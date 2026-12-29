"""Views for shared corrective actions, RACI assignments, observation sharing, attachments, and action plan distribution."""

from __future__ import annotations

import mimetypes

from django.contrib import messages
from django.db.models import Q
from django.http import FileResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.accounts.models import CustomUser
from apps.accounts.permissions import authenticated_usable_required, hse_staff_required
from apps.observations.models import Activity

from .models import (
    ActionPlanDistribution,
    CorrectiveActionItem,
    CorrectiveActionParticipant,
    ObservationShareParticipant,
    RaciRole,
    WorkflowAttachment,
    WorkflowComment,
    WorkflowModule,
    WorkflowTimelineEvent,
)
from .services import (
    add_workflow_comment,
    create_corrective_action,
    distribute_action_plan,
    reassign_action_participant,
    save_workflow_attachment,
    share_observation_with_participants,
    update_action_progress,
    user_can_access_record,
    verify_and_close_action,
)


@authenticated_usable_required
def action_list_view(request):
    user = request.user
    status_filter = request.GET.get("status", "").strip().upper()
    module_filter = request.GET.get("module", "").strip().upper()
    query = request.GET.get("q", "").strip()

    if user.is_hse_leadership:
        qs = CorrectiveActionItem.objects.all()
    elif user.is_hse_staff:
        qs = CorrectiveActionItem.objects.filter(
            Q(participants__user=user) | Q(created_by=user)
        ).distinct()
    else:
        qs = CorrectiveActionItem.objects.filter(participants__user=user).distinct()

    if status_filter in dict(CorrectiveActionItem.Status.choices):
        qs = qs.filter(status=status_filter)
    if module_filter in dict(WorkflowModule.choices):
        qs = qs.filter(source_module=module_filter)
    if query:
        qs = qs.filter(
            Q(reference_number__icontains=query) | Q(title__icontains=query)
        )

    assignable_users = (
        CustomUser.objects.filter(account_status=CustomUser.AccountStatus.ACTIVE, is_active=True)
        .order_by("role", "full_name")
        if user.is_hse_staff
        else CustomUser.objects.none()
    )
    distributions = (
        ActionPlanDistribution.objects.prefetch_related("actions", "recipients")[:10]
        if user.is_hse_manager
        else ActionPlanDistribution.objects.filter(recipients=user)[:10]
    )
    return render(
        request,
        "workflows/action_list.html",
        {
            "actions": qs.prefetch_related("participants__user")[:150],
            "assignable_users": assignable_users,
            "distributions": distributions,
            "status_filter": status_filter,
            "module_filter": module_filter,
            "query": query,
            "statuses": CorrectiveActionItem.Status.choices,
            "priorities": CorrectiveActionItem.Priority.choices,
            "modules": WorkflowModule.choices,
            "raci_roles": RaciRole.choices,
        },
    )


@hse_staff_required
@require_POST
def action_create_view(request):
    title = (request.POST.get("title") or "").strip()
    if len(title) < 3:
        messages.error(request, "Action title must be at least 3 characters.")
        return redirect("workflows:action_list")

    source_module = (request.POST.get("source_module") or WorkflowModule.OBSERVATION).strip().upper()
    if source_module not in dict(WorkflowModule.choices):
        source_module = WorkflowModule.OBSERVATION
    source_record_id = (request.POST.get("source_record_id") or "").strip()
    priority = (request.POST.get("priority") or CorrectiveActionItem.Priority.MEDIUM).strip().upper()
    if priority not in dict(CorrectiveActionItem.Priority.choices):
        priority = CorrectiveActionItem.Priority.MEDIUM
    due_date = request.POST.get("due_date") or None

    activity = None
    if source_module == WorkflowModule.OBSERVATION and source_record_id:
        activity = Activity.objects.filter(pk=source_record_id).first()

    participants = []
    for role_key in ("RESPONSIBLE", "ACCOUNTABLE", "CONSULTED", "INFORMED"):
        uids = request.POST.getlist(f"raci_{role_key.lower()}")
        for u in CustomUser.objects.filter(pk__in=uids):
            participants.append((u, role_key))

    item = create_corrective_action(
        title=title,
        description=request.POST.get("description", ""),
        source_module=source_module,
        source_record_id=source_record_id,
        activity=activity,
        priority=priority,
        due_date=due_date,
        created_by=request.user,
        participants=participants,
        request=request,
    )
    messages.success(request, f"Corrective action {item.reference_number} created.")
    next_url = request.POST.get("next") or ""
    if next_url.startswith("/"):
        return redirect(next_url)
    return redirect("workflows:action_detail", pk=item.id)


