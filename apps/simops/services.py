"""SIMOPS deterministic overlap detection & authorized workflow transitions."""

from __future__ import annotations

from django.db import transaction
from django.utils import timezone

from apps.audit.services import log_audit_event
from apps.notifications.models import NotificationEventType
from apps.notifications.services import notify_user, notify_users
from apps.workflows.models import WorkflowModule
from apps.workflows.services import record_timeline_event

from .models import SimopsActivity, SimopsInterfaceConflict, SimopsRecord

MANAGER_ONLY_STATUSES = {
    SimopsRecord.Status.APPROVED,
    SimopsRecord.Status.ACTIVE,
    SimopsRecord.Status.SUSPENDED,
    SimopsRecord.Status.CLOSED,
    SimopsRecord.Status.REJECTED,
}

ALLOWED_TRANSITIONS = {
    SimopsRecord.Status.DRAFT: {SimopsRecord.Status.SUBMITTED_FOR_REVIEW},
    SimopsRecord.Status.RETURNED_FOR_REVISION: {SimopsRecord.Status.SUBMITTED_FOR_REVIEW},
    SimopsRecord.Status.SUBMITTED_FOR_REVIEW: {
        SimopsRecord.Status.COORDINATION_REVIEW,
        SimopsRecord.Status.RETURNED_FOR_REVISION,
        SimopsRecord.Status.REJECTED,
    },
    SimopsRecord.Status.COORDINATION_REVIEW: {
        SimopsRecord.Status.APPROVED,
        SimopsRecord.Status.RETURNED_FOR_REVISION,
        SimopsRecord.Status.REJECTED,
    },
    SimopsRecord.Status.APPROVED: {
        SimopsRecord.Status.ACTIVE,
        SimopsRecord.Status.SUSPENDED,
        SimopsRecord.Status.RETURNED_FOR_REVISION,
    },
    SimopsRecord.Status.ACTIVE: {
        SimopsRecord.Status.SUSPENDED,
        SimopsRecord.Status.COMPLETED,
    },
    SimopsRecord.Status.SUSPENDED: {
        SimopsRecord.Status.ACTIVE,
        SimopsRecord.Status.CLOSED,
        SimopsRecord.Status.RETURNED_FOR_REVISION,
    },
    SimopsRecord.Status.COMPLETED: {SimopsRecord.Status.CLOSED},
    SimopsRecord.Status.REJECTED: {SimopsRecord.Status.DRAFT},
    SimopsRecord.Status.CLOSED: set(),
}


def detect_simops_overlaps(simops: SimopsRecord) -> list[SimopsInterfaceConflict]:
    """Deterministically detect time, location, equipment, and common-system overlaps.

    Flags potential interactions for human coordination review; NEVER auto-authorizes
    or auto-prohibits operations.
    """
    activities = list(simops.activities.order_by("planned_start"))
    created: list[SimopsInterfaceConflict] = []
    for idx in range(len(activities)):
        a = activities[idx]
        for jdx in range(idx + 1, len(activities)):
            b = activities[jdx]
            time_overlap = a.planned_start < b.planned_end and b.planned_start < a.planned_end
            if not time_overlap:
                continue

            dims = []
            loc_a, loc_b = a.work_location.strip().lower(), b.work_location.strip().lower()
            if loc_a and loc_b and (loc_a == loc_b or loc_a in loc_b or loc_b in loc_a):
                dims.append(
                    (
                        SimopsInterfaceConflict.OverlapDimension.LOCATION,
                        f"Overlapping work boundary and schedule between '{a.activity_title}' and '{b.activity_title}' at '{a.work_location}'.",
                    )
                )
            else:
                dims.append(
                    (
                        SimopsInterfaceConflict.OverlapDimension.TIME,
                        f"Concurrent schedule overlap between '{a.activity_title}' ({a.work_location}) and '{b.activity_title}' ({b.work_location}).",
                    )
                )

            eq_a, eq_b = a.shared_equipment.strip().lower(), b.shared_equipment.strip().lower()
            if eq_a and eq_b and eq_a == eq_b:
                dims.append(
                    (
                        SimopsInterfaceConflict.OverlapDimension.SHARED_EQUIPMENT,
                        f"Both activities reference shared equipment '{a.shared_equipment}'.",
                    )
                )

            sys_a, sys_b = a.common_system.strip().lower(), b.common_system.strip().lower()
            if sys_a and sys_b and sys_a == sys_b:
                dims.append(
                    (
                        SimopsInterfaceConflict.OverlapDimension.COMMON_SYSTEM,
                        f"Both activities interact with common operating system '{a.common_system}'.",
                    )
                )

            for dim, desc in dims:
                exists = SimopsInterfaceConflict.objects.filter(
                    simops=simops,
                    activity_a=a,
                    activity_b=b,
                    overlap_dimension=dim,
                ).exists()
                if not exists:
                    created.append(
                        SimopsInterfaceConflict.objects.create(
                            simops=simops,
                            activity_a=a,
                            activity_b=b,
                            overlap_dimension=dim,
                            potential_interaction=desc,
                            associated_risk="Potential combined hazard exposure — requires authorized human SIMOPS review.",
                            coordination_requirements="Verify physical segregation, isolation boundaries, and toolbox talk alignment prior to authorization.",
                            auto_detected=True,
                        )
                    )
    return created


@transaction.atomic
def transition_simops_status(
    *,
    simops: SimopsRecord,
    actor,
    target_status: str,
    notes: str = "",
    request=None,
) -> SimopsRecord:
    allowed = ALLOWED_TRANSITIONS.get(simops.status, set())
    if target_status not in allowed:
        raise ValueError(f"Transition from {simops.status} to {target_status} is not permitted.")
    if target_status in MANAGER_ONLY_STATUSES and not actor.is_hse_manager:
        raise PermissionError("Only an authorized HSE Manager may approve, activate, suspend, reject, or close SIMOPS records.")

    old_status = simops.status
    simops.status = target_status
    if notes:
        simops.decision_notes = notes.strip()
    if target_status == SimopsRecord.Status.APPROVED:
        simops.approved_by = actor
        simops.approved_at = timezone.now()
    simops.save()

    record_timeline_event(
        module=WorkflowModule.SIMOPS,
        record_id=str(simops.id),
        event_type="SIMOPS_STATUS_CHANGED",
        summary=f"Status changed {old_status} → {target_status} by {actor.full_name}.",
        actor=actor,
        metadata={"old_status": old_status, "new_status": target_status},
    )
    log_audit_event(
        action="SIMOPS_STATUS_CHANGED",
        actor=actor,
        target_type="simops_record",
        target_id=str(simops.id),
        request=request,
        metadata={"reference": simops.reference_number, "old_status": old_status, "new_status": target_status},
    )
    event_type = (
        NotificationEventType.SIMOPS_REVIEW_REQUESTED
        if target_status == SimopsRecord.Status.SUBMITTED_FOR_REVIEW
        else NotificationEventType.SIMOPS_STATUS_CHANGED
    )
    recipients = [simops.coordinator] + list(simops.participating_engineers.all())
    if simops.hse_reviewer:
        recipients.append(simops.hse_reviewer)
    notify_users(
        recipients=[u for u in recipients if u and u.pk != actor.pk],
        sender=actor,
        title=f"SIMOPS {simops.reference_number} → {simops.get_status_display()}",
        message=f"{actor.full_name} moved '{simops.title}' to {simops.get_status_display()}.\n{notes}".strip(),
        event_type=event_type,
        link_url=f"/simops/{simops.id}/",
        related_module=WorkflowModule.SIMOPS,
        related_record_id=str(simops.id),
    )
    return simops
