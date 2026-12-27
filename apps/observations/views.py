"""Views for Shared AI Safety Workspace, Role-Separated Activity Details, Before/After, and Private Media."""

from __future__ import annotations

import logging
import threading

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import connections, transaction
from django.db.models import F
from django.http import FileResponse, HttpResponse, HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from apps.accounts.i18n import get_request_language
from apps.accounts.permissions import manager_required
from apps.ai_analysis.arabic_normalizer import (
    build_formal_official_report_context,
    localize_before_after,
    localize_limitations,
)
from apps.ai_analysis.image_annotator import (
    COLOR_BY_CLASSIFICATION,
    build_ai_hazard_boxes_from_result,
    refresh_yolo_run_annotated_image,
    render_ai_hazard_annotated_jpeg,
    resolve_effective_box_state,
)
from apps.ai_analysis.models import (
    CorrectiveSolution,
    DetectedHazard,
    DetectionHumanVerification,
    YOLODetectedObject,
)
from apps.ai_analysis.progress import get_analysis_progress, set_analysis_progress
from apps.ai_analysis.serializers import (
    build_engineer_activity_payload,
    build_manager_activity_payload,
    sanitize_intelligence_branding,
)
from apps.ai_analysis.tasks import (
    run_activity_safety_analysis_task,
    run_before_after_comparison_task,
)
from apps.audit.services import log_audit_event
from apps.notifications.models import Notification
from apps.profiles.models import EngineerProfile

from .forms import (
    BeforeAfterUploadForm,
    ManagerReviewForm,
    PhotoSafetyAnalysisForm,
    QuickPhotoScanForm,
    RecordCorrectiveActionForm,
)
from .models import (
    Activity,
    ActivityMedia,
    ManagerReview,
    SelectedCorrectiveAction,
)
from .report_exporter import (
    build_official_observation_docx,
    convert_docx_bytes_to_pdf_bytes,
)

logger = logging.getLogger(__name__)

UPSTREAM_503_WARNING_MESSAGE = (
    "ORASCOM HSE Intelligence cloud capacity is temporarily busy (HTTP 503). "
    "Your photograph was saved securely and an interim ORASCOM HSE Intelligence safety analysis + procedure retrieval was generated. "
    "You can re-run ORASCOM HSE Intelligence analysis anytime from this page."
)


def _has_upstream_fallback(analysis) -> bool:
    if analysis is None:
        return True
    return any("Upstream notice" in lim for lim in (analysis.limitations or []))


def _launch_background_analysis(
    activity_id: str,
    yolo_conf_threshold: float | None = None,
) -> None:
    """Dispatch analysis asynchronously so the UI can poll real server-side progress."""
    set_analysis_progress(
        activity_id,
        percent=10,
        stage_label="Queued for safety & object analysis",
        stage_label_ar="تم استلام الصورة وجاري بدء التحليل...",
        state="RUNNING",
    )
    if getattr(settings, "CELERY_TASK_ALWAYS_EAGER", False):
        def _runner():
            try:
                run_activity_safety_analysis_task(
                    activity_id,
                    yolo_conf_threshold=yolo_conf_threshold,
                )
            except Exception:
                logger.exception("Background safety analysis failed for activity %s", activity_id)
            finally:
                connections.close_all()

        t = threading.Thread(target=_runner, daemon=True)
        t.start()
    else:
        run_activity_safety_analysis_task.delay(
            activity_id,
            yolo_conf_threshold=yolo_conf_threshold,
        )


def dispatch_safety_analysis_safely(
    request,
    activity: Activity,
    *,
    success_message: str,
    yolo_conf_threshold: float | None = None,
) -> None:
    """Run vision safety analysis task without crashing the request if upstream fails."""
    try:
        run_activity_safety_analysis_task.delay(
            str(activity.id),
            yolo_conf_threshold=yolo_conf_threshold,
        )
    except Exception:
        logger.exception("Safety analysis task failed for activity %s", activity.id)
        if activity.latest_analysis is None:
            activity.status = Activity.Status.NEEDS_CLARIFICATION
            activity.save(update_fields=["status", "updated_at"])
        messages.warning(request, UPSTREAM_503_WARNING_MESSAGE)
        return

    activity.refresh_from_db()
    if _has_upstream_fallback(activity.latest_analysis):
        messages.warning(request, UPSTREAM_503_WARNING_MESSAGE)
    else:
        messages.success(request, success_message)


def _get_accessible_activity_or_403(request, pk):
    activity = get_object_or_404(Activity.objects.select_related("engineer"), pk=pk)
    if not Activity.objects.for_user(request.user).filter(pk=activity.pk).exists():
        log_audit_event(
            action="UNAUTHORIZED_ACTIVITY_ACCESS_DENIED",
            actor=request.user,
            target_type="activity",
            target_id=str(activity.id),
            request=request,
        )
        return None
    return activity


