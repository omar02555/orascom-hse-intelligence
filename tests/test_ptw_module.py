"""Tests for independent Permit to Work (PTW) module."""

from __future__ import annotations

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import CustomUser
from apps.ptw.models import PermitToWork, PermitTypeConfig
from apps.ptw.services import ensure_default_permit_types, sync_expired_permits
from apps.simops.models import SimopsRecord

pytestmark = pytest.mark.django_db


def test_ptw_lifecycle_expiry_simops_link_and_exports(client):
    ensure_default_permit_types()
    assert PermitTypeConfig.objects.count() >= 9

    mgr = CustomUser.objects.create_manager("mgr-ptw@test.local", "PTW Manager", "StrongPass!12345")
    eng = CustomUser.objects.create_user(
        "eng-ptw@test.local", "PTW Engineer", "StrongPass!12345", must_change_password=False
    )
    site_eng = CustomUser.objects.create_site_engineer(
        "site-ptw@test.local", "Site Eng", "StrongPass!12345", must_change_password=False
    )

    client.force_login(site_eng)
    assert client.get(reverse("ptw:index")).status_code == 403

    now = timezone.now()
    simops = SimopsRecord.objects.create(
        title="Unit A Simultaneous Ops",
        site_station="Station A",
        work_area="Rack 2",
        planned_start=now,
        planned_end=now + timedelta(hours=8),
        coordinator=eng,
        created_by=eng,
    )
    hot_work = PermitTypeConfig.objects.get(code="HOT_WORK")

    client.force_login(eng)
    resp = client.post(
        reverse("ptw:create"),
        {
            "permit_type": str(hot_work.id),
            "work_description": "Welding support bracket",
            "location": "Rack 2",
            "work_start": now.strftime("%Y-%m-%dT%H:%M"),
            "work_end": (now + timedelta(hours=4)).strftime("%Y-%m-%dT%H:%M"),
            "performing_authority": str(eng.id),
            "hse_reviewer": str(mgr.id),
            "related_simops": str(simops.id),
        },
    )
    assert resp.status_code == 302
    permit = PermitToWork.objects.get(location="Rack 2")
    assert permit.related_simops == simops

    # Step through review states; engineer forbidden from authorizing
    for st in (
        PermitToWork.Status.SUBMITTED,
        PermitToWork.Status.TECHNICAL_REVIEW,
        PermitToWork.Status.HSE_REVIEW,
    ):
        assert client.post(
            reverse("ptw:transition", args=[permit.id]), {"target_status": st}
        ).status_code == 302
    assert client.post(
        reverse("ptw:transition", args=[permit.id]),
        {"target_status": PermitToWork.Status.APPROVED},
    ).status_code == 403

    # Manager approves and activates
    client.force_login(mgr)
    assert client.post(
        reverse("ptw:transition", args=[permit.id]),
        {"target_status": PermitToWork.Status.APPROVED},
    ).status_code == 302
    assert client.post(
        reverse("ptw:transition", args=[permit.id]),
        {"target_status": PermitToWork.Status.ACTIVE},
    ).status_code == 302

    # Force expiry check
    PermitToWork.objects.filter(pk=permit.id).update(work_end=now - timedelta(hours=1))
    expired_count = sync_expired_permits()
    assert expired_count == 1
    permit.refresh_from_db()
    assert permit.status == PermitToWork.Status.EXPIRED

    # Exports
    assert client.get(reverse("ptw:export_excel")).status_code == 200
    assert client.get(reverse("ptw:export_pdf")).content.startswith(b"%PDF")
