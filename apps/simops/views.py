"""Views for the independent SIMOPS module with two-way central RACI Action Tracking."""

from __future__ import annotations

from django.conf import settings
from django.contrib import messages
from django.db.models import Q
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.views.decorators.http import require_POST

from apps.accounts.models import CustomUser
from apps.accounts.permissions import authenticated_usable_required, hse_staff_required, manager_required
from apps.audit.services import log_audit_event
from apps.company_procedures.models import CompanyProcedure
from apps.hazid.models import HazidStudy
from apps.hazop.models import HazopStudy
from apps.notifications.models import NotificationEventType
from apps.notifications.services import get_contextual_email_history, notify_user
from apps.risk_assessment.models import RiskAssessment
from apps.workflows.exports import build_excel_response, build_pdf_response
from apps.workflows.models import (
    CorrectiveActionItem,
    RaciRole,
    WorkflowAttachment,
    WorkflowComment,
    WorkflowModule,
    WorkflowTimelineEvent,
)
from apps.workflows.services import (
    add_workflow_comment,
    create_corrective_action,
    record_timeline_event,
    save_workflow_attachment,
    user_has_assigned_simops_action,
)

from .models import SimopsActivity, SimopsInterfaceConflict, SimopsRecord
from .services import ALLOWED_TRANSITIONS, detect_simops_overlaps, transition_simops_status


def _filtered_simops_queryset(request):
    qs = SimopsRecord.objects.select_related("coordinator", "hse_reviewer", "approved_by").all()
    status_filter = request.GET.get("status", "").strip().upper()
    query = request.GET.get("q", "").strip()
    if status_filter in dict(SimopsRecord.Status.choices):
        qs = qs.filter(status=status_filter)
    if query:
        qs = qs.filter(
            Q(reference_number__icontains=query)
            | Q(title__icontains=query)
            | Q(site_station__icontains=query)
            | Q(work_area__icontains=query)
        )
    return qs, status_filter, query


