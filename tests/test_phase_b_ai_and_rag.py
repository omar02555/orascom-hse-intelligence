"""Phase B tests: Local ingestion, standards retrieval, AI safety analysis, and role-split DTOs."""

from __future__ import annotations

from io import BytesIO
import pytest
from PIL import Image, ImageDraw

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import Client
from django.urls import reverse

from apps.accounts.models import CustomUser
from apps.ai_analysis.models import AIAnalysis, CorrectiveSolution, DetectedHazard
from apps.ai_analysis.serializers import (
    build_engineer_activity_payload,
    build_manager_activity_payload,
)
from apps.company_procedures.models import CompanyProcedure, ProcedureExcerpt, ProcedureRevision
from apps.observations.models import Activity


def _make_site_photo(color=(45, 95, 80), size=(400, 300)) -> SimpleUploadedFile:
    buf = BytesIO()
    img = Image.new("RGB", size, color=color)
    draw = ImageDraw.Draw(img)
    draw.rectangle([40, 40, 260, 220], fill=(235, 200, 75))
    img.save(buf, format="JPEG")
    return SimpleUploadedFile("site.jpg", buf.getvalue(), content_type="image/jpeg")


def _make_dark_blank_photo() -> SimpleUploadedFile:
    buf = BytesIO()
    Image.new("RGB", (200, 200), color=(2, 2, 2)).save(buf, format="JPEG")
    return SimpleUploadedFile("dark.jpg", buf.getvalue(), content_type="image/jpeg")


@pytest.mark.django_db
def test_procedure_ingestion_pending_approval_and_standards_seed(strong_password):
    call_command("seed_verified_standards")
    call_command("ingest_orascom_procedures", limit=2)

    assert ProcedureRevision.objects.count() == 2
    assert ProcedureRevision.objects.filter(is_current_active=True).count() == 0
    assert ProcedureExcerpt.objects.count() > 0

    mgr = CustomUser.objects.create_manager(
        email="mgr@orascom.local", full_name="Manager", password=strong_password
    )
    rev = ProcedureRevision.objects.first()
    c = Client()
    assert c.login(email="mgr@orascom.local", password=strong_password)

    # Requires acknowledgement checkbox
    fail_resp = c.post(
        reverse("company_procedures:approve_revision", kwargs={"rev_id": rev.id}),
        {"verified_revision": "03"},
    )
    assert fail_resp.status_code == 302
    rev.refresh_from_db()
    assert rev.is_current_active is False

    # Valid approval activates revision
    ok_resp = c.post(
        reverse("company_procedures:approve_revision", kwargs={"rev_id": rev.id}),
        {"verified_revision": "03", "acknowledged": "on"},
    )
    assert ok_resp.status_code == 302
    rev.refresh_from_db()
    assert rev.is_current_active is True
    assert rev.verification_status == ProcedureRevision.VerificationStatus.ACTIVE_CONTROLLED


@pytest.mark.django_db
def test_photo_analysis_role_split_hides_citations_from_engineer(strong_password):
    call_command("seed_verified_standards")
    mgr = CustomUser.objects.create_manager(
        email="mgr@orascom.local", full_name="HSE Manager", password=strong_password
    )
    eng = CustomUser.objects.create_user(
        email="eng@orascom.local",
        full_name="HSE Engineer",
        password=strong_password,
        created_by=mgr,
        must_change_password=False,
    )

    eng_client = Client()
    assert eng_client.login(email="eng@orascom.local", password=strong_password)

    # Invalid file rejected
    bad_upload = SimpleUploadedFile("bad.txt", b"not-an-image", content_type="text/plain")
    bad_resp = eng_client.post(
        reverse("observations:workspace"),
        {
            "photo": bad_upload,
            "analysis_type": "CONSTRUCTION_SITE_PHOTO",
            "title": "Invalid upload test",
        },
    )
    assert bad_resp.status_code == 400

    # Valid floor-opening photo triggers analysis + >= 5 corrective options
    resp = eng_client.post(
        reverse("observations:workspace"),
        {
            "photo": _make_site_photo(),
            "analysis_type": "UNSAFE_CONDITION",
            "title": "Unprotected floor opening near staircase",
            "description": "Open slab hole without guardrail or cover",
            "work_location_text": "Level 2 West Wing",
        },
        follow=True,
    )
    assert resp.status_code == 200
    act = Activity.objects.get(engineer=eng)
    assert act.status == Activity.Status.ANALYSIS_COMPLETED
    analysis = act.latest_analysis
    assert analysis is not None
    assert analysis.model_id == "gemini-4-hydrogen"
    assert analysis.thinking_level == "high"
    assert analysis.solutions.count() >= 5
    assert analysis.references.count() >= 1

    # Backend serializer strips all technical citations from Engineer payload
    eng_payload = build_engineer_activity_payload(act)
    assert "references" not in eng_payload
    assert b"MANAGER-ONLY TECHNICAL REFERENCE TRAIL" not in resp.content
    assert b"1926.501" not in resp.content

    # Manager payload and view contain full verified technical references
    mgr_payload = build_manager_activity_payload(act)
    assert len(mgr_payload["references"]) >= 1
    mgr_client = Client()
    assert mgr_client.login(email="mgr@orascom.local", password=strong_password)
    mgr_resp = mgr_client.get(reverse("observations:detail", kwargs={"pk": act.id}))
    assert mgr_resp.status_code == 200
    assert b"MANAGER-ONLY TECHNICAL REFERENCE TRAIL" in mgr_resp.content
    assert b"1926.501" in mgr_resp.content
    assert b"gemini" not in resp.content.lower()
    assert b"hydrogen" not in resp.content.lower()
    assert b"gemini" not in mgr_resp.content.lower()
    assert b"hydrogen" not in mgr_resp.content.lower()


