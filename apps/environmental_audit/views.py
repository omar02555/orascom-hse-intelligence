"""Views for Environmental Audit Checklist, Field NCR Inspection, Camera Evidence, PDF & Manager Review."""

from __future__ import annotations

from django.conf import settings
from django.contrib import messages
from django.db.models import Q
from django.http import FileResponse, HttpResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_time
from django.views.decorators.http import require_POST

from apps.accounts.models import CustomUser
from apps.accounts.permissions import authenticated_usable_required, hse_staff_required, manager_required
from apps.audit.services import log_audit_event
from apps.notifications.models import NotificationEventType
from apps.notifications.services import get_contextual_email_history, notify_user
from apps.workflows.exports import build_excel_response, build_pdf_response
from apps.workflows.models import (
    CorrectiveActionItem,
    CorrectiveActionParticipant,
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
    user_assigned_env_findings_qs,
)

from .models import (
    EnvironmentalAudit,
    EnvironmentalAuditResponse,
    EnvironmentalCategory,
    EnvironmentalChecklistItem,
    EnvironmentalChecklistTemplate,
    EnvironmentalFinding,
    EnvironmentalFindingPhoto,
    EnvironmentalNcrReportVersion,
    NcrRootCauseChoices,
)
from .ncr_pdf import build_ncr_pdf_bytes
from .services import (
    MANAGER_ONLY_NCR_TARGETS,
    attach_finding_photos,
    get_allowed_ncr_transitions,
    manager_review_ncr,
    save_ncr_pdf_version,
    submit_environmental_ncr,
    transition_environmental_audit_status,
    validate_ncr_ready_for_closure,
)


def ensure_starter_templates() -> None:
    if EnvironmentalChecklistTemplate.objects.exists():
        return
    t1 = EnvironmentalChecklistTemplate.objects.create(
        title="Waste & Housekeeping Inspection (Configurable Draft)",
        audit_scope="Construction Site Waste & Segregation",
        category=EnvironmentalCategory.WASTE_MANAGEMENT,
        approval_status="DRAFT_CONFIGURABLE",
    )
    for idx, (cat, q, ev) in enumerate(
        [
            (EnvironmentalCategory.WASTE_MANAGEMENT, "Are waste skips clearly labelled and segregated?", "Photo of waste area"),
            (EnvironmentalCategory.HAZARDOUS_WASTE, "Is hazardous waste stored in bunded, covered containers?", "Bund inspection photo"),
            (EnvironmentalCategory.HOUSEKEEPING, "Are drainage channels and walkways free of debris and litter?", "Site walkway photo"),
        ],
        start=1,
    ):
        EnvironmentalChecklistItem.objects.create(template=t1, order=idx, category=cat, question=q, evidence_requirement=ev)

    t2 = EnvironmentalChecklistTemplate.objects.create(
        title="Chemical Storage & Spill Prevention Audit (Configurable Draft)",
        audit_scope="Chemical Stores & Fuel Bunds",
        category=EnvironmentalCategory.SPILL_PREVENTION,
        approval_status="DRAFT_CONFIGURABLE",
    )
    for idx, (cat, q, ev) in enumerate(
        [
            (EnvironmentalCategory.CHEMICAL_STORAGE, "Are current SDS binders accessible at the storage location?", "SDS register photo"),
            (EnvironmentalCategory.SPILL_PREVENTION, "Are spill kits stocked, sealed, and positioned near storage?", "Spill kit photo"),
            (EnvironmentalCategory.WASTEWATER, "Is washout/wastewater contained without soil discharge?", "Discharge check photo"),
        ],
        start=1,
    ):
        EnvironmentalChecklistItem.objects.create(template=t2, order=idx, category=cat, question=q, evidence_requirement=ev)


def _filtered_audits(request):
    qs = EnvironmentalAudit.objects.select_related("template", "auditor", "reviewer").all()
    if not request.user.is_hse_leadership:
        qs = qs.filter(Q(auditor=request.user) | Q(reviewer=request.user))
    status_filter = request.GET.get("status", "").strip().upper()
    query = request.GET.get("q", "").strip()
    if status_filter in dict(EnvironmentalAudit.Status.choices):
        qs = qs.filter(status=status_filter)
    if query:
        qs = qs.filter(
            Q(reference_number__icontains=query)
            | Q(ncr_reference__icontains=query)
            | Q(title__icontains=query)
            | Q(audit_location__icontains=query)
            | Q(project_site__icontains=query)
        )
    return qs, status_filter, query


