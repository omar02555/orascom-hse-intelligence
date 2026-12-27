"""Views for two-role authentication, first-login password enforcement, and engineer lifecycle."""

from __future__ import annotations

import json
import pathlib

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.db.models import Count
from django.http import HttpResponse, HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views import View
from django.views.decorators.http import require_GET, require_POST

from .i18n import LANG_COOKIE_KEY, LANG_SESSION_KEY, SUPPORTED_LANGUAGES

from apps.audit.models import AuditLog
from apps.audit.services import log_audit_event

from .forms import (
    CreateEngineerForm,
    EmailLoginForm,
    FirstLoginPasswordChangeForm,
    ResetEngineerPasswordForm,
)
from .models import CustomUser
from .permissions import manager_required
from .services import (
    clear_failed_logins,
    create_engineer_account,
    is_login_rate_limited,
    reactivate_engineer_account,
    record_failed_login,
    reset_engineer_password,
    suspend_engineer_account,
    verify_login_credentials,
)


@require_GET
def health_check(request):
    from django.db import connection

    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        return JsonResponse(
            {"status": "ok", "platform": "ORASCOM HSE Intelligence", "database": "ok"}
        )
    except Exception:
        return JsonResponse(
            {"status": "degraded", "platform": "ORASCOM HSE Intelligence", "database": "unavailable"},
            status=503,
        )