@login_required
def workspace_view(request):
    if request.method == "POST":
        form = PhotoSafetyAnalysisForm(request.POST, request.FILES)
        if form.is_valid():
            photo_cf = form.cleaned_data["photo"]
            meta = photo_cf._normalized_meta
            is_nm = bool(form.cleaned_data["is_near_miss"])
            act_type = (
                Activity.ActivityType.NEAR_MISS
                if is_nm
                else Activity.ActivityType.PHOTO_ANALYSIS
            )
            with transaction.atomic():
                activity = Activity.objects.create(
                    engineer=request.user,
                    activity_type=act_type,
                    analysis_type=form.cleaned_data["analysis_type"],
                    status=Activity.Status.UPLOADED,
                    title=form.cleaned_data["title"].strip(),
                    description=(form.cleaned_data.get("description") or "").strip(),
                    work_location_text=(form.cleaned_data.get("work_location_text") or "").strip(),
                    is_near_miss=is_nm,
                )
                ActivityMedia.objects.create(
                    activity=activity,
                    media_role=(
                        ActivityMedia.MediaRole.NEAR_MISS_EVIDENCE
                        if is_nm
                        else ActivityMedia.MediaRole.PRIMARY
                    ),
                    file=photo_cf,
                    sha256=meta.sha256,
                    width=meta.width,
                    height=meta.height,
                    original_format=meta.original_format,
                )
                if request.user.is_hse_engineer:
                    EngineerProfile.objects.filter(user=request.user).update(
                        total_recorded_activities=F("total_recorded_activities") + 1
                    )
                log_audit_event(
                    action="ACTIVITY_PHOTO_SUBMITTED",
                    actor=request.user,
                    target_type="activity",
                    target_id=str(activity.id),
                    request=request,
                    metadata={"activity_type": act_type, "sha256": meta.sha256},
                )
            if request.headers.get("X-Requested-With") == "XMLHttpRequest":
                _launch_background_analysis(
                    str(activity.id),
                    yolo_conf_threshold=form.cleaned_data.get("yolo_confidence_threshold"),
                )
                return JsonResponse(
                    {
                        "ok": True,
                        "activity_id": str(activity.id),
                        "progress_url": reverse("observations:analysis_progress", args=[activity.id]),
                        "redirect_url": reverse("observations:detail", args=[activity.id]),
                    },
                    status=202,
                )
            dispatch_safety_analysis_safely(
                request,
                activity,
                success_message="Photograph uploaded securely and safety analysis processed.",
                yolo_conf_threshold=form.cleaned_data.get("yolo_confidence_threshold"),
            )
            return redirect("observations:detail", pk=activity.id)
        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            err_parts = [
                f"{field}: {', '.join(str(e) for e in errs)}"
                for field, errs in form.errors.items()
            ]
            return JsonResponse(
                {
                    "ok": False,
                    "error": " | ".join(err_parts) or "Please check the uploaded photograph and required fields.",
                },
                status=400,
            )
        return render(
            request,
            "observations/workspace.html",
            {"form": form, "recent_activities": Activity.objects.for_user(request.user)[:8]},
            status=400,
        )

    initial_loc = (request.GET.get("location") or "").strip()
    return render(
        request,
        "observations/workspace.html",
        {
            "form": PhotoSafetyAnalysisForm(
                initial={"work_location_text": initial_loc} if initial_loc else None
            ),
            "recent_activities": Activity.objects.for_user(request.user)[:8],
        },
    )


@login_required
def quick_photo_scan_view(request):
    """Dedicated single-purpose page: upload a photo + location only for full AI & PPE inspection."""
    if request.method == "POST":
        form = QuickPhotoScanForm(request.POST, request.FILES)
        if form.is_valid():
            photo_cf = form.cleaned_data["photo"]
            meta = photo_cf._normalized_meta
            location = form.cleaned_data["work_location_text"].strip()
            with transaction.atomic():
                activity = Activity.objects.create(
                    engineer=request.user,
                    activity_type=Activity.ActivityType.PHOTO_ANALYSIS,
                    analysis_type=Activity.AnalysisType.CONSTRUCTION_SITE_PHOTO,
                    status=Activity.Status.UPLOADED,
                    title=f"Site Safety Scan — {location}"[:200],
                    description="Comprehensive site safety, PPE, fault, and emerging-hazard inspection.",
                    work_location_text=location,
                    is_near_miss=False,
                )
                ActivityMedia.objects.create(
                    activity=activity,
                    media_role=ActivityMedia.MediaRole.PRIMARY,
                    file=photo_cf,
                    sha256=meta.sha256,
                    width=meta.width,
                    height=meta.height,
                    original_format=meta.original_format,
                )
                if request.user.is_hse_engineer:
                    EngineerProfile.objects.filter(user=request.user).update(
                        total_recorded_activities=F("total_recorded_activities") + 1
                    )
                log_audit_event(
                    action="QUICK_PHOTO_SCAN_SUBMITTED",
                    actor=request.user,
                    target_type="activity",
                    target_id=str(activity.id),
                    request=request,
                    metadata={"location": location, "sha256": meta.sha256},
                )

            if request.headers.get("X-Requested-With") == "XMLHttpRequest":
                _launch_background_analysis(str(activity.id), yolo_conf_threshold=0.25)
                return JsonResponse(
                    {
                        "ok": True,
                        "activity_id": str(activity.id),
                        "progress_url": reverse("observations:analysis_progress", args=[activity.id]),
                        "redirect_url": reverse("observations:detail", args=[activity.id]),
                    },
                    status=202,
                )

            dispatch_safety_analysis_safely(
                request,
                activity,
                success_message="Photograph scanned securely and comprehensive safety analysis completed.",
                yolo_conf_threshold=0.25,
            )
            return redirect("observations:detail", pk=activity.id)

        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            err_parts = [
                f"{field}: {', '.join(str(e) for e in errs)}"
                for field, errs in form.errors.items()
            ]
            return JsonResponse(
                {
                    "ok": False,
                    "error": " | ".join(err_parts) or "Please upload a valid photo and specify the location.",
                },
                status=400,
            )
        return render(
            request,
            "observations/quick_scan.html",
            {"form": form},
            status=400,
        )

    initial_loc = (request.GET.get("location") or "").strip()
    return render(
        request,
        "observations/quick_scan.html",
        {
            "form": QuickPhotoScanForm(
                initial={"work_location_text": initial_loc} if initial_loc else None
            ),
        },
    )