@hse_staff_required
def env_index_view(request):
    ensure_starter_templates()
    qs, status_filter, query = _filtered_audits(request)
    all_audits = EnvironmentalAudit.objects.all()
    if not request.user.is_hse_leadership:
        all_audits = all_audits.filter(Q(auditor=request.user) | Q(reviewer=request.user))
    all_findings = EnvironmentalFinding.objects.filter(audit__in=all_audits)
    overdue = CorrectiveActionItem.objects.filter(
        source_module=WorkflowModule.ENV_AUDIT,
        due_date__lt=timezone.localdate(),
    ).exclude(
        status__in=[
            CorrectiveActionItem.Status.VERIFIED_CLOSED,
            CorrectiveActionItem.Status.CANCELLED,
        ]
    ).count()
    kpis = {
        "total": all_audits.count(),
        "scheduled": all_audits.filter(status__in=[EnvironmentalAudit.Status.DRAFT, EnvironmentalAudit.Status.SCHEDULED]).count(),
        "submitted_ncrs": all_audits.filter(
            status__in=[EnvironmentalAudit.Status.SUBMITTED, EnvironmentalAudit.Status.HSE_MANAGER_REVIEW]
        ).count(),
        "completed": all_audits.filter(
            status__in=[EnvironmentalAudit.Status.VERIFIED, EnvironmentalAudit.Status.CLOSED]
        ).count(),
        "open_findings": all_findings.exclude(status=EnvironmentalFinding.Status.VERIFIED_CLOSED).count(),
        "major_findings": all_findings.filter(
            severity__in=[EnvironmentalFinding.Severity.MAJOR, EnvironmentalFinding.Severity.SERIOUS]
        ).exclude(status=EnvironmentalFinding.Status.VERIFIED_CLOSED).count(),
        "corrective_actions": CorrectiveActionItem.objects.filter(source_module=WorkflowModule.ENV_AUDIT).count(),
        "overdue_actions": overdue,
        "verified_closures": all_findings.filter(status=EnvironmentalFinding.Status.VERIFIED_CLOSED).count(),
    }
    return render(
        request,
        "environmental_audit/index.html",
        {
            "audits": qs[:120],
            "kpis": kpis,
            "status_filter": status_filter,
            "query": query,
            "statuses": EnvironmentalAudit.Status.choices,
        },
    )


@hse_staff_required
def env_field_new_view(request):
    """Photo-first mobile Field Environmental Inspection form (Auditor = authenticated user)."""
    ensure_starter_templates()
    now = timezone.localtime()
    if request.method == "POST":
        title = (request.POST.get("title") or "").strip()
        location = (request.POST.get("audit_location") or "").strip()
        finding_desc = (request.POST.get("description") or "").strip()
        incoming_photos = (
            list(request.FILES.getlist("camera_photos"))
            + list(request.FILES.getlist("gallery_photos"))
            + list(request.FILES.getlist("photos"))
        )
        submit_action = (request.POST.get("submit_action") or "draft").strip().lower()

        if not title or not location:
            messages.error(request, "Inspection title and work area / location are required.")
        elif incoming_photos and not finding_desc:
            messages.error(
                request,
                "Please enter the manual Description of Non-Conformity for the captured site photo(s).",
            )
        else:
            insp_date = parse_date(request.POST.get("inspection_date") or "") or timezone.localdate()
            insp_time = parse_time(request.POST.get("inspection_time") or "")
            audit = EnvironmentalAudit.objects.create(
                title=title,
                inspection_type=request.POST.get("inspection_type") or EnvironmentalAudit.InspectionType.FIELD_NCR,
                template_id=request.POST.get("template") or None,
                project_site=request.POST.get("project_site", "").strip(),
                station_facility=request.POST.get("station_facility", "").strip(),
                audit_location=location,
                auditee_contractor=request.POST.get("auditee_contractor", "").strip(),
                department=request.POST.get("department", "").strip(),
                inspection_date=insp_date,
                inspection_time=insp_time,
                auditor=request.user,  # Always authenticated user; never spoofable
                reviewer_id=request.POST.get("reviewer") or None,
                status=EnvironmentalAudit.Status.DRAFT,
                summary_notes=request.POST.get("summary_notes", "").strip(),
            )
            record_timeline_event(
                module=WorkflowModule.ENV_AUDIT,
                record_id=str(audit.id),
                event_type="FIELD_INSPECTION_CREATED",
                summary=f"Created field environmental inspection {audit.reference_number}.",
                actor=request.user,
            )
            log_audit_event(
                action="ENV_FIELD_INSPECTION_CREATED",
                actor=request.user,
                target_type="environmental_audit",
                target_id=str(audit.id),
                request=request,
                metadata={"reference": audit.reference_number},
            )

            # Create initial photo-backed manual finding when provided in Step 1 & 2
            if finding_desc:
                resp_user = (
                    CustomUser.objects.filter(pk=request.POST["responsible_user"]).first()
                    if request.POST.get("responsible_user")
                    else None
                )
                acc_user = (
                    CustomUser.objects.filter(pk=request.POST["accountable_reviewer"]).first()
                    if request.POST.get("accountable_reviewer")
                    else None
                )
                severity = (request.POST.get("severity") or EnvironmentalFinding.Severity.MAJOR).strip().upper()
                if severity not in dict(EnvironmentalFinding.Severity.choices):
                    severity = EnvironmentalFinding.Severity.MAJOR
                due_date = parse_date(request.POST.get("due_date") or "") or None
                req_action = (request.POST.get("required_corrective_action") or "").strip()
                root_causes = [rc for rc in request.POST.getlist("root_causes") if rc in dict(NcrRootCauseChoices.choices)]
                finding_title = (request.POST.get("finding_title") or request.POST.get("title") or "").strip()

                action = None
                if resp_user:
                    participants = [(resp_user, RaciRole.RESPONSIBLE)]
                    if acc_user:
                        participants.append((acc_user, RaciRole.ACCOUNTABLE))
                    prio_map = {
                        EnvironmentalFinding.Severity.SERIOUS: CorrectiveActionItem.Priority.CRITICAL,
                        EnvironmentalFinding.Severity.MAJOR: CorrectiveActionItem.Priority.HIGH,
                        EnvironmentalFinding.Severity.MINOR: CorrectiveActionItem.Priority.MEDIUM,
                    }
                    action = create_corrective_action(
                        title=f"Env Finding ({audit.reference_number}): {(finding_title or finding_desc)[:120]}",
                        description=f"{finding_desc}\n\n{req_action}".strip(),
                        source_module=WorkflowModule.ENV_AUDIT,
                        source_record_id=str(audit.id),
                        priority=prio_map.get(severity, CorrectiveActionItem.Priority.MEDIUM),
                        due_date=due_date,
                        created_by=request.user,
                        participants=participants,
                        request=request,
                    )

                finding = EnvironmentalFinding.objects.create(
                    audit=audit,
                    title=finding_title,
                    environmental_aspect=request.POST.get("environmental_aspect") or EnvironmentalCategory.OTHER,
                    exact_location=(request.POST.get("exact_location") or audit.audit_location).strip(),
                    observed_condition=(request.POST.get("observed_condition") or "").strip(),
                    description=finding_desc,
                    applicable_requirement=(request.POST.get("applicable_requirement") or "").strip(),
                    severity=severity,
                    classification=severity,
                    root_causes=root_causes,
                    root_cause_other=(request.POST.get("root_cause_other") or "").strip(),
                    immediate_action_taken=(request.POST.get("immediate_action_taken") or "").strip(),
                    required_corrective_action=req_action,
                    responsible_department=(request.POST.get("responsible_department") or "").strip(),
                    responsible_user=resp_user,
                    accountable_reviewer=acc_user,
                    due_date=due_date,
                    auditor_comments=(request.POST.get("auditor_comments") or "").strip(),
                    linked_action=action,
                    status=EnvironmentalFinding.Status.ACTION_ASSIGNED if action else EnvironmentalFinding.Status.OPEN,
                )
                concerned_ids = request.POST.getlist("concerned_parties")
                if concerned_ids:
                    finding.concerned_parties.set(CustomUser.objects.filter(pk__in=concerned_ids))
                if incoming_photos:
                    try:
                        attach_finding_photos(
                            finding,
                            incoming_photos,
                            uploaded_by=request.user,
                            caption=request.POST.get("photo_caption", ""),
                        )
                    except ValueError as exc:
                        messages.warning(request, f"Inspection saved, but a photo was rejected: {exc}")

            if submit_action == "submit":
                try:
                    audit, pdf_ver = submit_environmental_ncr(audit=audit, actor=request.user, request=request)
                    messages.success(
                        request,
                        f"NCR {audit.ncr_reference} (PDF v{pdf_ver.version_number}) submitted successfully. "
                        "HSE Manager in-app notification and background email have been queued.",
                    )
                except ValueError as exc:
                    messages.error(request, f"Saved as draft, could not submit yet: {exc}")
            else:
                messages.success(
                    request,
                    f"Field inspection {audit.reference_number} saved. You can add more findings or submit the NCR report.",
                )
            return redirect("environmental_audit:detail", pk=audit.id)

    return render(
        request,
        "environmental_audit/field_inspection_form.html",
        {
            "templates": EnvironmentalChecklistTemplate.objects.filter(is_active=True),
            "inspection_types": EnvironmentalAudit.InspectionType.choices,
            "categories": EnvironmentalCategory.choices,
            "severities": EnvironmentalFinding.Severity.choices,
            "root_cause_choices": NcrRootCauseChoices.choices,
            "users": CustomUser.objects.filter(account_status=CustomUser.AccountStatus.ACTIVE, is_active=True).order_by("full_name"),
            "default_date": now.strftime("%Y-%m-%d"),
            "default_time": now.strftime("%H:%M"),
        },
    )