@hse_staff_required
def simops_index_view(request):
    qs, status_filter, query = _filtered_simops_queryset(request)
    all_qs = SimopsRecord.objects.all()
    today = timezone.localdate()

    # Central RACI actions scoped to SIMOPS (single source of truth)
    all_simops_actions = CorrectiveActionItem.objects.filter(
        Q(simops_record__isnull=False) | Q(source_module=WorkflowModule.SIMOPS)
    ).select_related("simops_record", "simops_activity").prefetch_related("participants__user")

    action_kpis = {
        "total": all_simops_actions.count(),
        "pending": all_simops_actions.filter(status=CorrectiveActionItem.Status.OPEN).count(),
        "in_progress": all_simops_actions.filter(status=CorrectiveActionItem.Status.IN_PROGRESS).count(),
        "awaiting_verification": all_simops_actions.filter(
            status=CorrectiveActionItem.Status.AWAITING_VERIFICATION
        ).count(),
        "verified_closed": all_simops_actions.filter(
            status=CorrectiveActionItem.Status.VERIFIED_CLOSED
        ).count(),
        "overdue": all_simops_actions.filter(due_date__lt=today)
        .exclude(
            status__in=[
                CorrectiveActionItem.Status.VERIFIED_CLOSED,
                CorrectiveActionItem.Status.CANCELLED,
            ]
        )
        .count(),
    }

    action_status_filter = request.GET.get("action_status", "").strip().upper()
    action_priority_filter = request.GET.get("action_priority", "").strip().upper()
    action_responsible_filter = request.GET.get("responsible", "").strip()
    action_due_before = request.GET.get("due_before", "").strip()
    action_simops_ref = request.GET.get("simops_ref", "").strip()

    filtered_actions = all_simops_actions
    if action_status_filter == "OVERDUE":
        filtered_actions = filtered_actions.filter(due_date__lt=today).exclude(
            status__in=[
                CorrectiveActionItem.Status.VERIFIED_CLOSED,
                CorrectiveActionItem.Status.CANCELLED,
            ]
        )
    elif action_status_filter in dict(CorrectiveActionItem.Status.choices):
        filtered_actions = filtered_actions.filter(status=action_status_filter)
    if action_priority_filter in dict(CorrectiveActionItem.Priority.choices):
        filtered_actions = filtered_actions.filter(priority=action_priority_filter)
    if action_responsible_filter:
        filtered_actions = filtered_actions.filter(
            participants__user_id=action_responsible_filter,
            participants__raci_role=RaciRole.RESPONSIBLE,
        ).distinct()
    if action_due_before:
        filtered_actions = filtered_actions.filter(due_date__lte=action_due_before)
    if action_simops_ref:
        filtered_actions = filtered_actions.filter(
            simops_record__reference_number__icontains=action_simops_ref
        )

    unlinked_simops_actions = (
        CorrectiveActionItem.objects.filter(
            source_module=WorkflowModule.SIMOPS, simops_record__isnull=True
        ).order_by("-created_at")
        if request.user.is_hse_manager
        else CorrectiveActionItem.objects.none()
    )

    kpis = {
        "total": all_qs.count(),
        "active": all_qs.filter(status=SimopsRecord.Status.ACTIVE).count(),
        "planned": all_qs.filter(
            status__in=[SimopsRecord.Status.DRAFT, SimopsRecord.Status.APPROVED]
        ).count(),
        "under_review": all_qs.filter(
            status__in=[
                SimopsRecord.Status.SUBMITTED_FOR_REVIEW,
                SimopsRecord.Status.COORDINATION_REVIEW,
            ]
        ).count(),
        "conflicts": SimopsInterfaceConflict.objects.filter(
            review_status__in=[
                SimopsInterfaceConflict.ReviewStatus.OPEN,
                SimopsInterfaceConflict.ReviewStatus.ESCALATED,
            ]
        ).count(),
        "open_actions": all_simops_actions.exclude(
            status__in=[
                CorrectiveActionItem.Status.VERIFIED_CLOSED,
                CorrectiveActionItem.Status.CANCELLED,
            ]
        ).count(),
        "suspended_or_closed": all_qs.filter(
            status__in=[SimopsRecord.Status.SUSPENDED, SimopsRecord.Status.CLOSED]
        ).count(),
    }
    return render(
        request,
        "simops/index.html",
        {
            "records": qs[:120],
            "all_simops_records": all_qs[:120],
            "kpis": kpis,
            "action_kpis": action_kpis,
            "simops_actions": filtered_actions[:120],
            "unlinked_simops_actions": unlinked_simops_actions,
            "status_filter": status_filter,
            "query": query,
            "statuses": SimopsRecord.Status.choices,
            "action_statuses": CorrectiveActionItem.Status.choices,
            "action_priorities": CorrectiveActionItem.Priority.choices,
            "action_status_filter": action_status_filter,
            "action_priority_filter": action_priority_filter,
            "action_responsible_filter": action_responsible_filter,
            "action_due_before": action_due_before,
            "action_simops_ref": action_simops_ref,
            "users": CustomUser.objects.filter(
                account_status=CustomUser.AccountStatus.ACTIVE, is_active=True
            ).order_by("full_name"),
        },
    )


@manager_required
@require_POST
def simops_reconcile_action_view(request):
    """Manually link an existing unlinked SIMOPS CorrectiveActionItem to a SimopsRecord."""
    action = get_object_or_404(CorrectiveActionItem, pk=request.POST.get("action_id"))
    simops = get_object_or_404(SimopsRecord, pk=request.POST.get("simops_id"))
    action.simops_record = simops
    action.source_module = WorkflowModule.SIMOPS
    action.source_record_id = str(simops.id)
    action.save(update_fields=["simops_record", "source_module", "source_record_id", "updated_at"])
    record_timeline_event(
        module=WorkflowModule.SIMOPS,
        record_id=str(simops.id),
        event_type="ACTION_RECONCILED",
        summary=f"Manager manually linked existing action {action.reference_number}.",
        actor=request.user,
    )
    log_audit_event(
        action="SIMOPS_ACTION_RECONCILED",
        actor=request.user,
        target_type="corrective_action_item",
        target_id=str(action.id),
        request=request,
        metadata={"simops_ref": simops.reference_number, "action_ref": action.reference_number},
    )
    messages.success(
        request,
        f"Action {action.reference_number} linked to SIMOPS {simops.reference_number}.",
    )
    return redirect("simops:index")


