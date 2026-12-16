"""Tests for Arabic AI answers, formal report PDF/DOCX, Official Near Miss form, and HSE-P-04 matrix."""

from __future__ import annotations

from io import BytesIO
import pytest
import docx
from PIL import Image, ImageDraw

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import CustomUser
from apps.near_miss.models import NearMissReport
from apps.observations.models import Activity


def _photo(name: str = "site.jpg") -> SimpleUploadedFile:
    buf = BytesIO()
    img = Image.new("RGB", (360, 260), color=(25, 70, 120))
    ImageDraw.Draw(img).rectangle([40, 40, 220, 200], fill=(240, 180, 50))
    img.save(buf, format="JPEG")
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/jpeg")


@pytest.mark.django_db
def test_arabic_ai_answers_simple_guidance_and_official_formal_report(strong_password):
    mgr = CustomUser.objects.create_manager(
        email="mgr.ar@orascom.local", full_name="Manager AR", password=strong_password
    )
    eng = CustomUser.objects.create_user(
        email="eng.ar@orascom.local",
        full_name="Engineer AR",
        password=strong_password,
        created_by=mgr,
        must_change_password=False,
    )

    c_eng = Client()
    assert c_eng.login(email="eng.ar@orascom.local", password=strong_password)
    c_eng.post(
        reverse("observations:workspace"),
        {
            "photo": _photo(),
            "analysis_type": "UNSAFE_CONDITION",
            "title": "Unprotected floor opening near mezzanine edge",
            "work_location_text": "Ahmed Omar Hashem Station — Mezzanine Floor North",
        },
    )
    act = Activity.objects.get(engineer=eng)

    # Switch Engineer to Arabic and verify AI answers render in simple Arabic
    c_eng.post(
        reverse("set_language"),
        {"lang": "ar", "next": reverse("observations:detail", kwargs={"pk": act.id})},
    )
    ar_resp = c_eng.get(reverse("observations:detail", kwargs={"pk": act.id}))
    assert ar_resp.status_code == 200
    assert "أنت محتاج".encode("utf-8") in ar_resp.content
    assert "خطر سقوط من ارتفاع".encode("utf-8") in ar_resp.content
    assert "١. إزالة الخطر".encode("utf-8") in ar_resp.content
    assert b"gemini" not in ar_resp.content.lower()
    assert b"hydrogen" not in ar_resp.content.lower()

    # Official formal report view, DOCX, and PDF
    rep_html = c_eng.get(
        reverse("observations:official_report", kwargs={"pk": act.id}) + "?report_lang=ar"
    )
    assert rep_html.status_code == 200
    assert "شركة أوراسكوم للإنشاءات".encode("utf-8") in rep_html.content
    assert "محطة أحمد عمر هاشم".encode("utf-8") in rep_html.content

    rep_docx = c_eng.get(
        reverse("observations:official_report_docx", kwargs={"pk": act.id}) + "?report_lang=ar"
    )
    assert rep_docx.status_code == 200
    parsed_doc = docx.Document(BytesIO(rep_docx.content))
    doc_text = "\n".join(
        cell.text for tbl in parsed_doc.tables for row in tbl.rows for cell in row.cells
    )
    assert "561" in doc_text

    rep_pdf = c_eng.get(
        reverse("observations:official_report_pdf", kwargs={"pk": act.id}) + "?report_lang=ar"
    )
    assert rep_pdf.status_code == 200
    assert rep_pdf["Content-Type"] == "application/pdf"
    assert rep_pdf.content.startswith(b"%PDF-")


