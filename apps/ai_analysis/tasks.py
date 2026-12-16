"""Celery background tasks orchestrating retrieval-first safety & Before/After analysis."""

from __future__ import annotations

from celery import shared_task
from django.core.files.base import ContentFile
from django.db import transaction

from apps.audit.services import log_audit_event
from apps.notifications.models import Notification
from apps.observations.models import Activity, ActivityMedia, BeforeAfterComparison
from apps.station_diagrams.retriever import retrieve_matching_station_diagram

from .before_after_analyzer import compare_before_after_photos
from .corrective_action_generator import generate_corrective_options
from .hazard_detector import classify_severity_band
from .image_annotator import (
    build_ai_hazard_boxes_from_result,
    refresh_yolo_run_annotated_image,
    render_ai_hazard_annotated_jpeg,
)
from .models import (
    AIAnalysis,
    AIAnalysisReference,
    CorrectiveSolution,
    DetectedHazard,
    YOLODetectedObject,
    YOLODetectionRun,
)
from .procedure_retriever import retrieve_relevant_procedures
from .progress import set_analysis_progress
from .schemas import DetectedHazardSchema
from .standards_retriever import retrieve_relevant_standards
from .vision_analyzer import analyze_site_photograph
from .yolo_detector import run_yolo_detection


CATEGORY_TO_GROUP = {
    "ELIMINATION": CorrectiveSolution.SolutionGroup.STANDARDS_ALIGNED,
    "SUBSTITUTION": CorrectiveSolution.SolutionGroup.LONG_TERM_PREVENTIVE,
    "ENGINEERING": CorrectiveSolution.SolutionGroup.ENGINEERING,
    "ADMINISTRATIVE": CorrectiveSolution.SolutionGroup.ADMINISTRATIVE,
    "TEMPORARY_RISK_REDUCTION": CorrectiveSolution.SolutionGroup.TEMPORARY_RISK_REDUCTION,
    "LONG_TERM_PREVENTIVE": CorrectiveSolution.SolutionGroup.LONG_TERM_PREVENTIVE,
    "PPE": CorrectiveSolution.SolutionGroup.PRACTICAL_SITE,
}


def _canonical_retrieval_categories(hazards: list[DetectedHazardSchema]) -> list[str]:
    """Map Gemini hazard categories and observation kinds to canonical RAG categories."""
    ordered: list[str] = []
    seen: set[str] = set()

    def _push(cat: str) -> None:
        if cat and cat not in seen:
            seen.add(cat)
            ordered.append(cat)

    for haz in hazards:
        text = f"{haz.hazard_category} {haz.hazard_name} {haz.observation_kind}".lower()
        if any(k in text for k in ("height", "scaffold", "fall", "ladder", "opening", "edge", "roof")):
            _push("work_at_height")
        if any(k in text for k in ("ppe", "helmet", "vest", "boot", "shoe", "barefoot", "glove", "goggle", "harness")):
            _push("ppe")
        if any(k in text for k in ("electr", "cable", "wire", "plug", "panel", "loto", "gfci", "voltage")):
            _push("electrical")
        if any(k in text for k in ("lift", "crane", "sling", "rig", "hoist", "excavator", "forklift", "vehicle")):
            _push("lifting")
        if any(k in text for k in ("trench", "excavat", "soil", "shor", "spoil")):
            _push("excavation")
        if any(k in text for k in ("fire", "weld", "hot", "cylinder", "flamm")):
            _push("fire_hot_work")
        if haz.hazard_category in {
            "work_at_height",
            "ppe",
            "electrical",
            "lifting",
            "excavation",
            "fire_hot_work",
            "other",
        }:
            _push(haz.hazard_category)
    return ordered or ["other"]


