"""Tests for multi-tier HSE RBAC hierarchy, safe bootstrap, and manager-controlled account creation."""

from __future__ import annotations

import pytest
from django.core.management import CommandError, call_command
from django.urls import reverse

from apps.accounts.models import CustomUser
from apps.accounts.services import (
    create_engineer_account,
    reactivate_engineer_account,
    reset_engineer_password,
    suspend_engineer_account,
)
from apps.observations.models import Activity

pytestmark = pytest.mark.django_db


def test_role_hierarchy_dashboards_sidebar_and_strict_boundaries(client):
    mgr = CustomUser.objects.create_manager("nader.t@test.local", "Eng. Nader", "StrongPass!12345")
    tl = CustomUser.objects.create_team_leader(
        "tl.t@test.local", "Eng. Bishnona", "StrongPass!12345", must_change_password=False
    )
    sup = CustomUser.objects.create_senior_supervisor(
        "sup.t@test.local", "Eng. Omar", "StrongPass!12345", must_change_password=False
    )
    eng = CustomUser.objects.create_user(
        "eng.t@test.local", "Other Eng", "StrongPass!12345", must_change_password=False
    )
    other_act = Activity.objects.create(engineer=eng, title="Other Engineer Observation")

    # 1. HSE Manager has full administrative & operational access
    client.force_login(mgr)
    assert client.get(reverse("manager:dashboard")).status_code == 200
    assert client.get(reverse("manager:engineer_list")).status_code == 200
    assert client.get(reverse("audit:list")).status_code == 200
    assert client.get(reverse("activity_history:manager_all")).status_code == 200

    # 2. HSE Team Leader sees team oversight dashboard, all activities, read-only standards/procedures, operational modules
    #    but is DENIED manager admin routes (manager dashboard, manage engineers, audit log)
    client.force_login(tl)
    tl_dash = client.get(reverse("engineer:dashboard"))
    assert tl_dash.status_code == 200
    assert b"Team Leader Dashboard" in tl_dash.content
    assert b"Manage Engineers" not in tl_dash.content
    assert b"System Settings" not in tl_dash.content
    assert client.get(reverse("activity_history:manager_all")).status_code == 200
    assert client.get(reverse("observations:detail", args=[other_act.id])).status_code == 200
    assert client.get(reverse("company_procedures:library")).status_code == 200
    assert client.get(reverse("standards:index")).status_code == 200
    assert client.get(reverse("simops:index")).status_code == 200
    assert client.get(reverse("ptw:index")).status_code == 200
    assert client.get(reverse("environmental_audit:index")).status_code == 200
    assert client.get(reverse("chemical_safety:index")).status_code == 200
    # Strict manager-only denials
    assert client.get(reverse("manager:dashboard")).status_code == 403
    assert client.get(reverse("manager:engineer_list")).status_code == 403
    assert client.get(reverse("audit:list")).status_code == 403
    assert client.get(reverse("environmental_audit:manager_review_queue")).status_code == 403

    # 3. Senior HSE Supervisor sees Supervisor Dashboard + field ops, DENIED admin routes & other engineers' activities
    client.force_login(sup)
    sup_dash = client.get(reverse("engineer:dashboard"))
    assert sup_dash.status_code == 200
    assert b"Supervisor Dashboard" in sup_dash.content or b"SENIOR HSE SUPERVISOR" in sup_dash.content
    assert b"Manage Engineers" not in sup_dash.content
    assert b"System Settings" not in sup_dash.content
    assert client.get(reverse("environmental_audit:field_new")).status_code == 200
    assert client.get(reverse("simops:index")).status_code == 200
    assert client.get(reverse("ptw:index")).status_code == 200
    assert client.get(reverse("chemical_safety:index")).status_code == 200
    assert client.get(reverse("manager:dashboard")).status_code == 403
    assert client.get(reverse("manager:engineer_list")).status_code == 403
    assert client.get(reverse("audit:list")).status_code == 403
    assert client.get(reverse("activity_history:manager_all")).status_code == 403
    assert client.get(reverse("observations:detail", args=[other_act.id])).status_code == 403


def test_provision_hse_team_command_is_removed():
    with pytest.raises(CommandError):
        call_command("provision_hse_team")


