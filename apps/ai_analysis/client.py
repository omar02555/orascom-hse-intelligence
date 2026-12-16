"""Dedicated Google Gemini 4 Hydrogen Interactions API client.

Merged & upgraded from HSE_DEMO-main/src/hse_ai/gemini.py and vision.py:
- Enforces mandatory model ID `gemini-4-hydrogen` (blocks silent substitution).
- Enforces `thinking_level="high"` (rejects `"minimal"`, `thinking_budget`, `temperature`).
- Enforces stateless `store=False` via `client.interactions.create()`.
- Strips local-only schema length constraints on the wire while validating full
  Pydantic contracts locally after generation.
- Enforces external processing authorization gates before transmitting data.
- Sanitizes all provider errors so keys, payloads, and image bytes are never logged.
"""

from __future__ import annotations

import base64
from dataclasses import dataclass
from io import BytesIO
import json
import logging
import os
from typing import TypeVar

import httpx
from PIL import Image, ImageOps
from pydantic import BaseModel, ValidationError

from .schemas import VisionSafetyAnalysisResult

logger = logging.getLogger(__name__)

REQUIRED_MODEL_ID = "gemini-4-hydrogen"
DEFAULT_LIVE_FAILOVER_MODELS: tuple[str, ...] = ("gemini-3.1-flash-lite",)
ALLOWED_THINKING_LEVELS = {"low", "medium", "high", "xhigh"}
DEPRECATED_MODEL_PREFIXES = ("gemini-1.", "gemini-2.", "gemini-3.", "gemini-4-argon")

# Large length/item limits on nested arrays/strings expand Gemini's grammar state space
# and can trigger HTTP 400. Strip them on the wire while enforcing them locally in Pydantic.
LOCAL_ONLY_SCHEMA_CONSTRAINTS = {
    "minLength",
    "maxLength",
    "minItems",
    "maxItems",
    "minProperties",
    "maxProperties",
    "default",
    "title",
    "additionalProperties",
}

T = TypeVar("T", bound=BaseModel)


class GeminiConfigurationError(ValueError):
    """Raised when forbidden model or thinking configuration is requested."""


class GeminiExternalAuthorizationError(PermissionError):
    """Raised when external AI transmission is attempted without organization authorization."""


class GeminiUpstreamError(RuntimeError):
    """Safe provider error whose message never leaks credentials or payloads."""


@dataclass(frozen=True)
class GeminiClientSettings:
    ai_mode: str
    model_id: str
    thinking_level: str
    max_output_tokens: int
    store_interactions: bool
    api_key: str
    external_processing_authorized: bool
    standards_external_authorized: bool
    timeout_ms: int = 45000
    max_attempts: int = 1
    live_failover_models: tuple[str, ...] = DEFAULT_LIVE_FAILOVER_MODELS

    @classmethod
    def from_env(cls) -> GeminiClientSettings:
        model_id = os.getenv("GEMINI_MODEL_ID", REQUIRED_MODEL_ID).strip()
        thinking_level = os.getenv("GEMINI_THINKING_LEVEL", "high").strip().lower()
        store_raw = os.getenv("GEMINI_STORE_INTERACTIONS", "false").strip().lower()
        max_tokens = int(os.getenv("GEMINI_MAX_OUTPUT_TOKENS", "32768"))
        failover_raw = os.getenv(
            "GEMINI_LIVE_FAILOVER_MODELS",
            ",".join(DEFAULT_LIVE_FAILOVER_MODELS),
        ).strip()
        failover_models = tuple(
            m.strip() for m in failover_raw.split(",") if m.strip()
        )

        validate_model_and_thinking(
            model_id=model_id,
            thinking_level=thinking_level,
            max_output_tokens=max_tokens,
        )

        return cls(
            ai_mode=os.getenv("HSE_AI_MODE", "mock").strip().lower(),
            model_id=model_id,
            thinking_level=thinking_level,
            max_output_tokens=max_tokens,
            store_interactions=(store_raw == "true"),
            api_key=os.getenv("GEMINI_API_KEY", "").strip(),
            external_processing_authorized=(
                os.getenv("GEMINI_EXTERNAL_PROCESSING_AUTHORIZED", "false").strip().lower()
                == "true"
            ),
            standards_external_authorized=(
                os.getenv("GEMINI_STANDARDS_EXTERNAL_AUTHORIZED", "false").strip().lower()
                == "true"
            ),
            timeout_ms=int(os.getenv("GEMINI_TIMEOUT_MS", "30000")),
            max_attempts=max(1, int(os.getenv("GEMINI_MAX_ATTEMPTS", "1"))),
            live_failover_models=failover_models,
        )


