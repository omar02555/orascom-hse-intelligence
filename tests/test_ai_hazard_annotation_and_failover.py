"""Tests for live Gemini failover, box_2d AI hazard rendering, and 3-column viewer RBAC."""

from __future__ import annotations

from io import BytesIO
import pytest
from PIL import Image, ImageDraw

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import Client
from django.urls import reverse

from apps.accounts.models import CustomUser
from apps.ai_analysis.client import (
    GeminiClientSettings,
    GeminiHydrogenClient,
    _parse_and_validate_wire_json,
    mock_vision_analysis,
    provider_schema,
)
from apps.ai_analysis.schemas import VisionSafetyAnalysisResult
from apps.ai_analysis.image_annotator import (
    build_ai_hazard_boxes_from_result,
    normalize_box_2d,
    render_ai_hazard_annotated_jpeg,
)
from apps.ai_analysis.procedure_retriever import retrieve_relevant_procedures
from apps.company_procedures.models import CompanyProcedure, ProcedureExcerpt, ProcedureRevision
from apps.observations.models import Activity


def _sample_site_photo() -> SimpleUploadedFile:
    buf = BytesIO()
    img = Image.new("RGB", (600, 450), color=(40, 80, 120))
    draw = ImageDraw.Draw(img)
    draw.rectangle([120, 80, 460, 380], fill=(220, 180, 60))
    img.save(buf, format="JPEG")
    return SimpleUploadedFile("scaffold_check.jpg", buf.getvalue(), content_type="image/jpeg")


def test_normalize_box_2d_and_render_ai_hazard_annotated_jpeg():
    assert normalize_box_2d([900, 800, 200, 100], 1000, 500) == (
        [100.0, 100.0, 800.0, 450.0],
        [0.1, 0.2, 0.8, 0.9],
    )
    assert normalize_box_2d([100, 100, 101, 101], 1000, 500) is None
    assert normalize_box_2d([10, 20], 1000, 500) is None

    mock_res = mock_vision_analysis("hazard_detected")
    boxes = build_ai_hazard_boxes_from_result(mock_res, 600, 450, lang="en")
    assert len(boxes) >= 1
    assert boxes[0]["box_id"] == "HZ-01"

    orig_bytes = _sample_site_photo().read()
    annotated_bytes = render_ai_hazard_annotated_jpeg(orig_bytes, boxes)
    assert annotated_bytes != orig_bytes
    with Image.open(BytesIO(annotated_bytes)) as rendered_img:
        assert rendered_img.size == (600, 450)


@pytest.mark.django_db
def test_procedure_retriever_includes_pending_even_when_one_active_exists():
    p_active = CompanyProcedure.objects.create(
        document_code="HSE-P-76",
        title="On-boarding & Training center",
        category="other",
    )
    r_active = ProcedureRevision.objects.create(
        procedure=p_active,
        revision_label="01",
        sha256="sha-active-hse-p-76",
        is_current_active=True,
        verification_status=ProcedureRevision.VerificationStatus.ACTIVE_CONTROLLED,
    )
    ProcedureExcerpt.objects.create(
        revision=r_active,
        page_number=1,
        content="New workers shall complete HSE site induction before entry.",
    )

    p_scaffold = CompanyProcedure.objects.create(
        document_code="HSE-P-11",
        title="Scaffolding",
        category="work_at_height",
    )
    r_scaffold = ProcedureRevision.objects.create(
        procedure=p_scaffold,
        revision_label="02",
        sha256="sha-pending-hse-p-11",
        is_current_active=False,
        verification_status=ProcedureRevision.VerificationStatus.PENDING_CONTROLLED_COPY_VERIFICATION,
    )
    ProcedureExcerpt.objects.create(
        revision=r_scaffold,
        page_number=4,
        content="All scaffolds require full decking, top guardrails, mid-rails, and toe-boards before climbing.",
    )

    # Strict mode still excludes pending
    strict_hits = retrieve_relevant_procedures(
        "scaffold guardrail decking", category="work_at_height", allow_pending_fallback=False
    )
    assert all(h["document_code"] != "HSE-P-11" for h in strict_hits)

    # Preview fallback includes HSE-P-11 alongside active procedures
    fallback_hits = retrieve_relevant_procedures(
        "scaffold guardrail decking", category="work_at_height", allow_pending_fallback=True
    )
    assert any(h["document_code"] == "HSE-P-11" for h in fallback_hits)


def test_candidate_models_order_preserves_hydrogen_first():
    settings = GeminiClientSettings(
        ai_mode="gemini",
        model_id="gemini-4-hydrogen",
        thinking_level="high",
        max_output_tokens=32768,
        store_interactions=False,
        api_key="test-key",
        external_processing_authorized=True,
        standards_external_authorized=False,
        live_failover_models=("gemini-3.1-flash-lite", "gemini-4-hydrogen"),
    )
    client = GeminiHydrogenClient(settings=settings)
    assert client._candidate_models() == ["gemini-4-hydrogen", "gemini-3.1-flash-lite"]


