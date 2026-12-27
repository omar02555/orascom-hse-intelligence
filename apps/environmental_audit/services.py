"""Services for Field Environmental Inspection, NCR numbering, photo sanitization, PDF versioning, submission & review."""

from __future__ import annotations

import hashlib
import io
import os

from django.conf import settings
from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Max
from django.utils import timezone
from PIL import Image, ImageOps

from apps.accounts.models import CustomUser
from apps.audit.services import log_audit_event
from apps.notifications.models import NotificationEventType
from apps.notifications.services import notify_user, notify_users
from apps.workflows.models import CorrectiveActionItem, RaciRole, WorkflowModule
from apps.workflows.services import create_corrective_action, record_timeline_event

from .models import (
    EnvironmentalAudit,
    EnvironmentalFinding,
    EnvironmentalFindingPhoto,
    EnvironmentalNcrReportVersion,
)
from .ncr_pdf import build_ncr_pdf_bytes

ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
MAX_PHOTO_BYTES = 15 * 1024 * 1024  # 15 MB


def sanitize_and_validate_photo(uploaded_file) -> tuple[ContentFile, str, str, int]:
    """Validate real image payload, orient via EXIF, strip EXIF metadata, preserve visual pixels."""
    if not uploaded_file:
        raise ValueError("No image file provided.")
    if uploaded_file.size > MAX_PHOTO_BYTES:
        raise ValueError("Photograph exceeds maximum allowed size of 15 MB.")
    name = uploaded_file.name or "site_photo.jpg"
    _, ext = os.path.splitext(name)
    if ext.lower() not in ALLOWED_IMAGE_EXTENSIONS:
        raise ValueError("Only JPEG, PNG, or WEBP photographs are accepted.")

    raw = uploaded_file.read()
    try:
        pil = Image.open(io.BytesIO(raw))
        pil.verify()
        pil = Image.open(io.BytesIO(raw))
        pil = ImageOps.exif_transpose(pil)
        rgb = pil.convert("RGB")
    except Exception as exc:
        raise ValueError(f"Invalid or corrupted image file: {exc}") from exc

    buf = io.BytesIO()
    rgb.save(buf, format="JPEG", quality=90)
    clean_bytes = buf.getvalue()
    sha256 = hashlib.sha256(clean_bytes).hexdigest()
    safe_name = os.path.splitext(os.path.basename(name))[0][:80] + ".jpg"
    return ContentFile(clean_bytes, name=safe_name), sha256, "image/jpeg", len(clean_bytes)


def attach_finding_photos(finding: EnvironmentalFinding, files, uploaded_by, caption: str = "") -> list[EnvironmentalFindingPhoto]:
    saved = []
    for f in files:
        if not f:
            continue
        cf, sha256, ctype, size = sanitize_and_validate_photo(f)
        saved.append(
            EnvironmentalFindingPhoto.objects.create(
                finding=finding,
                file=cf,
                original_filename=(f.name or cf.name)[:255],
                content_type=ctype,
                file_size=size,
                sha256=sha256,
                caption=(caption or "")[:240],
                uploaded_by=uploaded_by,
            )
        )
    return saved


@transaction.atomic
def generate_next_ncr_reference(year: int | None = None) -> str:
    """Atomically allocate unique dynamic reference: NCR-ENV-<YYYY>-<0001>."""
    target_year = year or timezone.localdate().year
    prefix = f"NCR-ENV-{target_year}-"
    existing_refs = list(
        EnvironmentalAudit.objects.filter(ncr_reference__startswith=prefix).values_list(
            "ncr_reference", flat=True
        )
    )
    max_seq = 0
    for ref in existing_refs:
        try:
            seq = int(ref.replace(prefix, ""))
            if seq > max_seq:
                max_seq = seq
        except (ValueError, TypeError):
            continue
    return f"{prefix}{max_seq + 1:04d}"