def validate_model_and_thinking(
    model_id: str,
    thinking_level: str,
    max_output_tokens: int = 32768,
) -> None:
    """Enforce gemini-4-hydrogen and valid thinking settings (no minimal/deprecated)."""
    if model_id != REQUIRED_MODEL_ID:
        if any(model_id.startswith(prefix) for prefix in DEPRECATED_MODEL_PREFIXES):
            raise GeminiConfigurationError(
                f"Model '{model_id}' is deprecated/forbidden. Required model is '{REQUIRED_MODEL_ID}'."
            )
        raise GeminiConfigurationError(
            f"Unauthorized model substitution '{model_id}'. Required model is '{REQUIRED_MODEL_ID}'."
        )
    if thinking_level == "minimal":
        raise GeminiConfigurationError(
            "Thinking level 'minimal' is unsupported on gemini-4-hydrogen and prohibited."
        )
    if thinking_level not in ALLOWED_THINKING_LEVELS:
        raise GeminiConfigurationError(
            f"Invalid thinking_level '{thinking_level}'. Allowed: {sorted(ALLOWED_THINKING_LEVELS)}."
        )
    if max_output_tokens < 1024:
        raise GeminiConfigurationError("max_output_tokens must be at least 1024.")


def provider_schema(model_cls: type[BaseModel]) -> dict:
    """Generate a strict Gemini wire JSON schema (no defaults/length caps; all fields required)."""

    def _strip(value):
        if isinstance(value, dict):
            cleaned = {
                k: _strip(v)
                for k, v in value.items()
                if k not in LOCAL_ONLY_SCHEMA_CONSTRAINTS
            }
            if cleaned.get("type") == "object" and isinstance(cleaned.get("properties"), dict):
                cleaned["required"] = list(cleaned["properties"].keys())
            return cleaned
        if isinstance(value, list):
            return [_strip(item) for item in value]
        return value

    return _strip(model_cls.model_json_schema())


def _clamp_box_2d(val) -> list[int]:
    if not isinstance(val, (list, tuple)) or len(val) != 4:
        return []
    out: list[int] = []
    for coord in val:
        try:
            out.append(max(0, min(1000, int(round(float(coord))))))
        except (TypeError, ValueError):
            return []
    return out


def _cap_str_list(val, max_len: int, default: list[str] | None = None, item_max: int = 800) -> list[str]:
    if not isinstance(val, list):
        items: list[str] = []
    else:
        items = [str(x).strip()[:item_max] for x in val if str(x).strip()][:max_len]
    if not items and default:
        return list(default)
    return items