@manager_required
def env_manager_review_queue_view(request):
    """Dedicated HSE Manager NCR review queue."""
    status_filter = request.GET.get("status", "").strip().upper()
    qs = EnvironmentalAudit.objects.select_related("auditor", "reviewer", "verified_by").prefetch_related("findings")
    if status_filter in dict(EnvironmentalAudit.Status.choices):
        qs = qs.filter(status=status_filter)
    else:
        qs = qs.exclude(status=EnvironmentalAudit.Status.DRAFT)
    return render(
        request,
        "environmental_audit/manager_review.html",
        {
            "audits": qs[:120],
            "status_filter": status_filter,
            "statuses": EnvironmentalAudit.Status.choices,
        },
    )


@hse_staff_required
def env_templates_view(request):
    ensure_starter_templates()
    if request.method == "POST":
        if not request.user.is_hse_manager:
            return HttpResponseForbidden("Only an HSE Manager may create or edit checklist templates.")
        title = (request.POST.get("title") or "").strip()
        if title:
            tpl = EnvironmentalChecklistTemplate.objects.create(
                title=title,
                audit_scope=request.POST.get("audit_scope", ""),
                category=request.POST.get("category") or EnvironmentalCategory.WASTE_MANAGEMENT,
                applicable_department=request.POST.get("applicable_department", ""),
                reference_procedure=request.POST.get("reference_procedure", ""),
                created_by=request.user,
            )
            questions = [q.strip() for q in (request.POST.get("questions") or "").splitlines() if q.strip()]
            for idx, q in enumerate(questions, start=1):
                EnvironmentalChecklistItem.objects.create(
                    template=tpl,
                    order=idx,
                    category=tpl.category,
                    question=q,
                )
            messages.success(request, f"Checklist template '{tpl.title}' created with {len(questions)} item(s).")
            return redirect("environmental_audit:templates")
    templates = EnvironmentalChecklistTemplate.objects.prefetch_related("items").all()
    return render(
        request,
        "environmental_audit/templates.html",
        {"templates": templates, "categories": EnvironmentalCategory.choices},
    )


