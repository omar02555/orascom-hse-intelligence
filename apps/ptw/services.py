"""PTW workflow rules, expiry sync, and deterministic completeness check."""

from __future__ import annotations

from django.db import transaction
from django.utils import timezone

from apps.audit.services import log_audit_event
from apps.notifications.models import NotificationEventType
from apps.notifications.services import notify_users
from apps.workflows.models import WorkflowModule
from apps.workflows.services import record_timeline_event

from .models import PermitToWork, PermitTypeConfig

DEFAULT_PERMIT_TYPES = [
    ("HOT_WORK", "Hot Work", False, False, "Welding shield, flame-resistant coveralls, gloves"),
    ("COLD_WORK", "Cold Work", False, False, "Helmet, safety glasses, steel-toe boots, hi-vis"),
    ("CONFINED_SPACE", "Confined Space Entry", True, True, "Harness, gas detector, rescue standby gear"),
    ("WORK_AT_HEIGHT", "Work at Height", False, False, "Full-body harness, double lanyard, helmet with chinstrap"),
    ("ELECTRICAL_WORK", "Electrical Work", False, True, "Insulated gloves, arc-flash PPE, dielectric footwear"),
    ("EXCAVATION", "Excavation", True, False, "Helmet, boots, hi-vis, edge protection verification"),
    ("LIFTING_OPERATIONS", "Lifting Operations", False, False, "Helmet, hi-vis, rigger gloves, exclusion zone"),
    ("ISOLATION_LOTO", "Isolation / LOTO", False, True, "Personal lockout padlock, danger tags, voltage tester"),
    ("OTHER", "Other Company-Defined Permit", False, False, "Per approved procedure"),
]


def ensure_default_permit_types() -> None:
    for code, name, gas, loto, ppe in DEFAULT_PERMIT_TYPES:
        PermitTypeConfig.objects.get_or_create(
            code=code,
            defaults={
                "name": name,
                "requires_gas_test": gas,
                "requires_loto": loto,
                "default_required_ppe": ppe,
                "approval_status": "DRAFT_CONFIGURABLE",
                "is_active": True,
            },
        )


MANAGER_ONLY_PTW_STATUSES = {
    PermitToWork.Status.APPROVED,
    PermitToWork.Status.ACTIVE,
    PermitToWork.Status.SUSPENDED,
    PermitToWork.Status.EXTENDED,
    PermitToWork.Status.CLOSED,
    PermitToWork.Status.REJECTED,
}

PTW_TRANSITIONS = {
    PermitToWork.Status.DRAFT: {PermitToWork.Status.SUBMITTED},
    PermitToWork.Status.RETURNED_FOR_MODIFICATION: {PermitToWork.Status.SUBMITTED},
    PermitToWork.Status.SUBMITTED: {
        PermitToWork.Status.TECHNICAL_REVIEW,
        PermitToWork.Status.RETURNED_FOR_MODIFICATION,
        PermitToWork.Status.REJECTED,
    },
    PermitToWork.Status.TECHNICAL_REVIEW: {
        PermitToWork.Status.HSE_REVIEW,
        PermitToWork.Status.RETURNED_FOR_MODIFICATION,
        PermitToWork.Status.REJECTED,
    },
    PermitToWork.Status.HSE_REVIEW: {
        PermitToWork.Status.APPROVED,
        PermitToWork.Status.RETURNED_FOR_MODIFICATION,
        PermitToWork.Status.REJECTED,
    },
    PermitToWork.Status.APPROVED: {
        PermitToWork.Status.ACTIVE,
        PermitToWork.Status.SUSPENDED,
        PermitToWork.Status.EXTENDED,
    },
    PermitToWork.Status.ACTIVE: {
        PermitToWork.Status.SUSPENDED,
        PermitToWork.Status.EXTENDED,
        PermitToWork.Status.COMPLETED,
    },
    PermitToWork.Status.EXTENDED: {
        PermitToWork.Status.ACTIVE,
        PermitToWork.Status.SUSPENDED,
        PermitToWork.Status.COMPLETED,
    },
    PermitToWork.Status.SUSPENDED: {
        PermitToWork.Status.ACTIVE,
        PermitToWork.Status.CLOSED,
        PermitToWork.Status.RETURNED_FOR_MODIFICATION,
    },
    PermitToWork.Status.COMPLETED: {PermitToWork.Status.CLOSED},
    PermitToWork.Status.REJECTED: {PermitToWork.Status.DRAFT},
    PermitToWork.Status.EXPIRED: {PermitToWork.Status.CLOSED, PermitToWork.Status.EXTENDED},
    PermitToWork.Status.CLOSED: set(),
}