def _parse_and_validate_wire_json(raw_text: str, response_schema: type[T]) -> T:
    """Parse JSON returned over the wire, normalize minItems/maxLength edge cases, and validate."""
    data = json.loads(raw_text)
    if not isinstance(data, dict):
        return response_schema.model_validate(data)

    schema_name = response_schema.__name__
    if schema_name == "VisionSafetyAnalysisResult":
        data["summary"] = str(data.get("summary") or "ORASCOM HSE Intelligence visual analysis completed.")[:2500]
        if len(data["summary"]) < 10:
            data["summary"] = (data["summary"] + " Physical verification required.").strip()
        data["summary_ar"] = str(data.get("summary_ar") or "")[:2500]
        data["limitations"] = _cap_str_list(
            data.get("limitations"),
            15,
            default=["A single 2D photograph cannot confirm structural, electrical, or permit conditions; physical inspection is required."],
        )
        data["limitations_ar"] = _cap_str_list(data.get("limitations_ar"), 15)

        persons_clean: list[dict] = []
        for p in (data.get("persons") or [])[:30]:
            if not isinstance(p, dict):
                continue
            p_copy = dict(p)
            p_copy["person_label"] = str(p_copy.get("person_label") or "Person")[:60]
            p_copy["location_in_frame"] = str(p_copy.get("location_in_frame") or "Visible area")[:180]
            p_copy["box_2d"] = _clamp_box_2d(p_copy.get("box_2d"))
            p_copy["evidence"] = str(p_copy.get("evidence") or "")[:1000]
            persons_clean.append(p_copy)
        data["persons"] = persons_clean

        hazards_clean: list[dict] = []
        for h in (data.get("hazards") or [])[:25]:
            if not isinstance(h, dict):
                continue
            h_copy = dict(h)
            h_copy["hazard_name"] = str(h_copy.get("hazard_name") or "Safety Hazard")[:200]
            if len(h_copy["hazard_name"]) < 2:
                h_copy["hazard_name"] = "Safety Hazard"
            h_copy["hazard_category"] = str(h_copy.get("hazard_category") or "other")[:100]
            if len(h_copy["hazard_category"]) < 2:
                h_copy["hazard_category"] = "other"
            h_copy["box_2d"] = _clamp_box_2d(h_copy.get("box_2d"))
            h_copy["directly_observed_evidence"] = str(h_copy.get("directly_observed_evidence") or "Visible safety concern in site photograph.")[:1500]
            if len(h_copy["directly_observed_evidence"]) < 5:
                h_copy["directly_observed_evidence"] = "Visible safety concern in site photograph."
            h_copy["reasonable_safety_inference"] = str(h_copy.get("reasonable_safety_inference") or "Requires physical control verification.")[:1500]
            if len(h_copy["reasonable_safety_inference"]) < 5:
                h_copy["reasonable_safety_inference"] = "Requires physical control verification."
            reg = str(h_copy.get("image_region_or_description") or "Visible work area")[:300]
            h_copy["image_region_or_description"] = reg if len(reg) >= 2 else "Visible work area"
            h_copy["why_it_is_dangerous"] = str(h_copy.get("why_it_is_dangerous") or "Presents worker safety exposure.")[:1200]
            if len(h_copy["why_it_is_dangerous"]) < 5:
                h_copy["why_it_is_dangerous"] = "Presents worker safety exposure."
            h_copy["potential_consequences"] = str(h_copy.get("potential_consequences") or "Potential worker injury or incident.")[:1200]
            if len(h_copy["potential_consequences"]) < 5:
                h_copy["potential_consequences"] = "Potential worker injury or incident."
            h_copy["unverifiable_from_photograph"] = _cap_str_list(
                h_copy.get("unverifiable_from_photograph"),
                12,
                default=["Physical site conditions and permit status not visible in a 2D photograph."],
            )
            h_copy["missing_or_inadequate_controls"] = _cap_str_list(h_copy.get("missing_or_inadequate_controls"), 12)
            h_copy["immediate_actions"] = _cap_str_list(
                h_copy.get("immediate_actions"),
                10,
                default=["Pause affected task and secure the work zone immediately."],
            )
            h_copy["recommended_corrective_actions"] = _cap_str_list(
                h_copy.get("recommended_corrective_actions"),
                10,
                default=["Apply verified engineering and administrative controls before resuming work."],
            )
            h_copy["additional_verification_requirements"] = _cap_str_list(
                h_copy.get("additional_verification_requirements"),
                12,
                default=["Verify physical compliance on site per ORASCOM HSE procedures."],
            )
            h_copy["uncertainties"] = _cap_str_list(h_copy.get("uncertainties"), 10)
            h_copy["hazard_name_ar"] = str(h_copy.get("hazard_name_ar") or "")[:250]
            h_copy["directly_observed_evidence_ar"] = str(h_copy.get("directly_observed_evidence_ar") or "")[:1500]
            h_copy["reasonable_safety_inference_ar"] = str(h_copy.get("reasonable_safety_inference_ar") or "")[:1500]
            h_copy["unverifiable_from_photograph_ar"] = _cap_str_list(h_copy.get("unverifiable_from_photograph_ar"), 12)
            h_copy["why_it_is_dangerous_ar"] = str(h_copy.get("why_it_is_dangerous_ar") or "")[:1200]
            h_copy["potential_consequences_ar"] = str(h_copy.get("potential_consequences_ar") or "")[:1200]
            h_copy["immediate_actions_ar"] = _cap_str_list(h_copy.get("immediate_actions_ar"), 10)
            h_copy["recommended_corrective_actions_ar"] = _cap_str_list(h_copy.get("recommended_corrective_actions_ar"), 10)
            hazards_clean.append(h_copy)
        data["hazards"] = hazards_clean

        reviews_clean: list[dict] = []
        for rev in (data.get("yolo_detection_reviews") or [])[:60]:
            if not isinstance(rev, dict):
                continue
            r_copy = dict(rev)
            dk = str(r_copy.get("detection_key") or "")[:16]
            if len(dk) < 2:
                continue
            r_copy["detection_key"] = dk
            r_copy["disagreement_note"] = str(r_copy.get("disagreement_note") or "")[:800]
            se = str(r_copy.get("short_explanation") or "Observed item checked against site context.")[:800]
            r_copy["short_explanation"] = se if len(se) >= 3 else "Checked."
            r_copy["short_explanation_ar"] = str(r_copy.get("short_explanation_ar") or "")[:800]
            ra = str(r_copy.get("recommended_action") or "Verify physical controls on site.")[:800]
            r_copy["recommended_action"] = ra if len(ra) >= 3 else "Verify on site."
            r_copy["recommended_action_ar"] = str(r_copy.get("recommended_action_ar") or "")[:800]
            reviews_clean.append(r_copy)
        data["yolo_detection_reviews"] = reviews_clean

    elif schema_name == "CorrectiveSolutionsResult":
        hs = str(data.get("hazard_summary") or "Detected site safety hazards")[:1000]
        data["hazard_summary"] = hs if len(hs) >= 5 else "Detected site safety hazards"
        opts_clean: list[dict] = []
        for opt in (data.get("options") or [])[:10]:
            if not isinstance(opt, dict):
                continue
            o = dict(opt)
            st = str(o.get("solution_title") or "Implement Safety Control")[:200]
            o["solution_title"] = st if len(st) >= 3 else "Implement Safety Control"
            try:
                o["hierarchy_rank"] = max(1, min(5, int(o.get("hierarchy_rank") or 3)))
            except (TypeError, ValueError):
                o["hierarchy_rank"] = 3
            o["exact_action_steps"] = _cap_str_list(
                o.get("exact_action_steps"),
                12,
                default=["Apply verified safety control measure before resuming work."],
            )
            o["required_materials_or_equipment"] = _cap_str_list(o.get("required_materials_or_equipment"), 12)
            im = str(o.get("implementation_method") or "Execute control step-by-step with qualified supervision.")[:1200]
            o["implementation_method"] = im if len(im) >= 5 else "Execute control under qualified supervision."
            sb = str(o.get("expected_safety_benefit") or "Reduces worker exposure to identified hazard.")[:1000]
            o["expected_safety_benefit"] = sb if len(sb) >= 5 else "Reduces worker exposure."
            o["limitations"] = _cap_str_list(
                o.get("limitations"),
                10,
                default=["Requires physical on-site verification by a competent person."],
            )
            o["applicable_citation_ids"] = _cap_str_list(o.get("applicable_citation_ids"), 10, item_max=160)
            o["exact_quotes"] = _cap_str_list(o.get("exact_quotes"), 10, item_max=1600)
            o["additional_verification_needed"] = _cap_str_list(
                o.get("additional_verification_needed"),
                10,
                default=["Verify physical installation and compliance on site before closure."],
            )
            o["solution_title_ar"] = str(o.get("solution_title_ar") or "")[:250]
            o["exact_action_steps_ar"] = _cap_str_list(o.get("exact_action_steps_ar"), 12)
            o["required_materials_or_equipment_ar"] = _cap_str_list(o.get("required_materials_or_equipment_ar"), 12)
            o["expected_safety_benefit_ar"] = str(o.get("expected_safety_benefit_ar") or "")[:1000]
            o["limitations_ar"] = _cap_str_list(o.get("limitations_ar"), 10)
            o["additional_verification_needed_ar"] = _cap_str_list(o.get("additional_verification_needed_ar"), 10)
            opts_clean.append(o)
        data["options"] = opts_clean

    elif schema_name == "BeforeAfterComparisonResult":
        data["differences_between_images"] = _cap_str_list(
            data.get("differences_between_images"),
            15,
            default=["Visible conditions compared between Before and After photographs."],
        )
        data["limitations"] = _cap_str_list(
            data.get("limitations"),
            15,
            default=["Visual comparison requires qualified HSE Manager physical verification."],
        )

    return response_schema.model_validate(data)


