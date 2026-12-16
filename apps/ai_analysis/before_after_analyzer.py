"""Before / After photograph comparison engine (Gemini 4 Hydrogen + local pixel-diff engine)."""

from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO

import numpy as np
from PIL import Image

from .client import (
    GeminiClientSettings,
    GeminiHydrogenClient,
    GeminiUpstreamError,
    REQUIRED_MODEL_ID,
)
from .prompts import BEFORE_AFTER_SYSTEM_PROMPT
from .schemas import BeforeAfterComparisonResult


@dataclass(frozen=True)
class BeforeAfterOutcome:
    result: BeforeAfterComparisonResult
    model_id: str
    execution_mode: str
    upstream_warning: str = ""


def _local_before_after_compare(
    *,
    before_bytes: bytes,
    after_bytes: bytes,
    original_hazard: str,
    reported_action_taken: str,
) -> BeforeAfterComparisonResult:
    with Image.open(BytesIO(before_bytes)) as b_img:
        b_small = np.asarray(b_img.convert("RGB").resize((128, 128)), dtype=np.float32)
        b_size = b_img.size
    with Image.open(BytesIO(after_bytes)) as a_img:
        a_small = np.asarray(a_img.convert("RGB").resize((128, 128)), dtype=np.float32)
        a_size = a_img.size

    mean_abs_diff = float(np.mean(np.abs(b_small - a_small)))

    if mean_abs_diff < 1.5:
        assessment = "NOT_VISUALLY_ADDRESSED"
        diffs = [
            f"Before and After images show minimal visual change (mean pixel delta={mean_abs_diff:.2f}/255)."
        ]
        remaining = [f"Original condition '{original_hazard}' appears unchanged in the After photograph."]
        further = ["Verify actual field corrective work was executed and capture a clear After photograph."]
    elif mean_abs_diff > 95.0:
        assessment = "INSUFFICIENT_EVIDENCE"
        diffs = [
            f"Large scene shift detected between photographs (mean delta={mean_abs_diff:.2f}/255); framing or location may differ."
        ]
        remaining = ["Cannot confirm whether the After photo depicts the exact same hazard location."]
        further = ["Re-capture After photograph from the same angle and reference landmarks, then verify physically."]
    else:
        assessment = "FURTHER_PHYSICAL_VERIFICATION_REQUIRED"
        diffs = [
            f"Visible scene change recorded between Before ({b_size[0]}x{b_size[1]}) and After ({a_size[0]}x{a_size[1]}) photographs (delta={mean_abs_diff:.2f}/255)."
        ]
        remaining = ["Physical strength, anchorage torque, electrical de-energization, and permit closure cannot be verified from photographs."]
        further = ["Qualified HSE Manager must inspect physical installation and confirm closure."]

    return BeforeAfterComparisonResult(
        original_hazard=original_hazard,
        visible_before_condition=f"Before photograph ({b_size[0]}x{b_size[1]}px) documenting: {original_hazard}",
        reported_action_taken=reported_action_taken,
        visible_after_condition=f"After photograph ({a_size[0]}x{a_size[1]}px) submitted following reported action.",
        differences_between_images=diffs,
        remaining_visible_hazards=remaining,
        new_potential_hazards=[],
        missing_evidence=[
            "Physical measurement / torque / load-rating / continuity test records cannot be inferred from photos."
        ],
        recommended_further_action=further,
        ai_assessment=assessment,
        confidence_level="MEDIUM",
        limitations=[
            "Executed by local offline comparison engine.",
            "Visual comparison never establishes structural strength, installation quality, or regulatory compliance.",
        ],
    )


def compare_before_after_photos(
    *,
    before_bytes: bytes,
    after_bytes: bytes,
    original_hazard: str,
    reported_action_taken: str,
) -> BeforeAfterOutcome:
    settings = GeminiClientSettings.from_env()
    upstream_warning = ""
    if (
        settings.ai_mode == "gemini"
        and settings.external_processing_authorized
        and settings.api_key
    ):
        client = GeminiHydrogenClient(settings=settings)
        prompt = (
            f"Compare the FIRST image (BEFORE) and SECOND image (AFTER).\n"
            f"- Original Hazard: {original_hazard}\n"
            f"- Reported Action Taken: {reported_action_taken}\n"
        )
        try:
            result, _ = client.create_structured_interaction(
                system_instruction=BEFORE_AFTER_SYSTEM_PROMPT,
                prompt_text=prompt,
                response_schema=BeforeAfterComparisonResult,
                images_jpeg=[before_bytes, after_bytes],
                includes_confidential_standards=False,
                purpose="Before / After Comparison",
            )
            return BeforeAfterOutcome(
                result=result,
                model_id=REQUIRED_MODEL_ID,
                execution_mode="GEMINI_4_HYDROGEN_LIVE",
            )
        except GeminiUpstreamError as exc:
            upstream_warning = str(exc)

    local_res = _local_before_after_compare(
        before_bytes=before_bytes,
        after_bytes=after_bytes,
        original_hazard=original_hazard,
        reported_action_taken=reported_action_taken,
    )
    if upstream_warning:
        notice = (
            f"Upstream notice (ORASCOM HSE Intelligence): {upstream_warning} "
            "Interim ORASCOM HSE Intelligence local comparison was generated; re-run analysis shortly."
        )
        local_res = local_res.model_copy(
            update={"limitations": [notice, *list(local_res.limitations)][:15]}
        )
    return BeforeAfterOutcome(
        result=local_res,
        model_id=REQUIRED_MODEL_ID,
        execution_mode="LOCAL_OFFLINE_ENGINE",
        upstream_warning=upstream_warning,
    )
