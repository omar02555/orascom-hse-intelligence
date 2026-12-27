"""Tests for independent SIMOPS module: CRUD, overlap detection, transitions, permissions, exports."""

from __future__ import annotations

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import CustomUser
from apps.simops.models import SimopsActivity, SimopsInterfaceConflict, SimopsRecord

pytestmark = pytest.mark.django_db


def _make_users():
    mgr = CustomUser.objects.create_manager("mgr-sim@test.local", "Simops Manager", "StrongPass!12345")
    eng = CustomUser.objects.create_user(
        "eng-sim@test.local", "Simops Engineer", "StrongPass!12345", must_change_password=False
    )
    site_eng = CustomUser.objects.create_site_engineer(
        "site-sim@test.local", "Site Eng", "StrongPass!12345", must_change_password=False
    )
    return mgr, eng, site_eng


def test_simops_create_overlap_detection_and_manager_only_approval(client):
    mgr, eng, site_eng = _make_users()

    # SITE_ENGINEER denied access to independent SIMOPS register
    client.force_login(site_eng)
    assert client.get(reverse("simops:index")).status_code == 403

    # HSE Engineer can create and add overlapping concurrent activities
    client.force_login(eng)
    now = timezone.now()
    resp = client.post(
        reverse("simops:create"),
        {
            "title": "Crane & Hot Work Overlap",
            "site_station": "Ahmed Omar Hashem Station",
            "work_area": "Bay 4",
            "planned_start": now.strftime("%Y-%m-%dT%H:%M"),
            "planned_end": (now + timedelta(hours=6)).strftime("%Y-%m-%dT%H:%M"),
            "coordinator": str(eng.id),
            "hse_reviewer": str(mgr.id),
        },
    )
    assert resp.status_code == 302
    simops = SimopsRecord.objects.get(title="Crane & Hot Work Overlap")

    # Add two overlapping activities in the same location with shared crane
    for title in ("Heavy Lift Bay 4", "Welding Pipe Rack Bay 4"):
        r = client.post(
            reverse("simops:add_activity", args=[simops.id]),
            {
                "activity_title": title,
                "work_location": "Bay 4",
                "planned_start": (now + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M"),
                "planned_end": (now + timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M"),
                "shared_equipment": "Mobile Crane 50T",
                "common_system": "Main Header",
            },
        )
        assert r.status_code == 302

    # Run deterministic overlap check
    r_chk = client.post(reverse("simops:detect_conflicts", args=[simops.id]))
    assert r_chk.status_code == 302
    assert simops.conflicts.filter(review_status=SimopsInterfaceConflict.ReviewStatus.OPEN).count() >= 3

    # Move through review; engineer cannot approve directly
    assert client.post(
        reverse("simops:transition", args=[simops.id]),
        {"target_status": SimopsRecord.Status.SUBMITTED_FOR_REVIEW},
    ).status_code == 302
    assert client.post(
        reverse("simops:transition", args=[simops.id]),
        {"target_status": SimopsRecord.Status.COORDINATION_REVIEW},
    ).status_code == 302
    assert client.post(
        reverse("simops:transition", args=[simops.id]),
        {"target_status": SimopsRecord.Status.APPROVED},
    ).status_code == 403

    # Manager approves and activates
    client.force_login(mgr)
    assert client.post(
        reverse("simops:transition", args=[simops.id]),
        {"target_status": SimopsRecord.Status.APPROVED, "notes": "Verified segregation"},
    ).status_code == 302
    simops.refresh_from_db()
    assert simops.status == SimopsRecord.Status.APPROVED
    assert simops.approved_by == mgr

    # Exports return Excel & PDF
    xlsx = client.get(reverse("simops:export_excel"))
    assert xlsx.status_code == 200
    assert "spreadsheetml" in xlsx["Content-Type"]
    pdf = client.get(reverse("simops:export_pdf"))
    assert pdf.status_code == 200
    assert pdf["Content-Type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF")
