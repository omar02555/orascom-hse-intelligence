"""Corrective solution generator producing 5+ genuinely distinct safe options."""

from __future__ import annotations

from dataclasses import dataclass
import json

from .client import GeminiClientSettings, GeminiHydrogenClient, GeminiUpstreamError
from .prompts import CORRECTIVE_ACTION_SYSTEM_PROMPT
from .schemas import CorrectiveSolutionsResult, DetectedHazardSchema
from .validators import CitationSourceRecord, verify_quotes_against_sources


@dataclass(frozen=True)
class CorrectivePlanOutcome:
    result: CorrectiveSolutionsResult
    verified_citations: list[dict]
    rejected_citations_count: int


def _local_hierarchy_solutions(
    hazard: DetectedHazardSchema,
    proc_refs: list[dict],
    std_refs: list[dict],
) -> CorrectiveSolutionsResult:
    """Generate 6 distinct, safe, non-overlapping Hierarchy-of-Controls options offline."""
    cat = hazard.hazard_category.lower()
    citation_ids = [r["citation_id"] for r in proc_refs if r.get("approved")][:2]
    exact_quotes = [r["text"][:220] for r in proc_refs if r.get("approved") and len(r.get("text", "")) >= 15][:2]

    if cat == "work_at_height":
        options = [
            {
                "solution_title": "Eliminate Work-at-Height / Pre-Assemble at Ground Level",
                "control_category": "ELIMINATION",
                "hierarchy_rank": 1,
                "exact_action_steps": [
                    "Evaluate relocating assembly, finishing, or edge-adjacent tasks to grade level before lifting.",
                    "Close off unnecessary slab access until permanent floor/wall elements are installed.",
                ],
                "required_materials_or_equipment": ["Ground-level fabrication jigs", "Barricade signage"],
                "implementation_method": "Perform fabrication/installation at ground level or schedule slab pour/permanent closure prior to trade entry.",
                "expected_safety_benefit": "Completely removes worker exposure to the fall hazard.",
                "limitations": ["Not feasible where structural geometry requires in-situ elevated work."],
                "relative_cost_level": "MEDIUM",
                "implementation_difficulty": "MEDIUM",
                "temporary_or_permanent": "PERMANENT",
                "applicable_citation_ids": citation_ids,
                "exact_quotes": exact_quotes,
                "additional_verification_needed": ["Engineering confirmation of pre-assembly lifting points."],
            },
            {
                "solution_title": "Install Collective Double Guardrail & Toe-Board System",
                "control_category": "ENGINEERING",
                "hierarchy_rank": 3,
                "exact_action_steps": [
                    "Erect rigid top guardrail, intermediate mid-rail, and toe-board along the entire open edge.",
                    "Ensure vertical gaps do not exceed procedural limits and torque-check all couplers/anchors.",
                ],
                "required_materials_or_equipment": ["Scaffold tube/post stanchions", "Double couplers", "Toe-boards"],
                "implementation_method": "Anchor engineered collective edge protection across the exposed perimeter before permitting adjacent trades.",
                "expected_safety_benefit": "Provides continuous passive collective fall protection without relying on individual tie-off.",
                "limitations": ["Requires competent-person torque and load-resistance verification."],
                "relative_cost_level": "MEDIUM",
                "implementation_difficulty": "LOW",
                "temporary_or_permanent": "PERMANENT",
                "applicable_citation_ids": citation_ids,
                "exact_quotes": exact_quotes,
                "additional_verification_needed": ["Physically verify guardrail height, anchor pull-out strength, and coupler torque."],
            },
            {
                "solution_title": "Install Engineered Secured Hole Cover or Steel Plate",
                "control_category": "ENGINEERING",
                "hierarchy_rank": 3,
                "exact_action_steps": [
                    "Cover floor opening with structural-grade timber/plywood on battens or engineered steel plate overlapping all sides.",
                    "Fix positively against displacement and stencil 'Warning - Hole Below' clearly.",
                ],
                "required_materials_or_equipment": ["Structural plywood/steel plate", "Timber battens/welded lugs", "Stencil paint"],
                "implementation_method": "Mechanically secure cover rated for expected foot or vehicle traffic and log hole ID.",
                "expected_safety_benefit": "Prevents both personnel falls and dropped-object exposure to lower levels.",
                "limitations": ["Must be designed by a qualified engineer if vehicles or plant traverse the opening."],
                "relative_cost_level": "LOW",
                "implementation_difficulty": "LOW",
                "temporary_or_permanent": "PERMANENT",
                "applicable_citation_ids": citation_ids,
                "exact_quotes": exact_quotes,
                "additional_verification_needed": ["Verify actual board thickness/steel grade and mechanical anchorage."],
            },
            {
                "solution_title": "Establish Hard Exclusion Zone & Temporary Watch Control",
                "control_category": "TEMPORARY_RISK_REDUCTION",
                "hierarchy_rank": 4,
                "exact_action_steps": [
                    "Erect rigid hard barricades set back from the hazard edge immediately while permanent barriers are erected.",
                    "Post bilingual warning signage and restrict access to barrier-installation crew only.",
                ],
                "required_materials_or_equipment": ["Hard crowd/safety barriers", "Warning signage"],
                "implementation_method": "Temporary stop-gap control strictly during active installation of permanent guardrails/covers.",
                "expected_safety_benefit": "Immediately isolates non-essential personnel from the unprotected drop.",
                "limitations": ["Temporary measure only; does not replace physical edge protection for ongoing work."],
                "relative_cost_level": "LOW",
                "implementation_difficulty": "LOW",
                "temporary_or_permanent": "TEMPORARY",
                "applicable_citation_ids": citation_ids,
                "exact_quotes": exact_quotes,
                "additional_verification_needed": ["Confirm setback distance and barricade stability on site."],
            },
            {
                "solution_title": "Enforce Work-at-Height Permit, Daily Hole Inspection & STARRT Briefing",
                "control_category": "ADMINISTRATIVE",
                "hierarchy_rank": 4,
                "exact_action_steps": [
                    "Issue/verify Work-at-Height permit and conduct pre-task STARRT briefing covering edge controls.",
                    "Assign a nominated inspector to log daily edge/hole cover integrity.",
                ],
                "required_materials_or_equipment": ["Daily inspection sheet", "Permit register"],
                "implementation_method": "Administrative control ensuring controls remain intact across shift changes and material deliveries.",
                "expected_safety_benefit": "Prevents unauthorized barrier removal and detects damage early.",
                "limitations": ["Administrative controls alone cannot arrest a fall; must pair with engineering barriers."],
                "relative_cost_level": "LOW",
                "implementation_difficulty": "LOW",
                "temporary_or_permanent": "PERMANENT",
                "applicable_citation_ids": citation_ids,
                "exact_quotes": exact_quotes,
                "additional_verification_needed": ["Verify daily inspection log entries and permit sign-off."],
            },
            {
                "solution_title": "Provide Certified Full-Body Fall-Arrest Harness with Engineered Anchor",
                "control_category": "PPE",
                "hierarchy_rank": 5,
                "exact_action_steps": [
                    "Equip barrier-installation workers with inspected full-body harness and shock-absorbing lanyard tied to a certified anchor.",
                    "Inspect dorsal D-ring, snap hooks, and webbing before donning; verify rescue plan readiness.",
                ],
                "required_materials_or_equipment": ["Inspected full-body harness", "Energy-absorbing lanyard / SRL", "Certified anchor"],
                "implementation_method": "Mandatory last-line personal fall arrest during barrier erection or where collective edges cannot yet be closed.",
                "expected_safety_benefit": "Arrests a fall and limits arrest forces when collective protection is temporarily incomplete.",
                "limitations": ["Requires certified anchorage capacity and pre-arranged suspension-trauma rescue plan."],
                "relative_cost_level": "MEDIUM",
                "implementation_difficulty": "MEDIUM",
                "temporary_or_permanent": "TEMPORARY",
                "applicable_citation_ids": citation_ids,
                "exact_quotes": exact_quotes,
                "additional_verification_needed": ["Verify anchorage engineering capacity and monthly harness inspection tag."],
            },
        ]
    else:
        options = [
            {
                "solution_title": f"Eliminate Exposure to {hazard.hazard_name}",
                "control_category": "ELIMINATION",
                "hierarchy_rank": 1,
                "exact_action_steps": [
                    f"Remove the hazard source ({hazard.hazard_name}) or de-energize/isolate equipment completely before work continues.",
                    "Relocate personnel outside the affected work envelope until the hazardous condition is removed.",
                ],
                "required_materials_or_equipment": ["Lockout/isolation locks or physical removal equipment"],
                "implementation_method": "Eliminate the hazardous energy, defective tool, or physical obstruction at the source.",
                "expected_safety_benefit": "Removes the root physical hazard rather than relying on worker behavior.",
                "limitations": ["May require temporary work pause or engineering re-sequencing."],
                "relative_cost_level": "MEDIUM",
                "implementation_difficulty": "MEDIUM",
                "temporary_or_permanent": "PERMANENT",
                "applicable_citation_ids": citation_ids,
                "exact_quotes": exact_quotes,
                "additional_verification_needed": ["Verify complete source removal/isolation on site."],
            },
            {
                "solution_title": "Substitute Defective / High-Risk Equipment with Certified Safe Alternative",
                "control_category": "SUBSTITUTION",
                "hierarchy_rank": 2,
                "exact_action_steps": [
                    "Tag out and remove defective, uncertified, or improvised gear from the work zone.",
                    "Replace with factory-certified, quarterly color-coded equipment or lower-voltage/safer tooling.",
                ],
                "required_materials_or_equipment": ["RED defective tag", "Certified replacement equipment"],
                "implementation_method": "Swap non-compliant or damaged equipment for inspected, specification-compliant units.",
                "expected_safety_benefit": "Reduces failure probability at the hardware level.",
                "limitations": ["Depends on site store availability of certified replacements."],
                "relative_cost_level": "MEDIUM",
                "implementation_difficulty": "LOW",
                "temporary_or_permanent": "PERMANENT",
                "applicable_citation_ids": citation_ids,
                "exact_quotes": exact_quotes,
                "additional_verification_needed": ["Verify inspection color code and 3rd-party test certificate."],
            },
            {
                "solution_title": "Implement Physical Engineering Barriers, Guards, or Circuit Protection",
                "control_category": "ENGINEERING",
                "hierarchy_rank": 3,
                "exact_action_steps": [
                    "Install fixed guards, hard barricades, GFCI protection, shoring, or elevated cable hangers as applicable.",
                    "Test protective devices and secure physical barriers against accidental displacement.",
                ],
                "required_materials_or_equipment": ["Rigid barriers/guards", "GFCI / protective hardware", "Signage"],
                "implementation_method": "Physically separate workers from the hazard energy path using engineered safeguards.",
                "expected_safety_benefit": "Provides reliable passive protection independent of continuous supervision.",
                "limitations": ["Requires physical testing (e.g., GFCI trip test, structural torque check) to confirm effectiveness."],
                "relative_cost_level": "MEDIUM",
                "implementation_difficulty": "MEDIUM",
                "temporary_or_permanent": "PERMANENT",
                "applicable_citation_ids": citation_ids,
                "exact_quotes": exact_quotes,
                "additional_verification_needed": ["Perform functional test / competent-person sign-off."],
            },
            {
                "solution_title": "Temporary Exclusion Zone & Immediate Stop-Work Containment",
                "control_category": "TEMPORARY_RISK_REDUCTION",
                "hierarchy_rank": 4,
                "exact_action_steps": [
                    "Clear non-essential workers from the hazard zone and install temporary hard barricades and warning signs.",
                    "Maintain physical watch until permanent engineering controls are verified in place.",
                ],
                "required_materials_or_equipment": ["Hard barricades", "Warning signs"],
                "implementation_method": "Immediate interim isolation while permanent controls are mobilized.",
                "expected_safety_benefit": "Prevents immediate exposure during mobilization of permanent remediation.",
                "limitations": ["Interim measure only; must not substitute for permanent hazard correction."],
                "relative_cost_level": "LOW",
                "implementation_difficulty": "LOW",
                "temporary_or_permanent": "TEMPORARY",
                "applicable_citation_ids": citation_ids,
                "exact_quotes": exact_quotes,
                "additional_verification_needed": ["Confirm permanent fix timeline with supervisor."],
            },
            {
                "solution_title": "Update Pre-Task STARRT Briefing, Permit Controls & Inspection Cadence",
                "control_category": "ADMINISTRATIVE",
                "hierarchy_rank": 4,
                "exact_action_steps": [
                    "Conduct focused toolbox/STARRT briefing addressing the specific hazard and required safe work method.",
                    "Verify applicable permits, operator competency (VOC), and shift-handover inspection checklists.",
                ],
                "required_materials_or_equipment": ["STARRT card", "Checklist / Permit documentation"],
                "implementation_method": "Strengthen supervisory verification, sequencing, and worker awareness.",
                "expected_safety_benefit": "Addresses systemic procedural and supervision gaps causing recurrence.",
                "limitations": ["Administrative measures are less reliable than engineering controls when used alone."],
                "relative_cost_level": "LOW",
                "implementation_difficulty": "LOW",
                "temporary_or_permanent": "PERMANENT",
                "applicable_citation_ids": citation_ids,
                "exact_quotes": exact_quotes,
                "additional_verification_needed": ["Verify crew attendance and supervisor sign-off."],
            },
            {
                "solution_title": "Verify & Issue Task-Specific Certified PPE",
                "control_category": "PPE",
                "hierarchy_rank": 5,
                "exact_action_steps": [
                    "Confirm workers wear certified task-appropriate PPE (helmet, hi-vis vest, gloves, safety footwear, eye/arc protection).",
                    "Inspect PPE for damage or expired ratings before re-entering the work area.",
                ],
                "required_materials_or_equipment": ["Certified task-specific PPE"],
                "implementation_method": "Last-line personal defense complementing elimination and engineering barriers.",
                "expected_safety_benefit": "Mitigates residual injury severity if an unexpected contact occurs.",
                "limitations": ["PPE does not eliminate the hazard and fails if improperly fitted or damaged."],
                "relative_cost_level": "LOW",
                "implementation_difficulty": "LOW",
                "temporary_or_permanent": "PERMANENT",
                "applicable_citation_ids": citation_ids,
                "exact_quotes": exact_quotes,
                "additional_verification_needed": ["Inspect PPE certification markings and physical condition."],
            },
        ]

    return CorrectiveSolutionsResult(
        hazard_summary=f"{hazard.hazard_name}: {hazard.why_it_is_dangerous}",
        options=options,
        fewer_than_five_justification=None,
    )


