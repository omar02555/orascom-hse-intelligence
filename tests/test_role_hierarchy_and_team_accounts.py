"""Tests for multi-tier HSE RBAC hierarchy and idempotent team provisioning command."""

from __future__ import annotations

import pytest
from django.core.management import call_command
from django.urls import reverse

from apps.accounts.models import CustomUser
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


def test_provision_hse_team_idempotency_and_roles(monkeypatch):
    # Pre-create Omar as HSE_MANAGER to verify clean role transition
    CustomUser.objects.create_manager(
        "omarradwan781@gmail.com", "Omar Old", "TempOldPass!12345"
    )
    monkeypatch.setenv("HSE_BOOTSTRAP_TEAM_PASSWORD", "UnitTestPass!987654")
    monkeypatch.setenv("HSE_BOOTSTRAP_TEAM_REQUIRE_CHANGE", "true")

    call_command("provision_hse_team")
    call_command("provision_hse_team")  # idempotent second run

    nader = CustomUser.objects.get(email="nader.mohamed@orascom.com")
    beshnona = CustomUser.objects.get(email="eng.beshnona@gmail.com")
    omar = CustomUser.objects.get(email="omarradwan781@gmail.com")
    youssef = CustomUser.objects.get(email="youssefmortada420@gmail.com")

    assert nader.role == CustomUser.Role.HSE_MANAGER and nader.is_staff is True
    assert beshnona.role == CustomUser.Role.HSE_TEAM_LEADER and beshnona.is_staff is False
    assert omar.role == CustomUser.Role.SENIOR_HSE_SUPERVISOR and omar.is_staff is False
    assert youssef.role == CustomUser.Role.SENIOR_HSE_SUPERVISOR and youssef.is_staff is False
    assert nader.must_change_password is True
    assert beshnona.must_change_password is True