def _build_detection_payload(activity: Activity, payload: dict, lang: str) -> dict:
    """Assemble role-safe YOLO, AI spatial hazard map, AI cross-review, and human audit state."""
    yolo_run = activity.latest_yolo_run
    latest_analysis = activity.latest_analysis
    primary_media = (
        activity.media_items.filter(media_role=ActivityMedia.MediaRole.PRIMARY).first()
        or activity.media_items.first()
    )
    original_url = reverse("observations:private_media", args=[primary_media.id]) if primary_media else ""
    annotated_url = (
        reverse("observations:annotated_image", args=[activity.id])
        if (yolo_run and yolo_run.annotated_image)
        else original_url
    )
    ai_annotated_url = (
        reverse("observations:ai_annotated_image", args=[activity.id])
        if primary_media
        else ""
    )
    img_w = (yolo_run.image_width if yolo_run and yolo_run.image_width else None) or (
        primary_media.width if primary_media else 0
    )
    img_h = (yolo_run.image_height if yolo_run and yolo_run.image_height else None) or (
        primary_media.height if primary_media else 0
    )
    ai_hazard_boxes = (
        build_ai_hazard_boxes_from_result(latest_analysis, img_w, img_h, lang=lang)
        if latest_analysis
        else []
    )

    detected_objects = (
        [resolve_effective_box_state(d, lang=lang) for d in yolo_run.detections.all()]
        if yolo_run
        else []
    )
    manual_qs = activity.detection_verifications.filter(
        is_manual_observation=True
    ).select_related("reviewed_by")
    manual_observations = [
        {
            "id": str(obs.id),
            "title": obs.manual_title,
            "observation_type": obs.manual_observation_type,
            "observation_type_label": obs.get_manual_observation_type_display(),
            "description": obs.corrected_description,
            "corrective_action": obs.corrected_action,
            "reviewer_notes": obs.reviewer_notes,
            "reviewed_by": obs.reviewed_by.full_name,
            "created_at": obs.created_at.strftime("%Y-%m-%d %H:%M"),
        }
        for obs in manual_qs
    ]

    unsafe_acts: list[dict] = []
    unsafe_conditions: list[dict] = []
    for haz in payload.get("hazards", []):
        kind = haz.get("observation_kind") or DetectedHazard.ObservationKind.UNSAFE_CONDITION
        if kind == DetectedHazard.ObservationKind.UNSAFE_ACT:
            unsafe_acts.append(haz)
        else:
            unsafe_conditions.append(haz)

    confirmed_count = sum(1 for d in detected_objects if d["effective_state"]["classification"] == "CONFIRMED_HAZARD")
    verified_safe_count = sum(1 for d in detected_objects if d["effective_state"]["classification"] == "VERIFIED_SAFE")
    rejected_count = sum(1 for d in detected_objects if d["effective_state"]["hidden"])
    pending_count = sum(1 for d in detected_objects if d["effective_state"]["verification_status"] == "PENDING_HUMAN_REVIEW")

    return {
        "yolo_run": yolo_run,
        "yolo_model": (
            {
                "model_name": yolo_run.model_name,
                "model_version": yolo_run.model_version,
                "weights_identifier": yolo_run.weights_identifier,
                "confidence_threshold": yolo_run.confidence_threshold,
                "iou_threshold": yolo_run.iou_threshold,
                "image_width": yolo_run.image_width,
                "image_height": yolo_run.image_height,
                "inference_ms": yolo_run.inference_ms,
                "status": yolo_run.status,
                "supported_categories": yolo_run.supported_categories,
                "unsupported_categories": yolo_run.unsupported_categories,
                "error_message": yolo_run.error_message,
            }
            if yolo_run
            else None
        ),
        "primary_media": primary_media,
        "original_image_url": original_url,
        "annotated_image_url": annotated_url,
        "ai_annotated_image_url": ai_annotated_url,
        "ai_hazard_boxes": ai_hazard_boxes,
        "detected_objects": detected_objects,
        "unsafe_acts": unsafe_acts,
        "unsafe_conditions": unsafe_conditions,
        "manual_observations": manual_observations,
        "verification_summary": {
            "total_detected": len(detected_objects),
            "confirmed_hazards": confirmed_count,
            "verified_safe": verified_safe_count,
            "rejected": rejected_count,
            "pending_review": pending_count,
            "manual_count": len(manual_observations),
        },
    }


