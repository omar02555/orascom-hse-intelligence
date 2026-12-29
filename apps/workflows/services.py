"""Shared workflow services: access checks, validation, RACI assignment, sharing, closure, distribution."""

from __future__ import annotations

import os
from typing import Iterable

from django.db import transaction
from django.utils import timezone

from apps.audit.services import log_audit_event
from apps.notifications.models import NotificationEventType
from apps.notifications.services import notify_user, notify_users

from .models import (
    ActionPlanDistribution,
    CorrectiveActionItem,
    CorrectiveActionParticipant,
    ObservationShare,
    ObservationShareParticipant,
    RaciRole,
    WorkflowAttachment,
    WorkflowComment,
    WorkflowModule,
    WorkflowTimelineEvent,
)

ALLOWED_ATTACHMENT_EXTENSIONS = {
    ".pdf",
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".doc",
    ".docx",
    ".xls",
    ".xlsx",
    ".csv",
    ".txt",
}
MAX_ATTACHMENT_BYTES = 15 * 1024 * 1024  # 15 MB


def validate_uploaded_attachment(uploaded_file) -> None:
    if uploaded_file is None:
        raise ValueError("No file provided.")
    if uploaded_file.size > MAX_ATTACHMENT_BYTES:
        raise ValueError("File exceeds maximum allowed size of 15 MB.")
    _, ext = os.path.splitext(uploaded_file.name or "")
    if ext.lower() not in ALLOWED_ATTACHMENT_EXTENSIONS:
        raise ValueError(
            f"Unsupported file extension '{ext}'. Allowed: {', '.join(sorted(ALLOWED_ATTACHMENT_EXTENSIONS))}."
        )


def record_timeline_event(
    *,
    module: str,
    record_id: str,
    event_type: str,
    summary: str,
    actor=None,
    metadata: dict | None = None,
) -> WorkflowTimelineEvent:
    return WorkflowTimelineEvent.objects.create(
        module=module,
        record_id=str(record_id),
        actor=actor,
        event_type=event_type,
        summary=summary[:300],
        metadata=metadata or {},
    )


def save_workflow_attachment(
    *,
    module: str,
    record_id: str,
    uploaded_file,
    uploaded_by,
    caption: str = "",
    request=None,
) -> WorkflowAttachment:
    validate_uploaded_attachment(uploaded_file)
    att = WorkflowAttachment.objects.create(
        module=module,
        record_id=str(record_id),
        file=uploaded_file,
        original_filename=(uploaded_file.name or "attachment")[:255],
        content_type=getattr(uploaded_file, "content_type", "") or "application/octet-stream",
        file_size=uploaded_file.size or 0,
        caption=(caption or "")[:240],
        uploaded_by=uploaded_by,
    )
    record_timeline_event(
        module=module,
        record_id=str(record_id),
        event_type="ATTACHMENT_UPLOADED",
        summary=f"Uploaded private attachment: {att.original_filename}",
        actor=uploaded_by,
        metadata={"attachment_id": str(att.id), "sha256": att.sha256},
    )
    log_audit_event(
        action="WORKFLOW_ATTACHMENT_UPLOADED",
        actor=uploaded_by,
        target_type="workflow_attachment",
        target_id=str(att.id),
        request=request,
        metadata={"module": module, "record_id": str(record_id), "filename": att.original_filename},
    )
    return att


def user_has_assigned_simops_action(user, simops_record_id) -> bool:
    """Return True if `user` is assigned as a participant on any action linked to `simops_record_id`."""
    from django.db.models import Q

    if not user or not getattr(user, "is_authenticated", False) or not getattr(user, "is_account_usable", False):
        return False
    rec_id = str(simops_record_id)
    return CorrectiveActionItem.objects.filter(
        Q(simops_record_id=rec_id) | Q(source_module=WorkflowModule.SIMOPS, source_record_id=rec_id),
        participants__user=user,
    ).exists()


def user_assigned_env_findings_qs(user, audit_id):
    """Return ONLY EnvironmentalFinding rows whose linked central RACI action includes `user`."""
    from apps.environmental_audit.models import EnvironmentalFinding

    if not user or not getattr(user, "is_authenticated", False) or not getattr(user, "is_account_usable", False):
        return EnvironmentalFinding.objects.none()
    return EnvironmentalFinding.objects.filter(
        audit_id=audit_id,
        linked_action__participants__user=user,
    ).distinct()