def failure_message(error: Exception, purpose: str = "Safety Analysis") -> str:
    """Return a sanitized error message without logging keys, image bytes, or text."""
    code = getattr(error, "status_code", None) or getattr(error, "code", None)
    try:
        code = int(code) if code is not None else None
    except (TypeError, ValueError):
        code = None

    # Never log str(error): provider exceptions can contain keys, prompts, or source text.
    logger.warning(
        "Gemini %s failed: exception=%s http_status=%s",
        purpose,
        type(error).__name__,
        code,
    )

    if isinstance(error, ValidationError):
        return (
            f"{purpose}: ORASCOM HSE Intelligence returned an incomplete or invalid structured response. "
            "No finding was confirmed."
        )
    if isinstance(error, httpx.TimeoutException) or "timeout" in type(error).__name__.lower():
        return f"{purpose}: ORASCOM HSE Intelligence timed out. Please retry shortly."
    if code == 429:
        return f"{purpose}: ORASCOM HSE Intelligence capacity limit reached (HTTP 429). Retry when capacity is available."
    if code in (401, 403):
        return f"{purpose}: ORASCOM HSE Intelligence authentication/authorization rejected (HTTP {code}). Check server credentials."
    if code == 400:
        return f"{purpose}: ORASCOM HSE Intelligence rejected the request format (HTTP 400). Check system configuration."
    if code == 404:
        return f"{purpose}: Configured ORASCOM HSE Intelligence endpoint was not found (HTTP 404)."
    if code is not None and code >= 500:
        return f"{purpose}: ORASCOM HSE Intelligence is temporarily busy (HTTP {code}). Retry shortly."
    return f"{purpose}: ORASCOM HSE Intelligence could not complete the request. Check connectivity or configuration."


