"""Tests for real backend image-analysis progress tracking & Uiverse loader UI."""

from __future__ import annotations

from io import BytesIO
import re

import pytest
from PIL import Image, ImageDraw
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from django.urls import reverse

from apps.accounts.models import CustomUser
from apps.ai_analysis.progress import get_analysis_progress, set_analysis_progress
from apps.ai_analysis.tasks import run_activity_safety_analysis_task
from apps.observations.models import Activity


def _sample_jpg() -> SimpleUploadedFile:
    img = Image.new("RGB", (400, 300), color=(210, 220, 230))
    draw = ImageDraw.Draw(img)
    draw.rectangle([40, 40, 200, 240], fill=(30, 80, 140), outline=(220, 50, 50), width=4)
    buf = BytesIO()
    img.save(buf, format="JPEG", quality=90)
    return SimpleUploadedFile("loader_test.jpg", buf.getvalue(), content_type="image/jpeg")


@pytest.mark.django_db
def test_workspace_renders_uiverse_analyzing_loader_csp_safely(strong_password):
    mgr = CustomUser.objects.create_manager(
        email="loader.mgr@orascom.local", full_name="Loader Manager", password=strong_password
    )
    eng = CustomUser.objects.create_user(
        email="loader.eng@orascom.local",
        full_name="Loader Engineer",
        password=strong_password,
        created_by=mgr,
        must_change_password=False,
    )
    c = Client()
    assert c.login(email=eng.email, password=strong_password)

    resp = c.get(reverse("observations:workspace"))
    assert resp.status_code == 200
    html = resp.content.decode("utf-8")

    assert "From Uiverse.io by pradip_1434" in html
    assert "hse-loader-wrapper" in html
    assert "hse-loader-letter" in html
    assert "analysis-loader.js" in html
    assert not re.search(r"<script(?![^>]*\bsrc=)", html, re.IGNORECASE)
    for forbidden in ("gemini", "hydrogen", "thinking_level"):
        assert forbidden not in html.lower()


@pytest.mark.django_db
def test_ajax_workspace_progress_tracking_and_rbac(strong_password, monkeypatch):
    mgr = CustomUser.objects.create_manager(
        email="prog.mgr@orascom.local", full_name="Prog Manager", password=strong_password
    )
    eng1 = CustomUser.objects.create_user(
        email="prog.eng1@orascom.local",
        full_name="Prog Eng 1",
        password=strong_password,
        created_by=mgr,
        must_change_password=False,
    )
    eng2 = CustomUser.objects.create_user(
        email="prog.eng2@orascom.local",
        full_name="Prog Eng 2",
        password=strong_password,
        created_by=mgr,
        must_change_password=False,
    )

    c1 = Client()
    assert c1.login(email=eng1.email, password=strong_password)

    # Invalid AJAX upload returns structured JSON 400
    bad_resp = c1.post(
        reverse("observations:workspace"),
        {"title": "ab"},
        HTTP_X_REQUESTED_WITH="XMLHttpRequest",
    )
    assert bad_resp.status_code == 400
    assert bad_resp.json()["ok"] is False

    # Valid AJAX upload spawns background analysis & returns 202 progress_url
    recorded_stages: list[int | None] = []
    real_set = set_analysis_progress

    def spy_progress(activity_id, *, percent, **kwargs):
        recorded_stages.append(percent)
        return real_set(activity_id, percent=percent, **kwargs)

    monkeypatch.setattr("apps.ai_analysis.tasks.set_analysis_progress", spy_progress)
    monkeypatch.setattr(
        "apps.observations.views._launch_background_analysis",
        lambda activity_id, yolo_conf_threshold=None: run_activity_safety_analysis_task(
            activity_id, yolo_conf_threshold=yolo_conf_threshold
        ),
    )

    ok_resp = c1.post(
        reverse("observations:workspace"),
        {
            "photo": _sample_jpg(),
            "analysis_type": "UNSAFE_CONDITION",
            "title": "Exposed cable on mezzanine deck",
            "description": "Damaged electrical cable near damp area.",
            "yolo_confidence_threshold": "0.25",
        },
        HTTP_X_REQUESTED_WITH="XMLHttpRequest",
    )
    assert ok_resp.status_code == 202
    data = ok_resp.json()
    assert data["ok"] is True
    act_id = data["activity_id"]

    # Real sequential progress milestones recorded without fake random percentages
    assert recorded_stages == [10, 25, 45, 75, 88, 100]

    prog_resp = c1.get(data["progress_url"])
    assert prog_resp.status_code == 200
    prog = prog_resp.json()
    assert prog["state"] == "COMPLETED"
    assert prog["percent"] == 100

    # Cross-engineer isolation enforced on progress endpoint
    c2 = Client()
    assert c2.login(email=eng2.email, password=strong_password)
    assert c2.get(reverse("observations:analysis_progress", args=[act_id])).status_code == 403