def user_can_access_record(user, module: str, record_id: str) -> bool:
    """Enforce least-privilege record-level access across shared workflows."""
    if not user or not getattr(user, "is_authenticated", False) or not getattr(user, "is_account_usable", False):
        return False
    if user.is_hse_leadership:
        return True

    rec_id = str(record_id)
    if module == WorkflowModule.ACTION_ITEM:
        return CorrectiveActionItem.objects.filter(
            pk=rec_id, participants__user=user
        ).exists() or CorrectiveActionItem.objects.filter(
            pk=rec_id, created_by=user
        ).exists()

    if module == WorkflowModule.OBSERVATION:
        from apps.observations.models import Activity

        if user.is_hse_engineer and Activity.objects.filter(pk=rec_id, engineer=user).exists():
            return True
        return (
            ObservationShareParticipant.objects.filter(
                share__activity_id=rec_id, user=user
            ).exists()
            or CorrectiveActionItem.objects.filter(
                activity_id=rec_id, participants__user=user
            ).exists()
        )

    if user.is_hse_staff:
        return True

    # SITE_ENGINEER least-privilege rules:
    # - SIMOPS: allowed only when assigned a linked CorrectiveActionItem on that record.
    if module == WorkflowModule.SIMOPS:
        return user_has_assigned_simops_action(user, rec_id)
    # - ENV_AUDIT: never grant access to whole-audit attachments (may cover unrelated findings).
    #   Assigned finding photos are served via finding-scoped proxy check; action files via ACTION_ITEM.
    if module == WorkflowModule.ENV_AUDIT:
        return False

    return CorrectiveActionItem.objects.filter(
        source_module=module, source_record_id=rec_id, participants__user=user
    ).exists()


@transaction.atomic
def create_corrective_action(
    *,
    title: str,
    description: str = "",
    source_module: str = WorkflowModule.OBSERVATION,
    source_record_id: str = "",
    activity=None,
    selected_action=None,
    simops_record=None,
    simops_activity=None,
    priority: str = CorrectiveActionItem.Priority.MEDIUM,
    due_date=None,
    created_by,
    participants: Iterable[tuple] = (),
    request=None,
) -> CorrectiveActionItem:
    import uuid as _uuid

    resolved_simops = simops_record
    if resolved_simops is None and source_module == WorkflowModule.SIMOPS and source_record_id:
        try:
            from apps.simops.models import SimopsRecord

            resolved_simops = SimopsRecord.objects.filter(
                pk=_uuid.UUID(str(source_record_id).strip())
            ).first()
        except (ValueError, TypeError):
            resolved_simops = None
    if resolved_simops is not None:
        source_module = WorkflowModule.SIMOPS
        source_record_id = str(resolved_simops.id)

    item = CorrectiveActionItem.objects.create(
        title=title.strip()[:220],
        description=(description or "").strip(),
        source_module=source_module,
        source_record_id=str(source_record_id or (activity.id if activity else "")),
        activity=activity,
        selected_action=selected_action,
        simops_record=resolved_simops,
        simops_activity=simops_activity,
        priority=priority,
        due_date=due_date,
        created_by=created_by,
    )
    assigned_users = []
    for user, raci_role in participants:
        if not user:
            continue
        role_val = raci_role if raci_role in dict(RaciRole.choices) else RaciRole.RESPONSIBLE
        CorrectiveActionParticipant.objects.get_or_create(
            action=item,
            user=user,
            raci_role=role_val,
            defaults={"assigned_by": created_by},
        )
        assigned_users.append((user, role_val))

    record_timeline_event(
        module=WorkflowModule.ACTION_ITEM,
        record_id=str(item.id),
        event_type="ACTION_CREATED",
        summary=f"Created corrective action {item.reference_number}: {item.title}",
        actor=created_by,
    )
    if item.source_record_id:
        record_timeline_event(
            module=item.source_module,
            record_id=item.source_record_id,
            event_type="ACTION_LINKED",
            summary=f"Linked corrective action {item.reference_number}: {item.title}",
            actor=created_by,
            metadata={"action_id": str(item.id)},
        )
    log_audit_event(
        action="CORRECTIVE_ACTION_CREATED",
        actor=created_by,
        target_type="corrective_action_item",
        target_id=str(item.id),
        request=request,
        metadata={
            "reference": item.reference_number,
            "source_module": item.source_module,
            "source_record_id": item.source_record_id,
            "priority": item.priority,
        },
    )

    action_url = f"/workflows/actions/{item.id}/"
    assign_event = (
        NotificationEventType.SIMOPS_ACTION_CREATED
        if item.source_module == WorkflowModule.SIMOPS
        else NotificationEventType.ACTION_ASSIGNED
    )
    for user, role_val in assigned_users:
        notify_user(
            recipient=user,
            sender=created_by,
            title=f"Action Assigned ({item.reference_number})",
            message=(
                f"You have been assigned as {role_val} on corrective action: {item.title}."
                + (f"\nDue date: {item.due_date}" if item.due_date else "")
            ),
            event_type=assign_event,
            link_url=action_url,
            related_module=item.source_module if item.source_module == WorkflowModule.SIMOPS else WorkflowModule.ACTION_ITEM,
            related_record_id=str(item.simops_record_id or item.id),
            action_reference=item.reference_number,
            dedupe_key=f"ca_assign:{item.id}:{role_val}",
        )
    return item