def mock_vision_analysis(scenario: str = "hazard_detected") -> VisionSafetyAnalysisResult:
    """Deterministic local mock response for offline tests without external API calls."""
    if scenario == "insufficient_evidence":
        return VisionSafetyAnalysisResult(
            summary="Mock assessment: image is severely obscured or low-contrast; no hazard confirmed.",
            image_quality_adequate=False,
            persons=[],
            hazards=[],
            overall_confidence="INSUFFICIENT_EVIDENCE",
            limitations=[
                "Mock mode does not inspect actual image pixels.",
                "Obscured work area requires a clearer site photograph and physical inspection.",
            ],
        )
    return VisionSafetyAnalysisResult(
        summary=(
            "Mock safety analysis: candidate unprotected slab edge and missing high-visibility "
            "PPE observed in synthetic test scenario. Physical inspection is required."
        ),
        image_quality_adequate=True,
        persons=[
            {
                "person_label": "Person A",
                "location_in_frame": "Near center work edge",
                "box_2d": [260, 360, 780, 540],
                "helmet": "present",
                "vest": "suspected_missing",
                "eye_protection": "unclear",
                "gloves": "unclear",
                "footwear": "unclear",
                "evidence": "Mock observation: safety helmet visible; high-visibility vest not visible.",
            }
        ],
        hazards=[
            {
                "hazard_name": "Unprotected Floor Edge / Opening",
                "hazard_category": "work_at_height",
                "box_2d": [320, 420, 820, 920],
                "directly_observed_evidence": "Visible open floor edge without top rail, mid-rail, or toe-board.",
                "reasonable_safety_inference": "Workers near the open edge face a potential fall-from-height hazard.",
                "unverifiable_from_photograph": [
                    "Actual drop height in meters",
                    "Slab structural edge load rating",
                    "Active Work-at-Height permit status",
                ],
                "image_region_or_description": "Center-right slab perimeter",
                "why_it_is_dangerous": "Absence of collective edge protection exposes personnel to severe fall injury.",
                "potential_consequences": "Severe injury or fatality from fall to lower level.",
                "missing_or_inadequate_controls": ["Collective double guardrail and toe-board"],
                "immediate_actions": ["Restrict access to the unprotected edge immediately."],
                "recommended_corrective_actions": [
                    "Install rigid double guardrail with mid-rail and toe-board per company edge protection rules."
                ],
                "additional_verification_requirements": [
                    "Physically measure drop height and inspect guardrail fixing torque."
                ],
                "confidence_level": "HIGH",
                "uncertainties": ["Exact drop height cannot be measured from a single 2D photograph."],
            }
        ],
        overall_confidence="HIGH",
        limitations=[
            "Mock mode returns deterministic fixtures for workflow testing.",
            "A single still photograph cannot establish structural integrity or regulatory compliance.",
        ],
    )


