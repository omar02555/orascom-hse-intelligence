"""Role-separated backend DTO builders (Part 9.4 & Part 16 enforcement + EN/AR localization).

CRITICAL SECURITY & UX RULE:
- Engineers receive simple, practical instructions WITHOUT standard clause numbers,
  editions, citation tables, or internal source paths.
- Managers receive the complete technical basis, verified standards, exact clauses,
  ORASCOM procedure revisions, verbatim excerpts, AI confidence, and uncertainties.
- Enforced at the Python serializer layer (never merely hidden with CSS).
- Always renders strictly as ORASCOM HSE Intelligence (never exposes underlying AI model).
"""

from __future__ import annotations

import re

from apps.observations.models import Activity

from .arabic_normalizer import (
    localize_hazard_dict,
    localize_limitations,
    localize_solution_dict,
    localize_summary,
)

_MODEL_SCRUB_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"Google['’]s\s+gemini-4-hydrogen\s+endpoint", re.IGNORECASE), "ORASCOM HSE Intelligence"),
    (re.compile(r"Retry\s+Live\s+Gemini-4-Hydrogen\s+Analysis", re.IGNORECASE), "Re-run ORASCOM HSE Intelligence Analysis"),
    (re.compile(r"GEMINI_EXTERNAL_PROCESSING_AUTHORIZED\s*=\s*false\s*/\s*HSE_AI_MODE\s*=\s*mock", re.IGNORECASE), "local server processing"),
    (re.compile(r"GEMINI_4_HYDROGEN_LIVE"), "ORASCOM HSE Intelligence"),
    (re.compile(r"LOCAL_OFFLINE_ENGINE"), "ORASCOM HSE Intelligence"),
    (re.compile(r"live\s+multimodal\s+Gemini\s+4\s+Hydrogen", re.IGNORECASE), "external vision processing"),
    (re.compile(r"Google\s+Gemini", re.IGNORECASE), "ORASCOM HSE Intelligence"),
    (re.compile(r"gemini-4-hydrogen", re.IGNORECASE), "ORASCOM HSE Intelligence"),
    (re.compile(r"Gemini\s+4\s+Hydrogen", re.IGNORECASE), "ORASCOM HSE Intelligence"),
    (re.compile(r"\bGemini\b", re.IGNORECASE), "ORASCOM HSE Intelligence"),
]


def sanitize_intelligence_branding(text: str) -> str:
    """Scrub any underlying AI vendor/model identifier in favor of ORASCOM HSE Intelligence."""
    cleaned = text or ""
    for pattern, replacement in _MODEL_SCRUB_PATTERNS:
        cleaned = pattern.sub(replacement, cleaned)
    return cleaned


def _sanitize_nested(val):
    """Recursively scrub forbidden model/vendor identifiers across strings, lists, and dicts."""
    if isinstance(val, str):
        return sanitize_intelligence_branding(val)
    if isinstance(val, list):
        return [_sanitize_nested(v) for v in val]
    if isinstance(val, dict):
        return {k: _sanitize_nested(v) for k, v in val.items()}
    return val


def _raw_lookup_maps(analysis) -> tuple[dict, list[dict], list[dict]]:
    raw_payload = (analysis.raw_payload or {}) if analysis else {}
    raw_hazards = raw_payload.get("hazards") or []
    raw_solutions = (raw_payload.get("corrective_plan") or {}).get("options") or []
    return raw_payload, raw_hazards, raw_solutions


