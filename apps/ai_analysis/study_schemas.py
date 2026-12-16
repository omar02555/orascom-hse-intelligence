"""Strict Pydantic v2 schemas for autonomous HAZID, HAZOP, and Risk Assessment studies."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

EvidenceClass = Literal[
    "USER_PROVIDED",
    "EXTRACTED_FROM_DOCUMENT",
    "RETRIEVED_STANDARD_REFERENCE",
    "AI_ENGINEERING_INFERENCE",
    "ASSUMPTION_REQUIRING_CONFIRMATION",
    "INSUFFICIENT_INFORMATION",
]


class HazidRowSchema(BaseModel):
    h_no: str = Field(..., min_length=2, max_length=24)
    guideword: str = Field(..., min_length=2, max_length=120)
    hazard_category: str = Field(..., min_length=2, max_length=120)
    hazard_description: str = Field(..., min_length=10)
    source_location: str = Field(..., min_length=2, max_length=250)
    company_specific_source: str = Field(default="")
    possible_causes: str = Field(..., min_length=5)
    top_event: str = Field(..., min_length=3, max_length=250)
    consequences: str = Field(..., min_length=5)
    worst_credible_consequence: str = Field(..., min_length=5)
    assess_for: str = Field(default="People, Assets, Environment, Reputation", max_length=120)
    mah: Literal["Yes", "No"] = "No"
    existing_controls: str = Field(..., min_length=5)
    barrier_type: str = Field(default="Prevention / Mitigation", max_length=120)
    initial_likelihood: int = Field(..., ge=1, le=6)
    initial_severity: int = Field(..., ge=1, le=6)
    current_likelihood: int = Field(..., ge=1, le=6)
    current_severity: int = Field(..., ge=1, le=6)
    recommendations: list[str] = Field(..., min_length=1)
    isd_opportunities: str = Field(default="")
    action_party: str = Field(..., min_length=2, max_length=150)
    residual_likelihood: int = Field(..., ge=1, le=6)
    residual_severity: int = Field(..., ge=1, le=6)
    remarks_evidence: str = Field(default="")
    evidence_classification: EvidenceClass = "AI_ENGINEERING_INFERENCE"


class HazidStudyOutputSchema(BaseModel):
    executive_summary: str = Field(..., min_length=30)
    system_equipment_description: str = Field(..., min_length=20)
    material_hazard_data: str = Field(default="")
    key_instrument_list: str = Field(default="")
    assumptions_and_limitations: list[str] = Field(default_factory=list)
    conclusions: str = Field(..., min_length=20)
    hazards: list[HazidRowSchema] = Field(..., min_length=6)


class HazopNodeSchema(BaseModel):
    node_id: str = Field(..., min_length=2, max_length=32)
    description: str = Field(..., min_length=5, max_length=300)
    boundary_from: str = Field(default="", max_length=200)
    boundary_to: str = Field(default="", max_length=200)
    operating_mode: str = Field(default="Normal", max_length=100)
    design_intent: str = Field(..., min_length=10)
    expected_operating_conditions: str = Field(default="")
    drawing_number: str = Field(default="", max_length=120)
    drawing_revision: str = Field(default="", max_length=64)
    page_number: str = Field(default="", max_length=32)


class HazopDeviationSchema(BaseModel):
    node_id: str = Field(..., min_length=2, max_length=32)
    deviation_id: str = Field(..., min_length=2, max_length=32)
    parameter: str = Field(..., min_length=2, max_length=80)
    guideword: str = Field(..., min_length=2, max_length=80)
    deviation: str = Field(..., min_length=3, max_length=160)
    design_intent: str = Field(..., min_length=10)
    causes: list[str] = Field(..., min_length=1)
    assess_for: str = Field(default="People, Assets, Environment, Reputation", max_length=120)
    consequences_unmitigated: str = Field(..., min_length=10)
    mah_candidate: bool = False
    existing_safeguards: list[str] = Field(..., min_length=1)
    recommendations: list[str] = Field(..., min_length=1)
    additional_safeguards: list[str] = Field(default_factory=list)
    initial_likelihood: int = Field(..., ge=1, le=6)
    initial_severity: int = Field(..., ge=1, le=6)
    current_likelihood: int = Field(..., ge=1, le=6)
    current_severity: int = Field(..., ge=1, le=6)
    residual_likelihood: int = Field(..., ge=1, le=6)
    residual_severity: int = Field(..., ge=1, le=6)
    action_party: str = Field(..., min_length=2, max_length=150)
    supporting_pid_ref: str = Field(default="", max_length=150)
    page_number: str = Field(default="", max_length=32)
    evidence_assumptions: str = Field(default="")
    remarks: str = Field(default="")
    evidence_classification: EvidenceClass = "AI_ENGINEERING_INFERENCE"


class HazopStudyOutputSchema(BaseModel):
    executive_summary: str = Field(..., min_length=30)
    system_equipment_description: str = Field(..., min_length=20)
    pnid_equipment: str = Field(default="")
    pnid_control_loops: str = Field(default="")
    assumptions_and_limitations: list[str] = Field(default_factory=list)
    conclusions: str = Field(..., min_length=20)
    nodes: list[HazopNodeSchema] = Field(..., min_length=2)
    deviations: list[HazopDeviationSchema] = Field(..., min_length=6)


class RiskScenarioSchema(BaseModel):
    risk_ref_no: str = Field(..., min_length=1, max_length=24)
    activity_step: str = Field(..., min_length=3, max_length=250)
    potential_hazard: str = Field(..., min_length=10)
    location: str = Field(default="", max_length=200)
    who_might_be_harmed: str = Field(..., min_length=3, max_length=250)
    causes: list[str] = Field(..., min_length=1)
    consequences: str = Field(..., min_length=10)
    existing_controls: str = Field(..., min_length=5)
    proposed_controls_with_standards: list[str] = Field(..., min_length=1)
    initial_likelihood: int = Field(..., ge=1, le=6)
    initial_severity: int = Field(..., ge=1, le=6)
    residual_likelihood: int = Field(..., ge=1, le=6)
    residual_severity: int = Field(..., ge=1, le=6)
    action_party: str = Field(..., min_length=2, max_length=150)
    evidence_references: str = Field(default="")
    assumptions_data_gaps: str = Field(default="")
    evidence_classification: EvidenceClass = "AI_ENGINEERING_INFERENCE"


class RiskAssessmentOutputSchema(BaseModel):
    executive_summary: str = Field(..., min_length=30)
    system_equipment_description: str = Field(..., min_length=20)
    assumptions_and_limitations: list[str] = Field(default_factory=list)
    conclusions: str = Field(..., min_length=20)
    scenarios: list[RiskScenarioSchema] = Field(..., min_length=6)


class StudyQCValidationSchema(BaseModel):
    passed: bool = True
    duplicate_count: int = 0
    unsupported_control_flags: list[str] = Field(default_factory=list)
    severity_reduction_warnings: list[str] = Field(default_factory=list)
    missing_context_or_refs: list[str] = Field(default_factory=list)
    qc_summary: str = Field(..., min_length=10)
