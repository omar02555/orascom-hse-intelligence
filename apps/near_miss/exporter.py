"""Official Orascom Construction Near Miss Form (.docx template filler + PDF converter)."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path

from django.conf import settings
import docx

TEMPLATE_DOCX_PATH = (
    Path(settings.BASE_DIR) / "source_documents" / "forms" / "orascom_near_miss_template.docx"
)


def _replace_cell_text(cell, value: str) -> None:
    if not cell.paragraphs:
        cell.text = value
        return
    p = cell.paragraphs[0]
    for extra in cell.paragraphs[1:]:
        for run in extra.runs:
            run.text = ""
    if p.runs:
        p.runs[0].text = value
        for r in p.runs[1:]:
            r.text = ""
    else:
        p.add_run(value)


def resolved_finding_text(report) -> str:
    if report.investigation_finding and report.investigation_finding.strip():
        return report.investigation_finding.strip()
    parts = [report.what_happened.strip()]
    if report.potential_consequences:
        parts.append(f"Potential consequences: {report.potential_consequences.strip()}")
    latest = report.activity.latest_analysis
    if latest and latest.hazards.exists():
        haz = latest.hazards.first()
        if haz and haz.reasonable_safety_inference:
            parts.append(haz.reasonable_safety_inference.strip())
    return "\n".join(p for p in parts if p)


def resolved_recommendations_text(report) -> str:
    if report.recommendations and report.recommendations.strip():
        return report.recommendations.strip()
    parts = [report.immediate_action_taken.strip()]
    latest = report.activity.latest_analysis
    if latest and latest.hazards.exists():
        haz = latest.hazards.first()
        if haz and haz.recommended_corrective_actions:
            parts.extend(str(item) for item in haz.recommended_corrective_actions[:2])
    return "\n".join(p for p in parts if p)


def build_official_near_miss_docx(report) -> bytes:
    """Populate the exact uploaded Orascom Near Miss Word template and return .docx bytes."""
    if TEMPLATE_DOCX_PATH.is_file():
        doc = docx.Document(str(TEMPLATE_DOCX_PATH))
    else:
        doc = docx.Document()

    date_str = report.occurred_at.strftime("%d %B %Y")
    time_str = report.occurred_at.strftime("%H:%M")
    location_str = (
        report.optional_work_location
        or report.activity.work_location_text
        or "Ahmed Omar Hashem Station (A.O.H.S)"
    )
    proj_no = report.project_no or "561"
    proj_name = report.project_name or "Ahmed Omar Hashem Station (A.O.H.S)"
    finding_txt = resolved_finding_text(report)
    rec_txt = resolved_recommendations_text(report)
    sr_hse = report.sr_hse_supervisor_name or report.activity.engineer.full_name
    safety_mgr = report.safety_manager_name or "Eng. Nader Mohamed"
    site_mgr = report.site_manager_name or "Eng. John Zarif"

    if len(doc.tables) >= 5:
        t0, t1, t2, t3, t4 = doc.tables[:5]
        # Table 0: Project header
        _replace_cell_text(t0.rows[0].cells[0], f"Project No. رقم المشروع :{proj_no}")
        _replace_cell_text(t0.rows[0].cells[3], proj_name)
        _replace_cell_text(t0.rows[0].cells[5], date_str)

        # Table 1: Location / Date / Time / Description
        _replace_cell_text(t1.rows[0].cells[2], location_str)
        _replace_cell_text(t1.rows[0].cells[5], date_str)
        _replace_cell_text(t1.rows[0].cells[7], time_str)
        _replace_cell_text(t1.rows[3].cells[3], report.what_happened.strip())

        # Table 2: Witnesses
        _replace_cell_text(t2.rows[0].cells[2], report.witness_1_name or "")
        _replace_cell_text(t2.rows[0].cells[5], report.witness_1_contact or "")
        _replace_cell_text(t2.rows[2].cells[2], report.witness_2_name or "")
        _replace_cell_text(t2.rows[2].cells[5], report.witness_2_contact or "")

        # Table 3: Risk potential + Finding + Recommendations
        is_major = (report.risk_potential or "MINOR").upper() == "MAJOR"
        _replace_cell_text(t3.rows[0].cells[6], "☐ Minor بسيط" if is_major else "☑ Minor بسيط")
        _replace_cell_text(t3.rows[0].cells[8], "☑ Major عالى" if is_major else "☐ Major عالى")
        _replace_cell_text(t3.rows[4].cells[2], finding_txt)
        _replace_cell_text(t3.rows[7].cells[1], rec_txt)

        # Table 4: Signatories
        _replace_cell_text(t4.rows[0].cells[2], sr_hse)
        _replace_cell_text(t4.rows[0].cells[8], date_str)
        _replace_cell_text(t4.rows[3].cells[2], safety_mgr)
        _replace_cell_text(t4.rows[3].cells[8], date_str)
        _replace_cell_text(t4.rows[6].cells[2], site_mgr)
        _replace_cell_text(t4.rows[6].cells[8], date_str)

    out = BytesIO()
    doc.save(out)
    return out.getvalue()
