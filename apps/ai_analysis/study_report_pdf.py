"""21-Section Professional Engineering PDF Report Generator for HAZID, HAZOP, and Risk Assessment."""

from __future__ import annotations

from collections import Counter
from io import BytesIO
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


ORASCOM_NAVY = colors.HexColor("#013d7d")
ORASCOM_TEAL = colors.HexColor("#204d42")
ORASCOM_BG = colors.HexColor("#f1f5f9")


def _p(text: Any, style: ParagraphStyle) -> Paragraph:
    safe = str(text or "—").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\n", "<br/>")
    return Paragraph(safe, style)


def build_21_section_study_pdf(
    *,
    study_type: str,
    study: Any,
    rows: list[dict[str, Any]],
    register_headers: list[str],
    register_matrix: list[list[str]],
    col_widths: list[int],
    mah_rows: list[str] | None = None,
) -> bytes:
    """Build a complete 21-section engineering report PDF using ReportLab."""
    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=landscape(A4),
        leftMargin=24,
        rightMargin=24,
        topMargin=28,
        bottomMargin=28,
    )
    styles = getSampleStyleSheet()
    h1 = ParagraphStyle("H1Orascom", parent=styles["Heading1"], textColor=ORASCOM_NAVY, fontSize=16, spaceAfter=6)
    h2 = ParagraphStyle("H2Orascom", parent=styles["Heading2"], textColor=ORASCOM_TEAL, fontSize=12, spaceBefore=10, spaceAfter=4)
    body = ParagraphStyle("BodyOrascom", parent=styles["Normal"], fontSize=9, leading=12)
    cell_style = ParagraphStyle("CellOrascom", parent=styles["Normal"], fontSize=7.2, leading=9.2)
    head_style = ParagraphStyle("HeadOrascom", parent=styles["Normal"], fontSize=7.5, leading=9.5, textColor=colors.white)

    elements: list[Any] = []

    # 1. Cover Page
    elements.append(Spacer(1, 36))
    elements.append(_p("ORASCOM CONSTRUCTION — HSE INTELLIGENCE PLATFORM", h2))
    elements.append(_p(f"{study_type} ENGINEERING STUDY REPORT", h1))
    elements.append(_p(f"<b>Study Title:</b> {study.title}", body))
    elements.append(_p(f"<b>Study Status:</b> {study.get_study_status_display() if hasattr(study, 'get_study_status_display') else 'Generated — Technical Review Required'}", body))
    elements.append(_p(f"<b>Owner:</b> {getattr(study.owner, 'full_name', '')} ({getattr(study.owner, 'email', '')})", body))
    elements.append(_p(f"<b>Methodology:</b> {getattr(study, 'methodology_version', 'ORASCOM-AI-STUDY-v2')}", body))
    elements.append(_p(f"<b>Generated At:</b> {study.created_at.strftime('%Y-%m-%d %H:%M UTC')}", body))
    elements.append(PageBreak())

    # 2. Study Details
    elements.append(_p("2. Study Details", h2))
    details_tbl = Table([
        [_p("Field", head_style), _p("Value", head_style)],
        [_p("Study Type", cell_style), _p(study_type, cell_style)],
        [_p("Title", cell_style), _p(study.title, cell_style)],
        [_p("Review Status", cell_style), _p(getattr(study, "study_status", "GENERATED_REVIEW_REQUIRED"), cell_style)],
        [_p("Total Register Rows", cell_style), _p(str(len(rows)), cell_style)],
    ], colWidths=[180, 560])
    details_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), ORASCOM_NAVY),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    elements.append(details_tbl)

    # 3-7. Summary, Purpose, Scope, System/Equipment, Process Design Parameters
    exec_sum = getattr(study, "executive_summary", "") or getattr(study, "study_description", "") or getattr(study, "description", "")
    purpose = getattr(study, "purpose", "") or "Not specified."
    scope = getattr(study, "scope", "") or f"{getattr(study, 'scope_in', '')} {getattr(study, 'scope_out', '')}".strip() or "Not specified."
    params = getattr(study, "process_design_parameters", "") or "Not specified."
    equip = getattr(study, "pnid_equipment", "") or getattr(study, "material_hazard_data", "") or "Derived from study inputs and attached technical documents."

    for idx_title, text in [
        ("3. Executive Summary", exec_sum),
        ("4. Purpose", purpose),
        ("5. Scope", scope),
        ("6. System / Equipment Description", equip),
        ("7. Process Design Parameters", params),
        ("8. Methodology", f"Autonomous multi-stage {study_type} engineering analysis grounded in hierarchy of controls, deterministic risk matrix evaluation, and independent technical consistency QC."),
    ]:
        elements.append(_p(idx_title, h2))
        elements.append(_p(text or "Not specified.", body))

    # 9. Source Documents
    elements.append(_p("9. Source Documents", h2))
    docs_meta = getattr(study, "source_documents_meta", None) or []
    if docs_meta:
        for d in docs_meta:
            elements.append(_p(f"• {d.get('filename')} ({d.get('category')}, Pages: {d.get('pages')}, Status: {d.get('status')})", body))
    else:
        elements.append(_p("No supporting documents uploaded; analysis based on user study parameters and local reference library.", body))

    # 10. Assumptions and Limitations
    elements.append(_p("10. Assumptions and Limitations", h2))
    for item in (getattr(study, "assumptions_and_limitations", None) or ["Site confirmation required for undocumented safeguards."]):
        elements.append(_p(f"• {item}", body))

    # 11. Detailed Technical Analysis
    elements.append(_p("11. Detailed Technical Analysis & QC Summary", h2))
    qc = getattr(study, "qc_validation_report", None) or {}
    elements.append(_p(qc.get("qc_summary", "Technical review required prior to formal engineering sign-off."), body))

    # 12. Full Study Register
    elements.append(PageBreak())
    elements.append(_p(f"12. Full {study_type} Study Register", h2))
    table_data = [[_p(h, head_style) for h in register_headers]]
    for row_vals in register_matrix:
        table_data.append([_p(v, cell_style) for v in row_vals])
    reg_tbl = Table(table_data, colWidths=col_widths, repeatRows=1)
    reg_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), ORASCOM_NAVY),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, ORASCOM_BG]),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.grey),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    elements.append(reg_tbl)
    elements.append(PageBreak())

    # 13-15. Initial, Current, Residual Risk Summaries
    init_counts = Counter(r.get("initial_band", "UNSCORED") for r in rows)
    curr_counts = Counter(r.get("current_band", "N/A") for r in rows)
    res_counts = Counter(r.get("residual_band", "UNSCORED") for r in rows)
    for sec_title, counts in [
        ("13. Initial Risk Summary", init_counts),
        ("14. Current Risk Summary", curr_counts),
        ("15. Residual Risk Summary", res_counts),
    ]:
        elements.append(_p(sec_title, h2))
        elements.append(_p(", ".join(f"{k}: {v}" for k, v in counts.items()) or "No scored rows.", body))

    # 16. MAH Register / Summary
    elements.append(_p("16. Major Accident Hazard (MAH) Summary", h2))
    if mah_rows:
        for m in mah_rows:
            elements.append(_p(f"• {m}", body))
    else:
        elements.append(_p("No Major Accident Hazard (MAH) candidates flagged in this register.", body))

    # 17-18. Detailed Recommendations & Action Tracking Register
    elements.append(_p("17. Detailed Recommendations", h2))
    for r in rows[:30]:
        elements.append(_p(f"• <b>{r.get('ref')}</b>: {r.get('recommendations')}", body))

    elements.append(_p("18. Action Tracking Register", h2))
    act_data = [[_p("Ref", head_style), _p("Action Party", head_style), _p("Initial Risk", head_style), _p("Residual Risk", head_style)]]
    for r in rows:
        act_data.append([
            _p(r.get("ref"), cell_style),
            _p(r.get("action_party"), cell_style),
            _p(r.get("initial_band"), cell_style),
            _p(r.get("residual_band"), cell_style),
        ])
    act_tbl = Table(act_data, colWidths=[70, 260, 200, 200], repeatRows=1)
    act_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), ORASCOM_TEAL),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.grey),
    ]))
    elements.append(act_tbl)

    # 19-21. Risk Matrix, Conclusions, References & Appendices
    elements.append(_p("19. Risk Matrix Governance", h2))
    elements.append(_p("Risk rankings follow the selected Risk Matrix Engine configuration. Provisional scores require approved corporate Risk Matrix confirmation before formal sign-off.", body))
    elements.append(_p("20. Conclusions", h2))
    elements.append(_p(getattr(study, "conclusions", "") or "Complete technical review and close action tracking items before commissioning or operation.", body))
    elements.append(_p("21. References and Appendices", h2))
    elements.append(_p("References: ISO 17776, IEC 61882, ISO 45001, OSHA 1910, and verified ORASCOM HSE Working Procedures where applicable.", body))

    doc.build(elements)
    return buf.getvalue()
