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
    from apps.ai_analysis.study_report_pdf import build_21_section_study_pdf

    deviations = list(study.deviations.all())
    rows_meta = [
        {
            "ref": f"{d.node_id_label}/{d.deviation_id}",
            "initial_band": str((d.initial_risk or {}).get("level") or "UNSCORED"),
            "current_band": str((d.current_risk or {}).get("level") or "UNSCORED"),
            "residual_band": str((d.residual_risk or {}).get("level") or "UNSCORED"),
            "recommendations": "; ".join(d.recommendations or []),
            "action_party": d.action_party or "—",
        }
        for d in deviations
    ]
    register_matrix = [
        [
            d.node_id_label,
            d.deviation_id,
            f"{d.guideword} {d.parameter} ({d.deviation})",
            d.design_intent,
            "\n".join(d.causes or []),
            d.consequences_unmitigated,
            "\n".join(d.existing_safeguards or []),
            str((d.initial_risk or {}).get("level") or "UNSCORED"),
            "\n".join(d.recommendations or []),
            str((d.residual_risk or {}).get("level") or "UNSCORED"),
            d.supporting_pid_ref or "—",
            d.action_party or "—",
        ]
        for d in deviations
    ]
    mah_rows = [
        f"{d.node_id_label}/{d.deviation_id} ({d.deviation}): {d.consequences_unmitigated}"
        for d in deviations
        if d.mah_candidate
    ]
    return build_21_section_study_pdf(
        study_type="HAZOP",
        study=study,
        rows=rows_meta,
        register_headers=[
            "Node", "Dev ID", "Deviation", "Design Intent", "Causes",
            "Consequences", "Existing Safeguards", "Initial Risk",
            "Recommendations", "Residual Risk", "P&ID Ref", "Action Party",
        ],
        register_matrix=register_matrix,
        col_widths=[40, 42, 72, 72, 72, 75, 72, 52, 85, 52, 60, 68],
        mah_rows=mah_rows,
    )