def test_ensure_prod_bootstrap_never_creates_engineers_or_alters_existing_users(monkeypatch):
    existing_suspended = CustomUser.objects.create_user(
        "existing.user@test.local",
        "Original Name",
        "OriginalPass!12345",
        role=CustomUser.Role.HSE_ENGINEER,
        account_status=CustomUser.AccountStatus.SUSPENDED,
        is_active=False,
        must_change_password=True,
    )
    monkeypatch.setenv("HSE_BOOTSTRAP_MANAGER_EMAIL", "existing.user@test.local")
    monkeypatch.setenv("HSE_BOOTSTRAP_MANAGER_PASSWORD", "AttemptedResetPass!999")
    monkeypatch.setenv("HSE_BOOTSTRAP_MANAGER_NAME", "Renamed By Bootstrap")
    monkeypatch.setenv("HSE_BOOTSTRAP_ENGINEER_EMAIL", "auto.eng@test.local")
    monkeypatch.setenv("HSE_BOOTSTRAP_ENGINEER_PASSWORD", "AttemptedEngPass!999")
    monkeypatch.setenv("HSE_BOOTSTRAP_TEAM_PASSWORD", "AttemptedTeamPass!999")

    call_command("ensure_prod_bootstrap")

    existing_suspended.refresh_from_db()
    assert existing_suspended.full_name == "Original Name"
    assert existing_suspended.role == CustomUser.Role.HSE_ENGINEER
    assert existing_suspended.account_status == CustomUser.AccountStatus.SUSPENDED
    assert existing_suspended.is_active is False
    assert existing_suspended.is_staff is False
    assert existing_suspended.is_superuser is False
    assert existing_suspended.check_password("OriginalPass!12345") is True
    assert existing_suspended.check_password("AttemptedResetPass!999") is False
    assert CustomUser.objects.filter(email="auto.eng@test.local").exists() is False
    assert CustomUser.objects.count() == 1


def test_manager_controlled_account_creation_all_roles_and_non_manager_denials(client):
    mgr = CustomUser.objects.create_manager("mgr-ctrl@test.local", "HSE Mgr", "StrongMgrPass!12345")
    client.force_login(mgr)

    supported_roles = [
        (CustomUser.Role.HSE_TEAM_LEADER, "tl-new@test.local", "New Team Leader"),
        (CustomUser.Role.SENIOR_HSE_SUPERVISOR, "sup-new@test.local", "New Senior Supervisor"),
        (CustomUser.Role.HSE_ENGINEER, "eng-new@test.local", "New HSE Engineer"),
        (CustomUser.Role.SITE_ENGINEER, "site-new@test.local", "New Site Engineer"),
    ]
    created_users = []
    for role, email, full_name in supported_roles:
        temp_pw = "TempInitPass!987654"
        resp = client.post(
            reverse("manager:engineer_create"),
            {
                "full_name": full_name,
                "email": email,
                "role": role,
                "initial_password": temp_pw,
                "confirm_initial_password": temp_pw,
            },
        )
        assert resp.status_code == 302
        u = CustomUser.objects.get(email=email)
        assert u.role == role
        assert u.must_change_password is True
        assert u.is_staff is False
        assert u.is_superuser is False
        assert u.created_by == mgr
        created_users.append(u)

    # First login forces password change for newly created accounts
    client.logout()
    login_resp = client.post(
        reverse("accounts:login"),
        {"email": "tl-new@test.local", "password": "TempInitPass!987654"},
    )
    assert login_resp.status_code == 302
    assert login_resp["Location"] == reverse("accounts:first_login_password")

    # Only HSE Manager has administrative is_staff privilege
    assert mgr.is_staff is True
    target = created_users[2]

    # Non-managers cannot create or modify staff accounts via views or services
    for non_mgr in created_users:
        non_mgr.must_change_password = False
        non_mgr.save(update_fields=["must_change_password"])
        client.force_login(non_mgr)
        assert client.get(reverse("manager:engineer_create")).status_code == 403
        assert (
            client.post(
                reverse("manager:engineer_create"),
                {
                    "full_name": "Unauthorized Attempt",
                    "email": f"unauth-{non_mgr.role.lower()}@test.local",
                    "role": CustomUser.Role.HSE_ENGINEER,
                    "initial_password": "TempInitPass!987654",
                    "confirm_initial_password": "TempInitPass!987654",
                },
            ).status_code
            == 403
        )
        assert client.post(reverse("manager:engineer_suspend", args=[target.id])).status_code == 403
        assert client.post(reverse("manager:engineer_reactivate", args=[target.id])).status_code == 403
        assert client.post(reverse("manager:engineer_reset_password", args=[target.id])).status_code == 403

        with pytest.raises(PermissionError):
            create_engineer_account(
                manager=non_mgr,
                full_name="Denied",
                email="denied-svc@test.local",
                initial_password="TempInitPass!987654",
            )
        with pytest.raises(PermissionError):
            suspend_engineer_account(manager=non_mgr, engineer=target)
        with pytest.raises(PermissionError):
            reactivate_engineer_account(manager=non_mgr, engineer=target)
        with pytest.raises(PermissionError):
            reset_engineer_password(
                manager=non_mgr,
                engineer=target,
                new_temporary_password="TempInitPass!987654",
            )