def generate_corrective_options(
    *,
    hazard: DetectedHazardSchema,
    hazards: list[DetectedHazardSchema] | None = None,
    proc_refs: list[dict],
    std_refs: list[dict],
) -> CorrectivePlanOutcome:
    """Generate 5+ safe Hierarchy-of-Controls options grounded in retrieved references."""
    settings = GeminiClientSettings.from_env()
    all_hazards = list(hazards) if hazards else [hazard]

    source_records = [
        CitationSourceRecord(
            citation_id=r["citation_id"],
            document_code=r["document_code"],
            title=r["title"],
            revision=r["revision"],
            page=r["page"],
            text=r["text"],
            approved=bool(r.get("approved")),
        )
        for r in proc_refs
    ]

    if (
        settings.ai_mode == "gemini"
        and settings.external_processing_authorized
        and settings.api_key
    ):
        client = GeminiHydrogenClient(settings=settings)
        # Strictly never transmit confidential company procedure excerpts unless explicitly authorized.
        supplied_procedures = (
            [
                {
                    "citation_id": r["citation_id"],
                    "document_code": r["document_code"],
                    "title": r["title"],
                    "revision": r["revision"],
                    "page": r["page"],
                    "verification_status": (
                        "ACTIVE_CONTROLLED"
                        if r.get("approved")
                        else "PENDING_CONTROLLED_COPY_VERIFICATION"
                    ),
                    "text": r["text"],
                }
                for r in proc_refs
            ]
            if settings.standards_external_authorized
            else []
        )
        supplied_standards = [
            {
                "citation_id": s["citation_id"],
                "authority": s["authority"],
                "identifier": s["identifier"],
                "edition": s["edition"],
                "clause": s["clause_number"],
                "scope": s["excerpt"],
            }
            for s in std_refs
        ]
        prompt = json.dumps(
            {
                "primary_hazard": hazard.model_dump(),
                "all_detected_hazards": [h.model_dump() for h in all_hazards],
                "company_procedures": supplied_procedures,
                "verified_international_standards": supplied_standards,
            },
            ensure_ascii=False,
        )
        try:
            result, _ = client.create_structured_interaction(
                system_instruction=CORRECTIVE_ACTION_SYSTEM_PROMPT,
                prompt_text=prompt,
                response_schema=CorrectiveSolutionsResult,
                includes_confidential_standards=bool(supplied_procedures),
                purpose="Corrective Action Generation",
            )
            if not isinstance(result, CorrectiveSolutionsResult):
                result = _local_hierarchy_solutions(hazard, proc_refs, std_refs)
        except GeminiUpstreamError:
            result = _local_hierarchy_solutions(hazard, proc_refs, std_refs)
    else:
        result = _local_hierarchy_solutions(hazard, proc_refs, std_refs)

    proposed_pairs = []
    for opt in result.options:
        for cid, quote in zip(opt.applicable_citation_ids, opt.exact_quotes):
            proposed_pairs.append({"citation_id": cid, "exact_quote": quote})

    verified = verify_quotes_against_sources(proposed_pairs, source_records)
    return CorrectivePlanOutcome(
        result=result,
        verified_citations=verified.verified,
        rejected_citations_count=verified.rejected_count,
    )