@transaction.atomic
def share_observation_with_participants(
    *,
    activity,
    shared_by,
    participants: Iterable[tuple],
    message: str = "",
    due_date=None,
    request=None,
) -> ObservationShare:
    share = ObservationShare.objects.create(
        activity=activity,
        shared_by=shared_by,
        message=(message or "").strip(),
        due_date=due_date,
    )
    notified = []
    for user, raci_role in participants:
        if not user:
            continue
        role_val = raci_role if raci_role in dict(RaciRole.choices) else RaciRole.INFORMED
        ObservationShareParticipant.objects.get_or_create(
            share=share,
            user=user,
            defaults={"raci_role": role_val},
        )
        notified.append((user, role_val))

    record_timeline_event(
        module=WorkflowModule.OBSERVATION,
        record_id=str(activity.id),
        event_type="OBSERVATION_SHARED",
        summary=f"Observation shared with {len(notified)} recipient(s) by {shared_by.full_name}.",
        actor=shared_by,
        metadata={"share_id": str(share.id)},
    )
    log_audit_event(
        action="OBSERVATION_SHARED",
        actor=shared_by,
        target_type="activity",
        target_id=str(activity.id),
        request=request,
        metadata={"share_id": str(share.id), "recipient_count": len(notified)},
    )
    for user, role_val in notified:
        notify_user(
            recipient=user,
            sender=shared_by,
            title=f"Observation Shared: {activity.title[:80]}",
            message=(
                f"{shared_by.full_name} shared an HSE observation with you ({role_val}).\n"
                f"{message}".strip()
            ),
            event_type=NotificationEventType.OBSERVATION_SHARED,
            link_url=f"/observations/{activity.id}/",
            related_module=WorkflowModule.OBSERVATION,
            related_record_id=str(activity.id),
            dedupe_key=f"obs_share:{share.id}:{user.pk}",
        )
    return share