@login_required
def activity_detail_view(request, pk):
    activity = _get_accessible_activity_or_403(request, pk)
    if activity is None:
        return HttpResponseForbidden("Access denied: you cannot view another engineer's activity.")

    lang = get_request_language(request)
    if request.user.is_hse_manager:
        payload = build_manager_activity_payload(activity, lang=lang)
        is_manager_view = True
    else:
        payload = build_engineer_activity_payload(activity, lang=lang)
        is_manager_view = False

    media_items = activity.media_items.all()
    selected_actions = activity.selected_actions.select_related("solution", "selected_by").all()
    reviews = activity.manager_reviews.select_related("reviewer").all()
    revisions = activity.revisions.select_related("revised_by").all()
    comparison = getattr(activity, "before_after_comparison", None)
    comparison_localized = localize_before_after(comparison, lang)
    comparison_limitations = (
        localize_limitations(
            [sanitize_intelligence_branding(lim) for lim in (comparison.limitations or [])],
            None,
            lang,
        )
        if comparison
        else []
    )
    near_miss_report = getattr(activity, "near_miss_report", None)
    detection_ctx = _build_detection_payload(activity, payload, lang)

    from apps.accounts.models import CustomUser
    from apps.workflows.models import (
        CorrectiveActionItem,
        RaciRole,
        WorkflowAttachment,
        WorkflowComment,
        WorkflowModule,
        WorkflowTimelineEvent,
    )

    collab_shares = activity.shares.select_related("shared_by").prefetch_related(
        "participants__user"
    )[:20]
    collab_actions = activity.workflow_actions.prefetch_related("participants__user")[:20]
    collab_comments = WorkflowComment.objects.filter(
        module=WorkflowModule.OBSERVATION, record_id=str(activity.id)
    ).select_related("author")[:40]
    collab_attachments = WorkflowAttachment.objects.filter(
        module=WorkflowModule.OBSERVATION, record_id=str(activity.id)
    ).select_related("uploaded_by")[:30]
    collab_timeline = WorkflowTimelineEvent.objects.filter(
        module=WorkflowModule.OBSERVATION, record_id=str(activity.id)
    ).select_related("actor")[:30]
    collab_users = (
        CustomUser.objects.filter(
            account_status=CustomUser.AccountStatus.ACTIVE, is_active=True
        ).order_by("role", "full_name")
        if request.user.is_hse_staff
        else CustomUser.objects.none()
    )

    from apps.notifications.services import get_contextual_email_history

    contextual_email_logs = (
        get_contextual_email_history(
            module=WorkflowModule.OBSERVATION,
            record_id=str(activity.id),
            action_refs=[a.reference_number for a in collab_actions],
            action_record_ids=[str(a.id) for a in collab_actions],
        )
        if request.user.is_hse_manager
        else []
    )

    return render(
        request,
        "observations/detail.html",
        {
            "activity": activity,
            "payload": payload,
            "is_manager_view": is_manager_view,
            "contextual_email_logs": contextual_email_logs,
            "webhook_configured": bool((settings.EMAIL_WEBHOOK_SECRET or "").strip()),
            "collab_shares": collab_shares,
            "collab_actions": collab_actions,
            "collab_comments": collab_comments,
            "collab_attachments": collab_attachments,
            "collab_timeline": collab_timeline,
            "collab_users": collab_users,
            "collab_raci_roles": RaciRole.choices,
            "collab_priorities": CorrectiveActionItem.Priority.choices,
            "media_items": media_items,
            "selected_actions": selected_actions,
            "reviews": reviews,
            "revisions": revisions,
            "comparison": comparison,
            "comparison_localized": comparison_localized,
            "comparison_limitations": comparison_limitations,
            "near_miss_report": near_miss_report,
            "action_form": RecordCorrectiveActionForm(),
            "review_form": ManagerReviewForm() if is_manager_view else None,
            "yolo_run": detection_ctx["yolo_run"],
            "primary_media": detection_ctx["primary_media"],
            "original_image_url": detection_ctx["original_image_url"],
            "annotated_image_url": detection_ctx["annotated_image_url"],
            "ai_annotated_image_url": detection_ctx["ai_annotated_image_url"],
            "ai_hazard_boxes": detection_ctx["ai_hazard_boxes"],
            "detected_objects": detection_ctx["detected_objects"],
            "unsafe_acts": detection_ctx["unsafe_acts"],
            "unsafe_conditions": detection_ctx["unsafe_conditions"],
            "manual_observations": detection_ctx["manual_observations"],
            "verification_summary": detection_ctx["verification_summary"],
            "verification_decisions": DetectionHumanVerification.Decision.choices,
            "manual_obs_types": DetectionHumanVerification.ManualObservationType.choices,
            "layer_legend": COLOR_BY_CLASSIFICATION,
        },
    )


@login_required
def activity_status_partial_view(request, pk):
    activity = _get_accessible_activity_or_403(request, pk)
    if activity is None:
        return HttpResponseForbidden("Access denied.")
    return render(request, "observations/partials/status_badge.html", {"activity": activity})


@login_required
@require_POST
def record_corrective_action_view(request, pk):
    activity = _get_accessible_activity_or_403(request, pk)
    if activity is None:
        return HttpResponseForbidden("Access denied.")

    form = RecordCorrectiveActionForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Please describe the implemented corrective action (min 5 chars).")
        return redirect("observations:detail", pk=activity.id)

    sol = None
    if form.cleaned_data.get("solution_id"):
        sol = CorrectiveSolution.objects.filter(
            pk=form.cleaned_data["solution_id"], analysis__activity=activity
        ).first()

    SelectedCorrectiveAction.objects.create(
        activity=activity,
        solution=sol,
        selected_by=request.user,
        action_taken=form.cleaned_data["action_taken"].strip(),
        implementation_notes=(form.cleaned_data.get("implementation_notes") or "").strip(),
    )
    # Action recorded requires qualified HSE Manager verification before closure.
    activity.status = Activity.Status.ACTION_RECORDED
    activity.save(update_fields=["status", "updated_at"])
    log_audit_event(
        action="CORRECTIVE_ACTION_RECORDED",
        actor=request.user,
        target_type="activity",
        target_id=str(activity.id),
        request=request,
        metadata={"solution_id": str(sol.id) if sol else None},
    )
    messages.success(
        request,
        "Corrective action recorded. Upload an After photograph or await HSE Manager verification.",
    )
    return redirect("observations:detail", pk=activity.id)