def save_ncr_pdf_version(
    *,
    audit: EnvironmentalAudit,
    actor,
    is_submitted_snapshot: bool = False,
    revision_reason: str = "",
) -> EnvironmentalNcrReportVersion:
    if not audit.ncr_reference:
        audit.ncr_reference = generate_next_ncr_reference()
        audit.save(update_fields=["ncr_reference", "updated_at"])

    pdf_bytes = build_ncr_pdf_bytes(audit)
    max_ver = (
        audit.ncr_versions.aggregate(m=Max("version_number")).get("m") or 0
    )
    ver_num = max_ver + 1
    filename = f"{audit.ncr_reference}_v{ver_num}.pdf"
    sha256 = hashlib.sha256(pdf_bytes).hexdigest()
    return EnvironmentalNcrReportVersion.objects.create(
        audit=audit,
        version_number=ver_num,
        ncr_reference=audit.ncr_reference,
        file=ContentFile(pdf_bytes, name=filename),
        sha256=sha256,
        is_submitted_snapshot=is_submitted_snapshot,
        revision_reason=(revision_reason or "")[:255],
        generated_by=actor,
    )


def validate_ncr_ready_for_submission(audit: EnvironmentalAudit) -> list[str]:
    errors: list[str] = []
    if not audit.title.strip():
        errors.append("Inspection title is required.")
    if not audit.audit_location.strip():
        errors.append("Site location / work area is required.")
    findings = list(audit.findings.prefetch_related("photos"))
    if not findings:
        errors.append("At least one manual non-conformance finding is required before submission.")
        return errors

    for idx, f in enumerate(findings, start=1):
        prefix = f"Finding #{idx} ({f.reference_number})"
        if not (f.description or "").strip():
            errors.append(f"{prefix}: Manual non-conformity description is required.")
        if not (f.required_corrective_action or "").strip():
            errors.append(f"{prefix}: Manual required corrective action is required.")
        if not f.responsible_user_id:
            errors.append(f"{prefix}: Responsible person / action owner is required.")
        if not f.due_date:
            errors.append(f"{prefix}: Target completion date is required.")
        if not f.photos.exists():
            errors.append(f"{prefix}: At least one evidence photograph is required.")
    return errors


