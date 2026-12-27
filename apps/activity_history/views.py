"""Views for immutable per-engineer and manager-wide activity history & auditable revisions."""

from __future__ import annotations

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Max
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.accounts.models import CustomUser
from apps.accounts.permissions import leadership_required, manager_required
from apps.audit.services import log_audit_event
from apps.observations.models import Activity

from .models import ActivityRevision


def _apply_history_filters(request, qs, allow_engineer_filter: bool = False):
    date_from = request.GET.get("date_from", "").strip()
    date_to = request.GET.get("date_to", "").strip()
    activity_type = request.GET.get("activity_type", "").strip()
    hazard_category = request.GET.get("hazard_category", "").strip()
    status = request.GET.get("status", "").strip()
    action_status = request.GET.get("action_status", "").strip()
    location_q = request.GET.get("location_q", "").strip()
    engineer_id = request.GET.get("engineer", "").strip() if allow_engineer_filter else ""

    if date_from:
        qs = qs.filter(created_at__date__gte=date_from)
    if date_to:
        qs = qs.filter(created_at__date__lte=date_to)
    if activity_type:
        qs = qs.filter(activity_type=activity_type)
    if hazard_category:
        qs = qs.filter(ai_analyses__hazards__hazard_category__iexact=hazard_category).distinct()
    if status:
        qs = qs.filter(status=status)
    if action_status == "RECORDED":
        qs = qs.filter(selected_actions__isnull=False).distinct()
    elif action_status == "PENDING":
        qs = qs.filter(selected_actions__isnull=True)
    if location_q:
        qs = qs.filter(work_location_text__icontains=location_q)
    if engineer_id:
        qs = qs.filter(engineer_id=engineer_id)

    return qs


@login_required
def engineer_history_view(request):
    qs = (
        Activity.objects.for_user(request.user)
        .filter(engineer=request.user)
        .select_related("engineer")
        .prefetch_related("ai_analyses__hazards", "selected_actions")
    )
    qs = _apply_history_filters(request, qs, allow_engineer_filter=False)
    return render(
        request,
        "activity_history/list.html",
        {
            "activities": qs[:200],
            "is_manager_scope": False,
            "activity_types": Activity.ActivityType.choices,
            "statuses": Activity.Status.choices,
        },
    )


@leadership_required
def manager_all_history_view(request):
    qs = (
        Activity.objects.for_user(request.user)
        .select_related("engineer")
        .prefetch_related("ai_analyses__hazards", "selected_actions")
    )
    qs = _apply_history_filters(request, qs, allow_engineer_filter=True)
    engineers = CustomUser.objects.filter(
        role__in=[
            CustomUser.Role.HSE_TEAM_LEADER,
            CustomUser.Role.SENIOR_HSE_SUPERVISOR,
            CustomUser.Role.HSE_ENGINEER,
        ]
    ).order_by("full_name")
    return render(
        request,
        "activity_history/list.html",
        {
            "activities": qs[:300],
            "is_manager_scope": True,
            "engineers": engineers,
            "activity_types": Activity.ActivityType.choices,
            "statuses": Activity.Status.choices,
        },
    )


@login_required
@require_POST
def add_activity_revision_view(request, pk):
    activity = get_object_or_404(Activity, pk=pk)
    if not request.user.is_hse_leadership and activity.engineer_id != request.user.id:
        return HttpResponseForbidden("Access denied.")

    reason = request.POST.get("reason", "").strip()
    new_description = request.POST.get("description", "").strip()
    new_location = request.POST.get("work_location_text", "").strip()
    if len(reason) < 5:
        messages.error(request, "An explicit revision reason (at least 5 characters) is required.")
        return redirect("observations:detail", pk=activity.id)

    with transaction.atomic():
        prev_snap = {
            "title": activity.title,
            "description": activity.description,
            "work_location_text": activity.work_location_text,
            "status": activity.status,
        }
        next_rev = (
            ActivityRevision.objects.filter(activity=activity).aggregate(
                m=Max("revision_number")
            )["m"]
            or 0
        ) + 1
        if new_description:
            activity.description = new_description
        if new_location:
            activity.work_location_text = new_location
        activity.save(update_fields=["description", "work_location_text", "updated_at"])

        new_snap = {
            "title": activity.title,
            "description": activity.description,
            "work_location_text": activity.work_location_text,
            "status": activity.status,
        }
        ActivityRevision.objects.create(
            activity=activity,
            revision_number=next_rev,
            revised_by=request.user,
            reason=reason,
            previous_snapshot=prev_snap,
            new_snapshot=new_snap,
        )
    log_audit_event(
        action="ACTIVITY_REVISION_RECORDED",
        actor=request.user,
        target_type="activity",
        target_id=str(activity.id),
        request=request,
        metadata={"revision_number": next_rev, "reason": reason},
    )
    messages.success(request, f"Auditable revision #{next_rev} recorded (original media and AI analysis preserved).")
    return redirect("observations:detail", pk=activity.id)