@login_required
def before_after_view(request):
    user_activities = Activity.objects.for_user(request.user).filter(
        media_items__media_role__in=[
            ActivityMedia.MediaRole.PRIMARY,
            ActivityMedia.MediaRole.BEFORE,
        ]
    ).distinct()[:30]

    if request.method == "POST":
        form = BeforeAfterUploadForm(request.POST, request.FILES)
        if form.is_valid():
            existing_id = form.cleaned_data.get("existing_activity_id")
            after_cf = form.cleaned_data["after_photo"]
            after_meta = after_cf._normalized_meta
            reported_action = form.cleaned_data["reported_action_taken"].strip()

            if existing_id:
                activity = _get_accessible_activity_or_403(request, existing_id)
                if activity is None:
                    return HttpResponseForbidden("Access denied.")
                if not activity.media_items.filter(
                    media_role__in=[ActivityMedia.MediaRole.PRIMARY, ActivityMedia.MediaRole.BEFORE]
                ).exists():
                    messages.error(request, "Selected activity does not have a Before photograph.")
                    return redirect("observations:before_after")
            else:
                before_cf = form.cleaned_data["before_photo"]
                before_meta = before_cf._normalized_meta
                with transaction.atomic():
                    activity = Activity.objects.create(
                        engineer=request.user,
                        activity_type=Activity.ActivityType.BEFORE_AFTER,
                        analysis_type=Activity.AnalysisType.BEFORE_AFTER_PHOTO,
                        status=Activity.Status.UPLOADED,
                        title=form.cleaned_data["title"].strip(),
                        work_location_text=(form.cleaned_data.get("work_location_text") or "").strip(),
                    )
                    ActivityMedia.objects.create(
                        activity=activity,
                        media_role=ActivityMedia.MediaRole.BEFORE,
                        file=before_cf,
                        sha256=before_meta.sha256,
                        width=before_meta.width,
                        height=before_meta.height,
                        original_format=before_meta.original_format,
                    )
                    if request.user.is_hse_engineer:
                        EngineerProfile.objects.filter(user=request.user).update(
                            total_recorded_activities=F("total_recorded_activities") + 1
                        )
                try:
                    run_activity_safety_analysis_task.delay(str(activity.id))
                except Exception:
                    logger.exception("Before-photo analysis failed for activity %s", activity.id)
                    if activity.latest_analysis is None:
                        activity.status = Activity.Status.NEEDS_CLARIFICATION
                        activity.save(update_fields=["status", "updated_at"])

            ActivityMedia.objects.create(
                activity=activity,
                media_role=ActivityMedia.MediaRole.AFTER,
                file=after_cf,
                sha256=after_meta.sha256,
                width=after_meta.width,
                height=after_meta.height,
                original_format=after_meta.original_format,
            )
            SelectedCorrectiveAction.objects.create(
                activity=activity,
                selected_by=request.user,
                action_taken=reported_action,
            )
            try:
                run_before_after_comparison_task.delay(str(activity.id), reported_action)
            except Exception:
                logger.exception("Before/After comparison failed for activity %s", activity.id)
                messages.warning(request, UPSTREAM_503_WARNING_MESSAGE)
                return redirect("observations:detail", pk=activity.id)

            activity.refresh_from_db()
            comparison = getattr(activity, "before_after_comparison", None)
            if _has_upstream_fallback(activity.latest_analysis) or (
                comparison and any("Upstream notice" in lim for lim in (comparison.limitations or []))
            ):
                messages.warning(request, UPSTREAM_503_WARNING_MESSAGE)
            else:
                messages.success(
                    request,
                    "Before / After comparison completed. Awaiting qualified HSE Manager verification for closure.",
                )
            if request.headers.get("X-Requested-With") == "XMLHttpRequest":
                set_analysis_progress(
                    str(activity.id),
                    percent=100,
                    stage_label="Before / After comparison completed",
                    stage_label_ar="اكتملت مقارنة قبل / بعد بنجاح",
                    state="COMPLETED",
                )
                return JsonResponse(
                    {
                        "ok": True,
                        "activity_id": str(activity.id),
                        "progress_url": reverse("observations:analysis_progress", args=[activity.id]),
                        "redirect_url": reverse("observations:detail", args=[activity.id]),
                    },
                    status=200,
                )
            return redirect("observations:detail", pk=activity.id)

        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            err_parts = [f"{f}: {', '.join(str(e) for e in errs)}" for f, errs in form.errors.items()]
            return JsonResponse(
                {"ok": False, "error": " | ".join(err_parts) or "Please check the Before / After form fields."},
                status=400,
            )

        return render(
            request,
            "observations/before_after.html",
            {"form": form, "candidate_activities": user_activities},
            status=400,
        )

    initial_loc = (request.GET.get("location") or "").strip()
    return render(
        request,
        "observations/before_after.html",
        {
            "form": BeforeAfterUploadForm(
                initial={"work_location_text": initial_loc} if initial_loc else None
            ),
            "candidate_activities": user_activities,
        },
    )