@transaction.atomic
def submit_environmental_ncr(
    *,
    audit: EnvironmentalAudit,
    actor,
    request=None,
) -> tuple[EnvironmentalAudit, EnvironmentalNcrReportVersion]:
    if not audit.is_editable_by_auditor:
        raise ValueError(f"NCR cannot be submitted from status {audit.get_status_display()}.")
    validation_errors = validate_ncr_ready_for_submission(audit)
    if validation_errors:
        raise ValueError(" | ".join(validation_errors))

    if not audit.ncr_reference:
        audit.ncr_reference = generate_next_ncr_reference()

    # Ensure every finding has a central RACI CorrectiveActionItem
    findings = list(
        audit.findings.select_related("responsible_user", "accountable_reviewer", "linked_action")
        .prefetch_related("concerned_parties", "photos")
    )
    for f in findings:
        if not f.linked_action_id and f.responsible_user:
            participants = [(f.responsible_user, RaciRole.RESPONSIBLE)]
            if f.accountable_reviewer:
                participants.append((f.accountable_reviewer, RaciRole.ACCOUNTABLE))
            for cp in f.concerned_parties.all():
                participants.append((cp, RaciRole.INFORMED))
            priority_map = {
                EnvironmentalFinding.Severity.SERIOUS: CorrectiveActionItem.Priority.CRITICAL,
                EnvironmentalFinding.Severity.MAJOR: CorrectiveActionItem.Priority.HIGH,
                EnvironmentalFinding.Severity.MINOR: CorrectiveActionItem.Priority.MEDIUM,
            }
            ca = create_corrective_action(
                title=f"NCR {audit.ncr_reference}: {f.title or f.description[:120]}",
                description=f"{f.description}\n\nRequired Corrective Action:\n{f.required_corrective_action}",
                source_module=WorkflowModule.ENV_AUDIT,
                source_record_id=str(audit.id),
                priority=priority_map.get(f.severity, CorrectiveActionItem.Priority.HIGH),
                due_date=f.due_date,
                created_by=actor,
                participants=participants,
                request=request,
            )
            f.linked_action = ca
            f.status = EnvironmentalFinding.Status.ACTION_ASSIGNED
            f.save(update_fields=["linked_action", "status"])

    audit.status = EnvironmentalAudit.Status.SUBMITTED
    audit.submitted_at = timezone.now()
    audit.submitted_by = actor
    audit.save(update_fields=["ncr_reference", "status", "submitted_at", "submitted_by", "updated_at"])

    # Generate immutable submitted snapshot PDF (Form F-HSE-0003 Rev. 07)
    pdf_version = save_ncr_pdf_version(
        audit=audit,
        actor=actor,
        is_submitted_snapshot=True,
        revision_reason="Official NCR submission snapshot",
    )

    record_timeline_event(
        module=WorkflowModule.ENV_AUDIT,
        record_id=str(audit.id),
        event_type="ENV_NCR_SUBMITTED",
        summary=f"NCR {audit.ncr_reference} (PDF v{pdf_version.version_number}) submitted by {actor.full_name}.",
        actor=actor,
        metadata={"ncr_reference": audit.ncr_reference, "pdf_version": pdf_version.version_number},
    )
    log_audit_event(
        action="ENV_NCR_SUBMITTED",
        actor=actor,
        target_type="environmental_audit",
        target_id=str(audit.id),
        request=request,
        metadata={
            "ncr_reference": audit.ncr_reference,
            "pdf_version": pdf_version.version_number,
            "finding_count": len(findings),
        },
    )

    # Notify ALL active HSE Manager accounts dynamically (never hardcoded email addresses)
    managers = list(
        CustomUser.objects.filter(
            role=CustomUser.Role.HSE_MANAGER,
            account_status=CustomUser.AccountStatus.ACTIVE,
            is_active=True,
        )
    )
    if audit.reviewer and audit.reviewer not in managers:
        managers.append(audit.reviewer)

    first_f = findings[0]
    site_label = audit.project_site or audit.station_facility or audit.audit_location
    subject = f"New Environmental NCR Submitted — {audit.ncr_reference} — {site_label}"
    body_msg = (
        f"NCR Reference: {audit.ncr_reference}\n"
        f"Inspection Title: {audit.title}\n"
        f"Site / Facility: {site_label}\n"
        f"Exact Location: {first_f.exact_location or audit.audit_location}\n"
        f"Auditor: {actor.full_name}\n"
        f"Priority: {first_f.get_severity_display()}\n"
        f"Finding Summary: {first_f.description[:280]}\n"
        f"Required Action Summary: {first_f.required_corrective_action[:280]}\n"
        f"Responsible Person: {first_f.responsible_user.full_name if first_f.responsible_user else '—'}\n"
        f"Target Completion Date: {first_f.due_date or '—'}"
    )
    att_path = pdf_version.file.name if getattr(settings, "NCR_EMAIL_ATTACH_PDF", True) else ""
    att_name = f"{audit.ncr_reference}_F-HSE-0003.pdf" if att_path else ""

    for mgr in managers:
        notify_user(
            recipient=mgr,
            sender=actor,
            title=f"New Environmental NCR: {audit.ncr_reference}",
            message=body_msg,
            event_type=NotificationEventType.ENV_NCR_SUBMITTED,
            link_url=f"/environmental-audit/{audit.id}/",
            related_module=WorkflowModule.ENV_AUDIT,
            related_record_id=str(audit.id),
            action_reference=audit.ncr_reference,
            email_subject=subject,
            attachment_path=att_path,
            attachment_filename=att_name,
            dedupe_key=f"ncr_submit:{audit.id}:v{pdf_version.version_number}",
        )

    # Notify concerned parties (in-app + email, no PDF attachment unless policy)
    concerned = set()
    for f in findings:
        for cp in f.concerned_parties.all():
            if cp.pk != actor.pk and cp not in managers:
                concerned.add(cp)
    if concerned:
        notify_users(
            recipients=list(concerned),
            sender=actor,
            title=f"Concerned Party Notice — NCR {audit.ncr_reference}",
            message=body_msg,
            event_type=NotificationEventType.ENV_AUDIT_FINDING,
            link_url=f"/environmental-audit/{audit.id}/",
            related_module=WorkflowModule.ENV_AUDIT,
            related_record_id=str(audit.id),
            action_reference=audit.ncr_reference,
            dedupe_key_prefix=f"ncr_cp:{audit.id}:v{pdf_version.version_number}",
        )

    return audit, pdf_version


