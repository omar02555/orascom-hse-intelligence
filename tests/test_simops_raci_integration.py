"""Tests for SIMOPS ↔ Central RACI two-way consistency, backfill command, and overdue tracking."""

from __future__ import annotations

from datetime import timedelta

import pytest
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import CustomUser
from apps.simops.models import SimopsActivity, SimopsRecord
from apps.workflows.models import CorrectiveActionItem, RaciRole, WorkflowModule

pytestmark = pytest.mark.django_db


def test_simops_raci_two_way_sync_no_duplication_and_reconcile_command(client):
    mgr = CustomUser.objects.create_manager("mgr-sr@test.local", "SR Manager", "StrongPass!12345")
    eng = CustomUser.objects.create_user(
        "eng-sr@test.local", "SR Engineer", "StrongPass!12345", must_change_password=False
    )
    site = CustomUser.objects.create_site_engineer(
        "site-sr@test.local", "Site Owner", "StrongPass!12345", must_change_password=False
    )
    now = timezone.now()
    simops = SimopsRecord.objects.create(
        title="Cable Tray & Scaffolding SIMOPS",
        site_station="Station B",
        work_area="Zone C",
        planned_start=now,
        planned_end=now + timedelta(hours=6),
        coordinator=eng,
        created_by=eng,
    )
    act = SimopsActivity.objects.create(
        simops=simops,
        activity_title="Install Cable Tray",
        work_location="Zone C",
        planned_start=now,
        planned_end=now + timedelta(hours=4),
    )

    # Create linked RACI action from inside SIMOPS
    client.force_login(eng)
    yesterday = (timezone.localdate() - timedelta(days=1)).strftime("%Y-%m-%d")
    r = client.post(
        reverse("simops:create_action", args=[simops.id]),
        {
            "title": "Barricade dropped-object zone below tray",
            "simops_activity": str(act.id),
            "priority": "HIGH",
            "due_date": yesterday,
            "raci_responsible": [str(site.id)],
            "raci_accountable": [str(mgr.id)],
        },
    )
    assert r.status_code == 302
    assert CorrectiveActionItem.objects.count() == 1
    ca = CorrectiveActionItem.objects.get()
    assert ca.simops_record == simops
    assert ca.simops_activity == act
    assert ca.is_overdue is True

    # Responsible Site Engineer marks action AWAITING_VERIFICATION (NOT closed!)
    client.force_login(site)
    client.post(
        reverse("workflows:action_status", args=[ca.id]),
        {"status": CorrectiveActionItem.Status.AWAITING_VERIFICATION, "notes": "Barricade installed"},
    )
    ca.refresh_from_db()
    assert ca.status == CorrectiveActionItem.Status.AWAITING_VERIFICATION
    assert ca.is_completed_pending_verification is True
    assert ca.is_verified_closed is False

    # Self-closure blocked
    assert client.post(reverse("workflows:action_verify_close", args=[ca.id])).status_code == 403

    # Check change appears immediately inside SIMOPS detail page (same single record)
    client.force_login(mgr)
    sim_det = client.get(reverse("simops:detail", args=[simops.id]))
    assert sim_det.status_code == 200
    assert b"COMPLETED BY RESPONSIBLE" in sim_det.content
    assert ca.reference_number.encode() in sim_det.content

    # Overdue KPI filter works on SIMOPS dashboard
    sim_idx = client.get(reverse("simops:index") + "?action_status=OVERDUE")
    assert sim_idx.status_code == 200
    assert ca.reference_number.encode() in sim_idx.content

    # Verify & close from central RACI -> reflects inside SIMOPS without creating duplicates
    client.post(
        reverse("workflows:action_verify_close", args=[ca.id]),
        {"verification_notes": "Confirmed on walkdown"},
    )
    assert CorrectiveActionItem.objects.count() == 1
    sim_det2 = client.get(reverse("simops:detail", args=[simops.id]))
    assert b"VERIFIED &amp; CLOSED BY HSE" in sim_det2.content

    # Legacy unlinked SIMOPS action with exact UUID is safely backfilled by reconcile_simops_actions
    legacy = CorrectiveActionItem.objects.create(
        title="Legacy SIMOPS Item",
        source_module=WorkflowModule.SIMOPS,
        source_record_id=str(simops.id),
        created_by=mgr,
    )
    assert legacy.simops_record is None
    call_command("reconcile_simops_actions")
    legacy.refresh_from_db()
    assert legacy.simops_record == simops

    # Ambiguous unlinked action (non-UUID ref) is NEVER guessed — left unlinked for admin reconciliation
    ambig = CorrectiveActionItem.objects.create(
        title="Ambiguous Legacy Item",
        source_module=WorkflowModule.SIMOPS,
        source_record_id="not-a-uuid",
        created_by=mgr,
    )
    call_command("reconcile_simops_actions")
    ambig.refresh_from_db()
    assert ambig.simops_record is None