@manager_required
@require_POST
def manager_review_view(request, pk):
    activity = get_object_or_404(Activity.objects.select_related("engineer"), pk=pk)
    form = ManagerReviewForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Please provide a valid review decision and comments.")
        return redirect("observations:detail", pk=activity.id)

    decision = form.cleaned_data["decision"]
    physical_ok = bool(form.cleaned_data["physical_verification_confirmed"])
    if decision == ManagerReview.Decision.VERIFIED_CLOSED and not physical_ok:
        messages.error(
            request,
            "Closure requires confirming physical/documentary verification — visual images alone do not verify compliance.",
        )
        return redirect("observations:detail", pk=activity.id)

    with transaction.atomic():
        ManagerReview.objects.create(
            activity=activity,
            reviewer=request.user,
            decision=decision,
            comments=form.cleaned_data["comments"].strip(),
            physical_verification_confirmed=physical_ok,
        )
        if decision == ManagerReview.Decision.VERIFIED_CLOSED:
            activity.status = Activity.Status.CLOSED
        elif decision == ManagerReview.Decision.VERIFIED_OPEN:
            activity.status = Activity.Status.VERIFIED
        else:
            activity.status = Activity.Status.NEEDS_CLARIFICATION
        activity.save(update_fields=["status", "updated_at"])

        Notification.objects.create(
            recipient=activity.engineer,
            title=f"Manager Review: {activity.title}",
            message=f"Decision: {dict(ManagerReview.Decision.choices)[decision]}",
            link_url=f"/observations/{activity.id}/",
        )

    log_audit_event(
        action="MANAGER_REVIEW_SUBMITTED",
        actor=request.user,
        target_type="activity",
        target_id=str(activity.id),
        request=request,
        metadata={"decision": decision, "new_status": activity.status},
    )
    messages.success(request, f"Review recorded. Activity status is now {activity.get_status_display()}.")
    return redirect("observations:detail", pk=activity.id)


@login_required
@require_POST
def retry_ai_analysis_view(request, pk):
    """Retry live gemini-4-hydrogen analysis for an activity whose previous run fell back."""
    activity = _get_accessible_activity_or_403(request, pk)
    if activity is None:
        return HttpResponseForbidden("Access denied: you cannot retry another engineer's activity.")

    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        _launch_background_analysis(str(activity.id))
        return JsonResponse(
            {
                "ok": True,
                "activity_id": str(activity.id),
                "progress_url": reverse("observations:analysis_progress", args=[activity.id]),
                "redirect_url": reverse("observations:detail", args=[activity.id]),
            },
            status=202,
        )

    try:
        run_activity_safety_analysis_task.delay(str(activity.id))
    except Exception:
        logger.exception("Retry safety analysis failed for activity %s", activity.id)

    if activity.media_items.filter(media_role=ActivityMedia.MediaRole.AFTER).exists():
        latest_action = activity.selected_actions.order_by("-recorded_at").first()
        existing_comp = getattr(activity, "before_after_comparison", None)
        reported_action = (
            latest_action.action_taken
            if latest_action
            else (
                existing_comp.reported_action_taken
                if existing_comp
                else "Corrective action implemented"
            )
        )
        try:
            run_before_after_comparison_task.delay(str(activity.id), reported_action)
        except Exception:
            logger.exception("Retry Before/After comparison failed for activity %s", activity.id)

    log_audit_event(
        action="AI_SAFETY_ANALYSIS_RETRIED",
        actor=request.user,
        target_type="activity",
        target_id=str(activity.id),
        request=request,
    )

    activity.refresh_from_db()
    latest = activity.latest_analysis
    if latest and latest.execution_mode == "GEMINI_4_HYDROGEN_LIVE":
        messages.success(request, "ORASCOM HSE Intelligence analysis completed successfully.")
    else:
        messages.warning(
            request,
            "ORASCOM HSE Intelligence is still experiencing high demand (HTTP 503). "
            "Interim ORASCOM HSE Intelligence analysis remains available — retry again shortly.",
        )
    return redirect("observations:detail", pk=activity.id)


@login_required
def official_observation_report_view(request, pk):
    """Printable formal Egyptian Arabic / English official HSE inspection report."""
    activity = _get_accessible_activity_or_403(request, pk)
    if activity is None:
        return HttpResponseForbidden("Access denied.")
    report_lang = (request.GET.get("report_lang") or get_request_language(request)).strip().lower()
    if report_lang not in {"ar", "en"}:
        report_lang = "ar"
    payload = (
        build_manager_activity_payload(activity, lang=report_lang)
        if request.user.is_hse_manager
        else build_engineer_activity_payload(activity, lang=report_lang)
    )
    report = build_formal_official_report_context(activity, payload, report_lang=report_lang)
    return render(
        request,
        "observations/official_report_print.html",
        {
            "activity": activity,
            "report": report,
            "media_items": activity.media_items.all(),
        },
    )


@login_required
def official_observation_report_docx_view(request, pk):
    activity = _get_accessible_activity_or_403(request, pk)
    if activity is None:
        return HttpResponseForbidden("Access denied.")
    report_lang = (request.GET.get("report_lang") or get_request_language(request)).strip().lower()
    if report_lang not in {"ar", "en"}:
        report_lang = "ar"
    payload = (
        build_manager_activity_payload(activity, lang=report_lang)
        if request.user.is_hse_manager
        else build_engineer_activity_payload(activity, lang=report_lang)
    )
    docx_bytes = build_official_observation_docx(activity, payload, report_lang=report_lang)
    resp = HttpResponse(
        docx_bytes,
        content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )
    resp["Content-Disposition"] = f'attachment; filename="OC-HSE-561-{str(activity.id)[:8]}.docx"'
    return resp