@transaction.atomic
def manager_review_ncr(
    *,
    audit: EnvironmentalAudit,
    manager,
    decision: str,
    notes: str = "",
    request=None,
) -> EnvironmentalAudit:
    if not manager.is_hse_manager:
        raise PermissionError("Only an authorized HSE Manager may review, return, verify, or close NCR reports.")
    allowed_decisions = {
        EnvironmentalAudit.Status.HSE_MANAGER_REVIEW,
        EnvironmentalAudit.Status.ACTIONS_ASSIGNED,
        EnvironmentalAudit.Status.RETURNED_FOR_REVISION,
        EnvironmentalAudit.Status.ON_HOLD,
        EnvironmentalAudit.Status.REJECTED,
        EnvironmentalAudit.Status.VERIFIED,
        EnvironmentalAudit.Status.CLOSED,
    }
    if decision not in allowed_decisions:
        raise ValueError(f"Invalid manager review decision: {decision}")

    old_status = audit.status
    audit.status = decision
    audit.reviewer = manager
    if notes:
        audit.manager_decision_notes = notes.strip()
    if decision in (EnvironmentalAudit.Status.VERIFIED, EnvironmentalAudit.Status.CLOSED):
        audit.verified_by = manager
        audit.verified_at = timezone.now()
        # Close linked findings only after explicit manager verification
        audit.findings.update(status=EnvironmentalFinding.Status.VERIFIED_CLOSED)
        save_ncr_pdf_version(
            audit=audit,
            actor=manager,
            is_submitted_snapshot=False,
            revision_reason=f"Manager {decision} update",
        )
    audit.save()

    record_timeline_event(
        module=WorkflowModule.ENV_AUDIT,
        record_id=str(audit.id),
        event_type=f"NCR_{decision}",
        summary=f"Manager {manager.full_name} moved NCR from {old_status} → {decision}.",
        actor=manager,
    )
    log_audit_event(
        action="ENV_NCR_MANAGER_REVIEW",
        actor=manager,
        target_type="environmental_audit",
        target_id=str(audit.id),
        request=request,
        metadata={"ncr_reference": audit.ncr_reference or audit.reference_number, "old_status": old_status, "new_status": decision},
    )

    if decision == EnvironmentalAudit.Status.RETURNED_FOR_REVISION:
        ev = NotificationEventType.ENV_NCR_RETURNED
    elif decision in (EnvironmentalAudit.Status.VERIFIED, EnvironmentalAudit.Status.CLOSED):
        ev = NotificationEventType.ENV_NCR_VERIFIED_CLOSED
    else:
        ev = NotificationEventType.ENV_AUDIT_FINDING

    notify_user(
        recipient=audit.auditor,
        sender=manager,
        title=f"NCR {audit.ncr_reference or audit.reference_number} → {audit.get_status_display()}",
        message=f"HSE Manager {manager.full_name} updated the NCR status to {audit.get_status_display()}.\n{notes}".strip(),
        event_type=ev,
        link_url=f"/environmental-audit/{audit.id}/",
        related_module=WorkflowModule.ENV_AUDIT,
        related_record_id=str(audit.id),
        action_reference=audit.ncr_reference or audit.reference_number,
    )
    return audit