@hse_staff_required
def simops_create_or_edit_view(request, pk=None):
    record = get_object_or_404(SimopsRecord, pk=pk) if pk else None
    if request.method == "POST":
        title = (request.POST.get("title") or "").strip()
        site_station = (request.POST.get("site_station") or "").strip()
        work_area = (request.POST.get("work_area") or "").strip()
        p_start = parse_datetime(request.POST.get("planned_start") or "")
        p_end = parse_datetime(request.POST.get("planned_end") or "")
        if not title or not site_station or not work_area or not p_start or not p_end:
            messages.error(request, "Title, site/station, work area, start, and end timestamps are required.")
        elif p_end <= p_start:
            messages.error(request, "Planned end time must be after planned start time.")
        else:
            if record is None:
                record = SimopsRecord.objects.create(
                    title=title,
                    site_station=site_station,
                    work_area=work_area,
                    description=request.POST.get("description", ""),
                    planned_start=p_start,
                    planned_end=p_end,
                    responsible_department=request.POST.get("responsible_department", ""),
                    coordinator_id=request.POST.get("coordinator") or request.user.id,
                    hse_reviewer_id=request.POST.get("hse_reviewer") or None,
                    created_by=request.user,
                )
                audit_action = "SIMOPS_CREATED"
                summary = f"Created SIMOPS record {record.reference_number}."
            else:
                record.title = title
                record.site_station = site_station
                record.work_area = work_area
                record.description = request.POST.get("description", "")
                record.planned_start = p_start
                record.planned_end = p_end
                record.responsible_department = request.POST.get("responsible_department", "")
                if request.POST.get("coordinator"):
                    record.coordinator_id = request.POST["coordinator"]
                record.hse_reviewer_id = request.POST.get("hse_reviewer") or None
                record.save()
                audit_action = "SIMOPS_UPDATED"
                summary = f"Updated SIMOPS record {record.reference_number}."

            record.participating_engineers.set(request.POST.getlist("participating_engineers"))
            record.related_risk_assessments.set(request.POST.getlist("related_risk_assessments"))
            record.related_hazid_studies.set(request.POST.getlist("related_hazid_studies"))
            record.related_hazop_studies.set(request.POST.getlist("related_hazop_studies"))
            record.related_procedures.set(request.POST.getlist("related_procedures"))
            record_timeline_event(
                module=WorkflowModule.SIMOPS,
                record_id=str(record.id),
                event_type=audit_action,
                summary=summary,
                actor=request.user,
            )
            log_audit_event(
                action=audit_action,
                actor=request.user,
                target_type="simops_record",
                target_id=str(record.id),
                request=request,
                metadata={"reference": record.reference_number},
            )
            messages.success(request, f"SIMOPS record {record.reference_number} saved.")
            return redirect("simops:detail", pk=record.id)

    users = CustomUser.objects.filter(account_status=CustomUser.AccountStatus.ACTIVE, is_active=True).order_by("full_name")
    return render(
        request,
        "simops/form.html",
        {
            "record": record,
            "users": users,
            "risk_assessments": RiskAssessment.objects.all()[:60],
            "hazid_studies": HazidStudy.objects.all()[:60],
            "hazop_studies": HazopStudy.objects.all()[:60],
            "procedures": CompanyProcedure.objects.all()[:80],
        },
    )