@pytest.mark.django_db
def test_unclear_low_contrast_image_triggers_needs_clarification(strong_password):
    mgr = CustomUser.objects.create_manager(
        email="mgr@orascom.local", full_name="HSE Manager", password=strong_password
    )
    eng = CustomUser.objects.create_user(
        email="eng@orascom.local",
        full_name="HSE Engineer",
        password=strong_password,
        created_by=mgr,
        must_change_password=False,
    )
    c = Client()
    assert c.login(email="eng@orascom.local", password=strong_password)
    c.post(
        reverse("observations:workspace"),
        {
            "photo": _make_dark_blank_photo(),
            "analysis_type": "CONSTRUCTION_SITE_PHOTO",
            "title": "Dark blurry area check",
        },
    )
    act = Activity.objects.get(engineer=eng)
    assert act.status == Activity.Status.NEEDS_CLARIFICATION
    assert act.latest_analysis.image_quality_adequate is False
    assert act.latest_analysis.overall_confidence == "INSUFFICIENT_EVIDENCE"


@pytest.mark.django_db
def test_upstream_gemini_503_falls_back_gracefully_and_supports_retry(strong_password, monkeypatch):
    from apps.ai_analysis.client import (
        GeminiHydrogenClient,
        GeminiUpstreamError,
        mock_vision_analysis,
    )

    call_command("seed_verified_standards")
    mgr = CustomUser.objects.create_manager(
        email="mgr503@orascom.local", full_name="HSE Manager", password=strong_password
    )
    eng = CustomUser.objects.create_user(
        email="eng503@orascom.local",
        full_name="HSE Engineer",
        password=strong_password,
        created_by=mgr,
        must_change_password=False,
    )
    other_eng = CustomUser.objects.create_user(
        email="other503@orascom.local",
        full_name="Other Engineer",
        password=strong_password,
        created_by=mgr,
        must_change_password=False,
    )

    monkeypatch.setenv("HSE_AI_MODE", "gemini")
    monkeypatch.setenv("GEMINI_EXTERNAL_PROCESSING_AUTHORIZED", "true")
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")

    def _raise_503(self, **kwargs):
        raise GeminiUpstreamError(
            "Site Vision Safety Analysis: Google Gemini is temporarily unavailable (HTTP 503). Retry shortly."
        )

    monkeypatch.setattr(GeminiHydrogenClient, "create_structured_interaction", _raise_503)

    c = Client()
    assert c.login(email="eng503@orascom.local", password=strong_password)
    resp = c.post(
        reverse("observations:workspace"),
        {
            "photo": _make_site_photo(),
            "analysis_type": "UNSAFE_CONDITION",
            "title": "Exposed cable near wet walkway",
            "description": "Damaged cable jacket near puddle",
        },
        follow=True,
    )
    assert resp.status_code == 200
    act = Activity.objects.get(engineer=eng)
    assert act.status == Activity.Status.NEEDS_CLARIFICATION
    first_analysis = act.latest_analysis
    assert first_analysis is not None
    assert first_analysis.execution_mode == AIAnalysis.ExecutionMode.LOCAL_OFFLINE_ENGINE
    assert first_analysis.solutions.count() >= 5
    assert any("Upstream notice" in lim for lim in first_analysis.limitations)
    assert b"Re-run ORASCOM HSE Intelligence Analysis" in resp.content
    assert b"gemini" not in resp.content.lower()
    assert b"hydrogen" not in resp.content.lower()

    other_client = Client()
    assert other_client.login(email="other503@orascom.local", password=strong_password)
    forbidden = other_client.post(
        reverse("observations:retry_analysis", kwargs={"pk": act.id})
    )
    assert forbidden.status_code == 403

    def _succeed_live(self, **kwargs):
        return mock_vision_analysis("hazard_detected"), "int-live-123"

    monkeypatch.setattr(GeminiHydrogenClient, "create_structured_interaction", _succeed_live)
    retry_resp = c.post(
        reverse("observations:retry_analysis", kwargs={"pk": act.id}),
        follow=True,
    )
    assert retry_resp.status_code == 200
    act.refresh_from_db()
    assert act.ai_analyses.count() == 2
    latest = act.latest_analysis
    assert latest.execution_mode == AIAnalysis.ExecutionMode.GEMINI_4_HYDROGEN_LIVE
    assert latest.interaction_id == "int-live-123"
    assert act.status == Activity.Status.ANALYSIS_COMPLETED
    assert b"Re-run ORASCOM HSE Intelligence Analysis" not in retry_resp.content