@pytest.mark.django_db
def test_official_near_miss_form_print_docx_pdf_and_isolation(strong_password):
    mgr = CustomUser.objects.create_manager(
        email="mgr.nm@orascom.local", full_name="Manager NM", password=strong_password
    )
    eng1 = CustomUser.objects.create_user(
        email="eng1.nm@orascom.local",
        full_name="Omar Ahmed",
        password=strong_password,
        created_by=mgr,
        must_change_password=False,
    )
    eng2 = CustomUser.objects.create_user(
        email="eng2.nm@orascom.local",
        full_name="Other Eng",
        password=strong_password,
        created_by=mgr,
        must_change_password=False,
    )

    c1 = Client()
    assert c1.login(email="eng1.nm@orascom.local", password=strong_password)
    resp = c1.post(
        reverse("near_miss:index"),
        {
            "project_no": "561",
            "project_name": "Ahmed Omar Hashem Station (A.O.H.S)",
            "title": "Worker tripped over timber beam at mezzanine",
            "photo": _photo("beam.jpg"),
            "occurred_at": timezone.now().strftime("%Y-%m-%dT%H:%M"),
            "optional_work_location": "Mezzanine - North Building",
            "what_happened": "While carrying a pipe, worker tripped over protruding timber beam.",
            "potential_consequences": "Serious fall or fracture injury.",
            "risk_potential": "MAJOR",
            "immediate_action_taken": "Removed protruding bottom timber beam and marked entrance.",
            "witness_1_name": "Yousef Mortada",
            "witness_1_contact": "01000000000",
            "investigation_finding": "Protruding bottom timber cross-beam left in door frame opening.",
            "recommendations": "Remove bottom timber cross-beams immediately after fixing.",
            "sr_hse_supervisor_name": "Omar Ahmed",
            "safety_manager_name": "Eng. Nader Mohamed",
            "site_manager_name": "Eng. John Zarif",
            "open_print_form": "1",
        },
        follow=True,
    )
    assert resp.status_code == 200
    nm = NearMissReport.objects.get(activity__engineer=eng1)
    assert nm.risk_potential == "MAJOR"
    assert nm.witness_1_name == "Yousef Mortada"

    # Ready-to-print HTML replica contains filled Orascom form fields
    assert b"561" in resp.content
    assert b"Ahmed Omar Hashem Station (A.O.H.S)" in resp.content
    assert b"Yousef Mortada" in resp.content
    assert b"Eng. Nader Mohamed" in resp.content
    assert b"Eng. John Zarif" in resp.content
    assert "Distribution: Original".encode("utf-8") in resp.content

    # Official DOCX download populates Word tables accurately
    docx_resp = c1.get(reverse("near_miss:export_docx", kwargs={"pk": nm.id}))
    assert docx_resp.status_code == 200
    filled_doc = docx.Document(BytesIO(docx_resp.content))
    all_cells = "\n".join(
        cell.text for tbl in filled_doc.tables for row in tbl.rows for cell in row.cells
    )
    assert "Yousef Mortada" in all_cells
    assert "Protruding bottom timber cross-beam" in all_cells
    assert "Eng. Nader Mohamed" in all_cells

    # Official PDF export succeeds
    pdf_resp = c1.get(reverse("near_miss:export_pdf", kwargs={"pk": nm.id}))
    assert pdf_resp.status_code == 200
    assert pdf_resp["Content-Type"] == "application/pdf"
    assert pdf_resp.content.startswith(b"%PDF-")

    # Another engineer cannot access print, DOCX, or PDF
    c2 = Client()
    assert c2.login(email="eng2.nm@orascom.local", password=strong_password)
    assert c2.get(reverse("near_miss:print_form", kwargs={"pk": nm.id})).status_code == 403
    assert c2.get(reverse("near_miss:export_docx", kwargs={"pk": nm.id})).status_code == 403
    assert c2.get(reverse("near_miss:export_pdf", kwargs={"pk": nm.id})).status_code == 403


@pytest.mark.django_db
def test_detailed_color_coded_hse_p04_risk_matrix(strong_password):
    mgr = CustomUser.objects.create_manager(
        email="mgr.mtx@orascom.local", full_name="Manager Matrix", password=strong_password
    )
    c = Client()
    assert c.login(email="mgr.mtx@orascom.local", password=strong_password)

    resp = c.get(reverse("risk_assessment:index"))
    assert resp.status_code == 200
    for expected in (
        b"People",
        b"Assets",
        b"Environment",
        b"Reputation",
        b"risk-cell-low",
        b"risk-cell-medium",
        b"risk-cell-high",
        b"HIGH / INTOLERABLE RISK",
    ):
        assert expected in resp.content

    c.post(reverse("set_language"), {"lang": "ar", "next": reverse("risk_assessment:index")})
    ar_resp = c.get(reverse("risk_assessment:index"))
    assert ar_resp.status_code == 200
    assert "الأفراد".encode("utf-8") in ar_resp.content
    assert "الممتلكات".encode("utf-8") in ar_resp.content
    assert "البيئة".encode("utf-8") in ar_resp.content
    assert "السمعة".encode("utf-8") in ar_resp.content