@hse_staff_required
def env_create_view(request):
    """Retained checklist-based audit creation view."""
    ensure_starter_templates()
    if request.method == "POST":
        title = (request.POST.get("title") or "").strip()
        tpl_id = request.POST.get("template")
        location = (request.POST.get("audit_location") or "").strip()
        if not title or not tpl_id or not location:
            messages.error(request, "Title, checklist template, and location are required.")
        else:
            audit = EnvironmentalAudit.objects.create(
                title=title,
                inspection_type=EnvironmentalAudit.InspectionType.ROUTINE_AUDIT,
                template_id=tpl_id,
                audit_location=location,
                department=request.POST.get("department", ""),
                scheduled_date=request.POST.get("scheduled_date") or None,
                auditor=request.user,
                reviewer_id=request.POST.get("reviewer") or None,
                status=EnvironmentalAudit.Status.SCHEDULED,
                summary_notes=request.POST.get("summary_notes", ""),
            )
            record_timeline_event(
                module=WorkflowModule.ENV_AUDIT,
                record_id=str(audit.id),
                event_type="ENV_AUDIT_CREATED",
                summary=f"Created environmental audit {audit.reference_number}.",
                actor=request.user,
            )
            log_audit_event(
                action="ENV_AUDIT_CREATED",
                actor=request.user,
                target_type="environmental_audit",
                target_id=str(audit.id),
                request=request,
                metadata={"reference": audit.reference_number},
            )
            messages.success(request, f"Environmental audit {audit.reference_number} created.")
            return redirect("environmental_audit:detail", pk=audit.id)

    return render(
        request,
        "environmental_audit/audit_form.html",
        {
            "templates": EnvironmentalChecklistTemplate.objects.filter(is_active=True),
            "users": CustomUser.objects.filter(account_status=CustomUser.AccountStatus.ACTIVE, is_active=True).order_by("full_name"),
        },
    )


@authenticated_usable_required
def env_detail_view(request, pk):
    audit = get_object_or_404(
        EnvironmentalAudit.objects.select_related("template", "auditor", "reviewer", "submitted_by", "verified_by"),
        pk=pk,
    )
    is_site_readonly = bool(request.user.is_site_engineer)
    if is_site_readonly:
        findings = list(
            user_assigned_env_findings_qs(request.user, audit.id)
            .select_related("responsible_user", "accountable_reviewer", "linked_action", "checklist_item")
            .prefetch_related("photos", "concerned_parties")
        )
        if not findings:
            return HttpResponseForbidden(
                "Access denied: you are not assigned to any finding on this Environmental NCR."
            )
        return render(
            request,
            "environmental_audit/detail.html",
            {
                "audit": audit,
                "item_rows": [],
                "findings": findings,
                "ncr_versions": [],
                "comments": [],
                "attachments": [],
                "timeline": [],
                "next_statuses": [],
                "users": CustomUser.objects.none(),
                "response_choices": EnvironmentalAuditResponse.ResponseChoice.choices,
                "classifications": EnvironmentalFinding.Classification.choices,
                "severities": EnvironmentalFinding.Severity.choices,
                "root_cause_choices": NcrRootCauseChoices.choices,
                "categories": EnvironmentalCategory.choices,
                "contextual_email_logs": [],
                "webhook_configured": False,
                "manager_review_choices": [],
                "closure_blockers": [],
                "is_site_engineer_readonly": True,
                "can_edit_env": False,
            },
        )

    if not request.user.is_hse_leadership and audit.auditor_id != request.user.id and audit.reviewer_id != request.user.id:
        return HttpResponseForbidden("Access denied: you do not have permission to view this inspection.")

    items = list(audit.template.items.all()) if audit.template_id else []
    resp_map = {r.item_id: r for r in audit.responses.all()}
    item_rows = [(item, resp_map.get(item.id)) for item in items]
    findings = list(
        audit.findings.select_related("responsible_user", "accountable_reviewer", "linked_action", "checklist_item")
        .prefetch_related("photos", "concerned_parties")
    )
    ncr_versions = audit.ncr_versions.select_related("generated_by").all()
    comments = WorkflowComment.objects.filter(module=WorkflowModule.ENV_AUDIT, record_id=str(audit.id)).select_related("author")
    attachments = WorkflowAttachment.objects.filter(module=WorkflowModule.ENV_AUDIT, record_id=str(audit.id)).select_related("uploaded_by")
    timeline = WorkflowTimelineEvent.objects.filter(module=WorkflowModule.ENV_AUDIT, record_id=str(audit.id)).select_related("actor")[:50]
    next_statuses = get_allowed_ncr_transitions(audit, request.user)
    manager_review_choices = (
        [(k, lbl) for k, lbl in next_statuses if k in MANAGER_ONLY_NCR_TARGETS]
        if request.user.is_hse_manager
        else []
    )
    closure_blockers = (
        validate_ncr_ready_for_closure(audit)
        if request.user.is_hse_manager
        and audit.status
        in (
            EnvironmentalAudit.Status.ACTIONS_ASSIGNED,
            EnvironmentalAudit.Status.FOLLOW_UP,
            EnvironmentalAudit.Status.AWAITING_VERIFICATION,
            EnvironmentalAudit.Status.VERIFIED,
        )
        else []
    )
    users = CustomUser.objects.filter(account_status=CustomUser.AccountStatus.ACTIVE, is_active=True).order_by("full_name")

    action_refs = [f.linked_action.reference_number for f in findings if f.linked_action_id]
    if audit.ncr_reference:
        action_refs.append(audit.ncr_reference)
    contextual_email_logs = (
        get_contextual_email_history(
            module=WorkflowModule.ENV_AUDIT,
            record_id=str(audit.id),
            action_refs=action_refs,
            action_record_ids=[str(f.linked_action_id) for f in findings if f.linked_action_id],
        )
        if request.user.is_hse_manager
        else []
    )
    return render(
        request,
        "environmental_audit/detail.html",
        {
            "audit": audit,
            "item_rows": item_rows,
            "findings": findings,
            "ncr_versions": ncr_versions,
            "comments": comments,
            "attachments": attachments,
            "timeline": timeline,
            "next_statuses": next_statuses,
            "users": users,
            "response_choices": EnvironmentalAuditResponse.ResponseChoice.choices,
            "classifications": EnvironmentalFinding.Classification.choices,
            "severities": EnvironmentalFinding.Severity.choices,
            "root_cause_choices": NcrRootCauseChoices.choices,
            "categories": EnvironmentalCategory.choices,
            "contextual_email_logs": contextual_email_logs,
            "webhook_configured": bool((settings.EMAIL_WEBHOOK_SECRET or "").strip()),
            "manager_review_choices": manager_review_choices,
            "closure_blockers": closure_blockers,
            "is_site_engineer_readonly": False,
            "can_edit_env": True,
        },
    )


