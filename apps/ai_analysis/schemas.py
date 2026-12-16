"""Strict Pydantic v2 structured output contracts for ORASCOM HSE Intelligence analysis.

- Anonymous Person A/B labels only (never facial recognition or worker identity).
- Explicit separation of directly observed evidence, reasonable safety inference,
  and conditions unverifiable from a still photograph.
- Never declares compliance from visual appearance alone.
- Hierarchy-of-Controls corrective solution options (aiming for >= 5 safe distinct options).
- Optional Arabic (_ar) fields populated for seamless EN/AR rendering.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

PPEStatus = Literal["present", "suspected_missing", "unclear", "not_applicable"]

ConfidenceLevel = Literal["HIGH", "MEDIUM", "LOW", "INSUFFICIENT_EVIDENCE"]

ObservationKind = Literal["UNSAFE_CONDITION", "UNSAFE_ACT", "PPE_DEFICIENCY", "UNCERTAIN"]

DetectionClassification = Literal[
    "CONFIRMED_HAZARD",
    "POTENTIAL_HAZARD",
    "PPE_ISSUE",
    "DETECTED_OBJECT",
]

YOLOAgreement = Literal["AGREES", "DISAGREES_FALSE_POSITIVE", "UNCERTAIN"]

ControlCategory = Literal[
    "ELIMINATION",
    "SUBSTITUTION",
    "ENGINEERING",
    "ADMINISTRATIVE",
    "TEMPORARY_RISK_REDUCTION",
    "LONG_TERM_PREVENTIVE",
    "PPE",
]

PermanenceType = Literal["TEMPORARY", "PERMANENT"]
CostDifficultyLevel = Literal["LOW", "MEDIUM", "HIGH", "VARIES_BY_SITE"]

BeforeAfterAssessmentCode = Literal[
    "VISUALLY_ADDRESSED",
    "PARTIALLY_ADDRESSED",
    "NOT_VISUALLY_ADDRESSED",
    "INSUFFICIENT_EVIDENCE",
    "FURTHER_PHYSICAL_VERIFICATION_REQUIRED",
]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PersonPPEObservation(StrictModel):
    """Anonymous image-local PPE observation (never identifies a worker)."""

    person_label: str = Field(
        max_length=60,
        description="Anonymous image-local label such as Person A or Person B, never an identity.",
    )
    location_in_frame: str = Field(max_length=180)
    box_2d: list[int] = Field(
        default_factory=list,
        max_length=4,
        description="2D bounding box [ymin, xmin, ymax, xmax] normalized 0-1000 enclosing this person on the image.",
    )
    helmet: PPEStatus
    vest: PPEStatus
    eye_protection: PPEStatus
    gloves: PPEStatus
    footwear: PPEStatus
    evidence: str = Field(max_length=1000)


class DetectedHazardSchema(StrictModel):
    hazard_name: str = Field(min_length=2, max_length=200)
    hazard_category: str = Field(min_length=2, max_length=100)
    observation_kind: ObservationKind = "UNSAFE_CONDITION"
    box_2d: list[int] = Field(
        default_factory=list,
        max_length=4,
        description="2D bounding box [ymin, xmin, ymax, xmax] normalized 0-1000 enclosing this hazard region on the image.",
    )
    directly_observed_evidence: str = Field(min_length=5, max_length=1500)
    reasonable_safety_inference: str = Field(min_length=5, max_length=1500)
    unverifiable_from_photograph: list[str] = Field(min_length=1, max_length=12)
    image_region_or_description: str = Field(min_length=2, max_length=300)
    why_it_is_dangerous: str = Field(min_length=5, max_length=1200)
    potential_consequences: str = Field(min_length=5, max_length=1200)
    missing_or_inadequate_controls: list[str] = Field(default_factory=list, max_length=12)
    immediate_actions: list[str] = Field(min_length=1, max_length=10)
    recommended_corrective_actions: list[str] = Field(min_length=1, max_length=10)
    additional_verification_requirements: list[str] = Field(min_length=1, max_length=12)
    confidence_level: ConfidenceLevel
    uncertainties: list[str] = Field(default_factory=list, max_length=10)
    # Optional bilingual Egyptian site Arabic fields
    hazard_name_ar: str = Field(default="", max_length=250)
    directly_observed_evidence_ar: str = Field(default="", max_length=1500)
    reasonable_safety_inference_ar: str = Field(default="", max_length=1500)
    unverifiable_from_photograph_ar: list[str] = Field(default_factory=list, max_length=12)
    why_it_is_dangerous_ar: str = Field(default="", max_length=1200)
    potential_consequences_ar: str = Field(default="", max_length=1200)
    immediate_actions_ar: list[str] = Field(default_factory=list, max_length=10)
    recommended_corrective_actions_ar: list[str] = Field(default_factory=list, max_length=10)


class YOLODetectionReviewSchema(StrictModel):
    """AI cross-review of an existing YOLO detection box (never fabricates coordinates)."""

    detection_key: str = Field(min_length=2, max_length=16)
    classification: DetectionClassification
    yolo_agreement: YOLOAgreement
    disagreement_note: str = Field(default="", max_length=800)
    short_explanation: str = Field(min_length=3, max_length=800)
    short_explanation_ar: str = Field(default="", max_length=800)
    recommended_action: str = Field(min_length=3, max_length=800)
    recommended_action_ar: str = Field(default="", max_length=800)
    severity_band: Literal["CRITICAL", "HIGH", "MEDIUM", "LOW"] = "LOW"


class VisionSafetyAnalysisResult(StrictModel):
    summary: str = Field(min_length=10, max_length=2500)
    image_quality_adequate: bool
    persons: list[PersonPPEObservation] = Field(default_factory=list, max_length=30)
    hazards: list[DetectedHazardSchema] = Field(default_factory=list, max_length=25)
    yolo_detection_reviews: list[YOLODetectionReviewSchema] = Field(default_factory=list, max_length=60)
    overall_confidence: ConfidenceLevel
    limitations: list[str] = Field(min_length=1, max_length=15)
    summary_ar: str = Field(default="", max_length=2500)
    limitations_ar: list[str] = Field(default_factory=list, max_length=15)


class CorrectiveOptionSchema(StrictModel):
    solution_title: str = Field(min_length=3, max_length=200)
    control_category: ControlCategory
    hierarchy_rank: int = Field(ge=1, le=5)
    exact_action_steps: list[str] = Field(min_length=1, max_length=12)
    required_materials_or_equipment: list[str] = Field(default_factory=list, max_length=12)
    implementation_method: str = Field(min_length=5, max_length=1200)
    expected_safety_benefit: str = Field(min_length=5, max_length=1000)
    limitations: list[str] = Field(min_length=1, max_length=10)
    relative_cost_level: CostDifficultyLevel
    implementation_difficulty: CostDifficultyLevel
    temporary_or_permanent: PermanenceType
    applicable_citation_ids: list[str] = Field(default_factory=list, max_length=10)
    exact_quotes: list[str] = Field(default_factory=list, max_length=10)
    additional_verification_needed: list[str] = Field(min_length=1, max_length=10)
    # Optional bilingual Egyptian site Arabic fields
    solution_title_ar: str = Field(default="", max_length=250)
    exact_action_steps_ar: list[str] = Field(default_factory=list, max_length=12)
    required_materials_or_equipment_ar: list[str] = Field(default_factory=list, max_length=12)
    expected_safety_benefit_ar: str = Field(default="", max_length=1000)
    limitations_ar: list[str] = Field(default_factory=list, max_length=10)
    additional_verification_needed_ar: list[str] = Field(default_factory=list, max_length=10)


class CorrectiveSolutionsResult(StrictModel):
    hazard_summary: str = Field(min_length=5, max_length=1000)
    options: list[CorrectiveOptionSchema] = Field(min_length=1, max_length=10)
    fewer_than_five_justification: str | None = Field(default=None, max_length=1000)


class QuotedEvidenceSelection(StrictModel):
    citation_id: str = Field(min_length=1, max_length=120)
    exact_quote: str = Field(min_length=15, max_length=1600)


class GroundedQuoteSelectionResult(StrictModel):
    actions: list[QuotedEvidenceSelection] = Field(max_length=8)


class BeforeAfterComparisonResult(StrictModel):
    original_hazard: str = Field(min_length=5, max_length=1000)
    visible_before_condition: str = Field(min_length=5, max_length=1500)
    reported_action_taken: str = Field(min_length=2, max_length=1500)
    visible_after_condition: str = Field(min_length=5, max_length=1500)
    differences_between_images: list[str] = Field(min_length=1, max_length=15)
    remaining_visible_hazards: list[str] = Field(default_factory=list, max_length=15)
    new_potential_hazards: list[str] = Field(default_factory=list, max_length=15)
    missing_evidence: list[str] = Field(default_factory=list, max_length=15)
    recommended_further_action: list[str] = Field(default_factory=list, max_length=15)
    ai_assessment: BeforeAfterAssessmentCode
    confidence_level: ConfidenceLevel
    limitations: list[str] = Field(min_length=1, max_length=15)
    differences_between_images_ar: list[str] = Field(default_factory=list, max_length=15)
    remaining_visible_hazards_ar: list[str] = Field(default_factory=list, max_length=15)
    recommended_further_action_ar: list[str] = Field(default_factory=list, max_length=15)