def sync_expired_permits() -> int:
    now = timezone.now()
    qs = PermitToWork.objects.filter(
        work_end__lt=now,
        status__in=[
            PermitToWork.Status.APPROVED,
            PermitToWork.Status.ACTIVE,
            PermitToWork.Status.EXTENDED,
        ],
    )
    count = 0
    for ptw in qs:
        ptw.status = PermitToWork.Status.EXPIRED
        ptw.save(update_fields=["status", "updated_at"])
        record_timeline_event(
            module=WorkflowModule.PTW,
            record_id=str(ptw.id),
            event_type="PTW_EXPIRED",
            summary="Permit validity window ended and status switched to EXPIRED.",
        )
        notify_users(
            recipients=[u for u in (ptw.performing_authority, ptw.hse_reviewer) if u],
            title=f"PTW Expired: {ptw.reference_number}",
            message=f"Permit {ptw.reference_number} at {ptw.location} passed its validity end time.",
            event_type=NotificationEventType.PTW_EXPIRING,
            link_url=f"/ptw/{ptw.id}/",
            related_module=WorkflowModule.PTW,
            related_record_id=str(ptw.id),
            dedupe_key_prefix=f"ptw_exp:{ptw.id}",
        )
        count += 1
    return count


def compute_completeness_advisory(ptw: PermitToWork) -> list[str]:
    gaps = []
    if not ptw.hazards_identified.strip():
        gaps.append("Hazard identification notes are blank.")
    if not ptw.required_precautions.strip():
        gaps.append("Required precautions are not documented.")
    if not ptw.toolbox_talk_confirmed:
        gaps.append("Toolbox Talk confirmation is unchecked.")
    if not ptw.competency_confirmed:
        gaps.append("Personnel competency confirmation is unchecked.")
    if ptw.permit_type.requires_gas_test and not ptw.gas_test_record.strip():
        gaps.append("Permit category typically requires gas testing documentation.")
    if ptw.permit_type.requires_loto and not ptw.loto_reference.strip():
        gaps.append("Permit category typically requires a LOTO / isolation reference.")
    return gaps


@transaction.atomic
def transition_ptw_status(
    *,
    ptw: PermitToWork,
    actor,
    target_status: str,
    notes: str = "",
    request=None,
) -> PermitToWork:
    allowed = PTW_TRANSITIONS.get(ptw.status, set())
    if target_status not in allowed:
        raise ValueError(f"Transition from {ptw.status} to {target_status} is not permitted.")
    if target_status in MANAGER_ONLY_PTW_STATUSES and not actor.is_hse_manager:
        raise PermissionError("Only an authorized HSE Manager may authorize, activate, suspend, extend, reject, or close PTW permits.")

    old_status = ptw.status
    ptw.status = target_status
    if notes:
        ptw.decision_notes = notes.strip()
    if target_status == PermitToWork.Status.APPROVED:
        ptw.approved_by = actor
        ptw.approved_at = timezone.now()
        ptw.issuing_authority = actor
    ptw.save()

    record_timeline_event(
        module=WorkflowModule.PTW,
        record_id=str(ptw.id),
        event_type="PTW_STATUS_CHANGED",
        summary=f"Status changed {old_status} → {target_status} by {actor.full_name}.",
        actor=actor,
        metadata={"old_status": old_status, "new_status": target_status},
    )
    log_audit_event(
        action="PTW_STATUS_CHANGED",
        actor=actor,
        target_type="permit_to_work",
        target_id=str(ptw.id),
        request=request,
        metadata={"reference": ptw.reference_number, "old_status": old_status, "new_status": target_status},
    )
    ev = (
        NotificationEventType.PTW_REVIEW_REQUESTED
        if target_status in (PermitToWork.Status.SUBMITTED, PermitToWork.Status.HSE_REVIEW)
        else NotificationEventType.PTW_STATUS_CHANGED
    )
    notify_users(
        recipients=[u for u in (ptw.performing_authority, ptw.hse_reviewer, ptw.created_by) if u and u.pk != actor.pk],
        sender=actor,
        title=f"PTW {ptw.reference_number} → {ptw.get_status_display()}",
        message=f"{actor.full_name} transitioned {ptw.permit_type.name} permit ({ptw.location}) to {ptw.get_status_display()}.\n{notes}".strip(),
        event_type=ev,
        link_url=f"/ptw/{ptw.id}/",
        related_module=WorkflowModule.PTW,
        related_record_id=str(ptw.id),
    )
    return ptw
