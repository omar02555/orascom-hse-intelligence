"""Resilient Pydantic v2 schemas for autonomous HAZID, HAZOP, and Risk Assessment studies."""

from __future__ import annotations

from typing import Any, Literal, get_args

from pydantic import BaseModel, Field, model_validator

EvidenceClass = Literal[
    "USER_PROVIDED",
    "EXTRACTED_FROM_DOCUMENT",
    "RETRIEVED_STANDARD_REFERENCE",
    "AI_ENGINEERING_INFERENCE",
    "ASSUMPTION_REQUIRING_CONFIRMATION",
    "INSUFFICIENT_INFORMATION",
]

_VALID_EVIDENCE = set(get_args(EvidenceClass))
_UNVERIFIED = "Not verified from supplied evidence — site confirmation required."


def _clamp_int(val: Any, low: int = 1, high: int = 6, default: int = 3) -> int:
    try:
        return max(low, min(high, int(val)))
    except (TypeError, ValueError):
        return default


def _str(val: Any, default: str = "", max_len: int | None = None) -> str:
    txt = str(val or "").strip() or default
    return txt[:max_len] if max_len else txt


def _str_list(val: Any, default: list[str]) -> list[str]:
    if isinstance(val, str):
        items = [line.strip() for line in val.splitlines() if line.strip()]
    elif isinstance(val, list):
        items = [str(x).strip() for x in val if str(x or "").strip()]
    else:
        items = []
    return items or list(default)


def _norm_evidence(val: Any) -> str:
    raw = str(val or "").strip().upper()
    return raw if raw in _VALID_EVIDENCE else "AI_ENGINEERING_INFERENCE"


