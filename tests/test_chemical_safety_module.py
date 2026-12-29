"""Tests for independent Chemical Safety module: inventory, SDS proxy, compatibility guardrails."""

from __future__ import annotations

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from apps.accounts.models import CustomUser
from apps.chemical_safety.models import ChemicalCompatibilityReview, ChemicalRecord, SafetyDataSheet

pytestmark = pytest.mark.django_db


def test_chemical_safety_sds_proxy_and_compatibility_guardrail(client):
    mgr = CustomUser.objects.create_manager("mgr-chem@test.local", "Chem Manager", "StrongPass!12345")
    eng = CustomUser.objects.create_user(
        "eng-chem@test.local", "Chem Engineer", "StrongPass!12345", must_change_password=False
    )
    site_eng = CustomUser.objects.create_site_engineer(
        "site-chem@test.local", "Site Eng", "StrongPass!12345", must_change_password=False
    )

    client.force_login(site_eng)
    assert client.get(reverse("chemical_safety:index")).status_code == 403

    client.force_login(eng)
    r1 = client.post(
        reverse("chemical_safety:create"),
        {"chemical_name": "Diesel Fuel", "cas_number": "68476-34-6", "storage_location": "Fuel Bund A"},
    )
    r2 = client.post(
        reverse("chemical_safety:create"),
        {"chemical_name": "Acetylene", "cas_number": "74-86-2", "storage_location": "Gas Cage B"},
    )
    assert r1.status_code == 302 and r2.status_code == 302
    chem_a = ChemicalRecord.objects.get(chemical_name="Diesel Fuel")
    chem_b = ChemicalRecord.objects.get(chemical_name="Acetylene")

    # Upload SDS and verify SHA-256 + private authenticated download proxy
    sds_file = SimpleUploadedFile("diesel_sds.pdf", b"%PDF-1.4\n%test sds", content_type="application/pdf")
    r_sds = client.post(
        reverse("chemical_safety:upload_sds", args=[chem_a.id]),
        {"revision": "Rev 02", "supplier": "Test Supplier", "file": sds_file},
    )
    assert r_sds.status_code == 302
    sds = SafetyDataSheet.objects.get(chemical=chem_a)
    assert len(sds.sha256) == 64

    dl = client.get(reverse("chemical_safety:download_sds", args=[sds.id]))
    assert dl.status_code == 200

    # Compatibility guardrail: claiming COMPATIBLE_PER_SDS without reference downgrades to INSUFFICIENT_DATA
    client.post(
        reverse("chemical_safety:add_compatibility", args=[chem_a.id]),
        {"chemical_b_id": str(chem_b.id), "verdict": "COMPATIBLE_PER_SDS", "reference_source": ""},
    )
    cr = ChemicalCompatibilityReview.objects.get(chemical_a=chem_a, chemical_b=chem_b)
    assert cr.verdict == ChemicalCompatibilityReview.Verdict.INSUFFICIENT_DATA

    # Engineer cannot approve chemical for use directly
    client.post(reverse("chemical_safety:transition", args=[chem_a.id]), {"target_status": "SUBMITTED"})
    client.post(reverse("chemical_safety:transition", args=[chem_a.id]), {"target_status": "HSE_REVIEW"})
    assert client.post(
        reverse("chemical_safety:transition", args=[chem_a.id]), {"target_status": "APPROVED_FOR_USE"}
    ).status_code == 403

    # Manager approves
    client.force_login(mgr)
    assert client.post(
        reverse("chemical_safety:transition", args=[chem_a.id]), {"target_status": "APPROVED_FOR_USE"}
    ).status_code == 302
    chem_a.refresh_from_db()
    assert chem_a.status == ChemicalRecord.Status.APPROVED_FOR_USE
    assert client.get(reverse("chemical_safety:export_excel")).status_code == 200
    assert client.get(reverse("chemical_safety:export_pdf")).content.startswith(b"%PDF")


def test_import_coshh_sds_command_idempotency_and_preserves_approval(tmp_path):
    from django.core.management import call_command

    mgr = CustomUser.objects.create_manager("mgr-coshh@test.local", "COSHH Mgr", "StrongPass!12345")
    # Create a tiny dummy PDF for Acetylene only to test attachment + deduplication
    (tmp_path / "F-HSE-053_Acetylene.pdf").write_bytes(b"%PDF-1.4\n%coshh acetylene test")

    call_command("import_coshh_sds", pdf_dir=str(tmp_path))
    assert ChemicalRecord.objects.count() == 20
    acetylene = ChemicalRecord.objects.get(chemical_name="Acetylene")
    assert acetylene.status == ChemicalRecord.Status.HSE_REVIEW
    assert acetylene.chemical_identifier == "F-HSE-053 Rev. 05"
    assert acetylene.sds_documents.count() == 1
    assert acetylene.sds_documents.first().review_status == SafetyDataSheet.ReviewStatus.PENDING_REVIEW

    # Manager approves Acetylene; re-running import must NOT overwrite status or duplicate SDS
    acetylene.status = ChemicalRecord.Status.APPROVED_FOR_USE
    acetylene.approved_by = mgr
    acetylene.save(update_fields=["status", "approved_by"])

    call_command("import_coshh_sds", pdf_dir=str(tmp_path))
    acetylene.refresh_from_db()
    assert ChemicalRecord.objects.count() == 20
    assert acetylene.status == ChemicalRecord.Status.APPROVED_FOR_USE
    assert acetylene.sds_documents.count() == 1
