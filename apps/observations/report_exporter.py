"""Formal Orascom HSE Inspection Report (.docx & .pdf via LibreOffice) exporter."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
import subprocess
import tempfile

from django.conf import settings
import docx
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

from apps.ai_analysis.arabic_normalizer import build_formal_official_report_context


def _set_cell_shading(cell, fill_hex: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill_hex)
    tc_pr.append(shd)


def _set_rtl_paragraph(paragraph) -> None:
    p_pr = paragraph._p.get_or_add_pPr()
    bidi = OxmlElement("w:bidi")
    p_pr.append(bidi)
    paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT


def _set_table_rtl(table) -> None:
    tbl_pr = table._tbl.tblPr
    bidi_visual = OxmlElement("w:bidiVisual")
    tbl_pr.append(bidi_visual)


def convert_docx_bytes_to_pdf_bytes(docx_bytes: bytes, fallback_title: str = "ORASCOM HSE Report") -> bytes:
    """Convert .docx bytes to shaped PDF via headless LibreOffice (fallback to ReportLab)."""
    try:
        with tempfile.TemporaryDirectory() as tmp_dir_str:
            tmp_dir = Path(tmp_dir_str)
            in_path = tmp_dir / "report.docx"
            in_path.write_bytes(docx_bytes)
            subprocess.run(
                [
                    "soffice",
                    "--headless",
                    "--norestore",
                    "--convert-to",
                    "pdf",
                    "--outdir",
                    str(tmp_dir),
                    str(in_path),
                ],
                check=True,
                timeout=45,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            pdf_path = tmp_dir / "report.pdf"
            if pdf_path.is_file():
                return pdf_path.read_bytes()
    except Exception:
        pass

    # Clean fallback PDF via ReportLab if LibreOffice is unavailable
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.setFont("Helvetica-Bold", 14)
    c.drawString(48, 790, "ORASCOM CONSTRUCTION — HSE INTELLIGENCE")
    c.setFont("Helvetica", 11)
    c.drawString(48, 768, fallback_title[:90])
    c.save()
    return buf.getvalue()


def build_official_observation_docx(activity, payload: dict, report_lang: str = "ar") -> bytes:
    """Build a formal official Orascom HSE Inspection Report Word document."""
    ctx = build_formal_official_report_context(activity, payload, report_lang=report_lang)
    labels = ctx["labels"]
    is_ar = ctx["lang"] == "ar"

    document = docx.Document()
    for sec in document.sections:
        sec.top_margin = Inches(0.55)
        sec.bottom_margin = Inches(0.55)
        sec.left_margin = Inches(0.6)
        sec.right_margin = Inches(0.6)

    normal_style = document.styles["Normal"]
    normal_style.font.name = "Arial"
    normal_style.font.size = Pt(10.5)

    # Header band with Orascom logo + official title
    hdr_table = document.add_table(rows=1, cols=2)
    hdr_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    if is_ar:
        _set_table_rtl(hdr_table)
    logo_cell, title_cell = hdr_table.rows[0].cells
    logo_path = Path(settings.BASE_DIR) / "static" / "img" / "orascom-logo.png"
    if logo_path.is_file():
        lp = logo_cell.paragraphs[0]
        lp.add_run().add_picture(str(logo_path), width=Inches(1.85))
    else:
        logo_cell.paragraphs[0].text = "ORASCOM CONSTRUCTION"

    tp = title_cell.paragraphs[0]
    run_co = tp.add_run(ctx["company_header"] + "\n")
    run_co.bold = True
    run_co.font.size = Pt(10)
    run_co.font.color.rgb = RGBColor(1, 61, 125)
    run_rt = tp.add_run(ctx["report_title"])
    run_rt.bold = True
    run_rt.font.size = Pt(12.5)
    run_rt.font.color.rgb = RGBColor(20, 24, 31)
    if is_ar:
        _set_rtl_paragraph(tp)

    document.add_paragraph("")

    # Metadata grid
    meta_table = document.add_table(rows=3, cols=4)
    meta_table.style = "Table Grid"
    if is_ar:
        _set_table_rtl(meta_table)
    meta_rows = [
        (labels["ref"], ctx["reference_code"], labels["date"], activity.created_at.strftime("%Y-%m-%d %H:%M")),
        (labels["project_no"], ctx["project_no"], labels["project"], ctx["project_name"]),
        (labels["location"], ctx["location"], labels["prepared_by"], activity.engineer.full_name),
    ]
    for r_idx, (k1, v1, k2, v2) in enumerate(meta_rows):
        row = meta_table.rows[r_idx]
        for c_idx, txt in enumerate((k1, v1, k2, v2)):
            cell = row.cells[c_idx]
            p = cell.paragraphs[0]
            run = p.add_run(str(txt))
            if c_idx in (0, 2):
                run.bold = True
                run.font.color.rgb = RGBColor(1, 61, 125)
                _set_cell_shading(cell, "EEF3FA")
            if is_ar:
                _set_rtl_paragraph(p)

    # Salutation & formal preamble
    p_sal = document.add_paragraph()
    p_sal.paragraph_format.space_before = Pt(10)
    r_sal = p_sal.add_run(ctx["recipient_salutation"])
    r_sal.bold = True
    if is_ar:
        _set_rtl_paragraph(p_sal)

    p_pre = document.add_paragraph(ctx["formal_preamble"])
    if is_ar:
        _set_rtl_paragraph(p_pre)

    # 1. Findings Table
    h1 = document.add_paragraph()
    h1.paragraph_format.space_before = Pt(8)
    r_h1 = h1.add_run(labels["findings_heading"])
    r_h1.bold = True
    r_h1.font.size = Pt(11.5)
    r_h1.font.color.rgb = RGBColor(1, 61, 125)
    if is_ar:
        _set_rtl_paragraph(h1)

    f_table = document.add_table(rows=1, cols=5)
    f_table.style = "Table Grid"
    if is_ar:
        _set_table_rtl(f_table)
    headers = [
        labels["col_no"],
        labels["col_hazard"],
        labels["col_severity"],
        labels["col_obs"],
        labels["col_action"],
    ]
    for i, htxt in enumerate(headers):
        c = f_table.rows[0].cells[i]
        _set_cell_shading(c, "013D7D")
        p = c.paragraphs[0]
        r = p.add_run(htxt)
        r.bold = True
        r.font.color.rgb = RGBColor(255, 255, 255)
        if is_ar:
            _set_rtl_paragraph(p)

    for row_data in ctx["hazard_rows"]:
        row = f_table.add_row()
        vals = [
            str(row_data["index"]),
            row_data["title"],
            row_data["severity"],
            f"{row_data['observation']}\n{row_data['consequences']}".strip(),
            row_data["directive"],
        ]
        for i, val in enumerate(vals):
            p = row.cells[i].paragraphs[0]
            p.add_run(val)
            if is_ar:
                _set_rtl_paragraph(p)

    # 2. Corrective & Preventive Directives
    h2 = document.add_paragraph()
    h2.paragraph_format.space_before = Pt(10)
    r_h2 = h2.add_run(labels["directives_heading"])
    r_h2.bold = True
    r_h2.font.size = Pt(11.5)
    r_h2.font.color.rgb = RGBColor(1, 61, 125)
    if is_ar:
        _set_rtl_paragraph(h2)

    for d_row in ctx["directive_rows"]:
        p = document.add_paragraph()
        r_t = p.add_run(f"• {d_row['title']} ({d_row['tier']}): ")
        r_t.bold = True
        p.add_run(" — ".join(d_row["steps"]))
        if is_ar:
            _set_rtl_paragraph(p)

    # 3. Evidence Photograph
    first_media = activity.media_items.first()
    if first_media is not None:
        try:
            with first_media.file.open("rb") as fh:
                img_stream = BytesIO(fh.read())
            h3 = document.add_paragraph()
            h3.paragraph_format.space_before = Pt(8)
            r_h3 = h3.add_run(labels["evidence_heading"])
            r_h3.bold = True
            r_h3.font.color.rgb = RGBColor(1, 61, 125)
            if is_ar:
                _set_rtl_paragraph(h3)
            p_img = document.add_paragraph()
            p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p_img.add_run().add_picture(img_stream, width=Inches(4.3))
        except Exception:
            pass

    # Closing clause + official signature table
    p_close = document.add_paragraph()
    p_close.paragraph_format.space_before = Pt(8)
    r_close = p_close.add_run(ctx["closing_clause"])
    r_close.bold = True
    if is_ar:
        _set_rtl_paragraph(p_close)

    sig_table = document.add_table(rows=4, cols=4)
    sig_table.style = "Table Grid"
    if is_ar:
        _set_table_rtl(sig_table)
    sig_headers = ["", labels["sig_name"], labels["sig_sign"], labels["sig_date"]]
    for i, sh in enumerate(sig_headers):
        c = sig_table.rows[0].cells[i]
        _set_cell_shading(c, "EEF3FA")
        p = c.paragraphs[0]
        r = p.add_run(sh)
        r.bold = True
        if is_ar:
            _set_rtl_paragraph(p)

    sig_people = [
        (labels["role_eng"], activity.engineer.full_name, "", activity.created_at.strftime("%Y-%m-%d")),
        (labels["role_mgr"], "Eng. Nader Mohamed", "", ""),
        (labels["role_site"], "Eng. John Zarif", "", ""),
    ]
    for r_idx, tup in enumerate(sig_people, start=1):
        for c_idx, txt in enumerate(tup):
            p = sig_table.rows[r_idx].cells[c_idx].paragraphs[0]
            r = p.add_run(txt)
            if c_idx == 0:
                r.bold = True
            if is_ar:
                _set_rtl_paragraph(p)

    out = BytesIO()
    document.save(out)
    return out.getvalue()
