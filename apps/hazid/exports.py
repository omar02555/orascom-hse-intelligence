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
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4))
    styles = getSampleStyleSheet()
    elements = [
        Paragraph(f"ORASCOM HAZID Study: {study.title}", styles["Title"]),
        Paragraph(f"Purpose: {study.purpose or 'N/A'} | Scope: {study.scope or 'N/A'}", styles["Normal"]),
        Spacer(1, 12),
    ]
    rows = [["H-No", "Guideword", "Hazard Description", "Top Event", "MAH", "Initial", "Residual", "Action Party"]]
    for h in study.hazards.all():
        rows.append([
            h.h_no,
            h.guideword[:20],
            h.hazard_description[:90],
            h.top_event[:45],
            h.mah,
            h.initial_ranking,
            h.residual_ranking,
            h.action_party[:25],
        ])
    tbl = Table(rows, repeatRows=1)
    tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#204d42")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
    ]))
    elements.append(tbl)
    doc.build(elements)
    return buf.getvalue()
