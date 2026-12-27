"""Views for the independent Permit to Work (PTW) module."""

from __future__ import annotations

from datetime import timedelta

from django.contrib import messages
from django.db.models import Q
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.views.decorators.http import require_POST

from apps.accounts.models import CustomUser
from apps.accounts.permissions import hse_staff_required, manager_required
from apps.audit.services import log_audit_event
from apps.chemical_safety.models import ChemicalRecord
from apps.company_procedures.models import CompanyProcedure
from apps.hazid.models import HazidStudy
from apps.hazop.models import HazopStudy
from apps.risk_assessment.models import RiskAssessment
from apps.simops.models import SimopsRecord
from apps.workflows.exports import build_excel_response, build_pdf_response
from apps.workflows.models import (
    WorkflowAttachment,
    WorkflowComment,
    WorkflowModule,
    WorkflowTimelineEvent,
)
from apps.workflows.services import (
    add_workflow_comment,
    record_timeline_event,
    save_workflow_attachment,
)

from .models import PermitToWork, PermitTypeConfig
from .services import (
    PTW_TRANSITIONS,
    compute_completeness_advisory,
    ensure_default_permit_types,
    sync_expired_permits,
    transition_ptw_status,
)


def _filtered_permits(request):
    qs = PermitToWork.objects.select_related(
        "permit_type", "performing_authority", "hse_reviewer", "related_simops"
    ).all()
    status_filter = request.GET.get("status", "").strip().upper()
    type_filter = request.GET.get("permit_type", "").strip()
    query = request.GET.get("q", "").strip()
    if status_filter in dict(PermitToWork.Status.choices):
        qs = qs.filter(status=status_filter)
    if type_filter:
        qs = qs.filter(permit_type_id=type_filter)
    if query:
        qs = qs.filter(
            Q(reference_number__icontains=query)
            | Q(work_description__icontains=query)
            | Q(location__icontains=query)
        )
    return qs, status_filter, type_filter, query


@hse_staff_required
def ptw_index_view(request):
    ensure_default_permit_types()
    sync_expired_permits()
    qs, status_filter, type_filter, query = _filtered_permits(request)
    all_qs = PermitToWork.objects.all()
    soon = timezone.now() + timedelta(hours=24)
    kpis = {
        "total": all_qs.count(),
        "draft": all_qs.filter(status=PermitToWork.Status.DRAFT).count(),
        "pending_review": all_qs.filter(
            status__in=[
                PermitToWork.Status.SUBMITTED,
                PermitToWork.Status.TECHNICAL_REVIEW,
                PermitToWork.Status.HSE_REVIEW,
            ]
        ).count(),
        "approved": all_qs.filter(status=PermitToWork.Status.APPROVED).count(),
        "active": all_qs.filter(status=PermitToWork.Status.ACTIVE).count(),
        "suspended": all_qs.filter(status=PermitToWork.Status.SUSPENDED).count(),
        "expiring": all_qs.filter(
            status__in=[PermitToWork.Status.APPROVED, PermitToWork.Status.ACTIVE, PermitToWork.Status.EXTENDED],
            work_end__lte=soon,
            work_end__gte=timezone.now(),
        ).count(),
        "closed": all_qs.filter(status=PermitToWork.Status.CLOSED).count(),
    }
    return render(
        request,
        "ptw/index.html",
        {
            "permits": qs[:120],
            "kpis": kpis,
            "permit_types": PermitTypeConfig.objects.filter(is_active=True),
            "statuses": PermitToWork.Status.choices,
            "status_filter": status_filter,
            "type_filter": type_filter,
            "query": query,
        },
    )