@hse_staff_required
@require_POST
def env_save_response_view(request, pk, item_id):
    audit = get_object_or_404(EnvironmentalAudit, pk=pk)
    if not audit.template_id:
        return redirect("environmental_audit:detail", pk=audit.id)
    item = get_object_or_404(EnvironmentalChecklistItem, pk=item_id, template=audit.template)
    resp_val = (request.POST.get("response") or EnvironmentalAuditResponse.ResponseChoice.NOT_APPLICABLE).strip().upper()
    if resp_val not in dict(EnvironmentalAuditResponse.ResponseChoice.choices):
        resp_val = EnvironmentalAuditResponse.ResponseChoice.NOT_APPLICABLE
    obj, _ = EnvironmentalAuditResponse.objects.get_or_create(audit=audit, item=item)
    obj.response = resp_val
    obj.observation = request.POST.get("observation", "")
    if request.FILES.get("photo"):
        obj.photo = request.FILES["photo"]
    obj.save()
    if audit.status in (EnvironmentalAudit.Status.DRAFT, EnvironmentalAudit.Status.SCHEDULED):
        audit.status = EnvironmentalAudit.Status.IN_PROGRESS
        audit.save(update_fields=["status", "updated_at"])
    messages.success(request, "Checklist item saved.")
    return redirect("environmental_audit:detail", pk=audit.id)


@hse_staff_required
def env_response_photo_proxy_view(request, response_id):
    obj = get_object_or_404(EnvironmentalAuditResponse, pk=response_id)
    if not obj.photo:
        return HttpResponseForbidden("No photo available.")
    return FileResponse(obj.photo.open("rb"), as_attachment=False)