def set_language_view(request):
    """Switch session & cookie language between English ('en') and Arabic ('ar')."""
    lang = (
        request.POST.get("lang")
        if request.method == "POST"
        else request.GET.get("lang")
    )
    lang = (lang or "en").strip().lower()
    if lang not in SUPPORTED_LANGUAGES:
        lang = "en"

    next_url = (
        request.POST.get("next")
        if request.method == "POST"
        else request.GET.get("next")
    ) or request.META.get("HTTP_REFERER") or "/"
    if not url_has_allowed_host_and_scheme(
        next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        next_url = "/"

    request.session[LANG_SESSION_KEY] = lang
    resp = redirect(next_url)
    resp.set_cookie(LANG_COOKIE_KEY, lang, max_age=365 * 24 * 3600, samesite="Lax")
    return resp


class RoleDashboardRedirectView(View):
    def get(self, request):
        if not request.user.is_authenticated:
            return redirect("accounts:login")
        if request.user.must_change_password:
            return redirect("accounts:first_login_password")
        if request.user.is_hse_manager:
            return redirect("manager:dashboard")
        return redirect("engineer:dashboard")


class PublicSignupDisabledView(View):
    """Explicitly reject any public registration attempt (Part 3 security requirement)."""

    def dispatch(self, request, *args, **kwargs):
        log_audit_event(
            action="PUBLIC_SIGNUP_REJECTED",
            actor=request.user if request.user.is_authenticated else None,
            target_type="auth",
            target_id=request.path,
            request=request,
        )
        return HttpResponseForbidden(
            "Public account registration is disabled. Contact the HSE Manager."
        )


class EmailLoginView(View):
    template_name = "accounts/login.html"

    def get(self, request):
        if request.user.is_authenticated:
            return redirect("home")
        form = EmailLoginForm()
        suspended_notice = request.GET.get("suspended") == "1"
        return render(
            request,
            self.template_name,
            {"form": form, "suspended_notice": suspended_notice},
        )

    def post(self, request):
        form = EmailLoginForm(request.POST)
        if not form.is_valid():
            return render(request, self.template_name, {"form": form}, status=400)

        email = form.cleaned_data["email"]
        password = form.cleaned_data["password"]

        if is_login_rate_limited(email):
            log_audit_event(
                action="LOGIN_RATE_LIMITED",
                actor_email=email,
                target_type="session",
                request=request,
            )
            form.add_error(
                None,
                "Too many failed login attempts. Try again in 15 minutes.",
            )
            return render(request, self.template_name, {"form": form}, status=429)

        user = verify_login_credentials(email, password)
        if user is None:
            record_failed_login(email, request=request)
            form.add_error(None, "Invalid email address or password.")
            return render(request, self.template_name, {"form": form}, status=401)

        if not user.is_account_usable:
            log_audit_event(
                action="SUSPENDED_LOGIN_DENIED",
                actor=user,
                actor_email=user.email,
                actor_role=user.role,
                target_type="session",
                request=request,
            )
            form.add_error(
                None,
                "This account is suspended. Contact the HSE Manager for assistance.",
            )
            return render(request, self.template_name, {"form": form}, status=403)

        clear_failed_logins(email)
        login(request, user)
        log_audit_event(
            action="USER_LOGIN_SUCCESS",
            actor=user,
            target_type="session",
            request=request,
        )

        if user.must_change_password:
            return redirect("accounts:first_login_password")
        if user.is_hse_manager:
            return redirect("manager:dashboard")
        return redirect("engineer:dashboard")


@require_POST
@login_required
def logout_view(request):
    log_audit_event(
        action="USER_LOGOUT",
        actor=request.user,
        target_type="session",
        request=request,
    )
    logout(request)
    return redirect("accounts:login")


class FirstLoginPasswordChangeView(View):
    template_name = "accounts/first_login_password.html"

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect("accounts:login")
        return super().dispatch(request, *args, **kwargs)

    def get(self, request):
        form = FirstLoginPasswordChangeForm(user=request.user)
        return render(request, self.template_name, {"form": form})

    def post(self, request):
        form = FirstLoginPasswordChangeForm(request.POST, user=request.user)
        if not form.is_valid():
            return render(request, self.template_name, {"form": form}, status=400)

        user = request.user
        user.set_password(form.cleaned_data["new_password"])
        user.must_change_password = False
        user.password_changed_at = timezone.now()
        user.save(update_fields=["password", "must_change_password", "password_changed_at", "updated_at"])
        update_session_auth_hash(request, user)
        log_audit_event(
            action="FIRST_LOGIN_PASSWORD_CHANGED",
            actor=user,
            target_type="custom_user",
            target_id=str(user.id),
            request=request,
        )
        messages.success(request, "Your password has been updated. Welcome to ORASCOM HSE Intelligence.")
        return redirect("home")


def _local_inventory_summary() -> dict:
    inv_path = pathlib.Path(settings.BASE_DIR) / "docs" / "source_inventory.json"
    if not inv_path.exists():
        return {"total_files": 0, "pdf_count": 0, "total_pdf_pages": 0}
    try:
        data = json.loads(inv_path.read_text(encoding="utf-8"))
        return {
            "total_files": data.get("total_files", 0),
            "pdf_count": data.get("pdf_count", 0),
            "total_pdf_pages": data.get("total_pdf_pages", 0),
        }
    except Exception:
        return {"total_files": 0, "pdf_count": 0, "total_pdf_pages": 0}


@manager_required
def manager_dashboard_view(request):
    from apps.analytics.services import compute_corporate_kpis, compute_integrated_modules_kpis
    from apps.company_procedures.models import CompanyProcedure, ProcedureExcerpt, ProcedureRevision
    from apps.observations.models import Activity

    engineers = CustomUser.objects.filter(role=CustomUser.Role.HSE_ENGINEER)
    suspended_engineers = engineers.filter(
        account_status=CustomUser.AccountStatus.SUSPENDED
    ).count()
    pending_pw_rotation = engineers.filter(must_change_password=True).count()
    kpis = compute_corporate_kpis(request.GET)
    integrated_kpis = compute_integrated_modules_kpis()
    recent_audit = AuditLog.objects.all()[:10]
    inventory = _local_inventory_summary()
    recent_activities = Activity.objects.select_related("engineer").all()[:8]

    return render(
        request,
        "manager/dashboard.html",
        {
            "active_engineers": kpis["active_engineers"],
            "suspended_engineers": suspended_engineers,
            "total_engineers": engineers.count(),
            "pending_pw_rotation": pending_pw_rotation,
            "kpis": kpis,
            "integrated_kpis": integrated_kpis,
            "total_activities": kpis["total_activities"],
            "critical_findings": kpis["critical_findings"],
            "near_miss_reports": kpis["near_miss_reports"],
            "verified_closures": kpis["verified_closures"],
            "inventory": inventory,
            "ingested_procedures": CompanyProcedure.objects.count(),
            "active_procedures": ProcedureRevision.objects.filter(is_current_active=True).count(),
            "indexed_excerpts": ProcedureExcerpt.objects.count(),
            "recent_audit": recent_audit,
            "recent_activities": recent_activities,
            "engineers": engineers.order_by("full_name"),
            "activity_types": Activity.ActivityType.choices,
            "statuses": Activity.Status.choices,
            "charts_query_string": request.GET.urlencode(),
        },
    )


@login_required
def engineer_dashboard_view(request):
    if request.user.is_hse_manager:
        return redirect("manager:dashboard")
    if request.user.is_hse_team_leader:
        from apps.environmental_audit.models import EnvironmentalAudit
        from apps.observations.models import Activity
        from apps.ptw.models import PermitToWork
        from apps.simops.models import SimopsInterfaceConflict, SimopsRecord
        from apps.workflows.models import CorrectiveActionItem

        team_activities = Activity.objects.select_related("engineer").order_by("-created_at")[:12]
        return render(
            request,
            "engineer/team_leader_dashboard.html",
            {
                "total_team_activities": Activity.objects.count(),
                "simops_active": SimopsRecord.objects.filter(status=SimopsRecord.Status.ACTIVE).count(),
                "simops_conflicts": SimopsInterfaceConflict.objects.filter(review_status__in=["OPEN", "ESCALATED"]).count(),
                "ptw_active": PermitToWork.objects.filter(status=PermitToWork.Status.ACTIVE).count(),
                "ptw_pending": PermitToWork.objects.filter(
                    status__in=["SUBMITTED", "TECHNICAL_REVIEW", "HSE_REVIEW"]
                ).count(),
                "submitted_ncrs": EnvironmentalAudit.objects.filter(
                    status__in=["SUBMITTED", "HSE_MANAGER_REVIEW", "RETURNED_FOR_REVISION"]
                ).count(),
                "open_actions": CorrectiveActionItem.objects.exclude(
                    status__in=["VERIFIED_CLOSED", "CANCELLED"]
                ).count(),
                "team_activities": team_activities,
                "pending_actions": CorrectiveActionItem.objects.exclude(
                    status__in=["VERIFIED_CLOSED", "CANCELLED"]
                ).order_by("due_date", "-created_at")[:12],
            },
        )
    if request.user.is_senior_hse_supervisor:
        from apps.environmental_audit.models import EnvironmentalAudit
        from apps.observations.models import Activity
        from apps.ptw.models import PermitToWork
        from apps.simops.models import SimopsRecord
        from apps.workflows.models import CorrectiveActionItem

        my_activities = Activity.objects.for_user(request.user).filter(engineer=request.user)
        my_actions = CorrectiveActionItem.objects.filter(
            participants__user=request.user
        ).exclude(status__in=["VERIFIED_CLOSED", "CANCELLED"]).distinct().order_by("due_date", "-created_at")[:10]
        return render(
            request,
            "engineer/supervisor_dashboard.html",
            {
                "my_observations_count": my_activities.count(),
                "simops_active": SimopsRecord.objects.filter(status=SimopsRecord.Status.ACTIVE).count(),
                "ptw_active": PermitToWork.objects.filter(status=PermitToWork.Status.ACTIVE).count(),
                "my_ncrs_count": EnvironmentalAudit.objects.filter(auditor=request.user).count(),
                "open_assigned_actions": my_actions.count(),
                "recent_activities": list(my_activities[:10]),
                "my_actions": my_actions,
            },
        )
    if request.user.is_site_engineer:
        from apps.workflows.models import (
            CorrectiveActionItem,
            ObservationShareParticipant,
        )

        assigned_actions = list(
            CorrectiveActionItem.objects.filter(
                participants__user=request.user
            )
            .distinct()
            .order_by("-created_at")[:15]
        )
        shared_observations = list(
            ObservationShareParticipant.objects.filter(user=request.user)
            .select_related("share", "share__activity", "share__shared_by")
            .order_by("-share__created_at")[:15]
        )
        open_actions_count = (
            CorrectiveActionItem.objects.filter(participants__user=request.user)
            .exclude(
                status__in=[
                    CorrectiveActionItem.Status.VERIFIED_CLOSED,
                    CorrectiveActionItem.Status.CANCELLED,
                ]
            )
            .distinct()
            .count()
        )
        return render(
            request,
            "engineer/site_engineer_dashboard.html",
            {
                "assigned_actions": assigned_actions,
                "shared_observations": shared_observations,
                "open_actions_count": open_actions_count,
                "shared_observations_count": ObservationShareParticipant.objects.filter(
                    user=request.user
                ).count(),
            },
        )
    from apps.observations.models import Activity

    profile = getattr(request.user, "engineer_profile", None)
    my_activities = Activity.objects.for_user(request.user).filter(engineer=request.user)
    recent_activities = list(my_activities[:10])
    total_count = my_activities.count()
    submitted_observations = my_activities.filter(
        activity_type=Activity.ActivityType.PHOTO_ANALYSIS
    ).count()
    near_miss_reports = my_activities.filter(is_near_miss=True).count()
    ai_analyses_completed = my_activities.filter(ai_analyses__isnull=False).distinct().count()
    corrective_actions_recorded = my_activities.filter(
        selected_actions__isnull=False
    ).distinct().count()
    before_after_submissions = my_activities.filter(
        activity_type=Activity.ActivityType.BEFORE_AFTER
    ).count()
    pending_reviews = my_activities.filter(
        status__in=[
            Activity.Status.ANALYSIS_COMPLETED,
            Activity.Status.ACTION_RECORDED,
            Activity.Status.MANAGER_REVIEW_REQUIRED,
        ]
    ).count()

    return render(
        request,
        "engineer/dashboard.html",
        {
            "profile": profile,
            "total_activities": total_count,
            "submitted_observations": submitted_observations,
            "near_miss_reports": near_miss_reports,
            "ai_analyses_completed": ai_analyses_completed,
            "corrective_actions_recorded": corrective_actions_recorded,
            "before_after_submissions": before_after_submissions,
            "pending_reviews": pending_reviews,
            "recent_activities": recent_activities,
        },
    )


MANAGED_ENGINEER_ROLES = (
    CustomUser.Role.HSE_TEAM_LEADER,
    CustomUser.Role.SENIOR_HSE_SUPERVISOR,
    CustomUser.Role.HSE_ENGINEER,
    CustomUser.Role.SITE_ENGINEER,
)


@manager_required
def engineer_list_view(request):
    from django.db.models import Q

    status_filter = request.GET.get("status", "").strip().upper()
    role_filter = request.GET.get("role", "").strip().upper()
    query = request.GET.get("q", "").strip()
    qs = CustomUser.objects.filter(role__in=MANAGED_ENGINEER_ROLES).select_related(
        "engineer_profile"
    )
    if role_filter in MANAGED_ENGINEER_ROLES:
        qs = qs.filter(role=role_filter)
    if status_filter in (
        CustomUser.AccountStatus.ACTIVE,
        CustomUser.AccountStatus.SUSPENDED,
    ):
        qs = qs.filter(account_status=status_filter)
    if query:
        qs = qs.filter(Q(full_name__icontains=query) | Q(email__icontains=query))

    context = {
        "engineers": qs.order_by("-created_at"),
        "status_filter": status_filter,
        "role_filter": role_filter,
        "query": query,
        "counts": CustomUser.objects.filter(role__in=MANAGED_ENGINEER_ROLES).aggregate(
            total=Count("id")
        ),
    }
    if request.headers.get("HX-Request") == "true":
        return render(request, "manager/partials/engineer_table.html", context)
    return render(request, "manager/engineer_list.html", context)


@manager_required
def engineer_create_view(request):
    if request.method == "POST":
        form = CreateEngineerForm(request.POST)
        if form.is_valid():
            role = form.cleaned_data.get("role") or CustomUser.Role.HSE_ENGINEER
            engineer = create_engineer_account(
                manager=request.user,
                full_name=form.cleaned_data["full_name"],
                email=form.cleaned_data["email"],
                initial_password=form.cleaned_data["initial_password"],
                role=role,
                request=request,
            )
            messages.success(
                request,
                f"{engineer.get_role_display()} account created for {engineer.full_name} ({engineer.email}). "
                "Communicate the initial password securely outside this platform. "
                "For security, the initial password is not stored or displayed again.",
            )
            return redirect("manager:engineer_detail", pk=engineer.id)
        return render(
            request, "manager/engineer_create.html", {"form": form}, status=400
        )

    return render(
        request,
        "manager/engineer_create.html",
        {"form": CreateEngineerForm()},
    )


@manager_required
def engineer_detail_view(request, pk):
    engineer = get_object_or_404(
        CustomUser.objects.select_related("engineer_profile", "created_by"),
        pk=pk,
        role__in=MANAGED_ENGINEER_ROLES,
    )
    reset_form = ResetEngineerPasswordForm(target_user=engineer)
    audit_events = AuditLog.objects.filter(target_id=str(engineer.id))[:20]
    return render(
        request,
        "manager/engineer_detail.html",
        {
            "engineer": engineer,
            "profile": getattr(engineer, "engineer_profile", None),
            "reset_form": reset_form,
            "audit_events": audit_events,
        },
    )


@manager_required
@require_POST
def engineer_suspend_view(request, pk):
    engineer = get_object_or_404(
        CustomUser, pk=pk, role__in=MANAGED_ENGINEER_ROLES
    )
    reason = request.POST.get("reason", "")
    suspend_engineer_account(
        manager=request.user, engineer=engineer, reason=reason, request=request
    )
    messages.warning(request, f"Account suspended for {engineer.email}. Active sessions revoked.")
    return redirect("manager:engineer_detail", pk=engineer.id)


@manager_required
@require_POST
def engineer_reactivate_view(request, pk):
    engineer = get_object_or_404(
        CustomUser, pk=pk, role__in=MANAGED_ENGINEER_ROLES
    )
    reactivate_engineer_account(manager=request.user, engineer=engineer, request=request)
    messages.success(request, f"Account reactivated for {engineer.email}.")
    return redirect("manager:engineer_detail", pk=engineer.id)


@manager_required
@require_POST
def engineer_reset_password_view(request, pk):
    engineer = get_object_or_404(
        CustomUser, pk=pk, role__in=MANAGED_ENGINEER_ROLES
    )
    form = ResetEngineerPasswordForm(request.POST, target_user=engineer)
    if not form.is_valid():
        return render(
            request,
            "manager/engineer_detail.html",
            {
                "engineer": engineer,
                "profile": getattr(engineer, "engineer_profile", None),
                "reset_form": form,
                "audit_events": AuditLog.objects.filter(target_id=str(engineer.id))[:20],
            },
            status=400,
        )
    reset_engineer_password(
        manager=request.user,
        engineer=engineer,
        new_temporary_password=form.cleaned_data["new_temporary_password"],
        request=request,
    )
    messages.success(
        request,
        f"Temporary password reset for {engineer.email}. "
        "Password rotation on next login is now required and active sessions were revoked.",
    )
    return redirect("manager:engineer_detail", pk=engineer.id)