def test_strict_wire_schema_and_empty_metadata_normalization():
    wire = provider_schema(VisionSafetyAnalysisResult)
    assert "hazards" in wire["required"]
    assert "persons" in wire["required"]
    assert "'default'" not in str(wire)
    assert "'maxLength'" not in str(wire)
    assert "'minItems'" not in str(wire)

    # Emulates model returning a hazard whose unverifiable_from_photograph list was empty
    raw_json = """{
      "summary": "Worker climbing unguarded scaffold frame without helmet.",
      "image_quality_adequate": true,
      "persons": [],
      "hazards": [
        {
          "hazard_name": "Unguarded Scaffold Frame",
          "hazard_category": "work_at_height",
          "observation_kind": "UNSAFE_CONDITION",
          "box_2d": [100, 150, 880, 720],
          "directly_observed_evidence": "Missing guardrails and platform planks.",
          "reasonable_safety_inference": "High fall risk.",
          "unverifiable_from_photograph": [],
          "image_region_or_description": "Center scaffold",
          "why_it_is_dangerous": "Worker can fall from height.",
          "potential_consequences": "Severe injury.",
          "missing_or_inadequate_controls": [],
          "immediate_actions": [],
          "recommended_corrective_actions": [],
          "additional_verification_requirements": [],
          "confidence_level": "HIGH",
          "uncertainties": []
        }
      ],
      "yolo_detection_reviews": [],
      "overall_confidence": "HIGH",
      "limitations": []
    }"""
    parsed = _parse_and_validate_wire_json(raw_json, VisionSafetyAnalysisResult)
    assert len(parsed.hazards) == 1
    assert parsed.hazards[0].box_2d == [100, 150, 880, 720]
    assert len(parsed.hazards[0].unverifiable_from_photograph) >= 1
    assert len(parsed.hazards[0].immediate_actions) >= 1
    assert len(parsed.limitations) >= 1


@pytest.mark.django_db
def test_three_column_ai_annotated_viewer_and_rbac(strong_password, monkeypatch):
    call_command("seed_verified_standards")
    monkeypatch.setenv("HSE_AI_MODE", "gemini")
    monkeypatch.setenv("GEMINI_EXTERNAL_PROCESSING_AUTHORIZED", "true")
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")

    def _mock_interaction(self, **kwargs):
        if kwargs.get("purpose") == "Site Vision Safety Analysis":
            return mock_vision_analysis("hazard_detected"), "int-spatial-001"
        from apps.ai_analysis.corrective_action_generator import _local_hierarchy_solutions
        from apps.ai_analysis.schemas import DetectedHazardSchema

        return _local_hierarchy_solutions(
            DetectedHazardSchema(**mock_vision_analysis("hazard_detected").hazards[0].model_dump()),
            [],
            [],
        ), "int-corr-001"

    monkeypatch.setattr(GeminiHydrogenClient, "create_structured_interaction", _mock_interaction)

    mgr = CustomUser.objects.create_manager(
        email="mgr.3col@orascom.local", full_name="Manager 3Col", password=strong_password
    )
    eng = CustomUser.objects.create_user(
        email="eng.3col@orascom.local",
        full_name="Engineer 3Col",
        password=strong_password,
        created_by=mgr,
        must_change_password=False,
    )
    other_eng = CustomUser.objects.create_user(
        email="other.3col@orascom.local",
        full_name="Other Eng",
        password=strong_password,
        created_by=mgr,
        must_change_password=False,
    )

    c_eng = Client()
    assert c_eng.login(email="eng.3col@orascom.local", password=strong_password)
    resp = c_eng.post(
        reverse("observations:quick_scan"),
        {
            "photo": _sample_site_photo(),
            "work_location_text": "Ahmed Omar Hashem Station — Mezzanine Floor North",
        },
        follow=True,
    )
    assert resp.status_code == 200
    act = Activity.objects.get(engineer=eng)
    analysis = act.latest_analysis
    assert analysis is not None
    assert bool(analysis.ai_annotated_image)
    assert analysis.hazards.first().box_2d == [320, 420, 820, 920]

    # 2-pane viewer (Original | AI Hazard Annotated) without middle YOLO pane or model leaks
    assert b'id="anno-pane-original"' in resp.content
    assert b'id="anno-pane-annotated"' not in resp.content
    assert b"YOLO Object Detection" not in resp.content
    assert b'id="anno-pane-ai-annotated"' in resp.content
    lowered = resp.content.lower()
    assert b"gemini" not in lowered
    assert b"hydrogen" not in lowered

    # Owner & Manager can download AI annotated image; unrelated engineer is blocked (403)
    ai_img_url = reverse("observations:ai_annotated_image", kwargs={"pk": act.id})
    assert c_eng.get(ai_img_url).status_code == 200

    c_mgr = Client()
    assert c_mgr.login(email="mgr.3col@orascom.local", password=strong_password)
    assert c_mgr.get(ai_img_url).status_code == 200

    c_other = Client()
    assert c_other.login(email="other.3col@orascom.local", password=strong_password)
    assert c_other.get(ai_img_url).status_code == 403

    # Detection JSON exposes ai_annotated_image_url & ai_hazard_boxes
    det_json = c_eng.get(reverse("observations:detection_data", kwargs={"pk": act.id})).json()
    assert det_json["ai_annotated_image_url"] == ai_img_url
    assert len(det_json["ai_hazard_boxes"]) >= 1