@transaction.atomic
def update_action_progress(
    *,
    action: CorrectiveActionItem,
    actor,
    new_status: str,
    notes: str = "",
    request=None,
) -> CorrectiveActionItem:
    allowed_assignee_statuses = {
        CorrectiveActionItem.Status.IN_PROGRESS,
        CorrectiveActionItem.Status.AWAITING_VERIFICATION,
    }
    if actor.is_site_engineer and new_status not in allowed_assignee_statuses:
        raise PermissionError(
            "Site Engineers can only move actions to In Progress or Awaiting Verification. "
            "Self-closure is strictly prohibited."
        )
    if new_status == CorrectiveActionItem.Status.VERIFIED_CLOSED:
        return verify_and_close_action(
            action=action, reviewer=actor, verification_notes=notes, request=request
        )
    if new_status not in dict(CorrectiveActionItem.Status.choices):
        raise ValueError("Invalid corrective action status.")

    old_status = action.status
    action.status = new_status
    if notes:
        action.completion_notes = (
            f"{action.completion_notes}\n[{actor.full_name}] {notes}".strip()
        )
    action.save(update_fields=["status", "completion_notes", "updated_at"])
    record_timeline_event(
        module=WorkflowModule.ACTION_ITEM,
        record_id=str(action.id),
        event_type="ACTION_STATUS_UPDATED",
        summary=f"Status changed {old_status} → {new_status} by {actor.full_name}.",
        actor=actor,
        metadata={"old_status": old_status, "new_status": new_status},
    )
    if action.simops_record_id:
        record_timeline_event(
            module=WorkflowModule.SIMOPS,
            record_id=str(action.simops_record_id),
            event_type="SIMOPS_ACTION_STATUS_UPDATED",
            summary=f"{action.reference_number}: {old_status} → {new_status} by {actor.full_name}.",
            actor=actor,
            metadata={"action_id": str(action.id), "old_status": old_status, "new_status": new_status},
        )
    log_audit_event(
        action="CORRECTIVE_ACTION_STATUS_UPDATED",
        actor=actor,
        target_type="corrective_action_item",
        target_id=str(action.id),
        request=request,
        metadata={"reference": action.reference_number, "old_status": old_status, "new_status": new_status},
    )
    recipients = [p.user for p in action.participants.select_related("user")] + [action.created_by]
    notify_users(
        recipients=[u for u in recipients if u.pk != actor.pk],
        sender=actor,
        title=f"Action {action.reference_number} → {action.get_status_display()}",
        message=f"{actor.full_name} updated {action.title} to {action.get_status_display()}.\n{notes}".strip(),
        event_type=NotificationEventType.ACTION_STATUS_UPDATED,
        link_url=f"/workflows/actions/{action.id}/",
        related_module=WorkflowModule.ACTION_ITEM,
        related_record_id=str(action.id),
        action_reference=action.reference_number,
    )
    return action


@transaction.atomic
def verify_and_close_action(
    *,
    action: CorrectiveActionItem,
    reviewer,
    verification_notes: str = "",
    request=None,
) -> CorrectiveActionItem:
    """Only HSE Managers (or non-responsible HSE Engineers) may verify and close an action.

    SITE_ENGINEER users and anyone acting as RESPONSIBLE on the action cannot self-close it.
    """
    if not reviewer.is_hse_staff:
        raise PermissionError("Only HSE staff may verify and close corrective actions.")
    is_responsible = action.participants.filter(
        user=reviewer, raci_role=RaciRole.RESPONSIBLE
    ).exists()
    if is_responsible and not reviewer.is_hse_manager:
        raise PermissionError("Self-closure of a corrective action you are responsible for is forbidden.")

    action.status = CorrectiveActionItem.Status.VERIFIED_CLOSED
    action.verified_by = reviewer
    action.verified_at = timezone.now()
    if verification_notes:
        action.verification_notes = verification_notes.strip()
    action.save(
        update_fields=["status", "verified_by", "verified_at", "verification_notes", "updated_at"]
    )
    record_timeline_event(
        module=WorkflowModule.ACTION_ITEM,
        record_id=str(action.id),
        event_type="ACTION_VERIFIED_CLOSED",
        summary=f"Verified and closed by {reviewer.full_name}.",
        actor=reviewer,
    )
    if action.simops_record_id:
        record_timeline_event(
            module=WorkflowModule.SIMOPS,
            record_id=str(action.simops_record_id),
            event_type="SIMOPS_ACTION_VERIFIED_CLOSED",
            summary=f"{action.reference_number} verified and closed by {reviewer.full_name}.",
            actor=reviewer,
            metadata={"action_id": str(action.id)},
        )
    # Synchronize linked Environmental NCR findings without auto-closing the parent NCR.
    from apps.environmental_audit.models import EnvironmentalFinding

    for env_finding in action.env_findings.select_related("audit"):
        if env_finding.status != EnvironmentalFinding.Status.VERIFIED_CLOSED:
            env_finding.status = EnvironmentalFinding.Status.VERIFIED_CLOSED
            env_finding.save(update_fields=["status"])
        record_timeline_event(
            module=WorkflowModule.ENV_AUDIT,
            record_id=str(env_finding.audit_id),
            event_type="NCR_FINDING_ACTION_VERIFIED",
            summary=(
                f"Linked action {action.reference_number} for finding {env_finding.reference_number} "
                f"verified and closed by {reviewer.full_name}."
            ),
            actor=reviewer,
            metadata={"action_id": str(action.id), "finding_id": str(env_finding.id)},
        )
    log_audit_event(
        action="CORRECTIVE_ACTION_VERIFIED_CLOSED",
        actor=reviewer,
        target_type="corrective_action_item",
        target_id=str(action.id),
        request=request,
        metadata={"reference": action.reference_number},
    )
    recipients = [p.user for p in action.participants.select_related("user")] + [action.created_by]
    notify_users(
        recipients=[u for u in recipients if u.pk != reviewer.pk],
        sender=reviewer,
        title=f"Action Verified Closed: {action.reference_number}",
        message=f"{reviewer.full_name} verified and closed {action.title}.",
        event_type=NotificationEventType.ACTION_VERIFIED_CLOSED,
        link_url=f"/workflows/actions/{action.id}/",
        related_module=WorkflowModule.ACTION_ITEM,
        related_record_id=str(action.id),
        action_reference=action.reference_number,
    )
    return action