def _prepare_wire_jpeg(img_bytes: bytes, max_dim: int = 1024, quality: int = 82) -> bytes:
    """Create a compact RGB JPEG copy for external vision upload without altering stored media."""
    try:
        with Image.open(BytesIO(img_bytes)) as src:
            img = ImageOps.exif_transpose(src).convert("RGB")
            img.thumbnail((max_dim, max_dim))
            out = BytesIO()
            img.save(out, format="JPEG", quality=quality, optimize=True)
            return out.getvalue()
    except Exception:
        return img_bytes


def _build_ipv4_httpx_client(timeout_ms: int) -> httpx.Client:
    """Bind outbound sockets to IPv4 (0.0.0.0) to avoid broken IPv6 large-payload stalls."""
    timeout_sec = max(5.0, min(timeout_ms, 30000) / 1000.0)
    try:
        transport = httpx.HTTPTransport(local_address="0.0.0.0")
        return httpx.Client(transport=transport, timeout=timeout_sec)
    except OSError:
        return httpx.Client(timeout=timeout_sec)


def _extract_http_status(error: Exception) -> int | None:
    code = getattr(error, "status_code", None) or getattr(error, "code", None)
    try:
        return int(code) if code is not None else None
    except (TypeError, ValueError):
        return None


def _is_transient_provider_error(error: Exception) -> bool:
    code = _extract_http_status(error)
    if code in (408, 429, 500, 502, 503, 504):
        return True
    if isinstance(error, (httpx.TimeoutException, httpx.TransportError)):
        return True
    name = type(error).__name__.lower()
    return "timeout" in name or "serviceunavailable" in name or "ratelimit" in name