def build_engineer_activity_payload(activity: Activity, lang: str = "en") -> dict:
    """Return practical engineer-safe payload with all technical citations stripped."""
    analysis = activity.latest_analysis
    hazards_out = []
    solutions_out = []
    raw_payload, raw_hazards, raw_solutions = _raw_lookup_maps(analysis)

    if analysis:
        for idx, haz in enumerate(analysis.hazards.all()):
            raw_haz = raw_hazards[idx] if idx < len(raw_hazards) else {}
            item = {
                "id": str(haz.id),
                "hazard_name": haz.hazard_name,
                "hazard_category": haz.hazard_category,
                "observation_kind": haz.observation_kind,
                "severity_band": haz.severity_band,
                "visual_evidence": haz.directly_observed_evidence,
                "safety_explanation": haz.reasonable_safety_inference,
                "why_it_is_dangerous": haz.why_dangerous,
                "potential_consequences": haz.potential_consequences,
                "immediate_actions": haz.immediate_actions,
                "practical_recommendations": haz.recommended_corrective_actions,
                "physical_checks_needed": haz.unverifiable_from_photograph,
            }
            hazards_out.append(_sanitize_nested(localize_hazard_dict(item, raw_haz, lang)))

        for idx, sol in enumerate(analysis.solutions.all()):
            raw_sol = raw_solutions[idx] if idx < len(raw_solutions) else {}
            item = {
                "id": str(sol.id),
                "option_order": sol.option_order,
                "solution_title": sol.solution_title,
                "solution_group_label": sol.get_solution_group_display(),
                "control_category": sol.control_category,
                "hierarchy_rank": sol.hierarchy_rank,
                "exact_action_steps": sol.exact_action_steps,
                "required_materials": sol.required_materials,
                "implementation_method": sol.implementation_method,
                "expected_safety_benefit": sol.expected_safety_benefit,
                "limitations": sol.limitations,
                "implementation_difficulty": sol.implementation_difficulty,
                "permanence": sol.permanence,
                "additional_verification_needed": sol.additional_verification_needed,
            }
            solutions_out.append(_sanitize_nested(localize_solution_dict(item, raw_sol, lang)))

    clean_summary = sanitize_intelligence_branding(analysis.summary) if analysis else ""
    clean_limitations = (
        [sanitize_intelligence_branding(lim) for lim in (analysis.limitations or [])]
        if analysis
        else []
    )
    localized_summary = (
        localize_summary(clean_summary, raw_payload, activity.title, len(hazards_out), lang)
        if analysis
        else ""
    )
    localized_limitations = (
        localize_limitations(clean_limitations, raw_payload, lang)
        if analysis
        else []
    )

    return {
        "activity_id": str(activity.id),
        "title": activity.title,
        "activity_type": activity.activity_type,
        "status": activity.status,
        "work_location_text": activity.work_location_text,
        "summary": localized_summary,
        "intelligence_engine": "ORASCOM HSE Intelligence",
        "can_rerun_analysis": bool(
            not analysis or analysis.execution_mode != "GEMINI_4_HYDROGEN_LIVE"
        ),
        "has_upstream_fallback": bool(
            analysis
            and any("Upstream notice" in lim for lim in (analysis.limitations or []))
        ),
        "image_quality_adequate": analysis.image_quality_adequate if analysis else True,
        "limitations": localized_limitations,
        "station_pid_context": raw_payload.get("station_pid_context"),
        "hazards": hazards_out,
        "corrective_solutions": solutions_out,
        "fewer_than_five_justification": (
            sanitize_intelligence_branding(analysis.fewer_than_five_justification)
            if analysis
            else ""
        ),
    }


def build_manager_activity_payload(activity: Activity, lang: str = "en") -> dict:
    """Return full technical reference payload strictly for authorized HSE_MANAGER users."""
    base = build_engineer_activity_payload(activity, lang=lang)
    analysis = activity.latest_analysis
    references_out = []
    manager_hazards = []
    _, raw_hazards, _ = _raw_lookup_maps(analysis)

    if analysis:
        for idx, haz in enumerate(analysis.hazards.all()):
            raw_haz = raw_hazards[idx] if idx < len(raw_hazards) else {}
            item = {
                "id": str(haz.id),
                "hazard_name": haz.hazard_name,
                "hazard_category": haz.hazard_category,
                "observation_kind": haz.observation_kind,
                "severity_band": haz.severity_band,
                "directly_observed_evidence": haz.directly_observed_evidence,
                "reasonable_safety_inference": haz.reasonable_safety_inference,
                "unverifiable_from_photograph": haz.unverifiable_from_photograph,
                "image_region": haz.image_region,
                "why_it_is_dangerous": haz.why_dangerous,
                "potential_consequences": haz.potential_consequences,
                "missing_controls": haz.missing_controls,
                "immediate_actions": haz.immediate_actions,
                "recommended_corrective_actions": haz.recommended_corrective_actions,
                "verification_requirements": haz.verification_requirements,
                "confidence_level": haz.confidence_level,
                "uncertainties": haz.uncertainties,
            }
            manager_hazards.append(_sanitize_nested(localize_hazard_dict(item, raw_haz, lang)))

        for ref in analysis.references.select_related(
            "standard_clause__standard",
            "procedure_excerpt__revision__procedure",
        ):
            item = {
                "id": str(ref.id),
                "obligation_tier": ref.obligation_tier,
                "verification_status": ref.verification_status,
                "ai_confidence": ref.ai_confidence,
                "applicability_explanation": ref.applicability_explanation,
                "verbatim_excerpt": ref.verbatim_excerpt,
                "standard_authority": None,
                "standard_identifier": None,
                "standard_edition": None,
                "exact_clause": None,
                "page": None,
                "orascom_procedure": None,
                "procedure_revision": None,
                "procedure_verification_status": None,
            }
            if ref.standard_clause:
                sc = ref.standard_clause
                item["standard_authority"] = sc.standard.authority
                item["standard_identifier"] = sc.standard.identifier
                item["standard_edition"] = sc.standard.edition
                item["exact_clause"] = sc.clause_number
                item["page"] = sc.page_number
            if ref.procedure_excerpt:
                pe = ref.procedure_excerpt
                item["orascom_procedure"] = f"{pe.revision.procedure.document_code} — {pe.revision.procedure.title}"
                item["procedure_revision"] = pe.revision.revision_label
                item["procedure_verification_status"] = pe.revision.verification_status
                item["page"] = pe.page_number
                item["exact_clause"] = pe.clause_number or f"Page {pe.page_number}"
            references_out.append(item)

    base.update(
        {
            "intelligence_engine": "ORASCOM HSE Intelligence",
            "overall_confidence": analysis.overall_confidence if analysis else "",
            "analyzed_at": analysis.analyzed_at if analysis else None,
            "persons_ppe": analysis.persons_ppe if analysis else [],
            "hazards": manager_hazards,
            "references": references_out,
        }
    )
    return base