@login_required
def official_observation_report_pdf_view(request, pk):
    activity = _get_accessible_activity_or_403(request, pk)
    if activity is None:
        return HttpResponseForbidden("Access denied.")
    report_lang = (request.GET.get("report_lang") or get_request_language(request)).strip().lower()
    if report_lang not in {"ar", "en"}:
        report_lang = "ar"
    payload = (
        build_manager_activity_payload(activity, lang=report_lang)
        if request.user.is_hse_manager
        else build_engineer_activity_payload(activity, lang=report_lang)
    )
    docx_bytes = build_official_observation_docx(activity, payload, report_lang=report_lang)
    pdf_bytes = convert_docx_bytes_to_pdf_bytes(docx_bytes, fallback_title=activity.title)
    resp = HttpResponse(pdf_bytes, content_type="application/pdf")
    resp["Content-Disposition"] = f'inline; filename="OC-HSE-561-{str(activity.id)[:8]}.pdf"'
    return resp


@login_required
def analysis_progress_json_view(request, pk):
    """Return real backend progress state for an in-flight or completed image analysis."""
    activity = _get_accessible_activity_or_403(request, pk)
    if activity is None:
        return HttpResponseForbidden("Access denied.")

    lang = get_request_language(request)
    prog = get_analysis_progress(str(activity.id))
    if prog is None:
        if activity.status in (
            Activity.Status.ANALYSIS_COMPLETED,
            Activity.Status.NEEDS_CLARIFICATION,
            Activity.Status.MANAGER_REVIEW_REQUIRED,
            Activity.Status.ACTION_RECORDED,
            Activity.Status.VERIFIED,
            Activity.Status.CLOSED,
        ):
            prog = {
                "activity_id": str(activity.id),
                "state": "COMPLETED",
                "percent": 100,
                "indeterminate_stage": False,
                "stage_label": "Analysis completed",
                "stage_label_ar": "اكتمل التحليل بنجاح",
                "error": "",
            }
        else:
            prog = {
                "activity_id": str(activity.id),
                "state": "RUNNING",
                "percent": None,
                "indeterminate_stage": True,
                "stage_label": "Analyzing site photograph...",
                "stage_label_ar": "جاري تحليل صورة الموقع...",
                "error": "",
            }

    return JsonResponse(
        {
            **prog,
            "display_stage": prog["stage_label_ar"] if lang == "ar" else prog["stage_label"],
            "redirect_url": reverse("observations:detail", args=[activity.id]),
        }
    )


@login_required
def annotated_image_proxy_view(request, pk):
    """Serve the backend-rendered 5-color YOLO annotated JPEG privately."""
    activity = _get_accessible_activity_or_403(request, pk)
    if activity is None:
        return HttpResponseForbidden("Access denied: you cannot view another engineer's evidence.")

    yolo_run = activity.latest_yolo_run
    if yolo_run and yolo_run.annotated_image:
        file_handle = yolo_run.annotated_image.open("rb")
    else:
        media = (
            activity.media_items.filter(media_role=ActivityMedia.MediaRole.PRIMARY).first()
            or activity.media_items.first()
        )
        if not media:
            return HttpResponse("No image evidence available.", status=404)
        file_handle = media.file.open("rb")

    resp = FileResponse(file_handle, content_type="image/jpeg")
    if request.GET.get("download") == "1":
        resp["Content-Disposition"] = f'attachment; filename="orascom-annotated-{str(activity.id)[:8]}.jpg"'
    return resp


@login_required
def ai_annotated_image_proxy_view(request, pk):
    """Serve the backend-rendered AI hazard & PPE annotated JPEG privately."""
    activity = _get_accessible_activity_or_403(request, pk)
    if activity is None:
        return HttpResponseForbidden("Access denied: you cannot view another engineer's evidence.")

    analysis = activity.latest_analysis
    if analysis and analysis.ai_annotated_image:
        resp = FileResponse(analysis.ai_annotated_image.open("rb"), content_type="image/jpeg")
    else:
        media = (
            activity.media_items.filter(media_role=ActivityMedia.MediaRole.PRIMARY).first()
            or activity.media_items.first()
        )
        if not media:
            return HttpResponse("No image evidence available.", status=404)
        with media.file.open("rb") as fh:
            orig_bytes = fh.read()
        if analysis:
            ai_boxes = build_ai_hazard_boxes_from_result(analysis, media.width, media.height, lang="en")
            rendered = render_ai_hazard_annotated_jpeg(orig_bytes, ai_boxes)
        else:
            rendered = orig_bytes
        resp = HttpResponse(rendered, content_type="image/jpeg")

    if request.GET.get("download") == "1":
        resp["Content-Disposition"] = f'attachment; filename="orascom-ai-hazards-{str(activity.id)[:8]}.jpg"'
    return resp


@login_required
def detection_data_json_view(request, pk):
    """Return structured YOLO + AI cross-review + human verification JSON for the viewer."""
    activity = _get_accessible_activity_or_403(request, pk)
    if activity is None:
        return HttpResponseForbidden("Access denied: you cannot access another engineer's detection data.")

    lang = get_request_language(request)
    payload = (
        build_manager_activity_payload(activity, lang=lang)
        if request.user.is_hse_manager
        else build_engineer_activity_payload(activity, lang=lang)
    )
    detection_ctx = _build_detection_payload(activity, payload, lang)
    data = {
        "activity_id": str(activity.id),
        "original_image_url": detection_ctx["original_image_url"],
        "annotated_image_url": detection_ctx["annotated_image_url"],
        "ai_annotated_image_url": detection_ctx["ai_annotated_image_url"],
        "ai_hazard_boxes": detection_ctx["ai_hazard_boxes"],
        "yolo_model": detection_ctx["yolo_model"],
        "detected_objects": detection_ctx["detected_objects"],
        "identified_hazards": payload.get("hazards", []),
        "unsafe_acts": detection_ctx["unsafe_acts"],
        "unsafe_conditions": detection_ctx["unsafe_conditions"],
        "corrective_solutions": payload.get("corrective_solutions", []),
        "manual_observations": detection_ctx["manual_observations"],
        "human_verification_status": {
            "activity_status": activity.status,
            "activity_status_label": activity.get_status_display(),
            **detection_ctx["verification_summary"],
        },
    }
    return JsonResponse(data)