@hse_staff_required
def ptw_create_or_edit_view(request, pk=None):
    ensure_default_permit_types()
    permit = get_object_or_404(PermitToWork, pk=pk) if pk else None
    if request.method == "POST":
        ptype_id = request.POST.get("permit_type")
        desc = (request.POST.get("work_description") or "").strip()
        location = (request.POST.get("location") or "").strip()
        w_start = parse_datetime(request.POST.get("work_start") or "")
        w_end = parse_datetime(request.POST.get("work_end") or "")
        if not ptype_id or not desc or not location or not w_start or not w_end:
            messages.error(request, "Permit type, description, location, start, and end times are required.")
        elif w_end <= w_start:
            messages.error(request, "Work end time must be after work start time.")
        else:
            common = {
                "permit_type_id": ptype_id,
                "work_description": desc,
                "location": location,
                "work_area": request.POST.get("work_area", ""),
                "performing_department": request.POST.get("performing_department", ""),
                "performing_authority_id": request.POST.get("performing_authority") or request.user.id,
                "accepting_authority": request.POST.get("accepting_authority", ""),
                "hse_reviewer_id": request.POST.get("hse_reviewer") or None,
                "work_start": w_start,
                "work_end": w_end,
                "hazards_identified": request.POST.get("hazards_identified", ""),
                "required_precautions": request.POST.get("required_precautions", ""),
                "isolation_requirements": request.POST.get("isolation_requirements", ""),
                "loto_reference": request.POST.get("loto_reference", ""),
                "gas_test_record": request.POST.get("gas_test_record", ""),
                "equipment_inspection": request.POST.get("equipment_inspection", ""),
                "toolbox_talk_confirmed": request.POST.get("toolbox_talk_confirmed") == "on",
                "competency_confirmed": request.POST.get("competency_confirmed") == "on",
                "emergency_arrangements": request.POST.get("emergency_arrangements", ""),
                "required_ppe": request.POST.get("required_ppe", ""),
                "related_simops_id": request.POST.get("related_simops") or None,
            }
            if permit is None:
                permit = PermitToWork.objects.create(created_by=request.user, **common)
                action = "PTW_CREATED"
            else:
                for k, v in common.items():
                    setattr(permit, k, v)
                permit.save()
                action = "PTW_UPDATED"
            permit.related_risk_assessments.set(request.POST.getlist("related_risk_assessments"))
            permit.related_hazid_studies.set(request.POST.getlist("related_hazid_studies"))
            permit.related_hazop_studies.set(request.POST.getlist("related_hazop_studies"))
            permit.related_chemicals.set(request.POST.getlist("related_chemicals"))
            permit.related_procedures.set(request.POST.getlist("related_procedures"))
            record_timeline_event(
                module=WorkflowModule.PTW,
                record_id=str(permit.id),
                event_type=action,
                summary=f"{action} for {permit.reference_number}.",
                actor=request.user,
            )
            log_audit_event(
                action=action,
                actor=request.user,
                target_type="permit_to_work",
                target_id=str(permit.id),
                request=request,
                metadata={"reference": permit.reference_number},
            )
            messages.success(request, f"Permit {permit.reference_number} saved.")
            return redirect("ptw:detail", pk=permit.id)

    return render(
        request,
        "ptw/form.html",
        {
            "permit": permit,
            "permit_types": PermitTypeConfig.objects.filter(is_active=True),
            "users": CustomUser.objects.filter(account_status=CustomUser.AccountStatus.ACTIVE, is_active=True).order_by("full_name"),
            "simops_records": SimopsRecord.objects.all()[:60],
            "chemicals": ChemicalRecord.objects.all()[:80],
            "risk_assessments": RiskAssessment.objects.all()[:60],
            "hazid_studies": HazidStudy.objects.all()[:60],
            "hazop_studies": HazopStudy.objects.all()[:60],
            "procedures": CompanyProcedure.objects.all()[:80],
        },
    )


@hse_staff_required
def ptw_detail_view(request, pk):
    sync_expired_permits()
    permit = get_object_or_404(
        PermitToWork.objects.select_related(
            "permit_type", "performing_authority", "issuing_authority", "hse_reviewer", "approved_by", "related_simops"
        ),
        pk=pk,
    )
    simops_conflicts = (
        permit.related_simops.conflicts.filter(review_status__in=["OPEN", "ESCALATED"])
        if permit.related_simops
        else []
    )
    comments = WorkflowComment.objects.filter(module=WorkflowModule.PTW, record_id=str(permit.id)).select_related("author")
    attachments = WorkflowAttachment.objects.filter(module=WorkflowModule.PTW, record_id=str(permit.id)).select_related("uploaded_by")
    timeline = WorkflowTimelineEvent.objects.filter(module=WorkflowModule.PTW, record_id=str(permit.id)).select_related("actor")[:40]
    next_statuses = [
        (s, dict(PermitToWork.Status.choices)[s])
        for s in sorted(PTW_TRANSITIONS.get(permit.status, set()))
    ]
    return render(
        request,
        "ptw/detail.html",
        {
            "permit": permit,
            "simops_conflicts": simops_conflicts,
            "completeness_gaps": compute_completeness_advisory(permit),
            "comments": comments,
            "attachments": attachments,
            "timeline": timeline,
            "next_statuses": next_statuses,
        },
    )