@transaction.atomic
def distribute_action_plan(
    *,
    title: str,
    message: str,
    distributed_by,
    actions: Iterable[CorrectiveActionItem],
    recipients: Iterable,
    request=None,
) -> ActionPlanDistribution:
    dist = ActionPlanDistribution.objects.create(
        title=title.strip()[:220],
        message=(message or "").strip(),
        distributed_by=distributed_by,
    )
    action_list = list(actions)
    recipient_list = list(recipients)
    dist.actions.set(action_list)
    dist.recipients.set(recipient_list)

    refs = ", ".join(a.reference_number for a in action_list[:10])
    log_audit_event(
        action="ACTION_PLAN_DISTRIBUTED",
        actor=distributed_by,
        target_type="action_plan_distribution",
        target_id=str(dist.id),
        request=request,
        metadata={"title": dist.title, "action_count": len(action_list), "recipient_count": len(recipient_list)},
    )
    notify_users(
        recipients=recipient_list,
        sender=distributed_by,
        title=f"HSE Action Plan: {dist.title}",
        message=(
            f"{distributed_by.full_name} distributed an action plan covering {len(action_list)} action(s): {refs}.\n"
            f"{dist.message}".strip()
        ),
        event_type=NotificationEventType.ACTION_PLAN_DISTRIBUTED,
        link_url="/workflows/actions/",
        related_module=WorkflowModule.ACTION_ITEM,
        related_record_id=str(dist.id),
        dedupe_key_prefix=f"plan:{dist.id}",
    )
    return dist


def add_workflow_comment(
    *,
    module: str,
    record_id: str,
    author,
    body: str,
    notify_recipients: Iterable = (),
    link_url: str = "",
    request=None,
) -> WorkflowComment:
    clean_body = (body or "").strip()
    if len(clean_body) < 2:
        raise ValueError("Comment cannot be empty.")
    comment = WorkflowComment.objects.create(
        module=module,
        record_id=str(record_id),
        author=author,
        body=clean_body,
    )
    record_timeline_event(
        module=module,
        record_id=str(record_id),
        event_type="COMMENT_ADDED",
        summary=f"Comment posted by {author.full_name}.",
        actor=author,
    )
    log_audit_event(
        action="WORKFLOW_COMMENT_ADDED",
        actor=author,
        target_type="workflow_comment",
        target_id=str(comment.id),
        request=request,
        metadata={"module": module, "record_id": str(record_id)},
    )
    if notify_recipients:
        notify_users(
            recipients=[u for u in notify_recipients if u and u.pk != author.pk],
            sender=author,
            title=f"New Comment on {module}",
            message=f"{author.full_name}: {clean_body[:240]}",
            event_type=NotificationEventType.COMMENT_ADDED,
            link_url=link_url,
            related_module=module,
            related_record_id=str(record_id),
            dedupe_key_prefix=f"comment:{comment.id}",
        )
    return comment


