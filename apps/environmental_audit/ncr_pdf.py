"""Official ORASCOM Form F-HSE-0003 Rev. 07 — HSE Non-Conformity Report PDF Generator.

Replicates the exact visual structure, header/footer boxes, tables, checkboxes,
typography, red non-conformity highlight, evidence photo placement, and signature
sections inspected from the supplied reference document. All text is structured,
searchable vector PDF text generated with ReportLab (never a background overlay).
"""

from __future__ import annotations

import io
from pathlib import Path
from xml.sax.saxutils import escape

from django.conf import settings
from PIL import Image as PilImage
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas as pdf_canvas
from reportlab.platypus import (
    Flowable,
    Image as RLImage,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

PAGE_W, PAGE_H = A4
MARGIN = 0.5 * inch
CONTENT_W = PAGE_W - 2 * MARGIN
LOGO_PATH = Path(settings.BASE_DIR) / "static" / "img" / "orascom-logo.png"


class CheckboxInline(Flowable):
    """Draw a crisp vector checkbox with an optional bold X/check mark and label."""

    def __init__(self, label: str, checked: bool = False, size: float = 9.0, bold: bool = False, font_size: float = 9.5):
        super().__init__()
        self.label = label
        self.checked = checked
        self.size = size
        self.bold = bold
        self.font_size = font_size
        self.width = size + 5 + len(label) * font_size * 0.52
        self.height = max(size + 2, font_size + 3)

    def draw(self):
        c = self.canv
        y_box = (self.height - self.size) / 2.0
        c.saveState()
        c.setLineWidth(0.9)
        c.setStrokeColor(colors.black)
        c.rect(0, y_box, self.size, self.size, stroke=1, fill=0)
        if self.checked:
            c.setLineWidth(1.3)
            c.line(1.5, y_box + 1.5, self.size - 1.5, y_box + self.size - 1.5)
            c.line(1.5, y_box + self.size - 1.5, self.size - 1.5, y_box + 1.5)
        c.setFont("Helvetica-Bold" if self.bold else "Helvetica", self.font_size)
        c.setFillColor(colors.black)
        c.drawString(self.size + 4, y_box + 1.0, self.label)
        c.restoreState()


class _NcrNumberedCanvas(pdf_canvas.Canvas):
    """Draws the authoritative 3-column Form F-HSE-0003 Rev. 07 header and footer on every page."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states = []

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self._draw_header_footer(total_pages)
            super().showPage()
        super().save()

    def _draw_header_footer(self, page_count: int):
        c = self
        c.saveState()
        # Header 3-column bordered box
        box_h = 0.72 * inch
        box_y = PAGE_H - MARGIN - box_h
        x0 = MARGIN
        col1_w = CONTENT_W * 0.27
        col2_w = CONTENT_W * 0.44
        col3_w = CONTENT_W * 0.29

        c.setStrokeColor(colors.black)
        c.setLineWidth(1.2)
        c.rect(x0, box_y, CONTENT_W, box_h, stroke=1, fill=0)
        c.line(x0 + col1_w, box_y, x0 + col1_w, box_y + box_h)
        c.line(x0 + col1_w + col2_w, box_y, x0 + col1_w + col2_w, box_y + box_h)

        # Horizontal dividers inside right metadata cell (3 equal rows)
        row_h = box_h / 3.0
        c.setLineWidth(0.9)
        c.line(x0 + col1_w + col2_w, box_y + row_h, x0 + CONTENT_W, box_y + row_h)
        c.line(x0 + col1_w + col2_w, box_y + 2 * row_h, x0 + CONTENT_W, box_y + 2 * row_h)

        # Left cell: ORASCOM Construction logo
        if LOGO_PATH.exists():
            try:
                ir = ImageReader(str(LOGO_PATH))
                iw, ih = ir.getSize()
                max_w = col1_w - 14
                max_h = box_h - 14
                scale = min(max_w / float(iw), max_h / float(ih))
                dw, dh = iw * scale, ih * scale
                c.drawImage(
                    ir,
                    x0 + (col1_w - dw) / 2.0,
                    box_y + (box_h - dh) / 2.0,
                    width=dw,
                    height=dh,
                    mask="auto",
                )
            except Exception:
                c.setFont("Helvetica-Bold", 11)
                c.drawCentredString(x0 + col1_w / 2.0, box_y + box_h / 2.0 - 4, "ORASCOM")
        else:
            c.setFont("Helvetica-Bold", 11)
            c.drawCentredString(x0 + col1_w / 2.0, box_y + box_h / 2.0 - 4, "ORASCOM")

        # Center cell: Report title
        c.setFont("Helvetica-Bold", 12)
        c.setFillColor(colors.black)
        c.drawCentredString(x0 + col1_w + col2_w / 2.0, box_y + box_h / 2.0 - 4, "HSE Non-Conformity Report")

        # Right cell stacked labels
        rx = x0 + col1_w + col2_w + 6
        c.setFont("Helvetica-Bold", 8.5)
        c.drawString(rx, box_y + 2 * row_h + 5.5, "Form Ref.:  F-HSE-0003")
        c.drawString(rx, box_y + row_h + 5.5, "Form Rev.: 07")
        c.drawString(rx, box_y + 5.5, f"Page: {self._pageNumber} of {page_count}")

        # Footer rule & issue date matching Form F-HSE-0003 Rev. 07
        foot_y = MARGIN - 4
        c.setLineWidth(0.7)
        c.line(x0, foot_y + 13, x0 + CONTENT_W, foot_y + 13)
        c.setFont("Helvetica", 8.5)
        c.setFillColor(colors.black)
        c.drawRightString(x0 + CONTENT_W, foot_y + 2, "Form issue/update date: 1/2022")
        c.restoreState()


def _safe_fit_image(file_field, max_w: float, max_h: float):
    """Open private storage image safely via Pillow and return aspect-ratio-preserved RLImage."""
    try:
        file_field.open("rb")
        raw = file_field.read()
        file_field.close()
        pil = PilImage.open(io.BytesIO(raw))
        iw, ih = pil.size
        if iw <= 0 or ih <= 0:
            return None
        scale = min(max_w / float(iw), max_h / float(ih))
        out = io.BytesIO()
        pil.convert("RGB").save(out, format="JPEG", quality=88)
        out.seek(0)
        return RLImage(out, width=iw * scale, height=ih * scale)
    except Exception:
        return None


def _fmt_text(value: str) -> str:
    return escape(value or "").replace("\n", "<br/>")


def _finding_story(
    audit,
    finding,
    finding_idx: int,
    total_findings: int,
    styles: dict,
    *,
    is_continuation: bool = False,
) -> list:
    elements: list = []
    if is_continuation:
        elements.append(PageBreak())

    # Centered title directly under header box (matching reference screenshot)
    title_label = "HSE Non-Conformity Report"
    if total_findings > 1:
        title_label = f"HSE Non-Conformity Report (Finding {finding_idx} of {total_findings})"
    elements.append(Paragraph(title_label, styles["title"]))
    elements.append(Spacer(1, 6))

    # Table 0: Metadata Grid (Report No., Severity Checkboxes, Date, Project, Location, Due date, NCR Classification)
    sev = (getattr(finding, "severity", "") or "MAJOR").upper()
    if sev not in ("MINOR", "MAJOR", "SERIOUS"):
        sev = "MAJOR"
    report_no = audit.ncr_reference or audit.reference_number
    if total_findings > 1:
        report_no = f"{report_no} ({finding_idx:02d})"
    insp_date = audit.inspection_date.strftime("%d %b. %Y") if audit.inspection_date else "—"
    due_date_str = finding.due_date.strftime("%d %b. %Y") if finding.due_date else "—"
    project_str = (audit.project_site or audit.station_facility or audit.title or "—")
    loc_str = finding.exact_location or audit.audit_location or "Jobsite"
    class_str = finding.get_environmental_aspect_display() if hasattr(finding, "get_environmental_aspect_display") else str(finding.environmental_aspect)

    meta_table = Table(
        [
            [
                Paragraph(f"<b>No. of Report:</b> {_fmt_text(report_no)}", styles["cell"]),
                CheckboxInline("Minor", checked=(sev == "MINOR"), size=8.5, font_size=9.5),
                CheckboxInline("Major", checked=(sev == "MAJOR"), size=8.5, font_size=9.5),
                CheckboxInline("Serious", checked=(sev == "SERIOUS"), size=8.5, font_size=9.5),
                Paragraph(f"<b>Date:</b> {_fmt_text(insp_date)}", styles["cell"]),
            ],
            [
                Paragraph(f"<b>Project:</b> {_fmt_text(project_str)}", styles["cell"]),
                Paragraph(f"<b>Location:</b> {_fmt_text(loc_str)}", styles["cell"]),
                "",
                "",
                Paragraph(f"<b>Due date:</b> {_fmt_text(due_date_str)}", styles["cell"]),
            ],
            [
                Paragraph("<b>NCR Classification</b>", styles["cell"]),
                Paragraph(f"<b>{_fmt_text(class_str)}</b>", styles["cell"]),
                "",
                "",
                "",
            ],
        ],
        colWidths=[CONTENT_W * 0.31, CONTENT_W * 0.14, CONTENT_W * 0.14, CONTENT_W * 0.15, CONTENT_W * 0.26],
    )
    meta_table.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.7, colors.black),
                ("BOX", (0, 0), (-1, -1), 1.0, colors.black),
                ("SPAN", (1, 1), (3, 1)),
                ("SPAN", (1, 2), (4, 2)),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    elements.append(meta_table)
    elements.append(Spacer(1, 8))

    # Description of Non-Conformity box (with optional applicable requirement + observed condition + red non-conformity text)
    desc_parts = ["<b>Description of Non-Conformity:</b>"]
    if finding.applicable_requirement:
        desc_parts[0] = f"<b>Description of Non-Conformity:</b> ({_fmt_text(finding.applicable_requirement)})"
    if finding.observed_condition:
        desc_parts.append(f"{_fmt_text(finding.observed_condition)}")
    if finding.title:
        desc_parts.append(f"<b>{_fmt_text(finding.title)}</b>")
    desc_parts.append(f"<font color='#C00000'>{_fmt_text(finding.description)}</font>")
    if finding.immediate_action_taken:
        desc_parts.append(f"<b>Immediate Action Taken:</b> {_fmt_text(finding.immediate_action_taken)}")

    desc_box = Table([[Paragraph("<br/>".join(desc_parts), styles["desc"])]], colWidths=[CONTENT_W])
    desc_box.setStyle(
        TableStyle(
            [
                ("BOX", (0, 0), (-1, -1), 0.9, colors.black),
                ("LEFTPADDING", (0, 0), (-1, -1), 7),
                ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    elements.append(desc_box)
    elements.append(Spacer(1, 5))

    # Prepared by table
    elements.append(Paragraph("Prepared by: -", styles["section"]))
    elements.append(Spacer(1, 3))
    auditor_name = audit.auditor.full_name if audit.auditor_id else "—"
    auditor_pos = audit.auditor.get_role_display() if audit.auditor_id else "HSE Auditor"
    prep_tbl = Table(
        [
            [
                Paragraph(f"<b>Name:</b> {_fmt_text(auditor_name)}", styles["cell"]),
                Paragraph(f"<b>Position:</b> {_fmt_text(auditor_pos)}", styles["cell"]),
            ]
        ],
        colWidths=[CONTENT_W * 0.48, CONTENT_W * 0.52],
    )
    prep_tbl.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.7, colors.black),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    elements.append(prep_tbl)
    elements.append(Spacer(1, 5))

    # Root Causes 2-row vector checkboxes
    rc_set = {str(x).upper() for x in (finding.root_causes or [])}
    other_label = "Other"
    if finding.root_cause_other:
        other_label = f"Other: {finding.root_cause_other[:30]}"
    elements.append(Paragraph("Root Causes:", styles["section"]))
    elements.append(Spacer(1, 2))
    rc_tbl = Table(
        [
            [
                CheckboxInline("Lack of Training", checked=("LACK_OF_TRAINING" in rc_set), size=9, font_size=9.5),
                CheckboxInline("Lack of Supervision", checked=("LACK_OF_SUPERVISION" in rc_set), size=9, font_size=9.5),
                CheckboxInline("Lack of Resources", checked=("LACK_OF_RESOURCES" in rc_set), size=9, font_size=9.5),
            ],
            [
                CheckboxInline("Management", checked=("MANAGEMENT" in rc_set), size=9, font_size=9.5),
                CheckboxInline(other_label, checked=("OTHER" in rc_set), size=9, font_size=9.5),
                "",
            ],
        ],
        colWidths=[CONTENT_W * 0.31, CONTENT_W * 0.35, CONTENT_W * 0.34],
    )
    rc_tbl.setStyle(
        TableStyle(
            [
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    elements.append(rc_tbl)
    elements.append(Spacer(1, 5))

    # Corrective / Preventive Action Requirements + Evidence photos table
    action_text = finding.required_corrective_action or "—"
    if finding.auditor_comments:
        action_text += f"\n\nNotes: {finding.auditor_comments}"
    photos = list(finding.photos.all())
    primary_img = _safe_fit_image(photos[0].file, CONTENT_W * 0.48, 2.05 * inch) if photos else None
    right_cell_content = (
        primary_img
        if primary_img is not None
        else Paragraph("<i>No evidence photograph attached.</i>", styles["muted"])
    )

    cap_tbl = Table(
        [
            [
                Paragraph("<b>Corrective/ Preventive Action Requirements</b>", styles["cell"]),
                Paragraph("<b>Evidence photos</b>", styles["cell_center"]),
            ],
            [
                Paragraph(f"<b>{_fmt_text(action_text)}</b>", styles["cell"]),
                right_cell_content,
            ],
        ],
        colWidths=[CONTENT_W * 0.48, CONTENT_W * 0.52],
        rowHeights=[None, 2.15 * inch],
    )
    cap_tbl.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.7, colors.black),
                ("BOX", (0, 0), (-1, -1), 1.0, colors.black),
                ("VALIGN", (0, 0), (1, 0), "MIDDLE"),
                ("VALIGN", (0, 1), (0, 1), "TOP"),
                ("VALIGN", (1, 1), (1, 1), "MIDDLE"),
                ("ALIGN", (1, 1), (1, 1), "CENTER"),
                ("LEFTPADDING", (0, 0), (-1, -1), 7),
                ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    elements.append(cap_tbl)
    elements.append(Spacer(1, 5))

    # Corrective / Preventive Action Responsible signature table
    resp_name = finding.responsible_user.full_name if finding.responsible_user_id else "—"
    resp_pos = finding.responsible_department or (
        finding.responsible_user.get_role_display() if finding.responsible_user_id else "Action Owner"
    )
    elements.append(Paragraph("<b>Corrective/ Preventive Action Responsible:</b>", styles["section"]))
    elements.append(Spacer(1, 3))
    resp_tbl = Table(
        [
            [
                Paragraph(f"<b>Name:</b> {_fmt_text(resp_name)}", styles["cell"]),
                Paragraph(f"<b>Date:</b> {_fmt_text(due_date_str)}", styles["cell"]),
            ],
            [
                Paragraph(f"<b>Position:</b> {_fmt_text(resp_pos)}", styles["cell"]),
                Paragraph("<b>Signature:</b>", styles["cell"]),
            ],
        ],
        colWidths=[CONTENT_W * 0.50, CONTENT_W * 0.50],
    )
    resp_tbl.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.7, colors.black),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    elements.append(resp_tbl)
    elements.append(Spacer(1, 5))

    # Follow up for complying by (HSE Manager) signature table
    mgr_user = audit.verified_by or finding.accountable_reviewer or audit.reviewer
    mgr_name = mgr_user.full_name if mgr_user else "HSE Manager"
    mgr_date = (
        audit.verified_at.strftime("%d %b. %Y")
        if audit.verified_at
        else (insp_date if audit.submitted_at else "—")
    )
    mgr_pos = "HSE Manager"
    elements.append(Paragraph("<b>Follow up for complying by:</b>", styles["section"]))
    elements.append(Spacer(1, 3))
    mgr_tbl = Table(
        [
            [
                Paragraph(f"<b>Name:</b> {_fmt_text(mgr_name)}", styles["cell"]),
                Paragraph(f"<b>Date:</b> {_fmt_text(mgr_date)}", styles["cell"]),
            ],
            [
                Paragraph(f"<b>Position:</b> {_fmt_text(mgr_pos)}", styles["cell"]),
                Paragraph("<b>Signature:</b>", styles["cell"]),
            ],
        ],
        colWidths=[CONTENT_W * 0.50, CONTENT_W * 0.50],
    )
    mgr_tbl.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.7, colors.black),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    elements.append(mgr_tbl)

    # Overflow evidence photos go onto clearly numbered Annex pages
    extra_photos = photos[1:]
    if extra_photos:
        for batch_start in range(0, len(extra_photos), 2):
            elements.append(PageBreak())
            elements.append(
                Paragraph(
                    f"Evidence Photo Annex — {_fmt_text(finding.reference_number)}",
                    styles["title"],
                )
            )
            elements.append(Spacer(1, 10))
            for idx, ph in enumerate(extra_photos[batch_start : batch_start + 2], start=batch_start + 2):
                img = _safe_fit_image(ph.file, CONTENT_W - 12, 3.6 * inch)
                cap = f"Photo {idx}: {ph.caption or ph.original_filename}"
                cell_items = [img if img else Paragraph("<i>Image unavailable</i>", styles["muted"]), Spacer(1, 4), Paragraph(_fmt_text(cap), styles["muted"])]
                ann_tbl = Table([[cell_items]], colWidths=[CONTENT_W])
                ann_tbl.setStyle(
                    TableStyle(
                        [
                            ("BOX", (0, 0), (-1, -1), 0.7, colors.black),
                            ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                            ("TOPPADDING", (0, 0), (-1, -1), 8),
                            ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                        ]
                    )
                )
                elements.append(ann_tbl)
                elements.append(Spacer(1, 12))

    return elements


def build_ncr_pdf_bytes(audit) -> bytes:
    """Build structured searchable-text PDF matching ORASCOM Form F-HSE-0003 Rev. 07."""
    buf = io.BytesIO()
    top_margin = MARGIN + 0.80 * inch
    bottom_margin = MARGIN + 0.24 * inch
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=MARGIN,
        rightMargin=MARGIN,
        topMargin=top_margin,
        bottomMargin=bottom_margin,
        title=f"HSE Non-Conformity Report — {audit.ncr_reference or audit.reference_number}",
        author=audit.auditor.full_name if audit.auditor_id else "ORASCOM HSE",
    )

    styles = {
        "title": ParagraphStyle("NcrTitle", fontName="Helvetica-Bold", fontSize=11.5, alignment=1, spaceAfter=2),
        "section": ParagraphStyle("NcrSec", fontName="Helvetica", fontSize=9.5, spaceBefore=0, spaceAfter=0),
        "cell": ParagraphStyle("NcrCell", fontName="Helvetica", fontSize=9.2, leading=11.8),
        "cell_center": ParagraphStyle("NcrCellC", fontName="Helvetica-Bold", fontSize=9.2, alignment=1),
        "desc": ParagraphStyle("NcrDesc", fontName="Helvetica", fontSize=9.3, leading=12.4),
        "muted": ParagraphStyle("NcrMuted", fontName="Helvetica", fontSize=8.5, textColor=colors.HexColor("#475569"), alignment=1),
    }

    findings = list(audit.findings.select_related("responsible_user", "accountable_reviewer").prefetch_related("photos"))
    story: list = []
    if not findings:
        # Clean empty-draft Form F-HSE-0003 preview
        class _BlankFinding:
            reference_number = "DRAFT"
            title = ""
            environmental_aspect = "OTHER"
            exact_location = audit.audit_location
            observed_condition = ""
            description = audit.summary_notes or "No non-conformity findings recorded yet."
            applicable_requirement = ""
            severity = "MAJOR"
            root_causes = []
            root_cause_other = ""
            immediate_action_taken = ""
            required_corrective_action = "Pending manual entry by Auditor."
            responsible_department = ""
            responsible_user = None
            responsible_user_id = None
            accountable_reviewer = None
            due_date = None
            auditor_comments = ""
            photos = []

            def get_environmental_aspect_display(self):
                return "Pending Finding"

        class _NoPhotos:
            def all(self):
                return []

        blank = _BlankFinding()
        blank.photos = _NoPhotos()
        story.extend(_finding_story(audit, blank, 1, 1, styles, is_continuation=False))
    else:
        for idx, f in enumerate(findings, start=1):
            story.extend(_finding_story(audit, f, idx, len(findings), styles, is_continuation=(idx > 1)))

    doc.build(story, canvasmaker=_NcrNumberedCanvas)
    return buf.getvalue()