@authenticated_usable_required
def action_detail_view(request, pk):
    action = get_object_or_404(
        CorrectiveActionItem.objects.select_related("created_by", "verified_by", "activity"),
        pk=pk,
    )
    if not user_can_access_record(request.user, WorkflowModule.ACTION_ITEM, str(action.id)):
        return HttpResponseForbidden("Access denied: you are not assigned to this corrective action.")

    participants = action.participants.select_related("user").order_by("raci_role", "user__full_name")
    comments = WorkflowComment.objects.filter(
        module=WorkflowModule.ACTION_ITEM, record_id=str(action.id)
    ).select_related("author")
    attachments = WorkflowAttachment.objects.filter(
        module=WorkflowModule.ACTION_ITEM, record_id=str(action.id)
    ).select_related("uploaded_by")
    timeline = WorkflowTimelineEvent.objects.filter(
        module=WorkflowModule.ACTION_ITEM, record_id=str(action.id)
    ).select_related("actor")[:40]
    assignable_users = (
        CustomUser.objects.filter(account_status=CustomUser.AccountStatus.ACTIVE, is_active=True)
        .order_by("role", "full_name")
        if request.user.is_hse_staff
        else CustomUser.objects.none()
    )
    if request.user.is_site_engineer:
        allowed_statuses = [
            (CorrectiveActionItem.Status.IN_PROGRESS, "In Progress"),
            (CorrectiveActionItem.Status.AWAITING_VERIFICATION, "Awaiting HSE Verification"),
        ]
    else:
        allowed_statuses = CorrectiveActionItem.Status.choices

    from django.conf import settings
    from apps.notifications.services import get_contextual_email_history

    contextual_email_logs = (
        get_contextual_email_history(
            module=WorkflowModule.ACTION_ITEM,
            record_id=str(action.id),
            action_refs=[action.reference_number],
        )
        if request.user.is_hse_manager
        else []
    )
    linked_env_findings = list(
        action.env_findings.select_related("audit").prefetch_related("photos")
    )
    return render(
        request,
        "workflows/action_detail.html",
        {
            "action": action,
            "participants": participants,
            "comments": comments,
            "attachments": attachments,
            "timeline": timeline,
            "assignable_users": assignable_users,
            "allowed_statuses": allowed_statuses,
            "raci_roles": RaciRole.choices,
            "contextual_email_logs": contextual_email_logs,
            "webhook_configured": bool((settings.EMAIL_WEBHOOK_SECRET or "").strip()),
            "linked_env_findings": linked_env_findings,
        },
    )


@authenticated_usable_required
@require_POST
def action_status_update_view(request, pk):
    action = get_object_or_404(CorrectiveActionItem, pk=pk)
    if not user_can_access_record(request.user, WorkflowModule.ACTION_ITEM, str(action.id)):
        return HttpResponseForbidden("Access denied.")
    new_status = (request.POST.get("status") or "").strip().upper()
    notes = request.POST.get("notes", "")
    try:
        update_action_progress(
            action=action, actor=request.user, new_status=new_status, notes=notes, request=request
        )
        messages.success(request, f"Action updated to {action.get_status_display()}.")
    except PermissionError as exc:
        return HttpResponseForbidden(str(exc))
    except ValueError as exc:
        messages.error(request, str(exc))
    next_url = request.POST.get("next") or ""
    if next_url.startswith("/"):
        return redirect(next_url)
    return redirect("workflows:action_detail", pk=action.id)


