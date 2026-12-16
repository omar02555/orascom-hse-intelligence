"""Tests for the dedicated single-purpose Quick AI Photo Scan page."""

from __future__ import annotations

from io import BytesIO
import re

import pytest
from PIL import Image, ImageDraw
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from django.urls import reverse

from apps.accounts.models import CustomUser
from apps.observations.models import Activity


def _photo_file() -> SimpleUploadedFile:
    img = Image.new("RGB", (480, 360), color=(215, 220, 228))
    draw = ImageDraw.Draw(img)
    draw.rectangle([60, 80, 220, 300], fill=(35, 85, 145), outline=(210, 40, 40), width=4)
    buf = BytesIO()
    img.save(buf, format="JPEG", quality=90)
    return SimpleUploadedFile("quick_scan.jpg", buf.getvalue(), content_type="image/jpeg")


@pytest.mark.django_db
def test_quick_scan_has_only_photo_and_location_inputs_and_runs_analysis(strong_password):
    mgr = CustomUser.objects.create_manager(
        email="qs.mgr@orascom.local", full_name="QS Manager", password=strong_password
    )
    eng = CustomUser.objects.create_user(
        email="qs.eng@orascom.local",
        full_name="QS Engineer",
        password=strong_password,
        created_by=mgr,
        must_change_password=False,
    )

    c = Client()
    assert c.login(email=eng.email, password=strong_password)

    url = reverse("observations:quick_scan")
    get_resp = c.get(url)
    assert get_resp.status_code == 200
    html = get_resp.content.decode("utf-8")

    # Only photo + work_location_text inputs exist on this page
    assert 'name="photo"' in html
    assert 'name="work_location_text"' in html
    assert 'name="title"' not in html
    assert 'name="analysis_type"' not in html
    assert 'name="description"' not in html
    assert 'name="is_near_miss"' not in html
    assert 'name="yolo_confidence_threshold"' not in html
    assert "analysis-loader.js" in html
    assert not re.search(r"<script(?![^>]*\bsrc=)", html, re.IGNORECASE)
    for forbidden in ("gemini", "hydrogen", "thinking_level"):
        assert forbidden not in html.lower()

    # Standard POST creates Activity + AI analysis + YOLO run cleanly
    post_resp = c.post(
        url,
        {
            "photo": _photo_file(),
            "work_location_text": "Ground Floor North",
        },
        follow=True,
    )
    assert post_resp.status_code == 200
    act = Activity.objects.order_by("-created_at").first()
    assert act is not None
    assert act.work_location_text == "Ground Floor North"
    assert "Ground Floor North" in act.title
    assert act.latest_yolo_run is not None
    assert act.latest_analysis is not None

    # AJAX POST returns 202 JSON progress URL
    ajax_resp = c.post(
        url,
        {
            "photo": _photo_file(),
            "work_location_text": "Mezzanine North",
        },
        HTTP_X_REQUESTED_WITH="XMLHttpRequest",
    )
    assert ajax_resp.status_code == 202
    assert ajax_resp.json()["ok"] is True