@authenticated_usable_required
def simops_detail_view(request, pk):
    from apps.ptw.models import PermitToWork

    record = get_object_or_404(
        SimopsRecord.objects.select_related("coordinator", "hse_reviewer", "approved_by"),
        pk=pk,
    )
    is_site_readonly = bool(request.user.is_site_engineer)
    if is_site_readonly and not user_has_assigned_simops_action(request.user, record.id):
        return HttpResponseForbidden(
            "Access denied: you are not assigned to any corrective action linked to this SIMOPS record."
        )
    if not request.user.is_hse_staff and not is_site_readonly:
        return HttpResponseForbidden("Access denied.")

    activities = record.activities.all()
    conflicts = record.conflicts.select_related("activity_a", "activity_b").all()
    related_permits = (
        PermitToWork.objects.none()
        if is_site_readonly
        else PermitToWork.objects.filter(related_simops=record)
    )

    # Single source of truth: central RACI CorrectiveActionItem records linked to this SIMOPS record
    linked_actions_qs = (
        CorrectiveActionItem.objects.filter(
            Q(simops_record=record)
            | Q(source_module=WorkflowModule.SIMOPS, source_record_id=str(record.id))
        )
        .select_related("simops_activity", "verified_by")
        .prefetch_related("participants__user")
        .distinct()
        .order_by("-created_at")
    )
    if is_site_readonly:
        linked_actions_qs = linked_actions_qs.filter(participants__user=request.user)
    linked_actions = list(linked_actions_qs)

    comments = WorkflowComment.objects.filter(
        module=WorkflowModule.SIMOPS, record_id=str(record.id)
    ).select_related("author")
    attachments = WorkflowAttachment.objects.filter(
        module=WorkflowModule.SIMOPS, record_id=str(record.id)
    ).select_related("uploaded_by")
    timeline = WorkflowTimelineEvent.objects.filter(
        module=WorkflowModule.SIMOPS, record_id=str(record.id)
    ).select_related("actor")[:50]
    next_statuses = (
        []
        if is_site_readonly
        else [
            (s, dict(SimopsRecord.Status.choices)[s])
            for s in sorted(ALLOWED_TRANSITIONS.get(record.status, set()))
        ]
    )
    users = (
        CustomUser.objects.none()
        if is_site_readonly
        else CustomUser.objects.filter(account_status=CustomUser.AccountStatus.ACTIVE, is_active=True).order_by("full_name")
    )

    contextual_email_logs = (
        get_contextual_email_history(
            module=WorkflowModule.SIMOPS,
            record_id=str(record.id),
            action_refs=[a.reference_number for a in linked_actions],
            action_record_ids=[str(a.id) for a in linked_actions],
        )
        if request.user.is_hse_manager
        else []
    )
    return render(
        request,
        "simops/detail.html",
        {
            "record": record,
            "activities": activities,
            "conflicts": conflicts,
            "related_permits": related_permits,
            "linked_actions": linked_actions,
            "comments": comments,
            "attachments": attachments,
            "timeline": timeline,
            "next_statuses": next_statuses,
            "users": users,
            "can_edit_simops": not is_site_readonly,
            "is_site_engineer_readonly": is_site_readonly,
            "overlap_dimensions": SimopsInterfaceConflict.OverlapDimension.choices,
            "conflict_statuses": SimopsInterfaceConflict.ReviewStatus.choices,
            "action_priorities": CorrectiveActionItem.Priority.choices,
            "action_statuses": CorrectiveActionItem.Status.choices,
            "contextual_email_logs": contextual_email_logs,
            "webhook_configured": bool((settings.EMAIL_WEBHOOK_SECRET or "").strip()),
            "advisory_note": (
                f"{conflicts.filter(review_status='OPEN').count()} open interface conflict(s) detected. "
                "Human HSE authorization is mandatory — the platform never auto-approves or auto-prohibits operations."
            ),
        },
    )


@hse_staff_required
@require_POST
def simops_create_action_view(request, pk):
    """Create a central RACI CorrectiveActionItem directly linked to this SIMOPS record."""
    record = get_object_or_404(SimopsRecord, pk=pk)
    title = (request.POST.get("title") or "").strip()
    if len(title) < 3:
        messages.error(request, "Action title must be at least 3 characters.")
        return redirect("simops:detail", pk=record.id)

    simops_activity = None
    act_id = (request.POST.get("simops_activity") or "").strip()
    if act_id:
        simops_activity = SimopsActivity.objects.filter(pk=act_id, simops=record).first()

    participants = []
    for role_key in ("RESPONSIBLE", "ACCOUNTABLE", "CONSULTED", "INFORMED"):
        uids = request.POST.getlist(f"raci_{role_key.lower()}")
        for u in CustomUser.objects.filter(pk__in=uids):
            participants.append((u, role_key))

    item = create_corrective_action(
        title=title,
        description=request.POST.get("description", ""),
        source_module=WorkflowModule.SIMOPS,
        source_record_id=str(record.id),
        simops_record=record,
        simops_activity=simops_activity,
        priority=(request.POST.get("priority") or CorrectiveActionItem.Priority.MEDIUM).strip().upper(),
        due_date=request.POST.get("due_date") or None,
        created_by=request.user,
        participants=participants,
        request=request,
    )
    messages.success(request, f"Linked central RACI action {item.reference_number} created.")
    return redirect("simops:detail", pk=record.id)