@hse_staff_required
@require_POST
def env_add_finding_view(request, pk):
    """Save a manual 17-field non-conformance finding with direct camera / gallery photos."""
    audit = get_object_or_404(EnvironmentalAudit, pk=pk)
    if not request.user.is_hse_manager and audit.auditor_id != request.user.id:
        return HttpResponseForbidden("Access denied.")
    if not audit.is_editable_by_auditor and not request.user.is_hse_manager:
        messages.error(request, "Findings cannot be modified after submission unless returned for revision.")
        return redirect("environmental_audit:detail", pk=audit.id)

    desc = (request.POST.get("description") or "").strip()
    if not desc:
        messages.error(request, "Manual description of non-conformity is required.")
        return redirect("environmental_audit:detail", pk=audit.id)

    resp_user = CustomUser.objects.filter(pk=request.POST["responsible_user"]).first() if request.POST.get("responsible_user") else None
    acc_user = CustomUser.objects.filter(pk=request.POST["accountable_reviewer"]).first() if request.POST.get("accountable_reviewer") else None
    severity = (request.POST.get("severity") or EnvironmentalFinding.Severity.MAJOR).strip().upper()
    if severity not in dict(EnvironmentalFinding.Severity.choices):
        severity = EnvironmentalFinding.Severity.MAJOR
    classification = (request.POST.get("classification") or severity).strip().upper()
    if classification not in dict(EnvironmentalFinding.Classification.choices):
        classification = EnvironmentalFinding.Classification.MAJOR
    due_date = parse_date(request.POST.get("due_date") or "") or None
    req_action = (request.POST.get("required_corrective_action") or "").strip()
    root_causes = [rc for rc in request.POST.getlist("root_causes") if rc in dict(NcrRootCauseChoices.choices)]

    action = None
    if resp_user:
        participants = [(resp_user, RaciRole.RESPONSIBLE)]
        if acc_user:
            participants.append((acc_user, RaciRole.ACCOUNTABLE))
        prio_map = {
            EnvironmentalFinding.Severity.SERIOUS: CorrectiveActionItem.Priority.CRITICAL,
            EnvironmentalFinding.Severity.MAJOR: CorrectiveActionItem.Priority.HIGH,
            EnvironmentalFinding.Severity.MINOR: CorrectiveActionItem.Priority.MEDIUM,
        }
        action = create_corrective_action(
            title=f"Env Finding ({audit.reference_number}): {(request.POST.get('title') or desc)[:120]}",
            description=f"{desc}\n\n{req_action}".strip(),
            source_module=WorkflowModule.ENV_AUDIT,
            source_record_id=str(audit.id),
            priority=prio_map.get(severity, CorrectiveActionItem.Priority.MEDIUM),
            due_date=due_date,
            created_by=request.user,
            participants=participants,
            request=request,
        )

    finding = EnvironmentalFinding.objects.create(
        audit=audit,
        checklist_item_id=request.POST.get("checklist_item") or None,
        title=(request.POST.get("title") or "").strip(),
        environmental_aspect=request.POST.get("environmental_aspect") or EnvironmentalCategory.OTHER,
        exact_location=(request.POST.get("exact_location") or audit.audit_location).strip(),
        observed_condition=(request.POST.get("observed_condition") or "").strip(),
        description=desc,
        applicable_requirement=(request.POST.get("applicable_requirement") or "").strip(),
        severity=severity,
        classification=classification,
        root_causes=root_causes,
        root_cause_other=(request.POST.get("root_cause_other") or "").strip(),
        immediate_action_taken=(request.POST.get("immediate_action_taken") or "").strip(),
        required_corrective_action=req_action,
        evidence=(request.POST.get("evidence") or "").strip(),
        responsible_department=(request.POST.get("responsible_department") or "").strip(),
        responsible_user=resp_user,
        accountable_reviewer=acc_user,
        due_date=due_date,
        auditor_comments=(request.POST.get("auditor_comments") or "").strip(),
        linked_action=action,
        status=EnvironmentalFinding.Status.ACTION_ASSIGNED if action else EnvironmentalFinding.Status.OPEN,
    )
    concerned_ids = request.POST.getlist("concerned_parties")
    if concerned_ids:
        finding.concerned_parties.set(CustomUser.objects.filter(pk__in=concerned_ids))

    # Attach camera and/or gallery photos linked specifically to this finding
    incoming_photos = list(request.FILES.getlist("camera_photos")) + list(request.FILES.getlist("gallery_photos")) + list(request.FILES.getlist("photos"))
    if incoming_photos:
        try:
            attach_finding_photos(finding, incoming_photos, uploaded_by=request.user, caption=request.POST.get("photo_caption", ""))
        except ValueError as exc:
            messages.warning(request, f"Finding saved, but a photo was rejected: {exc}")

    record_timeline_event(
        module=WorkflowModule.ENV_AUDIT,
        record_id=str(audit.id),
        event_type="FINDING_ADDED",
        summary=f"Manual finding {finding.reference_number} ({finding.get_severity_display()}) added with {finding.photos.count()} photo(s).",
        actor=request.user,
    )
    if audit.reviewer and audit.status != EnvironmentalAudit.Status.DRAFT:
        notify_user(
            recipient=audit.reviewer,
            sender=request.user,
            title=f"Environmental Finding: {finding.reference_number}",
            message=f"{finding.get_classification_display()} recorded on {audit.title}: {desc}",
            event_type=NotificationEventType.ENV_AUDIT_FINDING,
            link_url=f"/environmental-audit/{audit.id}/",
            related_module=WorkflowModule.ENV_AUDIT,
            related_record_id=str(audit.id),
        )
    messages.success(request, f"Finding {finding.reference_number} saved with {finding.photos.count()} evidence photo(s).")
    return redirect("environmental_audit:detail", pk=audit.id)


@hse_staff_required
@require_POST
def env_edit_finding_view(request, pk, finding_id):
    """Edit an existing manual finding while the NCR is editable (e.g. DRAFT or RETURNED_FOR_REVISION)."""
    audit = get_object_or_404(EnvironmentalAudit, pk=pk)
    finding = get_object_or_404(EnvironmentalFinding, pk=finding_id, audit=audit)
    if not request.user.is_hse_manager and audit.auditor_id != request.user.id:
        return HttpResponseForbidden("Access denied.")
    if not audit.is_editable_by_auditor and not request.user.is_hse_manager:
        messages.error(request, "Findings cannot be modified after submission unless returned for revision.")
        return redirect("environmental_audit:detail", pk=audit.id)

    desc = (request.POST.get("description") or "").strip()
    if not desc:
        messages.error(request, "Manual description of non-conformity is required.")
        return redirect("environmental_audit:detail", pk=audit.id)

    finding.title = (request.POST.get("title") if request.POST.get("title") is not None else finding.title).strip()
    finding.description = desc
    if request.POST.get("observed_condition") is not None:
        finding.observed_condition = request.POST.get("observed_condition", "").strip()
    if request.POST.get("exact_location") is not None:
        finding.exact_location = (request.POST.get("exact_location") or audit.audit_location).strip()
    if request.POST.get("applicable_requirement") is not None:
        finding.applicable_requirement = request.POST.get("applicable_requirement", "").strip()
    if request.POST.get("immediate_action_taken") is not None:
        finding.immediate_action_taken = request.POST.get("immediate_action_taken", "").strip()
    if request.POST.get("required_corrective_action") is not None:
        finding.required_corrective_action = request.POST.get("required_corrective_action", "").strip()
    if request.POST.get("due_date"):
        parsed_due = parse_date(request.POST.get("due_date") or "")
        if parsed_due:
            finding.due_date = parsed_due
    finding.save()

    # Keep existing linked central RACI action synced without creating a duplicate.
    if finding.linked_action_id:
        ca = finding.linked_action
        ca.description = f"{finding.description}\n\nRequired Corrective Action:\n{finding.required_corrective_action}".strip()
        if finding.due_date:
            ca.due_date = finding.due_date
        ca.save(update_fields=["description", "due_date", "updated_at"])

    record_timeline_event(
        module=WorkflowModule.ENV_AUDIT,
        record_id=str(audit.id),
        event_type="FINDING_UPDATED",
        summary=f"Finding {finding.reference_number} updated by {request.user.full_name}.",
        actor=request.user,
    )
    log_audit_event(
        action="ENV_FINDING_UPDATED",
        actor=request.user,
        target_type="environmental_finding",
        target_id=str(finding.id),
        request=request,
        metadata={"audit_id": str(audit.id), "finding_ref": finding.reference_number},
    )
    messages.success(request, f"Finding {finding.reference_number} updated.")
    return redirect("environmental_audit:detail", pk=audit.id)