@login_required
@require_POST
def verify_detection_view(request, pk):
    """Save an immutable human verification audit record for a YOLO detection or AI hazard."""
    activity = _get_accessible_activity_or_403(request, pk)
    if activity is None:
        return HttpResponseForbidden("Access denied: you cannot verify another engineer's activity.")

    decision = (request.POST.get("decision") or "").strip()
    if decision not in DetectionHumanVerification.Decision.values:
        messages.error(request, "Invalid verification decision.")
        return redirect("observations:detail", pk=activity.id)

    det_obj_id = (request.POST.get("detected_object_id") or "").strip()
    hazard_id = (request.POST.get("hazard_id") or "").strip()
    det_obj = None
    hazard = None

    if det_obj_id:
        det_obj = get_object_or_404(
            YOLODetectedObject.objects.select_related("yolo_run"),
            pk=det_obj_id,
            yolo_run__activity=activity,
        )
    if hazard_id:
        hazard = get_object_or_404(
            DetectedHazard,
            pk=hazard_id,
            analysis__activity=activity,
        )

    if det_obj is None and hazard is None:
        messages.error(request, "Select a detection or hazard to verify.")
        return redirect("observations:detail", pk=activity.id)

    corrected_desc = (request.POST.get("corrected_description") or "").strip()
    corrected_action = (request.POST.get("corrected_action") or "").strip()
    reviewer_notes = (request.POST.get("reviewer_notes") or "").strip()

    with transaction.atomic():
        verification = DetectionHumanVerification.objects.create(
            activity=activity,
            detected_object=det_obj,
            hazard=hazard,
            is_manual_observation=False,
            decision=decision,
            corrected_description=corrected_desc,
            corrected_action=corrected_action,
            reviewer_notes=reviewer_notes,
            reviewed_by=request.user,
        )
        if det_obj is not None:
            refresh_yolo_run_annotated_image(det_obj.yolo_run)

    log_audit_event(
        action="DETECTION_HUMAN_VERIFIED",
        actor=request.user,
        target_type="detection_verification",
        target_id=str(verification.id),
        request=request,
        metadata={
            "activity_id": str(activity.id),
            "detected_object_id": str(det_obj.id) if det_obj else None,
            "hazard_id": str(hazard.id) if hazard else None,
            "decision": decision,
        },
    )
    messages.success(request, "Human verification saved while preserving original AI & detection records.")
    return redirect("observations:detail", pk=activity.id)


@login_required
@require_POST
def add_manual_observation_view(request, pk):
    """Allow an engineer or manager to add a manual hazard or unsafe act not flagged by AI."""
    activity = _get_accessible_activity_or_403(request, pk)
    if activity is None:
        return HttpResponseForbidden("Access denied: you cannot modify another engineer's activity.")

    title = (request.POST.get("manual_title") or "").strip()
    obs_type = (request.POST.get("manual_observation_type") or "").strip()
    description = (request.POST.get("corrected_description") or "").strip()
    action_text = (request.POST.get("corrected_action") or "").strip()

    if not title or not description:
        messages.error(request, "Manual observation title and description are required.")
        return redirect("observations:detail", pk=activity.id)

    if obs_type not in DetectionHumanVerification.ManualObservationType.values:
        obs_type = DetectionHumanVerification.ManualObservationType.UNSAFE_CONDITION

    decision = (
        DetectionHumanVerification.Decision.PPE_ISSUE
        if obs_type == DetectionHumanVerification.ManualObservationType.PPE_ISSUE
        else DetectionHumanVerification.Decision.CONFIRMED_HAZARD
    )

    obs = DetectionHumanVerification.objects.create(
        activity=activity,
        is_manual_observation=True,
        decision=decision,
        manual_title=title[:200],
        manual_observation_type=obs_type,
        corrected_description=description,
        corrected_action=action_text,
        reviewer_notes=(request.POST.get("reviewer_notes") or "").strip(),
        reviewed_by=request.user,
    )
    log_audit_event(
        action="MANUAL_OBSERVATION_ADDED",
        actor=request.user,
        target_type="detection_verification",
        target_id=str(obs.id),
        request=request,
        metadata={"activity_id": str(activity.id), "type": obs_type},
    )
    messages.success(request, "Manual observation added to the activity audit log.")
    return redirect("observations:detail", pk=activity.id)


@login_required
def private_media_proxy_view(request, media_id):
    """Serve immutable activity evidence exclusively to owning Engineer or HSE Manager."""
    media = get_object_or_404(
        ActivityMedia.objects.select_related("activity"),
        pk=media_id,
    )
    if not Activity.objects.for_user(request.user).filter(pk=media.activity_id).exists():
        log_audit_event(
            action="UNAUTHORIZED_MEDIA_ACCESS_DENIED",
            actor=request.user,
            target_type="activity_media",
            target_id=str(media.id),
            request=request,
        )
        return HttpResponseForbidden("Access denied: you cannot view another engineer's private evidence.")

    return FileResponse(media.file.open("rb"), content_type="image/jpeg")
