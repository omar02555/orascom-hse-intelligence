"""Python Excel & PDF exporters for HAZID studies matching preserved Orascom layout."""

from __future__ import annotations

from io import BytesIO

import openpyxl
from reportlab.lib.pagesizes import landscape, A4
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet

from .models import HazidStudy


def export_hazid_excel_bytes(study: HazidStudy) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "HAZID Study"
    ws.append([
        "H-No",
        "Guideword",
        "Hazard Description",
        "Source Location / Activity",
        "Company Specific Source",
        "Possible Causes",
        "Top Event",
        "Consequences",
        "Assess For",
        "Initial Risk Ranking",
        "Initial L",
        "Initial S",
        "MAH",
        "Existing Controls",
        "Current Risk Ranking",
        "Current L",
        "Current S",
        "Recommendations",
        "Residual Risk Ranking",
        "Residual L",
        "Residual S",
        "Action Party",
        "Target Date",
    ])
    for h in study.hazards.all():
        ws.append([
            h.h_no,
            h.guideword,
            h.hazard_description,
            h.source_location,
            h.company_specific_source,
            h.possible_causes,
            h.top_event,
            h.consequences,
            h.assess_for,
            h.initial_ranking,
            h.initial_likelihood or "",
            h.initial_severity or "",
            h.mah,
            h.existing_controls,
            h.current_ranking,
            h.current_likelihood or "",
            h.current_severity or "",
            "\n".join(h.recommendations),
            h.residual_ranking,
            h.residual_likelihood or "",
            h.residual_severity or "",
            h.action_party,
            h.target_date,
        ])
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def export_hazid_pdf_bytes(study: HazidStudy) -> bytes:
    from apps.ai_analysis.study_report_pdf import build_21_section_study_pdf

    hazards = list(study.hazards.all())
    rows_meta = [
        {
            "ref": h.h_no,
            "initial_band": h.initial_risk_level or h.initial_ranking,
            "current_band": h.current_risk_level or h.current_ranking,
            "residual_band": h.residual_risk_level or h.residual_ranking,
            "recommendations": "; ".join(h.recommendations or []),
            "action_party": h.action_party or "—",
        }
        for h in hazards
    ]
    register_matrix = [
        [
            h.h_no,
            h.guideword,
            h.hazard_description,
            h.possible_causes,
            h.top_event,
            h.consequences,
            h.existing_controls,
            h.initial_risk_level or h.initial_ranking,
            "\n".join(h.recommendations or []),
            h.isd_opportunities or "—",
            h.residual_risk_level or h.residual_ranking,
            h.action_party or "—",
        ]
        for h in hazards
    ]
    mah_rows = [
        f"{h.h_no} ({h.top_event}): {h.worst_credible_consequence or h.consequences}"
        for h in hazards
        if h.mah == "Yes"
    ]
    return build_21_section_study_pdf(
        study_type="HAZID",
        study=study,
        rows=rows_meta,
        register_headers=[
            "H-No", "Guideword", "Hazard / Issue", "Causes", "Top Event",
            "Consequences", "Existing Controls", "Initial Risk",
            "Recommendations", "ISD", "Residual Risk", "Action Party",
        ],
        register_matrix=register_matrix,
        col_widths=[36, 52, 85, 70, 62, 72, 72, 52, 92, 55, 52, 62],
        mah_rows=mah_rows,
    )
