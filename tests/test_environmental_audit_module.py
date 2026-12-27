"""Tests for independent Environmental Audit Checklist module."""

from __future__ import annotations

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from apps.accounts.models import CustomUser
from apps.environmental_audit.models import (
    EnvironmentalAudit,
    EnvironmentalChecklistTemplate,
    EnvironmentalFinding,
)
from apps.workflows.models import CorrectiveActionItem

pytestmark = pytest.mark.django_db


def test_environmental_audit_execution_finding_capa_and_exports(client):
    mgr = CustomUser.objects.create_manager("mgr-env@test.local", "Env Manager", "StrongPass!12345")
    eng = CustomUser.objects.create_user(
        "eng-env@test.local", "Env Engineer", "StrongPass!12345", must_change_password=False
    )
    site_eng = CustomUser.objects.create_site_engineer(
        "site-env@test.local", "Site Eng", "StrongPass!12345", must_change_password=False
    )

    client.force_login(site_eng)
    assert client.get(reverse("environmental_audit:index")).status_code == 403

    client.force_login(eng)
    assert client.get(reverse("environmental_audit:index")).status_code == 200
    tpl = EnvironmentalChecklistTemplate.objects.first()
    assert tpl is not None

    resp = client.post(
        reverse("environmental_audit:create"),
        {
            "title": "Monthly Yard Waste Audit",
            "template": str(tpl.id),
            "audit_location": "Laydown Yard North",
            "reviewer": str(mgr.id),
        },
    )
    assert resp.status_code == 302
    audit = EnvironmentalAudit.objects.get(title="Monthly Yard Waste Audit")

    item = tpl.items.first()
    photo = SimpleUploadedFile("evidence.jpg", b"\xff\xd8\xff\xe0\x00\x10JFIF", content_type="image/jpeg")
    r_item = client.post(
        reverse("environmental_audit:save_response", args=[audit.id, item.id]),
        {"response": "NON_COMPLIANT", "observation": "Missing skip labels", "photo": photo},
    )
    assert r_item.status_code == 302
    audit.refresh_from_db()
    assert audit.status == EnvironmentalAudit.Status.IN_PROGRESS

    # Log finding with responsible user -> auto-creates linked CorrectiveActionItem
    r_find = client.post(
        reverse("environmental_audit:add_finding", args=[audit.id]),
        {
            "environmental_aspect": "WASTE_MANAGEMENT",
            "classification": "MAJOR",
            "description": "Unlabelled hazardous drum",
            "responsible_user": str(site_eng.id),
        },
    )
    assert r_find.status_code == 302
    finding = EnvironmentalFinding.objects.get(audit=audit)
    assert finding.linked_action is not None
    assert CorrectiveActionItem.objects.filter(
        pk=finding.linked_action_id, source_module="ENV_AUDIT"
    ).exists()

    # Exports
    assert client.get(reverse("environmental_audit:export_excel")).status_code == 200
    assert client.get(reverse("environmental_audit:export_pdf")).content.startswith(b"%PDF")