class HazidRowSchema(BaseModel):
    h_no: str = Field(..., min_length=1, max_length=24)
    guideword: str = Field(..., min_length=1, max_length=120)
    hazard_category: str = Field(..., min_length=1, max_length=120)
    hazard_description: str = Field(..., min_length=1)
    source_location: str = Field(..., min_length=1, max_length=250)
    company_specific_source: str = Field(default="")
    possible_causes: str = Field(..., min_length=1)
    top_event: str = Field(..., min_length=1, max_length=250)
    consequences: str = Field(..., min_length=1)
    worst_credible_consequence: str = Field(default="")
    assess_for: str = Field(default="People, Assets, Environment, Reputation", max_length=120)
    mah: Literal["Yes", "No"] = "No"
    existing_controls: str = Field(..., min_length=1)
    barrier_type: str = Field(default="Prevention / Mitigation", max_length=120)
    initial_likelihood: int = Field(..., ge=1, le=6)
    initial_severity: int = Field(..., ge=1, le=6)
    current_likelihood: int = Field(..., ge=1, le=6)
    current_severity: int = Field(..., ge=1, le=6)
    recommendations: list[str] = Field(..., min_length=1)
    isd_opportunities: str = Field(default="")
    action_party: str = Field(..., min_length=1, max_length=150)
    residual_likelihood: int = Field(..., ge=1, le=6)
    residual_severity: int = Field(..., ge=1, le=6)
    remarks_evidence: str = Field(default="")
    evidence_classification: EvidenceClass = "AI_ENGINEERING_INFERENCE"

    @model_validator(mode="before")
    @classmethod
    def normalize_row(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        d = dict(data)
        d["h_no"] = _str(d.get("h_no"), "H-001", 24)
        d["guideword"] = _str(d.get("guideword"), "Operational Hazard", 120)
        d["hazard_category"] = _str(d.get("hazard_category"), "Process / Construction", 120)
        d["hazard_description"] = _str(d.get("hazard_description"), "Site hazard scenario")
        d["source_location"] = _str(d.get("source_location"), "Work Area", 250)
        d["possible_causes"] = _str(d.get("possible_causes"), "Operational / execution failure")
        d["top_event"] = _str(d.get("top_event"), "Loss of control", 250)
        d["consequences"] = _str(d.get("consequences"), "Injury or equipment damage")
        d["worst_credible_consequence"] = _str(d.get("worst_credible_consequence"), d["consequences"])
        d["assess_for"] = _str(d.get("assess_for"), "People, Assets, Environment, Reputation", 120)
        mah_raw = str(d.get("mah") or "").strip().lower()
        d["mah"] = "Yes" if mah_raw in ("yes", "true", "1", "y") else "No"
        d["existing_controls"] = _str(d.get("existing_controls"), _UNVERIFIED)
        d["barrier_type"] = _str(d.get("barrier_type"), "Prevention / Mitigation", 120)
        d["initial_likelihood"] = _clamp_int(d.get("initial_likelihood"), 1, 6, 3)
        d["initial_severity"] = _clamp_int(d.get("initial_severity"), 1, 6, 4)
        d["current_likelihood"] = _clamp_int(d.get("current_likelihood"), 1, 6, d["initial_likelihood"])
        d["current_severity"] = _clamp_int(d.get("current_severity"), 1, 6, d["initial_severity"])
        d["residual_likelihood"] = _clamp_int(d.get("residual_likelihood"), 1, 6, 2)
        d["residual_severity"] = _clamp_int(d.get("residual_severity"), 1, 6, d["initial_severity"])
        d["recommendations"] = _str_list(d.get("recommendations"), ["Verify safeguards before execution."])
        d["action_party"] = _str(d.get("action_party"), "Engineering", 150)
        d["evidence_classification"] = _norm_evidence(d.get("evidence_classification"))
        return d


class HazidStudyOutputSchema(BaseModel):
    executive_summary: str = Field(..., min_length=1)
    system_equipment_description: str = Field(default="")
    material_hazard_data: str = Field(default="")
    key_instrument_list: str = Field(default="")
    assumptions_and_limitations: list[str] = Field(default_factory=list)
    conclusions: str = Field(..., min_length=1)
    hazards: list[HazidRowSchema] = Field(..., min_length=1)

    @model_validator(mode="before")
    @classmethod
    def normalize_study(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        d = dict(data)
        d["executive_summary"] = _str(d.get("executive_summary"), "HAZID study summary.")
        d["system_equipment_description"] = _str(d.get("system_equipment_description"), "Facility systems and activities.")
        d["conclusions"] = _str(d.get("conclusions"), "Complete technical review before execution.")
        d["assumptions_and_limitations"] = _str_list(d.get("assumptions_and_limitations"), [])
        return d


class HazopNodeSchema(BaseModel):
    node_id: str = Field(..., min_length=1, max_length=32)
    description: str = Field(..., min_length=1, max_length=300)
    boundary_from: str = Field(default="", max_length=200)
    boundary_to: str = Field(default="", max_length=200)
    operating_mode: str = Field(default="Normal", max_length=100)
    design_intent: str = Field(..., min_length=1)
    expected_operating_conditions: str = Field(default="")
    drawing_number: str = Field(default="", max_length=120)
    drawing_revision: str = Field(default="", max_length=64)
    page_number: str = Field(default="", max_length=32)

    @model_validator(mode="before")
    @classmethod
    def normalize_node(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        d = dict(data)
        d["node_id"] = _str(d.get("node_id"), "N-001", 32)
        d["description"] = _str(d.get("description"), "Process Node", 300)
        d["boundary_from"] = _str(d.get("boundary_from"), "", 200)
        d["boundary_to"] = _str(d.get("boundary_to"), "", 200)
        d["operating_mode"] = _str(d.get("operating_mode"), "Normal", 100)
        d["design_intent"] = _str(d.get("design_intent"), "Maintain design flow and containment.")
        d["drawing_number"] = _str(d.get("drawing_number"), "", 120)
        d["drawing_revision"] = _str(d.get("drawing_revision"), "", 64)
        d["page_number"] = _str(d.get("page_number"), "", 32)
        return d


class HazopDeviationSchema(BaseModel):
    node_id: str = Field(..., min_length=1, max_length=32)
    deviation_id: str = Field(..., min_length=1, max_length=32)
    parameter: str = Field(..., min_length=1, max_length=80)
    guideword: str = Field(..., min_length=1, max_length=80)
    deviation: str = Field(..., min_length=1, max_length=160)
    design_intent: str = Field(..., min_length=1)
    causes: list[str] = Field(..., min_length=1)
    assess_for: str = Field(default="People, Assets, Environment, Reputation", max_length=120)
    consequences_unmitigated: str = Field(..., min_length=1)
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
    action_party: str = Field(..., min_length=1, max_length=150)
    supporting_pid_ref: str = Field(default="", max_length=150)
    page_number: str = Field(default="", max_length=32)
    evidence_assumptions: str = Field(default="")
    remarks: str = Field(default="")
    evidence_classification: EvidenceClass = "AI_ENGINEERING_INFERENCE"

    @model_validator(mode="before")
    @classmethod
    def normalize_dev(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        d = dict(data)
        d["node_id"] = _str(d.get("node_id"), "N-001", 32)
        d["deviation_id"] = _str(d.get("deviation_id"), "D-001", 32)
        d["parameter"] = _str(d.get("parameter"), "Flow", 80)
        d["guideword"] = _str(d.get("guideword"), "No", 80)
        d["deviation"] = _str(d.get("deviation"), f"{d['guideword']} {d['parameter']}", 160)
        d["design_intent"] = _str(d.get("design_intent"), "Maintain design process intent.")
        d["causes"] = _str_list(d.get("causes"), ["Control or isolation failure"])
        d["assess_for"] = _str(d.get("assess_for"), "People, Assets, Environment, Reputation", 120)
        d["consequences_unmitigated"] = _str(d.get("consequences_unmitigated"), "Process upset / loss of containment.")
        d["existing_safeguards"] = _str_list(d.get("existing_safeguards"), [_UNVERIFIED])
        d["recommendations"] = _str_list(d.get("recommendations"), ["Verify process safeguards and interlocks."])
        d["additional_safeguards"] = _str_list(d.get("additional_safeguards"), [])
        d["initial_likelihood"] = _clamp_int(d.get("initial_likelihood"), 1, 6, 3)
        d["initial_severity"] = _clamp_int(d.get("initial_severity"), 1, 6, 4)
        d["current_likelihood"] = _clamp_int(d.get("current_likelihood"), 1, 6, d["initial_likelihood"])
        d["current_severity"] = _clamp_int(d.get("current_severity"), 1, 6, d["initial_severity"])
        d["residual_likelihood"] = _clamp_int(d.get("residual_likelihood"), 1, 6, 2)
        d["residual_severity"] = _clamp_int(d.get("residual_severity"), 1, 6, d["initial_severity"])
        d["action_party"] = _str(d.get("action_party"), "Process Engineering", 150)
        d["supporting_pid_ref"] = _str(d.get("supporting_pid_ref"), "", 150)
        d["page_number"] = _str(d.get("page_number"), "", 32)
        d["evidence_classification"] = _norm_evidence(d.get("evidence_classification"))
        return d


class HazopStudyOutputSchema(BaseModel):
    executive_summary: str = Field(..., min_length=1)
    system_equipment_description: str = Field(default="")
    pnid_equipment: str = Field(default="")
    pnid_control_loops: str = Field(default="")
    assumptions_and_limitations: list[str] = Field(default_factory=list)
    conclusions: str = Field(..., min_length=1)
    nodes: list[HazopNodeSchema] = Field(..., min_length=1)
    deviations: list[HazopDeviationSchema] = Field(..., min_length=1)

    @model_validator(mode="before")
    @classmethod
    def normalize_study(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        d = dict(data)
        d["executive_summary"] = _str(d.get("executive_summary"), "HAZOP study summary.")
        d["system_equipment_description"] = _str(d.get("system_equipment_description"), "Process nodes and headers.")
        d["conclusions"] = _str(d.get("conclusions"), "Complete technical review before commissioning.")
        d["assumptions_and_limitations"] = _str_list(d.get("assumptions_and_limitations"), [])
        return d


class RiskScenarioSchema(BaseModel):
    risk_ref_no: str = Field(..., min_length=1, max_length=24)
    activity_step: str = Field(..., min_length=1, max_length=250)
    potential_hazard: str = Field(..., min_length=1)
    location: str = Field(default="", max_length=200)
    who_might_be_harmed: str = Field(..., min_length=1, max_length=250)
    causes: list[str] = Field(..., min_length=1)
    consequences: str = Field(..., min_length=1)
    existing_controls: str = Field(..., min_length=1)
    proposed_controls_with_standards: list[str] = Field(..., min_length=1)
    initial_likelihood: int = Field(..., ge=1, le=6)
    initial_severity: int = Field(..., ge=1, le=6)
    residual_likelihood: int = Field(..., ge=1, le=6)
    residual_severity: int = Field(..., ge=1, le=6)
    action_party: str = Field(..., min_length=1, max_length=150)
    evidence_references: str = Field(default="")
    assumptions_data_gaps: str = Field(default="")
    evidence_classification: EvidenceClass = "AI_ENGINEERING_INFERENCE"

    @model_validator(mode="before")
    @classmethod
    def normalize_scenario(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        d = dict(data)
        d["risk_ref_no"] = _str(d.get("risk_ref_no"), "#1", 24)
        d["activity_step"] = _str(d.get("activity_step"), "Site Construction Activity", 250)
        d["potential_hazard"] = _str(d.get("potential_hazard"), "Occupational / process safety hazard")
        d["location"] = _str(d.get("location"), "", 200)
        d["who_might_be_harmed"] = _str(d.get("who_might_be_harmed"), "Site workers and operators", 250)
        d["causes"] = _str_list(d.get("causes"), ["Inadequate hazard controls or execution deviation"])
        d["consequences"] = _str(d.get("consequences"), "Serious injury or asset damage")
        d["existing_controls"] = _str(d.get("existing_controls"), _UNVERIFIED)
        d["proposed_controls_with_standards"] = _str_list(
            d.get("proposed_controls_with_standards"),
            ["Implement engineered safeguards and PTW controls prior to work."],
        )
        d["initial_likelihood"] = _clamp_int(d.get("initial_likelihood"), 1, 6, 4)
        d["initial_severity"] = _clamp_int(d.get("initial_severity"), 1, 6, 4)
        d["residual_likelihood"] = _clamp_int(d.get("residual_likelihood"), 1, 6, 2)
        d["residual_severity"] = _clamp_int(d.get("residual_severity"), 1, 6, d["initial_severity"])
        d["action_party"] = _str(d.get("action_party"), "Site Construction & HSE", 150)
        d["evidence_classification"] = _norm_evidence(d.get("evidence_classification"))
        return d


class RiskAssessmentOutputSchema(BaseModel):
    executive_summary: str = Field(..., min_length=1)
    system_equipment_description: str = Field(default="")
    assumptions_and_limitations: list[str] = Field(default_factory=list)
    conclusions: str = Field(..., min_length=1)
    scenarios: list[RiskScenarioSchema] = Field(..., min_length=1)

    @model_validator(mode="before")
    @classmethod
    def normalize_ra(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        d = dict(data)
        d["executive_summary"] = _str(d.get("executive_summary"), "Semi-quantitative Risk Assessment summary.")
        d["system_equipment_description"] = _str(d.get("system_equipment_description"), "Project scope and activities.")
        d["conclusions"] = _str(d.get("conclusions"), "Confirm site safeguards prior to execution.")
        d["assumptions_and_limitations"] = _str_list(d.get("assumptions_and_limitations"), [])
        return d


class StudyQCValidationSchema(BaseModel):
    passed: bool = True
    duplicate_count: int = 0
    unsupported_control_flags: list[str] = Field(default_factory=list)
    severity_reduction_warnings: list[str] = Field(default_factory=list)
    missing_context_or_refs: list[str] = Field(default_factory=list)
    qc_summary: str = Field(default="Technical review required.")
