"""Views for the independent Chemical Safety module."""

from __future__ import annotations

import os

from django.contrib import messages
from django.db.models import Q
from django.http import FileResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.accounts.permissions import hse_staff_required
from apps.audit.services import log_audit_event
from apps.notifications.models import NotificationEventType
from apps.notifications.services import notify_user
from apps.risk_assessment.models import RiskMatrixConfig
from apps.workflows.exports import build_excel_response, build_pdf_response
from apps.workflows.models import (
    CorrectiveActionItem,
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

from .models import (
    ChemicalCompatibilityReview,
    ChemicalRecord,
    ChemicalRiskAssessment,
    SafetyDataSheet,
)

MANAGER_ONLY_CHEM_STATUSES = {
    ChemicalRecord.Status.APPROVED_FOR_USE,
    ChemicalRecord.Status.ACTIVE,
    ChemicalRecord.Status.SUSPENDED,
    ChemicalRecord.Status.WITHDRAWN,
}

CHEM_TRANSITIONS = {
    ChemicalRecord.Status.DRAFT: {ChemicalRecord.Status.SUBMITTED},
    ChemicalRecord.Status.SUBMITTED: {ChemicalRecord.Status.HSE_REVIEW, ChemicalRecord.Status.DRAFT},
    ChemicalRecord.Status.HSE_REVIEW: {
        ChemicalRecord.Status.APPROVED_FOR_USE,
        ChemicalRecord.Status.REVIEW_REQUIRED,
        ChemicalRecord.Status.WITHDRAWN,
    },
    ChemicalRecord.Status.APPROVED_FOR_USE: {
        ChemicalRecord.Status.ACTIVE,
        ChemicalRecord.Status.SUSPENDED,
    },
    ChemicalRecord.Status.ACTIVE: {
        ChemicalRecord.Status.REVIEW_REQUIRED,
        ChemicalRecord.Status.SUSPENDED,
        ChemicalRecord.Status.WITHDRAWN,
    },
    ChemicalRecord.Status.REVIEW_REQUIRED: {
        ChemicalRecord.Status.HSE_REVIEW,
        ChemicalRecord.Status.SUSPENDED,
    },
    ChemicalRecord.Status.SUSPENDED: {
        ChemicalRecord.Status.HSE_REVIEW,
        ChemicalRecord.Status.WITHDRAWN,
    },
    ChemicalRecord.Status.WITHDRAWN: set(),
}


def _filtered_chemicals(request):
    qs = ChemicalRecord.objects.prefetch_related("sds_documents").all()
    status_filter = request.GET.get("status", "").strip().upper()
    query = request.GET.get("q", "").strip()
    if status_filter in dict(ChemicalRecord.Status.choices):
        qs = qs.filter(status=status_filter)
    if query:
        qs = qs.filter(
            Q(reference_number__icontains=query)
            | Q(chemical_name__icontains=query)
            | Q(trade_name__icontains=query)
            | Q(cas_number__icontains=query)
            | Q(storage_location__icontains=query)
        )
    return qs, status_filter, query


@hse_staff_required
def chemical_index_view(request):
    qs, status_filter, query = _filtered_chemicals(request)
    all_chems = list(ChemicalRecord.objects.prefetch_related("sds_documents").all())
    missing_or_outdated_sds = sum(1 for c in all_chems if not c.has_current_sds)
    kpis = {
        "total": len(all_chems),
        "active": sum(1 for c in all_chems if c.status == ChemicalRecord.Status.ACTIVE),
        "review_required": sum(
            1
            for c in all_chems
            if c.status in (ChemicalRecord.Status.REVIEW_REQUIRED, ChemicalRecord.Status.HSE_REVIEW)
        ),
        "missing_sds": missing_or_outdated_sds,
        "risk_assessments": ChemicalRiskAssessment.objects.count(),
        "open_actions": CorrectiveActionItem.objects.filter(
            source_module=WorkflowModule.CHEMICAL_SAFETY
        )
        .exclude(
            status__in=[
                CorrectiveActionItem.Status.VERIFIED_CLOSED,
                CorrectiveActionItem.Status.CANCELLED,
            ]
        )
        .count(),
        "compat_alerts": ChemicalCompatibilityReview.objects.filter(
            verdict__in=[
                ChemicalCompatibilityReview.Verdict.PENDING_MANUAL_REVIEW,
                ChemicalCompatibilityReview.Verdict.INSUFFICIENT_DATA,
            ]
        ).count(),
    }
    return render(
        request,
        "chemical_safety/index.html",
        {
            "chemicals": qs[:150],
            "kpis": kpis,
            "status_filter": status_filter,
            "query": query,
            "statuses": ChemicalRecord.Status.choices,
        },
    )


@hse_staff_required
def chemical_create_or_edit_view(request, pk=None):
    record = get_object_or_404(ChemicalRecord, pk=pk) if pk else None
    if request.method == "POST":
        name = (request.POST.get("chemical_name") or "").strip()
        if not name:
            messages.error(request, "Chemical name is required.")
        else:
            qty_raw = (request.POST.get("quantity") or "").strip()
            qty = qty_raw if qty_raw else None
            fields = {
                "chemical_name": name,
                "trade_name": request.POST.get("trade_name", ""),
                "manufacturer_supplier": request.POST.get("manufacturer_supplier", ""),
                "cas_number": request.POST.get("cas_number", ""),
                "chemical_identifier": request.POST.get("chemical_identifier", ""),
                "physical_state": request.POST.get("physical_state") or ChemicalRecord.PhysicalState.LIQUID,
                "storage_location": request.POST.get("storage_location", ""),
                "department_area": request.POST.get("department_area", ""),
                "quantity": qty,
                "unit": request.POST.get("unit", ""),
                "storage_conditions": request.POST.get("storage_conditions", ""),
                "ghs_classification": request.POST.get("ghs_classification", ""),
                "ghs_pictograms": request.POST.get("ghs_pictograms", ""),
                "hazard_statements": request.POST.get("hazard_statements", ""),
                "precautionary_statements": request.POST.get("precautionary_statements", ""),
                "exposure_routes": request.POST.get("exposure_routes", ""),
                "control_measures": request.POST.get("control_measures", ""),
                "emergency_response": request.POST.get("emergency_response", ""),
                "required_ppe": request.POST.get("required_ppe", ""),
            }
            if record is None:
                record = ChemicalRecord.objects.create(created_by=request.user, **fields)
                action = "CHEMICAL_RECORD_CREATED"
            else:
                for k, v in fields.items():
                    setattr(record, k, v)
                record.save()
                action = "CHEMICAL_RECORD_UPDATED"
            record_timeline_event(
                module=WorkflowModule.CHEMICAL_SAFETY,
                record_id=str(record.id),
                event_type=action,
                summary=f"{action} for {record.chemical_name} ({record.reference_number}).",
                actor=request.user,
            )
            log_audit_event(
                action=action,
                actor=request.user,
                target_type="chemical_record",
                target_id=str(record.id),
                request=request,
                metadata={"reference": record.reference_number},
            )
            messages.success(request, f"Chemical record {record.reference_number} saved.")
            return redirect("chemical_safety:detail", pk=record.id)

    return render(
        request,
        "chemical_safety/form.html",
        {"record": record, "physical_states": ChemicalRecord.PhysicalState.choices},
    )


@hse_staff_required
def chemical_detail_view(request, pk):
    record = get_object_or_404(ChemicalRecord.objects.select_related("created_by", "approved_by"), pk=pk)
    sds_list = record.sds_documents.select_related("uploaded_by").all()
    risk_assessments = record.risk_assessments.select_related("assessed_by").all()
    compat_reviews = (
        ChemicalCompatibilityReview.objects.filter(Q(chemical_a=record) | Q(chemical_b=record))
        .select_related("chemical_a", "chemical_b", "reviewed_by")
        .order_by("-created_at")
    )
    other_chemicals = ChemicalRecord.objects.exclude(pk=record.pk).order_by("chemical_name")[:120]
    comments = WorkflowComment.objects.filter(
        module=WorkflowModule.CHEMICAL_SAFETY, record_id=str(record.id)
    ).select_related("author")
    attachments = WorkflowAttachment.objects.filter(
        module=WorkflowModule.CHEMICAL_SAFETY, record_id=str(record.id)
    ).select_related("uploaded_by")
    timeline = WorkflowTimelineEvent.objects.filter(
        module=WorkflowModule.CHEMICAL_SAFETY, record_id=str(record.id)
    ).select_related("actor")[:40]
    next_statuses = [
        (s, dict(ChemicalRecord.Status.choices)[s])
        for s in sorted(CHEM_TRANSITIONS.get(record.status, set()))
    ]
    matrix = RiskMatrixConfig.objects.filter(is_active=True).first()
    matrix_active = bool(matrix and matrix.production_scoring_active)
    return render(
        request,
        "chemical_safety/detail.html",
        {
            "record": record,
            "sds_list": sds_list,
            "risk_assessments": risk_assessments,
            "compat_reviews": compat_reviews,
            "other_chemicals": other_chemicals,
            "verdicts": ChemicalCompatibilityReview.Verdict.choices,
            "comments": comments,
            "attachments": attachments,
            "timeline": timeline,
            "next_statuses": next_statuses,
            "matrix_active": matrix_active,
        },
    )


@hse_staff_required
@require_POST
def chemical_upload_sds_view(request, pk):
    record = get_object_or_404(ChemicalRecord, pk=pk)
    uploaded = request.FILES.get("file")
    revision = (request.POST.get("revision") or "").strip()
    if not uploaded or not revision:
        messages.error(request, "SDS file and revision identifier are required.")
        return redirect("chemical_safety:detail", pk=record.id)
    _, ext = os.path.splitext(uploaded.name or "")
    if ext.lower() not in {".pdf", ".png", ".jpg", ".jpeg"}:
        messages.error(request, "SDS upload supports PDF or image files only.")
        return redirect("chemical_safety:detail", pk=record.id)

    sds = SafetyDataSheet.objects.create(
        chemical=record,
        revision=revision,
        issue_date=request.POST.get("issue_date") or None,
        review_date=request.POST.get("review_date") or None,
        supplier=request.POST.get("supplier") or record.manufacturer_supplier,
        file=uploaded,
        original_filename=uploaded.name[:255],
        uploaded_by=request.user,
    )
    record_timeline_event(
        module=WorkflowModule.CHEMICAL_SAFETY,
        record_id=str(record.id),
        event_type="SDS_UPLOADED",
        summary=f"Uploaded SDS revision {sds.revision}: {sds.original_filename}",
        actor=request.user,
        metadata={"sha256": sds.sha256},
    )
    log_audit_event(
        action="CHEMICAL_SDS_UPLOADED",
        actor=request.user,
        target_type="safety_data_sheet",
        target_id=str(sds.id),
        request=request,
        metadata={"chemical_ref": record.reference_number, "revision": sds.revision},
    )
    messages.success(request, f"SDS revision {sds.revision} uploaded securely.")
    return redirect("chemical_safety:detail", pk=record.id)


@hse_staff_required
def chemical_download_sds_view(request, sds_id):
    sds = get_object_or_404(SafetyDataSheet, pk=sds_id)
    log_audit_event(
        action="CHEMICAL_SDS_DOWNLOADED",
        actor=request.user,
        target_type="safety_data_sheet",
        target_id=str(sds.id),
        request=request,
    )
    return FileResponse(sds.file.open("rb"), as_attachment=True, filename=sds.original_filename)


@hse_staff_required
@require_POST
def chemical_add_risk_assessment_view(request, pk):
    record = get_object_or_404(ChemicalRecord, pk=pk)
    task = (request.POST.get("task_and_conditions") or "").strip()
    if not task:
        messages.error(request, "Task and use conditions are required.")
        return redirect("chemical_safety:detail", pk=record.id)
    matrix = RiskMatrixConfig.objects.filter(is_active=True).first()
    scoring_status = (
        "SCORING_ACTIVE"
        if (matrix and matrix.production_scoring_active)
        else "PENDING_CONTROLLED_COPY_VERIFICATION"
    )
    ChemicalRiskAssessment.objects.create(
        chemical=record,
        task_and_conditions=task,
        exposure_potential=request.POST.get("exposure_potential", ""),
        existing_safeguards=request.POST.get("existing_safeguards", ""),
        additional_controls=request.POST.get("additional_controls", ""),
        scoring_status=scoring_status,
        assessed_by=request.user,
    )
    messages.success(request, f"Chemical risk assessment saved ({scoring_status}).")
    return redirect("chemical_safety:detail", pk=record.id)


@hse_staff_required
@require_POST
def chemical_add_compatibility_view(request, pk):
    record = get_object_or_404(ChemicalRecord, pk=pk)
    other = get_object_or_404(ChemicalRecord, pk=request.POST.get("chemical_b_id"))
    verdict = (request.POST.get("verdict") or ChemicalCompatibilityReview.Verdict.PENDING_MANUAL_REVIEW).strip().upper()
    if verdict not in dict(ChemicalCompatibilityReview.Verdict.choices):
        verdict = ChemicalCompatibilityReview.Verdict.PENDING_MANUAL_REVIEW
    ref_source = (request.POST.get("reference_source") or "").strip()
    # Guardrail: never allow compatibility verdict without citing an authoritative SDS/reference
    if verdict in (
        ChemicalCompatibilityReview.Verdict.COMPATIBLE_PER_SDS,
        ChemicalCompatibilityReview.Verdict.SEGREGATE_PER_SDS,
    ) and not ref_source:
        verdict = ChemicalCompatibilityReview.Verdict.INSUFFICIENT_DATA
        messages.warning(
            request,
            "No authoritative SDS/reference cited — flagged as Insufficient Authoritative Data for manual review.",
        )
    else:
        messages.success(request, "Compatibility review recorded.")
    ChemicalCompatibilityReview.objects.create(
        chemical_a=record,
        chemical_b=other,
        verdict=verdict,
        reference_source=ref_source,
        notes=request.POST.get("notes", ""),
        reviewed_by=request.user,
    )
    return redirect("chemical_safety:detail", pk=record.id)


@hse_staff_required
@require_POST
def chemical_transition_view(request, pk):
    record = get_object_or_404(ChemicalRecord, pk=pk)
    target = (request.POST.get("target_status") or "").strip().upper()
    if target not in CHEM_TRANSITIONS.get(record.status, set()):
        messages.error(request, f"Transition from {record.status} to {target} is not permitted.")
        return redirect("chemical_safety:detail", pk=record.id)
    if target in MANAGER_ONLY_CHEM_STATUSES and not request.user.is_hse_manager:
        return HttpResponseForbidden("Only an HSE Manager may approve, activate, suspend, or withdraw chemicals.")
    old_status = record.status
    record.status = target
    if target == ChemicalRecord.Status.APPROVED_FOR_USE:
        record.approved_by = request.user
        record.approved_at = timezone.now()
    record.save()
    record_timeline_event(
        module=WorkflowModule.CHEMICAL_SAFETY,
        record_id=str(record.id),
        event_type="CHEMICAL_STATUS_CHANGED",
        summary=f"Status changed {old_status} → {target} by {request.user.full_name}.",
        actor=request.user,
    )
    log_audit_event(
        action="CHEMICAL_STATUS_CHANGED",
        actor=request.user,
        target_type="chemical_record",
        target_id=str(record.id),
        request=request,
        metadata={"reference": record.reference_number, "old_status": old_status, "new_status": target},
    )
    if target in (ChemicalRecord.Status.REVIEW_REQUIRED, ChemicalRecord.Status.SUSPENDED):
        notify_user(
            recipient=record.created_by,
            sender=request.user,
            title=f"Chemical Review Alert: {record.chemical_name}",
            message=f"Status updated to {record.get_status_display()} by {request.user.full_name}.",
            event_type=NotificationEventType.CHEMICAL_REVIEW_ALERT,
            link_url=f"/chemical-safety/{record.id}/",
            related_module=WorkflowModule.CHEMICAL_SAFETY,
            related_record_id=str(record.id),
        )
    messages.success(request, f"Chemical status updated to {record.get_status_display()}.")
    return redirect("chemical_safety:detail", pk=record.id)


@hse_staff_required
@require_POST
def chemical_comment_view(request, pk):
    record = get_object_or_404(ChemicalRecord, pk=pk)
    try:
        add_workflow_comment(
            module=WorkflowModule.CHEMICAL_SAFETY,
            record_id=str(record.id),
            author=request.user,
            body=request.POST.get("body", ""),
            notify_recipients=[record.created_by],
            link_url=f"/chemical-safety/{record.id}/",
            request=request,
        )
        messages.success(request, "Comment added.")
    except ValueError as exc:
        messages.error(request, str(exc))
    return redirect("chemical_safety:detail", pk=record.id)


@hse_staff_required
@require_POST
def chemical_attachment_view(request, pk):
    record = get_object_or_404(ChemicalRecord, pk=pk)
    try:
        save_workflow_attachment(
            module=WorkflowModule.CHEMICAL_SAFETY,
            record_id=str(record.id),
            uploaded_file=request.FILES.get("file"),
            uploaded_by=request.user,
            caption=request.POST.get("caption", ""),
            request=request,
        )
        messages.success(request, "Attachment uploaded.")
    except ValueError as exc:
        messages.error(request, str(exc))
    return redirect("chemical_safety:detail", pk=record.id)


@hse_staff_required
def chemical_export_excel_view(request):
    qs, _, _ = _filtered_chemicals(request)
    headers = ["Reference", "Chemical Name", "Trade Name", "CAS", "State", "Location", "Quantity", "SDS Status", "Status"]
    rows = [
        [
            c.reference_number,
            c.chemical_name,
            c.trade_name,
            c.cas_number,
            c.get_physical_state_display(),
            c.storage_location,
            f"{c.quantity or ''} {c.unit}".strip(),
            "Current" if c.has_current_sds else "Missing / Outdated",
            c.get_status_display(),
        ]
        for c in qs
    ]
    return build_excel_response(
        filename="orascom_chemical_inventory.xlsx",
        sheet_title="Chemical Inventory",
        headers=headers,
        rows=rows,
    )


@hse_staff_required
def chemical_export_pdf_view(request):
    qs, _, _ = _filtered_chemicals(request)
    headers = ["Reference", "Chemical", "CAS", "Location", "SDS", "Status"]
    rows = [
        [
            c.reference_number,
            c.chemical_name,
            c.cas_number,
            c.storage_location,
            "Current" if c.has_current_sds else "Missing/Outdated",
            c.get_status_display(),
        ]
        for c in qs
    ]
    return build_pdf_response(
        filename="orascom_chemical_inventory.pdf",
        title="Chemical Safety Register",
        subtitle="Independent Chemical Inventory & SDS Compliance Register",
        headers=headers,
        rows=rows,
    )