@hse_staff_required
@require_POST
def env_upload_finding_photos_view(request, pk, finding_id):
    audit = get_object_or_404(EnvironmentalAudit, pk=pk)
    finding = get_object_or_404(EnvironmentalFinding, pk=finding_id, audit=audit)
    if not request.user.is_hse_manager and audit.auditor_id != request.user.id:
        return HttpResponseForbidden("Access denied.")
    files = list(request.FILES.getlist("camera_photos")) + list(request.FILES.getlist("gallery_photos")) + list(request.FILES.getlist("photos"))
    if not files:
        messages.error(request, "Please capture or select at least one photograph.")
        return redirect("environmental_audit:detail", pk=audit.id)
    try:
        saved = attach_finding_photos(finding, files, uploaded_by=request.user, caption=request.POST.get("caption", ""))
        messages.success(request, f"Uploaded {len(saved)} evidence photo(s) to {finding.reference_number}.")
    except ValueError as exc:
        messages.error(request, str(exc))
    return redirect("environmental_audit:detail", pk=audit.id)


@authenticated_usable_required
def env_finding_photo_proxy_view(request, photo_id):
    photo = get_object_or_404(EnvironmentalFindingPhoto.objects.select_related("finding__audit"), pk=photo_id)
    finding = photo.finding
    audit = finding.audit
    if request.user.is_site_engineer:
        if not finding.linked_action_id or not CorrectiveActionParticipant.objects.filter(
            action_id=finding.linked_action_id, user=request.user
        ).exists():
            return HttpResponseForbidden("Access denied: this photo belongs to an unassigned finding.")
        return FileResponse(photo.file.open("rb"), as_attachment=False, content_type=photo.content_type)
    if not request.user.is_hse_leadership and audit.auditor_id != request.user.id and audit.reviewer_id != request.user.id:
        return HttpResponseForbidden("Access denied.")
    return FileResponse(photo.file.open("rb"), as_attachment=False, content_type=photo.content_type)


@hse_staff_required
@require_POST
def env_delete_finding_photo_view(request, photo_id):
    photo = get_object_or_404(EnvironmentalFindingPhoto.objects.select_related("finding__audit"), pk=photo_id)
    audit = photo.finding.audit
    if not request.user.is_hse_manager and audit.auditor_id != request.user.id:
        return HttpResponseForbidden("Access denied.")
    if not audit.is_editable_by_auditor:
        return HttpResponseForbidden("Evidence photographs are immutable after NCR submission.")
    photo.file.delete(save=False)
    photo.delete()
    messages.info(request, "Photograph removed from draft finding.")
    return redirect("environmental_audit:detail", pk=audit.id)


@hse_staff_required
def env_ncr_pdf_preview_view(request, pk):
    audit = get_object_or_404(EnvironmentalAudit, pk=pk)
    if not request.user.is_hse_leadership and audit.auditor_id != request.user.id and audit.reviewer_id != request.user.id:
        return HttpResponseForbidden("Access denied.")
    pdf_bytes = build_ncr_pdf_bytes(audit)
    resp = HttpResponse(pdf_bytes, content_type="application/pdf")
    filename = f"{audit.ncr_reference or audit.reference_number}_F-HSE-0003_preview.pdf"
    resp["Content-Disposition"] = f'inline; filename="{filename}"'
    return resp


@hse_staff_required
def env_ncr_version_download_view(request, version_id):
    ver = get_object_or_404(EnvironmentalNcrReportVersion.objects.select_related("audit"), pk=version_id)
    audit = ver.audit
    if not request.user.is_hse_leadership and audit.auditor_id != request.user.id and audit.reviewer_id != request.user.id:
        return HttpResponseForbidden("Access denied.")
    log_audit_event(
        action="ENV_NCR_PDF_DOWNLOADED",
        actor=request.user,
        target_type="environmental_ncr_version",
        target_id=str(ver.id),
        request=request,
        metadata={"ncr_reference": ver.ncr_reference, "version": ver.version_number},
    )
    return FileResponse(
        ver.file.open("rb"),
        as_attachment=True,
        filename=f"{ver.ncr_reference}_F-HSE-0003_v{ver.version_number}.pdf",
        content_type="application/pdf",
    )


