"""Tests for Orascom branding, AI model hiding, EN/AR i18n, Engineer charts, and Station P&ID."""

from __future__ import annotations

from io import BytesIO
import pytest
from PIL import Image, ImageDraw

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from django.urls import reverse

from apps.accounts.models import CustomUser
from apps.observations.models import Activity


def _sample_photo() -> SimpleUploadedFile:
    buf = BytesIO()
    img = Image.new("RGB", (360, 260), color=(20, 65, 110))
    ImageDraw.Draw(img).rectangle([40, 40, 200, 180], fill=(230, 190, 60))
    img.save(buf, format="JPEG")
    return SimpleUploadedFile("station_check.jpg", buf.getvalue(), content_type="image/jpeg")


def _assert_no_ai_model_leak(content_bytes: bytes) -> None:
    lowered = content_bytes.lower()
    for forbidden in (b"gemini", b"hydrogen", b"google gemini", b"thinking_level"):
        assert forbidden not in lowered, f"Forbidden AI model string leaked in HTML: {forbidden!r}"


@pytest.mark.django_db
def test_no_ai_model_name_visible_across_pages_and_bilingual_switch(strong_password):
    mgr = CustomUser.objects.create_manager(
        email="mgr.brand@orascom.local", full_name="Manager Brand", password=strong_password
    )
    eng = CustomUser.objects.create_user(
        email="eng.brand@orascom.local",
        full_name="Engineer Brand",
        password=strong_password,
        created_by=mgr,
        must_change_password=False,
    )

    anon = Client()
    login_resp = anon.get(reverse("accounts:login"))
    assert login_resp.status_code == 200
    assert b"orascom-logo" in login_resp.content
    assert b"Ahmed Omar Hashem Station" in login_resp.content
    _assert_no_ai_model_leak(login_resp.content)

    # Switch language to Arabic on anonymous login page
    ar_resp = anon.post(
        reverse("set_language"),
        {"lang": "ar", "next": reverse("accounts:login")},
        follow=True,
    )
    assert ar_resp.status_code == 200
    assert b'<html lang="ar" dir="rtl">' in ar_resp.content
    assert "محطة أحمد عمر هاشم".encode("utf-8") in ar_resp.content
    _assert_no_ai_model_leak(ar_resp.content)

    # Switch back to English
    en_resp = anon.post(
        reverse("set_language"),
        {"lang": "en", "next": reverse("accounts:login")},
        follow=True,
    )
    assert b'<html lang="en" dir="ltr">' in en_resp.content

    # Engineer uploads observation & checks Workspace + Detail
    c_eng = Client()
    assert c_eng.login(email="eng.brand@orascom.local", password=strong_password)
    ws_resp = c_eng.get(reverse("observations:workspace"))
    assert ws_resp.status_code == 200
    _assert_no_ai_model_leak(ws_resp.content)

    det_resp = c_eng.post(
        reverse("observations:workspace"),
        {
            "photo": _sample_photo(),
            "analysis_type": "UNSAFE_CONDITION",
            "title": "Unprotected mezzanine edge at North Sector",
            "work_location_text": "Ahmed Omar Hashem Station — Mezzanine Floor North",
        },
        follow=True,
    )
    assert det_resp.status_code == 200
    assert b"ORASCOM HSE Intelligence" in det_resp.content
    _assert_no_ai_model_leak(det_resp.content)

    act = Activity.objects.get(engineer=eng)

    # Manager inspects Dashboard + Observation Detail + Arabic mode
    c_mgr = Client()
    assert c_mgr.login(email="mgr.brand@orascom.local", password=strong_password)
    mgr_dash = c_mgr.get(reverse("manager:dashboard"))
    assert mgr_dash.status_code == 200
    _assert_no_ai_model_leak(mgr_dash.content)

    mgr_det = c_mgr.get(reverse("observations:detail", kwargs={"pk": act.id}))
    assert mgr_det.status_code == 200
    _assert_no_ai_model_leak(mgr_det.content)

    c_mgr.post(
        reverse("set_language"),
        {"lang": "ar", "next": reverse("manager:dashboard")},
        follow=True,
    )
    mgr_ar = c_mgr.get(reverse("manager:dashboard"))
    assert b'<html lang="ar" dir="rtl">' in mgr_ar.content
    assert "لوحة تحكم مدير السلامة".encode("utf-8") in mgr_ar.content