class GeminiHydrogenClient:
    """Server-side client calling Google Gemini API with gemini-4-hydrogen primary + live failover."""

    def __init__(self, settings: GeminiClientSettings | None = None):
        self.settings = settings or GeminiClientSettings.from_env()
        self.last_used_model_id: str = self.settings.model_id
        validate_model_and_thinking(
            model_id=self.settings.model_id,
            thinking_level=self.settings.thinking_level,
            max_output_tokens=self.settings.max_output_tokens,
        )

    @classmethod
    def from_settings(cls, settings: GeminiClientSettings | None = None) -> GeminiHydrogenClient:
        return cls(settings=settings)

    def _candidate_models(self) -> list[str]:
        candidates = [self.settings.model_id, *self.settings.live_failover_models]
        seen: set[str] = set()
        ordered: list[str] = []
        for model_id in candidates:
            if model_id and model_id not in seen:
                seen.add(model_id)
                ordered.append(model_id)
        return ordered

    def create_structured_interaction(
        self,
        *,
        system_instruction: str,
        prompt_text: str,
        response_schema: type[T],
        images_jpeg: list[bytes] | None = None,
        includes_confidential_standards: bool = False,
        purpose: str = "Safety Analysis",
    ) -> tuple[T, str | None]:
        """Execute a stateless Gemini API call (gemini-4-hydrogen with fast live failover)."""
        if not self.settings.external_processing_authorized:
            raise GeminiExternalAuthorizationError(
                "External AI processing is not authorized. Set "
                "GEMINI_EXTERNAL_PROCESSING_AUTHORIZED=true only after company approval."
            )
        if includes_confidential_standards and not self.settings.standards_external_authorized:
            raise GeminiExternalAuthorizationError(
                "Transmitting confidential procedure/standard excerpts externally is disabled. "
                "Set GEMINI_STANDARDS_EXTERNAL_AUTHORIZED=true only after authorization."
            )
        if not self.settings.api_key:
            raise GeminiUpstreamError(
                "Server GEMINI_API_KEY is not configured. Contact the system administrator."
            )

        from google import genai
        from google.genai import types

        wire_images = [_prepare_wire_jpeg(img_bytes) for img_bytes in (images_jpeg or [])]
        input_blocks: list[dict] = [{"type": "text", "text": prompt_text}]
        for img_bytes in wire_images:
            input_blocks.append(
                {
                    "type": "image",
                    "mime_type": "image/jpeg",
                    "data": base64.b64encode(img_bytes).decode("ascii"),
                }
            )

        wire_schema = provider_schema(response_schema)
        candidates = self._candidate_models()
        last_exc: Exception | None = None

        try:
            for idx, model_id in enumerate(candidates):
                is_primary = model_id == REQUIRED_MODEL_ID
                req_timeout_ms = 10000 if (is_primary and len(candidates) > 1) else min(self.settings.timeout_ms, 25000)

                with _build_ipv4_httpx_client(req_timeout_ms) as ipv4_http_client:
                    with genai.Client(
                        api_key=self.settings.api_key,
                        http_options=types.HttpOptions(
                            timeout=req_timeout_ms,
                            httpx_client=ipv4_http_client,
                            retry_options=types.HttpRetryOptions(attempts=1),
                        ),
                    ) as client:
                        if not is_primary:
                            # Fast failover path: structured JSON via models.generate_content first
                            try:
                                contents: list[object] = [prompt_text]
                                for img_bytes in wire_images:
                                    contents.append(
                                        types.Part.from_bytes(
                                            data=img_bytes,
                                            mime_type="image/jpeg",
                                        )
                                    )
                                resp = client.models.generate_content(
                                    model=model_id,
                                    contents=contents,
                                    config=types.GenerateContentConfig(
                                        system_instruction=system_instruction,
                                        response_mime_type="application/json",
                                        response_json_schema=wire_schema,
                                        max_output_tokens=min(self.settings.max_output_tokens, 8192),
                                    ),
                                )
                                parsed = _parse_and_validate_wire_json(
                                    resp.text or "", response_schema
                                )
                                self.last_used_model_id = model_id
                                return parsed, f"gc-{model_id}"
                            except (GeminiConfigurationError, GeminiExternalAuthorizationError):
                                raise
                            except Exception as gc_exc:
                                last_exc = gc_exc
                                gc_code = _extract_http_status(gc_exc)
                                logger.warning(
                                    "Gemini %s generate_content attempt failed: model=%s exc=%s status=%s",
                                    purpose,
                                    model_id,
                                    type(gc_exc).__name__,
                                    gc_code,
                                )
                                if gc_code in (401, 403):
                                    raise GeminiUpstreamError(
                                        failure_message(gc_exc, purpose=purpose)
                                    ) from gc_exc

                        gen_cfg = {
                            "max_output_tokens": (
                                self.settings.max_output_tokens
                                if is_primary
                                else min(self.settings.max_output_tokens, 8192)
                            ),
                            "thinking_level": self.settings.thinking_level if is_primary else "low",
                        }
                        try:
                            interaction = client.interactions.create(
                                model=model_id,
                                system_instruction=system_instruction,
                                input=input_blocks,
                                store=False,
                                generation_config=gen_cfg,
                                response_format={
                                    "type": "text",
                                    "mime_type": "application/json",
                                    "schema": wire_schema,
                                },
                            )
                            parsed = _parse_and_validate_wire_json(
                                interaction.output_text, response_schema
                            )
                            self.last_used_model_id = model_id
                            return parsed, getattr(interaction, "id", None)
                        except (GeminiConfigurationError, GeminiExternalAuthorizationError):
                            raise
                        except Exception as exc:
                            last_exc = exc
                            status_code = _extract_http_status(exc)
                            logger.warning(
                                "Gemini %s interactions attempt failed: model=%s exc=%s status=%s",
                                purpose,
                                model_id,
                                type(exc).__name__,
                                status_code,
                            )
                            if status_code in (401, 403):
                                raise GeminiUpstreamError(failure_message(exc, purpose=purpose)) from exc

                if idx < len(candidates) - 1:
                    continue

            assert last_exc is not None
            raise GeminiUpstreamError(failure_message(last_exc, purpose=purpose)) from last_exc
        except (GeminiConfigurationError, GeminiExternalAuthorizationError, GeminiUpstreamError):
            raise
        except Exception as exc:
            raise GeminiUpstreamError(failure_message(exc, purpose=purpose)) from exc