@authenticated_usable_required
@require_POST
def action_verify_close_view(request, pk):
    action = get_object_or_404(CorrectiveActionItem, pk=pk)
    try:
        verify_and_close_action(
            action=action,
            reviewer=request.user,
            verification_notes=request.POST.get("verification_notes", ""),
            request=request,
        )
        messages.success(request, f"Action {action.reference_number} verified and closed.")
    except PermissionError as exc:
        return HttpResponseForbidden(str(exc))
    next_url = request.POST.get("next") or ""
    if next_url.startswith("/"):
        return redirect(next_url)
    return redirect("workflows:action_detail", pk=action.id)


@authenticated_usable_required
@require_POST
def action_comment_view(request, pk):
    action = get_object_or_404(CorrectiveActionItem, pk=pk)
    if not user_can_access_record(request.user, WorkflowModule.ACTION_ITEM, str(action.id)):
        return HttpResponseForbidden("Access denied.")
    recipients = [p.user for p in action.participants.select_related("user")] + [action.created_by]
    try:
        add_workflow_comment(
            module=WorkflowModule.ACTION_ITEM,
            record_id=str(action.id),
            author=request.user,
            body=request.POST.get("body", ""),
            notify_recipients=recipients,
            link_url=f"/workflows/actions/{action.id}/",
            request=request,
        )
        messages.success(request, "Comment added.")
    except ValueError as exc:
        messages.error(request, str(exc))
    return redirect("workflows:action_detail", pk=action.id)


@authenticated_usable_required
@require_POST
def action_attachment_upload_view(request, pk):
    action = get_object_or_404(CorrectiveActionItem, pk=pk)
    if not user_can_access_record(request.user, WorkflowModule.ACTION_ITEM, str(action.id)):
        return HttpResponseForbidden("Access denied.")
    try:
        save_workflow_attachment(
            module=WorkflowModule.ACTION_ITEM,
            record_id=str(action.id),
            uploaded_file=request.FILES.get("file"),
            uploaded_by=request.user,
            caption=request.POST.get("caption", ""),
            request=request,
        )
        messages.success(request, "Private evidence attachment uploaded.")
    except ValueError as exc:
        messages.error(request, str(exc))
    return redirect("workflows:action_detail", pk=action.id)


@hse_staff_required
@require_POST
def action_add_participant_view(request, pk):
    action = get_object_or_404(CorrectiveActionItem, pk=pk)
    target = get_object_or_404(CustomUser, pk=request.POST.get("user_id"))
    raci_role = (request.POST.get("raci_role") or RaciRole.RESPONSIBLE).strip().upper()
    if raci_role not in dict(RaciRole.choices):
        raci_role = RaciRole.RESPONSIBLE
    reassign_action_participant(
        action=action,
        actor=request.user,
        target_user=target,
        raci_role=raci_role,
        replace_existing_for_role=request.POST.get("replace_role") == "on",
        request=request,
    )
    messages.success(request, f"Assigned {target.full_name} as {raci_role}.")
    return redirect("workflows:action_detail", pk=action.id)


@authenticated_usable_required
def shared_observations_view(request):
    if request.user.is_hse_leadership:
        entries = ObservationShareParticipant.objects.select_related(
            "share", "share__activity", "share__shared_by", "user"
        ).order_by("-share__created_at")[:100]
    else:
        entries = ObservationShareParticipant.objects.filter(
            Q(user=request.user) | Q(share__shared_by=request.user)
        ).select_related(
            "share", "share__activity", "share__shared_by", "user"
        ).order_by("-share__created_at")[:100]
    return render(
        request,
        "workflows/shared_observations.html",
        {"entries": entries},
    )