@shared_task
def run_activity_safety_analysis_task(
    activity_id: str,
    yolo_conf_threshold: float | None = None,
) -> str:
    set_analysis_progress(
        activity_id,
        percent=10,
        stage_label="Validating uploaded site photograph",
        stage_label_ar="جاري التحقق من الصورة المرفوعة...",
        state="RUNNING",
    )
    try:
        activity = Activity.objects.select_related("engineer").get(pk=activity_id)
        activity.status = Activity.Status.PROCESSING
        activity.save(update_fields=["status", "updated_at"])

        media = (
            activity.media_items.filter(
                media_role__in=[
                    ActivityMedia.MediaRole.PRIMARY,
                    ActivityMedia.MediaRole.BEFORE,
                    ActivityMedia.MediaRole.NEAR_MISS_EVIDENCE,
                ]
            )
            .order_by("created_at")
            .first()
        )
        if media is None:
            activity.status = Activity.Status.NEEDS_CLARIFICATION
            activity.save(update_fields=["status", "updated_at"])
            set_analysis_progress(
                activity_id,
                percent=None,
                stage_label="No image media found for analysis",
                stage_label_ar="لم يتم العثور على صورة للتحليل",
                state="FAILED",
                error="No image media attached to this activity.",
            )
            return "NO_MEDIA"

        with media.file.open("rb") as fh:
            image_bytes = fh.read()

        # Step 1: Run backend YOLO object detection (never fabricates coordinates)
        set_analysis_progress(
            activity_id,
            percent=25,
            stage_label="Detecting objects & PPE with YOLO11n",
            stage_label_ar="جاري رصد العناصر ومهمات الوقاية (YOLO11n)...",
            state="RUNNING",
            indeterminate_stage=True,
        )
        yolo_outcome = run_yolo_detection(
            image_bytes,
            conf_threshold=yolo_conf_threshold,
        )

        # Step 2: Retrieve matching Station P&ID context & run multimodal vision analysis
        pid_context = retrieve_matching_station_diagram(
            work_location_text=activity.work_location_text,
            title=activity.title,
            description=activity.description,
        )
        set_analysis_progress(
            activity_id,
            percent=45,
            stage_label="Running comprehensive hazard & P&ID-aware risk analysis",
            stage_label_ar="جاري التحليل الشامل للمخاطر وربطه بمخططات المحطة...",
            state="RUNNING",
            indeterminate_stage=True,
        )
        outcome = analyze_site_photograph(
            image_bytes=image_bytes,
            title=activity.title,
            description=activity.description,
            analysis_type=activity.analysis_type,
            work_location_text=activity.work_location_text,
            is_near_miss=activity.is_near_miss,
            yolo_outcome=yolo_outcome,
            pid_context=pid_context,
        )
        vision_res = outcome.result

        # Retrieval-first grounding against ORASCOM procedures + verified standards
        set_analysis_progress(
            activity_id,
            percent=75,
            stage_label="Matching ORASCOM procedures & international standards",
            stage_label_ar="جاري مطابقة إجراءات أوراسكوم والمعايير المعتمدة...",
            state="RUNNING",
        )
        query_terms = [activity.title, activity.description, vision_res.summary]
        if vision_res.hazards:
            query_terms.extend(h.hazard_name for h in vision_res.hazards)
            query_terms.extend(h.directly_observed_evidence for h in vision_res.hazards)
        combined_query = " ".join(t for t in query_terms if t)
        retrieval_cats = _canonical_retrieval_categories(list(vision_res.hazards))
        primary_cat = retrieval_cats[0]

        proc_refs_by_id: dict[str, dict] = {}
        std_refs_by_id: dict[str, dict] = {}
        for cat in retrieval_cats[:3]:
            for pr in retrieve_relevant_procedures(
                combined_query,
                category=cat,
                limit=4,
                allow_pending_fallback=True,
            ):
                proc_refs_by_id.setdefault(pr["citation_id"], pr)
            for sr in retrieve_relevant_standards(
                combined_query,
                category=cat,
                limit=4,
            ):
                std_refs_by_id.setdefault(sr["citation_id"], sr)
        proc_refs = sorted(proc_refs_by_id.values(), key=lambda x: -x["score"])[:6]
        std_refs = sorted(std_refs_by_id.values(), key=lambda x: -x["score"])[:6]

        set_analysis_progress(
            activity_id,
            percent=88,
            stage_label="Generating per-standard corrective actions & visual overlays",
            stage_label_ar="جاري إعداد الحلول التصحيحية حسب المعايير ورسم تحديد المخاطر...",
            state="RUNNING",
        )
        first_hazard_schema: DetectedHazardSchema | None = (
            vision_res.hazards[0] if vision_res.hazards else None
        )
        plan_outcome = (
            generate_corrective_options(
                hazard=first_hazard_schema,
                hazards=list(vision_res.hazards),
                proc_refs=proc_refs,
                std_refs=std_refs,
            )
            if first_hazard_schema is not None
            else None
        )
    except Exception as exc:
        set_analysis_progress(
            activity_id,
            percent=None,
            stage_label="Analysis failed",
            stage_label_ar="تعذر إتمام التحليل",
            state="FAILED",
            error=str(exc),
        )
        raise

    raw_payload = vision_res.model_dump()
    if pid_context is not None:
        raw_payload["station_pid_context"] = pid_context
    if plan_outcome is not None:
        raw_payload["corrective_plan"] = plan_outcome.result.model_dump()
    raw_payload["yolo_summary"] = {
        "status": yolo_outcome.status,
        "model_name": yolo_outcome.model_name,
        "model_version": yolo_outcome.model_version,
        "weights_identifier": yolo_outcome.weights_identifier,
        "detections_count": len(yolo_outcome.detections),
    }

    review_map = {r.detection_key: r for r in (vision_res.yolo_detection_reviews or [])}

    img_w = yolo_outcome.image_width or media.width
    img_h = yolo_outcome.image_height or media.height
    ai_boxes = build_ai_hazard_boxes_from_result(
        vision_res,
        width=img_w,
        height=img_h,
        lang="en",
    )
    ai_annotated_file = None
    try:
        ai_annotated_bytes = render_ai_hazard_annotated_jpeg(image_bytes, ai_boxes)
        ai_annotated_file = ContentFile(
            ai_annotated_bytes,
            name=f"ai_annotated_{activity.id}.jpg",
        )
    except Exception:
        ai_annotated_file = None

    with transaction.atomic():
        yolo_run = YOLODetectionRun.objects.create(
            activity=activity,
            source_media=media,
            model_name=yolo_outcome.model_name,
            model_version=yolo_outcome.model_version,
            weights_identifier=yolo_outcome.weights_identifier,
            confidence_threshold=yolo_outcome.confidence_threshold,
            iou_threshold=yolo_outcome.iou_threshold,
            image_width=yolo_outcome.image_width,
            image_height=yolo_outcome.image_height,
            inference_ms=yolo_outcome.inference_ms,
            supported_categories=yolo_outcome.supported_categories,
            unsupported_categories=yolo_outcome.unsupported_categories,
            status=(
                YOLODetectionRun.RunStatus.COMPLETED
                if yolo_outcome.status == "COMPLETED"
                else YOLODetectionRun.RunStatus.FAILED
            ),
            error_message=yolo_outcome.error_message,
        )

        analysis = AIAnalysis.objects.create(
            activity=activity,
            model_id=outcome.model_id,
            execution_mode=outcome.execution_mode,
            thinking_level="high",
            interaction_id=outcome.interaction_id,
            summary=vision_res.summary,
            image_quality_adequate=vision_res.image_quality_adequate,
            persons_ppe=[p.model_dump() for p in vision_res.persons],
            overall_confidence=vision_res.overall_confidence,
            limitations=vision_res.limitations,
            raw_payload=raw_payload,
            ai_annotated_image=ai_annotated_file,
        )

        for det in yolo_outcome.detections:
            rev = review_map.get(det.detection_key)
            YOLODetectedObject.objects.create(
                yolo_run=yolo_run,
                analysis=analysis,
                detection_key=det.detection_key,
                source_model_slot=det.source_model_slot,
                class_id=det.class_id,
                raw_label=det.raw_label,
                object_category=det.object_category,
                confidence=det.confidence,
                x1=det.x1,
                y1=det.y1,
                x2=det.x2,
                y2=det.y2,
                norm_x1=det.norm_x1,
                norm_y1=det.norm_y1,
                norm_x2=det.norm_x2,
                norm_y2=det.norm_y2,
                ai_classification=(
                    rev.classification
                    if rev
                    else YOLODetectedObject.Classification.DETECTED_OBJECT
                ),
                ai_yolo_agreement=(
                    rev.yolo_agreement
                    if rev
                    else YOLODetectedObject.Agreement.AGREES
                ),
                ai_disagreement_reason=rev.disagreement_note if rev else "",
                ai_short_explanation=(
                    rev.short_explanation
                    if rev
                    else f"{det.object_category} detected ({int(round(det.confidence * 100))}%)."
                ),
                ai_short_explanation_ar=rev.short_explanation_ar if rev else "",
                ai_corrective_action=rev.recommended_action if rev else "",
                ai_corrective_action_ar=rev.recommended_action_ar if rev else "",
                ai_severity=rev.severity_band if rev else "LOW",
            )

        first_hazard_obj: DetectedHazard | None = None

        for h in vision_res.hazards:
            h_obj = DetectedHazard.objects.create(
                analysis=analysis,
                hazard_name=h.hazard_name,
                hazard_category=h.hazard_category,
                observation_kind=h.observation_kind,
                severity_band=classify_severity_band(h),
                directly_observed_evidence=h.directly_observed_evidence,
                reasonable_safety_inference=h.reasonable_safety_inference,
                unverifiable_from_photograph=h.unverifiable_from_photograph,
                image_region=h.image_region_or_description,
                box_2d=list(h.box_2d or []),
                why_dangerous=h.why_it_is_dangerous,
                potential_consequences=h.potential_consequences,
                missing_controls=h.missing_or_inadequate_controls,
                immediate_actions=h.immediate_actions,
                recommended_corrective_actions=h.recommended_corrective_actions,
                verification_requirements=h.additional_verification_requirements,
                confidence_level=h.confidence_level,
                uncertainties=h.uncertainties,
            )
            if first_hazard_obj is None:
                first_hazard_obj = h_obj

        if plan_outcome is not None:
            for idx, opt in enumerate(plan_outcome.result.options, start=1):
                CorrectiveSolution.objects.create(
                    analysis=analysis,
                    hazard=first_hazard_obj,
                    option_order=idx,
                    solution_title=opt.solution_title,
                    solution_group=CATEGORY_TO_GROUP.get(
                        opt.control_category,
                        CorrectiveSolution.SolutionGroup.PRACTICAL_SITE,
                    ),
                    control_category=opt.control_category,
                    hierarchy_rank=opt.hierarchy_rank,
                    exact_action_steps=opt.exact_action_steps,
                    required_materials=opt.required_materials_or_equipment,
                    implementation_method=opt.implementation_method,
                    expected_safety_benefit=opt.expected_safety_benefit,
                    limitations=opt.limitations,
                    relative_cost_level=opt.relative_cost_level,
                    implementation_difficulty=opt.implementation_difficulty,
                    permanence=opt.temporary_or_permanent,
                    additional_verification_needed=opt.additional_verification_needed,
                )

        # Persist Manager-only verified technical references (and flagged pending previews)
        for pr in proc_refs:
            is_active = bool(pr.get("approved"))
            AIAnalysisReference.objects.create(
                analysis=analysis,
                obligation_tier="COMPANY_PROCEDURE",
                procedure_excerpt=pr["excerpt_obj"],
                verbatim_excerpt=pr["text"][:1000],
                applicability_explanation=(
                    "Retrieved from ACTIVE_CONTROLLED ORASCOM procedure."
                    if is_active
                    else "Retrieved from local ORASCOM procedure currently PENDING_CONTROLLED_COPY_VERIFICATION."
                ),
                verification_status=(
                    AIAnalysisReference.VerificationStatus.VERIFIED
                    if is_active
                    else AIAnalysisReference.VerificationStatus.UNVERIFIED_FLAGGED
                ),
                ai_confidence=vision_res.overall_confidence,
            )

        for sr in std_refs:
            AIAnalysisReference.objects.create(
                analysis=analysis,
                obligation_tier=sr["obligation_tier"],
                standard_clause=sr["clause_obj"],
                verbatim_excerpt=sr["excerpt"],
                applicability_explanation=f"Matched {sr['authority']} {sr['identifier']} ({sr['clause_number']}).",
                verification_status=AIAnalysisReference.VerificationStatus.VERIFIED,
                ai_confidence=vision_res.overall_confidence,
            )

        if outcome.upstream_warning or not vision_res.image_quality_adequate:
            activity.status = Activity.Status.NEEDS_CLARIFICATION
        else:
            activity.status = Activity.Status.ANALYSIS_COMPLETED
        activity.save(update_fields=["status", "updated_at"])

        Notification.objects.create(
            recipient=activity.engineer,
            title=f"Safety Analysis Ready: {activity.title}",
            message=f"Status: {activity.get_status_display()}",
            link_url=f"/observations/{activity.id}/",
        )

    if yolo_run.image_width > 0 and yolo_run.image_height > 0:
        try:
            refresh_yolo_run_annotated_image(yolo_run)
        except Exception:
            pass

    audit_meta = {
        "model_id": outcome.model_id,
        "execution_mode": outcome.execution_mode,
        "hazards_count": len(vision_res.hazards),
        "yolo_detections_count": len(yolo_outcome.detections),
    }
    if outcome.upstream_warning:
        audit_meta["upstream_warning"] = outcome.upstream_warning
    log_audit_event(
        action="AI_SAFETY_ANALYSIS_COMPLETED",
        actor=activity.engineer,
        target_type="activity",
        target_id=str(activity.id),
        metadata=audit_meta,
    )
    set_analysis_progress(
        activity_id,
        percent=100,
        stage_label="Analysis completed",
        stage_label_ar="اكتمل التحليل بنجاح",
        state="COMPLETED",
    )
    return str(analysis.id)