@hse_staff_required
@require_POST
def ptw_transition_view(request, pk):
    permit = get_object_or_404(PermitToWork, pk=pk)
    target = (request.POST.get("target_status") or "").strip().upper()
    try:
        transition_ptw_status(
            ptw=permit,
            actor=request.user,
            target_status=target,
            notes=request.POST.get("notes", ""),
            request=request,
        )
        messages.success(request, f"Permit transitioned to {permit.get_status_display()}.")
    except PermissionError as exc:
        return HttpResponseForbidden(str(exc))
    except ValueError as exc:
        messages.error(request, str(exc))
    return redirect("ptw:detail", pk=permit.id)


@manager_required
def ptw_types_view(request):
    ensure_default_permit_types()
    if request.method == "POST":
        code = (request.POST.get("code") or "").strip().upper().replace(" ", "_")
        name = (request.POST.get("name") or "").strip()
        if code and name:
            PermitTypeConfig.objects.update_or_create(
                code=code,
                defaults={
                    "name": name,
                    "description": request.POST.get("description", ""),
                    "requires_gas_test": request.POST.get("requires_gas_test") == "on",
                    "requires_loto": request.POST.get("requires_loto") == "on",
                    "default_required_ppe": request.POST.get("default_required_ppe", ""),
                    "approval_status": request.POST.get("approval_status") or "DRAFT_CONFIGURABLE",
                    "is_active": True,
                },
            )
            messages.success(request, f"Permit type '{name}' saved.")
            return redirect("ptw:types")
    return render(
        request,
        "ptw/types.html",
        {"permit_types": PermitTypeConfig.objects.all()},
    )


@hse_staff_required
@require_POST
def ptw_comment_view(request, pk):
    permit = get_object_or_404(PermitToWork, pk=pk)
    try:
        add_workflow_comment(
            module=WorkflowModule.PTW,
            record_id=str(permit.id),
            author=request.user,
            body=request.POST.get("body", ""),
            notify_recipients=[permit.performing_authority, permit.hse_reviewer],
            link_url=f"/ptw/{permit.id}/",
            request=request,
        )
        messages.success(request, "Comment added.")
    except ValueError as exc:
        messages.error(request, str(exc))
    return redirect("ptw:detail", pk=permit.id)


@hse_staff_required
@require_POST
def ptw_attachment_view(request, pk):
    permit = get_object_or_404(PermitToWork, pk=pk)
    try:
        save_workflow_attachment(
            module=WorkflowModule.PTW,
            record_id=str(permit.id),
            uploaded_file=request.FILES.get("file"),
            uploaded_by=request.user,
            caption=request.POST.get("caption", ""),
            request=request,
        )
        messages.success(request, "Attachment uploaded.")
    except ValueError as exc:
        messages.error(request, str(exc))
    return redirect("ptw:detail", pk=permit.id)


@hse_staff_required
def ptw_export_excel_view(request):
    qs, _, _, _ = _filtered_permits(request)
    headers = ["Reference", "Type", "Location", "Start", "End", "Performing Authority", "SIMOPS", "Status"]
    rows = [
        [
            p.reference_number,
            p.permit_type.name,
            p.location,
            p.work_start.strftime("%Y-%m-%d %H:%M"),
            p.work_end.strftime("%Y-%m-%d %H:%M"),
            p.performing_authority.full_name,
            p.related_simops.reference_number if p.related_simops else "",
            p.get_status_display(),
        ]
        for p in qs
    ]
    return build_excel_response(
        filename="orascom_ptw_register.xlsx",
        sheet_title="PTW Register",
        headers=headers,
        rows=rows,
    )


@hse_staff_required
def ptw_export_pdf_view(request):
    qs, _, _, _ = _filtered_permits(request)
    headers = ["Reference", "Type", "Location", "Window", "Authority", "Status"]
    rows = [
        [
            p.reference_number,
            p.permit_type.name,
            p.location,
            f"{p.work_start:%Y-%m-%d %H:%M} → {p.work_end:%Y-%m-%d %H:%M}",
            p.performing_authority.full_name,
            p.get_status_display(),
        ]
        for p in qs
    ]
    return build_pdf_response(
        filename="orascom_ptw_register.pdf",
        title="Permit to Work Register",
        subtitle="Authorized PTW Register Export",
        headers=headers,
        rows=rows,
    )