@hse_staff_required
@require_POST
def share_observation_view(request, activity_id):
    activity = get_object_or_404(Activity.objects.for_user(request.user), pk=activity_id)
    recipient_ids = request.POST.getlist("recipient_ids")
    raci_role = (request.POST.get("raci_role") or RaciRole.INFORMED).strip().upper()
    users = list(
        CustomUser.objects.filter(
            pk__in=recipient_ids,
            account_status=CustomUser.AccountStatus.ACTIVE,
            is_active=True,
        )
    )
    if not users:
        messages.error(request, "Select at least one recipient to share the observation.")
        return redirect("observations:detail", pk=activity.id)
    share_observation_with_participants(
        activity=activity,
        shared_by=request.user,
        participants=[(u, raci_role) for u in users],
        message=request.POST.get("message", ""),
        due_date=request.POST.get("due_date") or None,
        request=request,
    )
    messages.success(request, f"Observation shared with {len(users)} recipient(s).")
    return redirect("observations:detail", pk=activity.id)


@authenticated_usable_required
@require_POST
def observation_comment_view(request, activity_id):
    if not user_can_access_record(request.user, WorkflowModule.OBSERVATION, str(activity_id)):
        return HttpResponseForbidden("Access denied.")
    activity = get_object_or_404(Activity, pk=activity_id)
    shared_users = list(
        CustomUser.objects.filter(
            shared_observation_entries__share__activity=activity
        ).distinct()
    )
    recipients = [activity.engineer] + shared_users
    try:
        add_workflow_comment(
            module=WorkflowModule.OBSERVATION,
            record_id=str(activity.id),
            author=request.user,
            body=request.POST.get("body", ""),
            notify_recipients=recipients,
            link_url=f"/observations/{activity.id}/",
            request=request,
        )
        messages.success(request, "Comment posted.")
    except ValueError as exc:
        messages.error(request, str(exc))
    return redirect("observations:detail", pk=activity.id)


@authenticated_usable_required
@require_POST
def observation_attachment_view(request, activity_id):
    if not user_can_access_record(request.user, WorkflowModule.OBSERVATION, str(activity_id)):
        return HttpResponseForbidden("Access denied.")
    try:
        save_workflow_attachment(
            module=WorkflowModule.OBSERVATION,
            record_id=str(activity_id),
            uploaded_file=request.FILES.get("file"),
            uploaded_by=request.user,
            caption=request.POST.get("caption", ""),
            request=request,
        )
        messages.success(request, "Attachment uploaded.")
    except ValueError as exc:
        messages.error(request, str(exc))
    return redirect("observations:detail", pk=activity_id)


@hse_staff_required
@require_POST
def distribute_action_plan_view(request):
    title = (request.POST.get("title") or "").strip()
    action_ids = request.POST.getlist("action_ids")
    recipient_ids = request.POST.getlist("recipient_ids")
    actions = list(CorrectiveActionItem.objects.filter(pk__in=action_ids))
    recipients = list(
        CustomUser.objects.filter(
            pk__in=recipient_ids,
            account_status=CustomUser.AccountStatus.ACTIVE,
            is_active=True,
        )
    )
    if not title or not actions or not recipients:
        messages.error(request, "Provide a title, at least one action, and at least one recipient.")
        return redirect("workflows:action_list")
    dist = distribute_action_plan(
        title=title,
        message=request.POST.get("message", ""),
        distributed_by=request.user,
        actions=actions,
        recipients=recipients,
        request=request,
    )
    messages.success(
        request,
        f"Action plan '{dist.title}' distributed to {len(recipients)} recipient(s).",
    )
    return redirect("workflows:action_list")


@authenticated_usable_required
def download_attachment_proxy_view(request, attachment_id):
    att = get_object_or_404(WorkflowAttachment, pk=attachment_id)
    if not user_can_access_record(request.user, att.module, att.record_id):
        return HttpResponseForbidden("Access denied: you cannot download this private attachment.")
    ctype = att.content_type or mimetypes.guess_type(att.original_filename)[0] or "application/octet-stream"
    return FileResponse(
        att.file.open("rb"),
        as_attachment=True,
        filename=att.original_filename,
        content_type=ctype,
    )