@hse_staff_required
@require_POST
def simops_add_activity_view(request, pk):
    record = get_object_or_404(SimopsRecord, pk=pk)
    title = (request.POST.get("activity_title") or "").strip()
    location = (request.POST.get("work_location") or "").strip()
    p_start = parse_datetime(request.POST.get("planned_start") or "")
    p_end = parse_datetime(request.POST.get("planned_end") or "")
    if not title or not location or not p_start or not p_end or p_end <= p_start:
        messages.error(request, "Provide valid activity title, location, and time window.")
        return redirect("simops:detail", pk=record.id)
    SimopsActivity.objects.create(
        simops=record,
        activity_title=title,
        work_location=location,
        responsible_person=request.POST.get("responsible_person", ""),
        planned_start=p_start,
        planned_end=p_end,
        related_permit_ref=request.POST.get("related_permit_ref", ""),
        shared_equipment=request.POST.get("shared_equipment", ""),
        common_system=request.POST.get("common_system", ""),
        main_hazards=request.POST.get("main_hazards", ""),
        required_controls=request.POST.get("required_controls", ""),
        coordination_requirements=request.POST.get("coordination_requirements", ""),
    )
    record_timeline_event(
        module=WorkflowModule.SIMOPS,
        record_id=str(record.id),
        event_type="ACTIVITY_ADDED",
        summary=f"Added concurrent activity: {title}",
        actor=request.user,
    )
    messages.success(request, f"Concurrent activity '{title}' added.")
    return redirect("simops:detail", pk=record.id)


@hse_staff_required
@require_POST
def simops_detect_conflicts_view(request, pk):
    record = get_object_or_404(SimopsRecord, pk=pk)
    created = detect_simops_overlaps(record)
    if created:
        record_timeline_event(
            module=WorkflowModule.SIMOPS,
            record_id=str(record.id),
            event_type="CONFLICTS_FLAGGED",
            summary=f"Overlap check flagged {len(created)} potential conflict(s) for review.",
            actor=request.user,
        )
        log_audit_event(
            action="SIMOPS_CONFLICTS_DETECTED",
            actor=request.user,
            target_type="simops_record",
            target_id=str(record.id),
            request=request,
            metadata={"reference": record.reference_number, "new_conflicts": len(created)},
        )
        notify_user(
            recipient=record.hse_reviewer or record.coordinator,
            sender=request.user,
            title=f"SIMOPS Conflicts Flagged: {record.reference_number}",
            message=f"{len(created)} potential interface conflict(s) require manual HSE coordination review on {record.title}.",
            event_type=NotificationEventType.SIMOPS_CONFLICT_FLAGGED,
            link_url=f"/simops/{record.id}/",
            related_module=WorkflowModule.SIMOPS,
            related_record_id=str(record.id),
        )
        messages.warning(request, f"Flagged {len(created)} potential interaction(s) for human review.")
    else:
        messages.info(request, "No new overlapping interactions detected.")
    return redirect("simops:detail", pk=record.id)


@hse_staff_required
@require_POST
def simops_transition_view(request, pk):
    record = get_object_or_404(SimopsRecord, pk=pk)
    target = (request.POST.get("target_status") or "").strip().upper()
    try:
        transition_simops_status(
            simops=record,
            actor=request.user,
            target_status=target,
            notes=request.POST.get("notes", ""),
            request=request,
        )
        messages.success(request, f"SIMOPS transitioned to {record.get_status_display()}.")
    except PermissionError as exc:
        return HttpResponseForbidden(str(exc))
    except ValueError as exc:
        messages.error(request, str(exc))
    return redirect("simops:detail", pk=record.id)