@hse_staff_required
@require_POST
def env_submit_ncr_view(request, pk):
    audit = get_object_or_404(EnvironmentalAudit, pk=pk)
    if not request.user.is_hse_manager and audit.auditor_id != request.user.id:
        return HttpResponseForbidden("Only the inspection Auditor or HSE Manager may submit this NCR.")
    try:
        audit, pdf_ver = submit_environmental_ncr(audit=audit, actor=request.user, request=request)
        messages.success(
            request,
            f"NCR {audit.ncr_reference} (PDF v{pdf_ver.version_number}) submitted successfully. "
            "HSE Manager in-app notification and background email have been queued.",
        )
    except ValueError as exc:
        messages.error(request, str(exc))
    return redirect("environmental_audit:detail", pk=audit.id)


@manager_required
@require_POST
def env_manager_review_action_view(request, pk):
    audit = get_object_or_404(EnvironmentalAudit, pk=pk)
    decision = (request.POST.get("decision") or "").strip().upper()
    try:
        manager_review_ncr(
            audit=audit,
            manager=request.user,
            decision=decision,
            notes=request.POST.get("notes", ""),
            request=request,
        )
        messages.success(request, f"NCR updated to {audit.get_status_display()}.")
    except (PermissionError, ValueError) as exc:
        messages.error(request, str(exc))
    return redirect("environmental_audit:detail", pk=audit.id)


@hse_staff_required
@require_POST
def env_regenerate_ncr_pdf_view(request, pk):
    audit = get_object_or_404(EnvironmentalAudit, pk=pk)
    if not request.user.is_hse_manager and audit.auditor_id != request.user.id:
        return HttpResponseForbidden("Access denied.")
    reason = (request.POST.get("revision_reason") or "Traceable PDF revision").strip()
    ver = save_ncr_pdf_version(audit=audit, actor=request.user, is_submitted_snapshot=False, revision_reason=reason)
    record_timeline_event(
        module=WorkflowModule.ENV_AUDIT,
        record_id=str(audit.id),
        event_type="NCR_PDF_VERSION_CREATED",
        summary=f"Generated NCR PDF v{ver.version_number}: {reason}",
        actor=request.user,
    )
    messages.success(request, f"Generated traceable NCR PDF version v{ver.version_number}.")
    return redirect("environmental_audit:detail", pk=audit.id)


@hse_staff_required
@require_POST
def env_transition_view(request, pk):
    audit = get_object_or_404(EnvironmentalAudit, pk=pk)
    target = (request.POST.get("target_status") or "").strip().upper()
    try:
        transition_environmental_audit_status(
            audit=audit,
            actor=request.user,
            target_status=target,
            notes=request.POST.get("notes", ""),
            request=request,
        )
        messages.success(request, f"Audit transitioned to {audit.get_status_display()}.")
    except PermissionError as exc:
        return HttpResponseForbidden(str(exc))
    except ValueError as exc:
        messages.error(request, str(exc))
    return redirect("environmental_audit:detail", pk=audit.id)


@hse_staff_required
@require_POST
def env_comment_view(request, pk):
    audit = get_object_or_404(EnvironmentalAudit, pk=pk)
    try:
        add_workflow_comment(
            module=WorkflowModule.ENV_AUDIT,
            record_id=str(audit.id),
            author=request.user,
            body=request.POST.get("body", ""),
            notify_recipients=[audit.auditor, audit.reviewer],
            link_url=f"/environmental-audit/{audit.id}/",
            request=request,
        )
        messages.success(request, "Comment added.")
    except ValueError as exc:
        messages.error(request, str(exc))
    return redirect("environmental_audit:detail", pk=audit.id)


@hse_staff_required
@require_POST
def env_attachment_view(request, pk):
    audit = get_object_or_404(EnvironmentalAudit, pk=pk)
    try:
        save_workflow_attachment(
            module=WorkflowModule.ENV_AUDIT,
            record_id=str(audit.id),
            uploaded_file=request.FILES.get("file"),
            uploaded_by=request.user,
            caption=request.POST.get("caption", ""),
            request=request,
        )
        messages.success(request, "Attachment uploaded.")
    except ValueError as exc:
        messages.error(request, str(exc))
    return redirect("environmental_audit:detail", pk=audit.id)


@hse_staff_required
def env_export_excel_view(request):
    qs, _, _ = _filtered_audits(request)
    headers = ["Reference", "NCR Ref", "Title", "Location", "Auditor", "Findings", "Status"]
    rows = [
        [
            a.reference_number,
            a.ncr_reference or "",
            a.title,
            a.audit_location,
            a.auditor.full_name,
            a.findings.count(),
            a.get_status_display(),
        ]
        for a in qs
    ]
    return build_excel_response(
        filename="orascom_environmental_audits.xlsx",
        sheet_title="Environmental Audits",
        headers=headers,
        rows=rows,
    )


@hse_staff_required
def env_export_pdf_view(request):
    qs, _, _ = _filtered_audits(request)
    headers = ["Reference", "NCR Ref", "Title", "Location", "Auditor", "Findings", "Status"]
    rows = [
        [
            a.reference_number,
            a.ncr_reference or "—",
            a.title,
            a.audit_location,
            a.auditor.full_name,
            a.findings.count(),
            a.get_status_display(),
        ]
        for a in qs
    ]
    return build_pdf_response(
        filename="orascom_environmental_audits.pdf",
        title="Environmental Audit & NCR Register",
        subtitle="Field Environmental Inspection & NCR Register Export",
        headers=headers,
        rows=rows,
    )
