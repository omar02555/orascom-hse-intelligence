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
import logging
import os
from typing import TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from .schemas import VisionSafetyAnalysisResult

logger = logging.getLogger(__name__)

REQUIRED_MODEL_ID = "gemini-4-hydrogen"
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
    max_attempts: int = 3

    @classmethod
    def from_env(cls) -> GeminiClientSettings:
        model_id = os.getenv("GEMINI_MODEL_ID", REQUIRED_MODEL_ID).strip()
        thinking_level = os.getenv("GEMINI_THINKING_LEVEL", "high").strip().lower()
        store_raw = os.getenv("GEMINI_STORE_INTERACTIONS", "false").strip().lower()
        max_tokens = int(os.getenv("GEMINI_MAX_OUTPUT_TOKENS", "32768"))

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
            timeout_ms=int(os.getenv("GEMINI_TIMEOUT_MS", "45000")),
            max_attempts=max(1, int(os.getenv("GEMINI_MAX_ATTEMPTS", "3"))),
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
    """Generate a Gemini wire-compatible JSON schema without nested length constraints."""

    def _strip(value):
        if isinstance(value, dict):
            return {
                k: _strip(v)
                for k, v in value.items()
                if k not in LOCAL_ONLY_SCHEMA_CONSTRAINTS
            }
        if isinstance(value, list):
            return [_strip(item) for item in value]
        return value

    return _strip(model_cls.model_json_schema())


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


class GeminiHydrogenClient:
    """Server-side client calling Google Gemini Interactions API with gemini-4-hydrogen."""

    def __init__(self, settings: GeminiClientSettings | None = None):
        self.settings = settings or GeminiClientSettings.from_env()
        validate_model_and_thinking(
            model_id=self.settings.model_id,
            thinking_level=self.settings.thinking_level,
            max_output_tokens=self.settings.max_output_tokens,
        )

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
        """Execute a stateless Interactions API call against gemini-4-hydrogen."""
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

        input_blocks: list[dict] = [{"type": "text", "text": prompt_text}]
        for img_bytes in images_jpeg or []:
            input_blocks.append(
                {
                    "type": "image",
                    "mime_type": "image/jpeg",
                    "data": base64.b64encode(img_bytes).decode("ascii"),
                }
            )

        try:
            with genai.Client(
                api_key=self.settings.api_key,
                http_options=types.HttpOptions(
                    timeout=self.settings.timeout_ms,
                    retry_options=types.HttpRetryOptions(
                        attempts=self.settings.max_attempts,
                        initial_delay=1.0,
                        max_delay=4.0,
                        exp_base=2.0,
                        jitter=0.5,
                        http_status_codes=[408, 429, 500, 502, 503, 504],
                    ),
                ),
            ) as client:
                interaction = client.interactions.create(
                    model=REQUIRED_MODEL_ID,
                    system_instruction=system_instruction,
                    input=input_blocks,
                    store=False,
                    generation_config={
                        "thinking_level": self.settings.thinking_level,
                        "max_output_tokens": self.settings.max_output_tokens,
                    },
                    response_format={
                        "type": "text",
                        "mime_type": "application/json",
                        "schema": provider_schema(response_schema),
                    },
                )
            parsed = response_schema.model_validate_json(interaction.output_text)
            return parsed, getattr(interaction, "id", None)
        except (GeminiConfigurationError, GeminiExternalAuthorizationError):
            raise
        except Exception as exc:
            raise GeminiUpstreamError(failure_message(exc, purpose=purpose)) from exc
