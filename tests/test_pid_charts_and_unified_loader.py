"""Tests for StationDiagram P&ID DB/PDFs, AI P&ID integration, 10 charts, and unified loader."""

from __future__ import annotations

from io import BytesIO
import pytest
from PIL import Image, ImageDraw

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import Client
from django.urls import reverse

from apps.accounts.models import CustomUser
from apps.analytics.services import compute_ten_charts_payload
from apps.observations.models import Activity
from apps.station_diagrams.models import StationDiagram
from apps.station_diagrams.retriever import retrieve_matching_station_diagram


def _sample_photo() -> SimpleUploadedFile:
    buf = BytesIO()
    img = Image.new("RGB", (400, 300), color=(40, 80, 120))
    ImageDraw.Draw(img).rectangle([50, 50, 260, 220], fill=(230, 185, 65))
    img.save(buf, format="JPEG")
    return SimpleUploadedFile("pid_field_check.jpg", buf.getvalue(), content_type="image/jpeg")


@pytest.mark.django_db
def test_station_pid_seeding_assets_and_ai_photo_correlation(strong_password):
    call_command("seed_station_diagrams")
    assert StationDiagram.objects.count() == 6

    matched = retrieve_matching_station_diagram(
        work_location_text="Ahmed Omar Hashem Station — Mezzanine Floor North"
    )
    assert matched is not None
    assert matched["code"] == "AOH-PID-N-MZ"
    assert matched["pdf_page_number"] == 2
    assert matched["pdf_filename"] == "ahmed_omar_hashem_north_sector.pdf"

    mgr = CustomUser.objects.create_manager(
        email="mgr.pid@orascom.local", full_name="Manager PID", password=strong_password
    )
    eng = CustomUser.objects.create_user(
        email="eng.pid@orascom.local",
        full_name="Engineer PID",
        password=strong_password,
        created_by=mgr,
        must_change_password=False,
    )

    c = Client()
    assert c.login(email="eng.pid@orascom.local", password=strong_password)

    # P&ID PDF and sheet PNG serve 200 OK
    pdf_resp = c.get(reverse("station_diagrams:sector_pdf", args=["north"]))
    assert pdf_resp.status_code == 200
    assert pdf_resp["Content-Type"] == "application/pdf"

    sheet_resp = c.get(reverse("station_diagrams:sheet_image", args=["mezzanine-floor-north"]))
    assert sheet_resp.status_code == 200
    assert sheet_resp["Content-Type"] == "image/png"

    # Field photo submission attaches matched Station P&ID context into AIAnalysis & detail view
    det_resp = c.post(
        reverse("observations:quick_scan"),
        {
            "photo": _sample_photo(),
            "work_location_text": "Ahmed Omar Hashem Station — Mezzanine Floor North",
        },
        follow=True,
    )
    assert det_resp.status_code == 200
    act = Activity.objects.get(engineer=eng)
    assert act.latest_analysis.raw_payload.get("station_pid_context", {}).get("code") == "AOH-PID-N-MZ"
    assert b"AOH-PID-N-MZ" in det_resp.content

    # Unified loader present on Near Miss and Before/After pages
    for url_name in ("near_miss:index", "observations:before_after"):
        page = c.get(reverse(url_name))
        assert page.status_code == 200
        assert b"hse-analysis-loader-box" in page.content
        assert b"analysis-loader.js" in page.content

    # All 10 Manager Dashboard chart series populate cleanly
    charts = compute_ten_charts_payload({})
    assert len(charts) == 10
    assert charts["cumulative_volume"]["values"][-1] >= 1
