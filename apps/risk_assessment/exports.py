"""21-Section PDF exporter for Semi-Quantitative Risk Assessment studies."""

from __future__ import annotations

from apps.ai_analysis.study_report_pdf import build_21_section_study_pdf

from .models import RiskAssessment


def export_risk_pdf_bytes(assessment: RiskAssessment) -> bytes:
    hazards = list(assessment.hazards.all())
    rows_meta = [
        {
            "ref": h.risk_ref_no or f"#{idx}",
            "initial_band": f"{h.unmitigated_band or 'UNSCORED'} ({h.unmitigated_score or '—'})",
            "current_band": "N/A",
            "residual_band": f"{h.controlled_band or 'UNSCORED'} ({h.controlled_score or '—'})",
            "recommendations": "\n".join(h.proposed_controls_with_standards or []) or h.recommended_control,
            "action_party": h.action_party or "—",
        }
        for idx, h in enumerate(hazards, start=1)
    ]
    register_matrix = [
        [
            h.risk_ref_no or f"#{idx}",
            h.activity_step,
            h.potential_hazard,
            h.who_might_be_harmed or "Personnel / Assets",
            h.consequences,
            f"L:{h.unmitigated_likelihood or '—'} S:{h.unmitigated_severity or '—'} = {h.unmitigated_score or '—'} ({h.unmitigated_band or 'UNSCORED'})",
            h.existing_controls or "Not verified — site confirmation required.",
            "\n".join(h.proposed_controls_with_standards or []) or h.recommended_control,
            f"L:{h.controlled_likelihood or '—'} S:{h.controlled_severity or '—'} = {h.controlled_score or '—'} ({h.controlled_band or 'UNSCORED'})",
            h.action_party or "—",
        ]
        for idx, h in enumerate(hazards, start=1)
    ]
    return build_21_section_study_pdf(
        study_type="Risk Assessment",
        study=assessment,
        rows=rows_meta,
        register_headers=[
            "Ref", "Activity / Equipment", "Hazard Description", "Who Harmed",
            "Consequences", "Initial Risk", "Existing Controls",
            "Proposed Controls & Standards", "Residual Risk", "Action Party",
        ],
        register_matrix=register_matrix,
        col_widths=[32, 75, 95, 65, 85, 72, 85, 110, 72, 65],
    )