@shared_task
def run_before_after_comparison_task(activity_id: str, reported_action_taken: str) -> str:
    activity = Activity.objects.select_related("engineer").get(pk=activity_id)
    before_media = (
        activity.media_items.filter(
            media_role__in=[ActivityMedia.MediaRole.BEFORE, ActivityMedia.MediaRole.PRIMARY]
        )
        .order_by("created_at")
        .first()
    )
    after_media = (
        activity.media_items.filter(media_role=ActivityMedia.MediaRole.AFTER)
        .order_by("-created_at")
        .first()
    )
    if before_media is None or after_media is None:
        raise ValueError("Both Before and After photographs are required for comparison.")

    with before_media.file.open("rb") as b_fh:
        before_bytes = b_fh.read()
    with after_media.file.open("rb") as a_fh:
        after_bytes = a_fh.read()

    latest = activity.latest_analysis
    orig_hazard = activity.title
    if latest and latest.hazards.exists():
        orig_hazard = latest.hazards.first().hazard_name

    outcome = compare_before_after_photos(
        before_bytes=before_bytes,
        after_bytes=after_bytes,
        original_hazard=orig_hazard,
        reported_action_taken=reported_action_taken,
    )
    res = outcome.result

    with transaction.atomic():
        BeforeAfterComparison.objects.update_or_create(
            activity=activity,
            defaults={
                "before_media": before_media,
                "after_media": after_media,
                "reported_action_taken": reported_action_taken,
                "original_hazard": res.original_hazard,
                "visible_before_condition": res.visible_before_condition,
                "visible_after_condition": res.visible_after_condition,
                "differences_between_images": res.differences_between_images,
                "remaining_visible_hazards": res.remaining_visible_hazards,
                "new_potential_hazards": res.new_potential_hazards,
                "missing_evidence": res.missing_evidence,
                "recommended_further_action": res.recommended_further_action,
                "ai_assessment": res.ai_assessment,
                "confidence_level": res.confidence_level,
                "limitations": res.limitations,
                "model_id": outcome.model_id,
                "execution_mode": outcome.execution_mode,
            },
        )
        activity.activity_type = Activity.ActivityType.BEFORE_AFTER
        activity.status = Activity.Status.MANAGER_REVIEW_REQUIRED
        activity.save(update_fields=["activity_type", "status", "updated_at"])

    log_audit_event(
        action="BEFORE_AFTER_COMPARISON_COMPLETED",
        actor=activity.engineer,
        target_type="activity",
        target_id=str(activity.id),
        metadata={"ai_assessment": res.ai_assessment, "execution_mode": outcome.execution_mode},
    )
    return res.ai_assessment
