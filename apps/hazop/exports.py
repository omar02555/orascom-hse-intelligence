"""Python Excel (2-row merged headers) & PDF exporters for IEC 61882 HAZOP studies."""

from __future__ import annotations

from io import BytesIO

import openpyxl
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .models import HazopStudy


def export_hazop_excel_bytes(study: HazopStudy) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "HAZOP Study"

    ws.append([
        "Node ID",
        "Node Description",
        "Deviation ID",
        "Parameter",
        "Guideword",
        "Deviation",
        "Design Intent",
        "Possible Causes",
        "Assess For",
        "Initial Risk", "", "", "",
        "Existing Safeguards",
        "Current Risk", "", "", "",
        "Recommendations",
        "Residual Risk", "", "", "",
        "Action Party",
        "Remarks",
        "Target Date",
    ])
    ws.append([
        "", "", "", "", "", "", "", "", "",
        "L", "S", "LxS", "Level",
        "",
        "L", "S", "LxS", "Level",
        "",
        "L", "S", "LxS", "Level",
        "", "", "",
    ])

    # Merge header cells matching legacy exportHazopToExcel.ts
    for col in [1, 2, 3, 4, 5, 6, 7, 8, 9, 14, 19, 24, 25, 26]:
        ws.merge_cells(start_row=1, start_column=col, end_row=2, end_column=col)
    ws.merge_cells(start_row=1, start_column=10, end_row=1, end_column=13)
    ws.merge_cells(start_row=1, start_column=15, end_row=1, end_column=18)
    ws.merge_cells(start_row=1, start_column=20, end_row=1, end_column=23)

    for dev in study.deviations.all():
        ir = dev.initial_risk or {}
        cr = dev.current_risk or {}
        rr = dev.residual_risk or {}
        ws.append([
            dev.node_id_label,
            dev.node_description,
            dev.deviation_id,
            dev.parameter,
            dev.guideword,
            dev.deviation,
            dev.design_intent,
            "\n".join(dev.causes),
            dev.assess_for,
            ir.get("likelihood") or "",
            ir.get("severity") or "",
            ir.get("risk") or "",
            ir.get("level") or "",
            "\n".join(dev.existing_safeguards),
            cr.get("likelihood") or "",
            cr.get("severity") or "",
            cr.get("risk") or "",
            cr.get("level") or "",
            "\n".join(dev.recommendations),
            rr.get("likelihood") or "",
            rr.get("severity") or "",
            rr.get("risk") or "",
            rr.get("level") or "",
            dev.action_party,
            dev.remarks,
            dev.target_date,
        ])

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def export_hazop_pdf_bytes(study: HazopStudy) -> bytes:
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4))
    styles = getSampleStyleSheet()
    elements = [
        Paragraph(f"ORASCOM HAZOP Study (IEC 61882): {study.title}", styles["Title"]),
        Paragraph(
            f"Facility: {study.facility_type or 'N/A'} | Phase: {study.lifecycle_phase or 'N/A'}",
            styles["Normal"],
        ),
        Spacer(1, 12),
    ]
    rows = [["Dev ID", "Node", "Deviation", "Causes", "Consequences", "Initial", "Residual", "Action Party"]]
    for d in study.deviations.all():
        rows.append([
            d.deviation_id,
            d.node_id_label,
            d.deviation[:35],
            "; ".join(d.causes)[:55],
            d.consequences_unmitigated[:65],
            (d.initial_risk or {}).get("level", "NOT_CONFIGURED"),
            (d.residual_risk or {}).get("level", "NOT_CONFIGURED"),
            d.action_party[:22],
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