@pytest.mark.django_db
def test_individual_engineer_performance_charts_and_team_overview_api(strong_password):
    mgr = CustomUser.objects.create_manager(
        email="mgr.perf@orascom.local", full_name="Manager Perf", password=strong_password
    )
    eng = CustomUser.objects.create_user(
        email="eng.perf@orascom.local",
        full_name="Engineer Perf",
        password=strong_password,
        created_by=mgr,
        must_change_password=False,
    )

    c_eng = Client()
    assert c_eng.login(email="eng.perf@orascom.local", password=strong_password)
    c_eng.post(
        reverse("observations:workspace"),
        {
            "photo": _sample_photo(),
            "analysis_type": "UNSAFE_CONDITION",
            "title": "Exposed cable in Ground Floor South",
            "work_location_text": "Ahmed Omar Hashem Station — Ground Floor South",
        },
    )

    # Engineer must be forbidden from Manager performance chart APIs
    assert (
        c_eng.get(reverse("performance:engineer_charts_data", kwargs={"engineer_id": eng.id})).status_code
        == 403
    )
    assert c_eng.get(reverse("performance:overview_charts_data")).status_code == 403

    # Manager accesses Engineer Performance Profile + JSON chart endpoints
    c_mgr = Client()
    assert c_mgr.login(email="mgr.perf@orascom.local", password=strong_password)
    page_resp = c_mgr.get(reverse("performance:engineer_detail", kwargs={"engineer_id": eng.id}))
    assert page_resp.status_code == 200
    assert b"eng-chart-timeline" in page_resp.content
    assert b"eng-chart-quality" in page_resp.content

    eng_charts = c_mgr.get(
        reverse("performance:engineer_charts_data", kwargs={"engineer_id": eng.id})
    )
    assert eng_charts.status_code == 200
    payload = eng_charts.json()
    for key in (
        "activity_timeline",
        "activity_types",
        "hazard_categories",
        "severity_split",
        "status_pipeline",
        "quality_profile",
    ):
        assert key in payload
        assert "labels" in payload[key]
        assert "values" in payload[key]
    assert sum(payload["activity_types"]["values"]) == 1

    team_charts = c_mgr.get(reverse("performance:overview_charts_data"))
    assert team_charts.status_code == 200
    team_data = team_charts.json()
    assert "Engineer Perf" in team_data["labels"]
    assert team_data["activities"] == [1]


@pytest.mark.django_db
def test_ahmed_omar_hashem_station_pid_module_auth_and_diagrams(strong_password):
    mgr = CustomUser.objects.create_manager(
        email="mgr.pid@orascom.local", full_name="Manager PID", password=strong_password
    )
    CustomUser.objects.create_user(
        email="eng.pid@orascom.local",
        full_name="Engineer PID",
        password=strong_password,
        created_by=mgr,
        must_change_password=False,
    )

    # Anonymous requests redirect to login
    anon = Client()
    assert anon.get(reverse("station_diagrams:hub")).status_code == 302
    assert (
        anon.get(
            reverse("station_diagrams:sheet_image", kwargs={"slug": "mezzanine-floor-south"})
        ).status_code
        == 302
    )

    # Authenticated Engineer & Manager access P&ID diagrams and PDF packages
    c_eng = Client()
    assert c_eng.login(email="eng.pid@orascom.local", password=strong_password)
    hub_resp = c_eng.get(reverse("station_diagrams:hub") + "?sheet=mezzanine-floor-south")
    assert hub_resp.status_code == 200
    assert b"Ahmed Omar Hashem Station" in hub_resp.content
    assert b"AOH-PID-S-MZ" in hub_resp.content

    img_resp = c_eng.get(
        reverse("station_diagrams:sheet_image", kwargs={"slug": "mezzanine-floor-south"})
    )
    assert img_resp.status_code == 200
    assert img_resp["Content-Type"] == "image/png"
    img_bytes = b"".join(img_resp.streaming_content)
    with Image.open(BytesIO(img_bytes)) as opened:
        assert opened.width > opened.height

    pdf_resp = c_eng.get(reverse("station_diagrams:sector_pdf", kwargs={"wing": "north"}))
    assert pdf_resp.status_code == 200
    assert pdf_resp["Content-Type"] == "application/pdf"
    pdf_bytes = b"".join(pdf_resp.streaming_content)
    assert pdf_bytes.startswith(b"%PDF-")