@hse_staff_required
@require_POST
def simops_conflict_status_view(request, pk, conflict_id):
    record = get_object_or_404(SimopsRecord, pk=pk)
    conflict = get_object_or_404(SimopsInterfaceConflict, pk=conflict_id, simops=record)
    new_status = (request.POST.get("review_status") or "").strip().upper()
    if new_status in dict(SimopsInterfaceConflict.ReviewStatus.choices):
        conflict.review_status = new_status
        conflict.coordination_requirements = request.POST.get(
            "coordination_requirements", conflict.coordination_requirements
        )
        conflict.save(update_fields=["review_status", "coordination_requirements"])
        messages.success(request, "Conflict review status updated.")
    return redirect("simops:detail", pk=record.id)


@hse_staff_required
@require_POST
def simops_comment_view(request, pk):
    record = get_object_or_404(SimopsRecord, pk=pk)
    try:
        add_workflow_comment(
            module=WorkflowModule.SIMOPS,
            record_id=str(record.id),
            author=request.user,
            body=request.POST.get("body", ""),
            notify_recipients=[record.coordinator, record.hse_reviewer],
            link_url=f"/simops/{record.id}/",
            request=request,
        )
        messages.success(request, "Comment added.")
    except ValueError as exc:
        messages.error(request, str(exc))
    return redirect("simops:detail", pk=record.id)


@hse_staff_required
@require_POST
def simops_attachment_view(request, pk):
    record = get_object_or_404(SimopsRecord, pk=pk)
    try:
        save_workflow_attachment(
            module=WorkflowModule.SIMOPS,
            record_id=str(record.id),
            uploaded_file=request.FILES.get("file"),
            uploaded_by=request.user,
            caption=request.POST.get("caption", ""),
            request=request,
        )
        messages.success(request, "Attachment uploaded.")
    except ValueError as exc:
        messages.error(request, str(exc))
    return redirect("simops:detail", pk=record.id)


@hse_staff_required
def simops_export_excel_view(request):
    qs, _, _ = _filtered_simops_queryset(request)
    headers = ["Reference", "Title", "Site / Station", "Work Area", "Planned Start", "Planned End", "Coordinator", "Status", "Open Conflicts", "Linked Actions"]
    rows = [
        [
            r.reference_number,
            r.title,
            r.site_station,
            r.work_area,
            r.planned_start.strftime("%Y-%m-%d %H:%M"),
            r.planned_end.strftime("%Y-%m-%d %H:%M"),
            r.coordinator.full_name,
            r.get_status_display(),
            r.conflicts.filter(review_status="OPEN").count(),
            r.corrective_actions.count(),
        ]
        for r in qs
    ]
    log_audit_event(action="SIMOPS_EXPORT_EXCEL", actor=request.user, target_type="simops_register", request=request)
    return build_excel_response(
        filename="orascom_simops_register.xlsx",
        sheet_title="SIMOPS Register",
        headers=headers,
        rows=rows,
    )


@hse_staff_required
def simops_export_pdf_view(request):
    qs, _, _ = _filtered_simops_queryset(request)
    headers = ["Reference", "Title", "Site", "Area", "Window", "Coordinator", "Status"]
    rows = [
        [
            r.reference_number,
            r.title,
            r.site_station,
            r.work_area,
            f"{r.planned_start:%Y-%m-%d %H:%M} → {r.planned_end:%Y-%m-%d %H:%M}",
            r.coordinator.full_name,
            r.get_status_display(),
        ]
        for r in qs
    ]
    log_audit_event(action="SIMOPS_EXPORT_PDF", actor=request.user, target_type="simops_register", request=request)
    return build_pdf_response(
        filename="orascom_simops_register.pdf",
        title="SIMOPS Register",
        subtitle="Simultaneous Operations Management — Authorized Export",
        headers=headers,
        rows=rows,
    )
