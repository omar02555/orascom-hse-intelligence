"""Account lifecycle services: session invalidation, lockout checks, engineer provisioning."""

from __future__ import annotations

from datetime import timedelta

from django.contrib.auth.hashers import check_password, make_password
from django.contrib.sessions.models import Session
from django.db import transaction
from django.utils import timezone

from apps.audit.services import log_audit_event
from apps.profiles.models import EngineerProfile

from .models import CustomUser, LoginAttempt, normalize_email_address

DUMMY_HASH = make_password("dummy-constant-time-check-value-not-used")
MAX_LOGIN_FAILURES = 8
LOCKOUT_WINDOW_MINUTES = 15


def is_login_rate_limited(email: str) -> bool:
    normalized = normalize_email_address(email)
    cutoff = timezone.now() - timedelta(minutes=LOCKOUT_WINDOW_MINUTES)
    LoginAttempt.objects.filter(attempted_at__lt=cutoff).delete()
    failures = LoginAttempt.objects.filter(
        email_normalized=normalized,
        attempted_at__gte=cutoff,
    ).count()
    return failures >= MAX_LOGIN_FAILURES


def verify_login_credentials(email: str, password: str) -> CustomUser | None:
    normalized = normalize_email_address(email)
    user = CustomUser.objects.filter(email__iexact=normalized).first()
    encoded = user.password if user else DUMMY_HASH
    password_valid = check_password(password, encoded)
    if not user or not password_valid:
        return None
    return user


def record_failed_login(email: str, request=None) -> None:
    normalized = normalize_email_address(email)
    ip = None
    if request is not None:
        xff = request.META.get("HTTP_X_FORWARDED_FOR")
        ip = xff.split(",")[0].strip() if xff else request.META.get("REMOTE_ADDR")
    LoginAttempt.objects.create(email_normalized=normalized, ip_address=ip)
    log_audit_event(
        action="LOGIN_FAILED",
        actor_email=normalized,
        target_type="session",
        request=request,
    )


def clear_failed_logins(email: str) -> None:
    LoginAttempt.objects.filter(email_normalized=normalize_email_address(email)).delete()


def invalidate_user_sessions(user: CustomUser) -> int:
    """Delete all active Django sessions belonging to `user`."""
    removed = 0
    uid_str = str(user.pk)
    for session in Session.objects.filter(expire_date__gte=timezone.now()):
        data = session.get_decoded()
        if str(data.get("_auth_user_id")) == uid_str:
            session.delete()
            removed += 1
    return removed


@transaction.atomic
def create_engineer_account(
    *,
    manager: CustomUser,
    full_name: str,
    email: str,
    initial_password: str,
    role: str = CustomUser.Role.HSE_ENGINEER,
    request=None,
) -> CustomUser:
    if not manager or not manager.is_hse_manager:
        raise PermissionError("Only an authorized HSE Manager may manage staff accounts.")
    if role not in (
        CustomUser.Role.HSE_TEAM_LEADER,
        CustomUser.Role.SENIOR_HSE_SUPERVISOR,
        CustomUser.Role.HSE_ENGINEER,
        CustomUser.Role.SITE_ENGINEER,
    ):
        raise ValueError("Unsupported role for manager-created account.")
    engineer = CustomUser.objects.create_user(
        email=email,
        full_name=full_name,
        password=initial_password,
        role=role,
        account_status=CustomUser.AccountStatus.ACTIVE,
        is_active=True,
        is_staff=False,
        is_superuser=False,
        must_change_password=True,
        created_by=manager,
    )
    EngineerProfile.objects.get_or_create(user=engineer)
    action = (
        "SITE_ENGINEER_ACCOUNT_CREATED"
        if role == CustomUser.Role.SITE_ENGINEER
        else "ENGINEER_ACCOUNT_CREATED"
    )
    log_audit_event(
        action=action,
        actor=manager,
        target_type="custom_user",
        target_id=str(engineer.id),
        request=request,
        metadata={
            "engineer_email": engineer.email,
            "role": role,
            "must_change_password": True,
        },
    )
    return engineer


@transaction.atomic
def suspend_engineer_account(
    *,
    manager: CustomUser,
    engineer: CustomUser,
    reason: str = "",
    request=None,
) -> CustomUser:
    if not manager or not manager.is_hse_manager:
        raise PermissionError("Only an authorized HSE Manager may manage staff accounts.")
    engineer.account_status = CustomUser.AccountStatus.SUSPENDED
    engineer.is_active = False
    engineer.suspended_at = timezone.now()
    engineer.suspended_reason = (reason or "").strip()[:255]
    engineer.save(
        update_fields=[
            "account_status",
            "is_active",
            "suspended_at",
            "suspended_reason",
            "updated_at",
        ]
    )
    sessions_revoked = invalidate_user_sessions(engineer)
    log_audit_event(
        action="ENGINEER_ACCOUNT_SUSPENDED",
        actor=manager,
        target_type="custom_user",
        target_id=str(engineer.id),
        request=request,
        metadata={
            "engineer_email": engineer.email,
            "reason": engineer.suspended_reason,
            "sessions_revoked": sessions_revoked,
        },
    )
    return engineer


@transaction.atomic
def reactivate_engineer_account(
    *,
    manager: CustomUser,
    engineer: CustomUser,
    request=None,
) -> CustomUser:
    if not manager or not manager.is_hse_manager:
        raise PermissionError("Only an authorized HSE Manager may manage staff accounts.")
    engineer.account_status = CustomUser.AccountStatus.ACTIVE
    engineer.is_active = True
    engineer.suspended_at = None
    engineer.suspended_reason = ""
    engineer.save(
        update_fields=[
            "account_status",
            "is_active",
            "suspended_at",
            "suspended_reason",
            "updated_at",
        ]
    )
    log_audit_event(
        action="ENGINEER_ACCOUNT_REACTIVATED",
        actor=manager,
        target_type="custom_user",
        target_id=str(engineer.id),
        request=request,
        metadata={"engineer_email": engineer.email},
    )
    return engineer


@transaction.atomic
def reset_engineer_password(
    *,
    manager: CustomUser,
    engineer: CustomUser,
    new_temporary_password: str,
    request=None,
) -> CustomUser:
    if not manager or not manager.is_hse_manager:
        raise PermissionError("Only an authorized HSE Manager may manage staff accounts.")
    engineer.set_password(new_temporary_password)
    engineer.must_change_password = True
    engineer.save(update_fields=["password", "must_change_password", "updated_at"])
    sessions_revoked = invalidate_user_sessions(engineer)
    log_audit_event(
        action="ENGINEER_PASSWORD_RESET",
        actor=manager,
        target_type="custom_user",
        target_id=str(engineer.id),
        request=request,
        metadata={
            "engineer_email": engineer.email,
            "sessions_revoked": sessions_revoked,
        },
    )
    return engineer