@transaction.atomic
def reassign_action_participant(
    *,
    action: CorrectiveActionItem,
    actor,
    target_user,
    raci_role: str = RaciRole.RESPONSIBLE,
    replace_existing_for_role: bool = False,
    request=None,
) -> CorrectiveActionParticipant:
    role_val = raci_role if raci_role in dict(RaciRole.choices) else RaciRole.RESPONSIBLE
    if replace_existing_for_role:
        action.participants.filter(raci_role=role_val).exclude(user=target_user).delete()
    part, created = CorrectiveActionParticipant.objects.get_or_create(
        action=action,
        user=target_user,
        raci_role=role_val,
        defaults={"assigned_by": actor},
    )
    record_timeline_event(
        module=WorkflowModule.ACTION_ITEM,
        record_id=str(action.id),
        event_type="ACTION_PARTICIPANT_ASSIGNED",
        summary=f"{target_user.full_name} assigned as {role_val} by {actor.full_name}.",
        actor=actor,
    )
    if action.simops_record_id:
        record_timeline_event(
            module=WorkflowModule.SIMOPS,
            record_id=str(action.simops_record_id),
            event_type="ACTION_PARTICIPANT_ASSIGNED",
            summary=f"{action.reference_number}: {target_user.full_name} assigned as {role_val}.",
            actor=actor,
        )
    log_audit_event(
        action="CORRECTIVE_ACTION_PARTICIPANT_ASSIGNED",
        actor=actor,
        target_type="corrective_action_item",
        target_id=str(action.id),
        request=request,
        metadata={"reference": action.reference_number, "user": target_user.email, "raci_role": role_val},
    )
    ev = (
        NotificationEventType.SIMOPS_ACTION_REASSIGNED
        if action.source_module == WorkflowModule.SIMOPS
        else NotificationEventType.ACTION_ASSIGNED
    )
    notify_user(
        recipient=target_user,
        sender=actor,
        title=f"Action Assigned ({action.reference_number})",
        message=f"{actor.full_name} assigned you as {role_val} on {action.title}.",
        event_type=ev,
        link_url=f"/workflows/actions/{action.id}/",
        related_module=action.source_module if action.simops_record_id else WorkflowModule.ACTION_ITEM,
        related_record_id=str(action.simops_record_id or action.id),
        action_reference=action.reference_number,
        dedupe_key=f"ca_reassign:{action.id}:{target_user.pk}:{role_val}:{timezone.now().strftime('%Y%m%d%H')}",
    )
    return part


def check_due_and_overdue_actions() -> dict:
    """Emit idempotent due-soon (<=2 days) and overdue notifications for open actions."""
    today = timezone.localdate()
    soon_cutoff = today + timezone.timedelta(days=2)
    open_qs = CorrectiveActionItem.objects.exclude(
        status__in=[
            CorrectiveActionItem.Status.VERIFIED_CLOSED,
            CorrectiveActionItem.Status.CANCELLED,
        ]
    ).filter(due_date__isnull=False)

    overdue_sent = 0
    due_soon_sent = 0
    for item in open_qs.prefetch_related("participants__user"):
        recipients = [p.user for p in item.participants.all()] or [item.created_by]
        if item.due_date < today:
            notify_users(
                recipients=recipients,
                title=f"Overdue Action: {item.reference_number}",
                message=f"Corrective action '{item.title}' passed its target date ({item.due_date}).",
                event_type=NotificationEventType.ACTION_OVERDUE,
                link_url=f"/workflows/actions/{item.id}/",
                related_module=item.source_module if item.simops_record_id else WorkflowModule.ACTION_ITEM,
                related_record_id=str(item.simops_record_id or item.id),
                action_reference=item.reference_number,
                dedupe_key_prefix=f"ca_overdue:{item.id}:{today}",
            )
            overdue_sent += 1
        elif item.due_date <= soon_cutoff:
            notify_users(
                recipients=recipients,
                title=f"Action Due Soon: {item.reference_number}",
                message=f"Corrective action '{item.title}' is due on {item.due_date}.",
                event_type=NotificationEventType.ACTION_DUE_REMINDER,
                link_url=f"/workflows/actions/{item.id}/",
                related_module=item.source_module if item.simops_record_id else WorkflowModule.ACTION_ITEM,
                related_record_id=str(item.simops_record_id or item.id),
                action_reference=item.reference_number,
                dedupe_key_prefix=f"ca_duesoon:{item.id}:{today}",
            )
            due_soon_sent += 1
    return {"overdue": overdue_sent, "due_soon": due_soon_sent}
