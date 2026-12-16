"""Tests for merged HSE_DEMO-main Python modules upgraded for ORASCOM HSE."""

from __future__ import annotations

from io import BytesIO
import pytest
from PIL import Image
from PIL.TiffImagePlugin import IFDRational

from apps.ai_analysis.client import (
    GeminiClientSettings,
    GeminiConfigurationError,
    GeminiExternalAuthorizationError,
    GeminiHydrogenClient,
    REQUIRED_MODEL_ID,
    failure_message,
    mock_vision_analysis,
    provider_schema,
    validate_model_and_thinking,
)
from apps.ai_analysis.schemas import VisionSafetyAnalysisResult
from apps.ai_analysis.validators import (
    CitationSourceRecord,
    verify_quotes_against_sources,
)
from apps.company_procedures.retrieval import (
    RetrievableExcerpt,
    lexical_bm25_retrieve,
)
from apps.observations.image_normalizer import (
    PhotoValidationError,
    normalize_photo,
)


def test_normalize_photo_strips_exif_and_rejects_invalid_bytes():
    img = Image.new("RGB", (600, 400), color=(20, 90, 70))
    exif = img.getexif()
    exif[0x010F] = "SensitiveCameraMake"
    exif[0x0112] = 6  # Orientation 90 deg CW (verifies exif_transpose)
    exif[0x8825] = {1: "N", 2: (IFDRational(30, 1), IFDRational(0, 1), IFDRational(0, 1))}
    buf = BytesIO()
    img.save(buf, format="JPEG", exif=exif)

    normalized = normalize_photo(buf.getvalue())
    assert normalized.width == 400
    assert normalized.height == 600
    assert len(normalized.sha256) == 64

    with Image.open(BytesIO(normalized.jpeg_bytes)) as clean_img:
        assert len(clean_img.getexif()) == 0

    with pytest.raises(PhotoValidationError):
        normalize_photo(b"not-a-valid-image")

    with pytest.raises(PhotoValidationError):
        normalize_photo(b"")


def test_gemini_client_enforces_hydrogen_high_thinking_and_auth_gate():
    assert REQUIRED_MODEL_ID == "gemini-4-hydrogen"

    with pytest.raises(GeminiConfigurationError):
        validate_model_and_thinking("gemini-3.1-flash-lite", "high")

    with pytest.raises(GeminiConfigurationError):
        validate_model_and_thinking("gemini-4-hydrogen", "minimal")

    settings = GeminiClientSettings(
        ai_mode="gemini",
        model_id="gemini-4-hydrogen",
        thinking_level="high",
        max_output_tokens=32768,
        store_interactions=False,
        api_key="dummy-never-logged",
        external_processing_authorized=False,
        standards_external_authorized=False,
    )
    client = GeminiHydrogenClient(settings=settings)
    with pytest.raises(GeminiExternalAuthorizationError):
        client.create_structured_interaction(
            system_instruction="Test",
            prompt_text="Test",
            response_schema=VisionSafetyAnalysisResult,
        )

    mock_res = mock_vision_analysis("hazard_detected")
    assert mock_res.hazards[0].directly_observed_evidence
    assert mock_res.hazards[0].unverifiable_from_photograph

    wire_schema = provider_schema(VisionSafetyAnalysisResult)
    serialized = str(wire_schema)
    assert "'maxLength'" not in serialized
    assert "'minItems'" not in serialized

    safe_err = failure_message(RuntimeError("sk-secret-key-leak-test"), purpose="Vision")
    assert "sk-secret-key-leak-test" not in safe_err


def test_retrieval_respects_approval_and_citation_validator_rejects_fabricated_quotes():
    excerpts = [
        RetrievableExcerpt(
            citation_id="cit-approved-1",
            document_code="HSE-P-10",
            title="Fall Protection & Working at Heights",
            revision="04",
            page=8,
            category="work_at_height",
            text="Top guardrail height shall be 1.1m +/- 50mm with mid-rail and toe-board.",
            approved=True,
        ),
        RetrievableExcerpt(
            citation_id="cit-pending-1",
            document_code="HSE-P-75",
            title="Protection of Holes and Voids",
            revision="03",
            page=5,
            category="work_at_height",
            text="Pending unverified hole protection excerpt.",
            approved=False,
        ),
    ]

    approved_only = lexical_bm25_retrieve(excerpts, "guardrail hole fall protection", include_pending=False)
    assert [e.citation_id for e in approved_only] == ["cit-approved-1"]

    with_pending = lexical_bm25_retrieve(excerpts, "guardrail hole fall protection", include_pending=True)
    assert len(with_pending) == 2

    sources = [
        CitationSourceRecord(
            citation_id="cit-approved-1",
            document_code="HSE-P-10",
            title="Fall Protection & Working at Heights",
            revision="04",
            page=8,
            text=excerpts[0].text,
            approved=True,
        )
    ]

    good = verify_quotes_against_sources(
        [{"citation_id": "cit-approved-1", "exact_quote": "Top guardrail height shall be 1.1m +/- 50mm"}],
        sources,
    )
    assert len(good.verified) == 1
    assert good.abstained is False

    fabricated = verify_quotes_against_sources(
        [{"citation_id": "cit-approved-1", "exact_quote": "Fabricated clause 99.9 says 5 meters."}],
        sources,
    )
    assert fabricated.verified == []
    assert fabricated.abstained is True
    assert fabricated.rejected_count == 1
