"""Phase C tests: Near Miss, Before/After pairs, immutability, revisions, and closure gate."""

from __future__ import annotations

from io import BytesIO
import pytest
from PIL import Image

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import CustomUser
from apps.near_miss.models import NearMissReport
from apps.observations.models import Activity, BeforeAfterComparison


def _textured_jpeg(name: str, base_rgb: tuple[int, int, int]) -> SimpleUploadedFile:
    buf = BytesIO()
    img = Image.new("RGB", (320, 240), color=base_rgb)
    for x in range(0, 320, 16):
        for y in range(0, 240, 16):
            img.putpixel((x, y), (220, 220, 220))
    img.save(buf, format="JPEG")
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/jpeg")


@pytest.mark.django_db
def test_near_miss_reporting_and_cross_engineer_isolation(strong_password):
    mgr = CustomUser.objects.create_manager(
        email="mgr@orascom.local", full_name="Manager", password=strong_password
    )
    eng1 = CustomUser.objects.create_user(
        email="eng1@orascom.local",
        full_name="Eng One",
        password=strong_password,
        created_by=mgr,
        must_change_password=False,
    )
    eng2 = CustomUser.objects.create_user(
        email="eng2@orascom.local",
        full_name="Eng Two",
        password=strong_password,
        created_by=mgr,
        must_change_password=False,
    )

    c1 = Client()
    assert c1.login(email="eng1@orascom.local", password=strong_password)
    resp = c1.post(
        reverse("near_miss:index"),
        {
            "title": "Dropped hammer missed worker below scaffold",
            "photo": _textured_jpeg("nm.jpg", (70, 50, 40)),
            "occurred_at": timezone.now().strftime("%Y-%m-%dT%H:%M"),
            "optional_work_location": "North Stairwell",
            "what_happened": "Unsecured hand tool slipped off scaffold platform edge.",
            "potential_consequences": "Head injury to worker walking below.",
            "immediate_action_taken": "Installed toe-board and barricaded drop zone.",
            "additional_comments": "Tool lanyards requested.",
        },
        follow=True,
    )
    assert resp.status_code == 200
    assert NearMissReport.objects.filter(activity__engineer=eng1).count() == 1
    act = Activity.objects.get(engineer=eng1)

    # Eng2 cannot view Eng1's Near Miss or private media
    c2 = Client()
    assert c2.login(email="eng2@orascom.local", password=strong_password)
    assert c2.get(reverse("observations:detail", kwargs={"pk": act.id})).status_code == 403
    media = act.media_items.first()
    assert c2.get(reverse("observations:private_media", kwargs={"media_id": media.id})).status_code == 403


@pytest.mark.django_db
def test_before_after_workflow_immutability_and_manager_closure_gate(strong_password):
    mgr = CustomUser.objects.create_manager(
        email="mgr@orascom.local", full_name="Manager", password=strong_password
    )
    eng = CustomUser.objects.create_user(
        email="eng@orascom.local",
        full_name="Eng One",
        password=strong_password,
        created_by=mgr,
        must_change_password=False,
    )
    c_eng = Client()
    assert c_eng.login(email="eng@orascom.local", password=strong_password)

    # Missing Before photo rejected on new Before/After pair
    missing_before = c_eng.post(
        reverse("observations:before_after"),
        {
            "title": "Staircase void cover",
            "after_photo": _textured_jpeg("after.jpg", (30, 110, 60)),
            "reported_action_taken": "Installed plywood cover.",
        },
    )
    assert missing_before.status_code == 400

    # Valid Before/After pair
    ok_resp = c_eng.post(
        reverse("observations:before_after"),
        {
            "title": "Staircase void guardrail installation",
            "before_photo": _textured_jpeg("before.jpg", (160, 40, 40)),
            "after_photo": _textured_jpeg("after.jpg", (30, 120, 70)),
            "reported_action_taken": "Installed rigid double guardrail and toe-board.",
        },
        follow=True,
    )
    assert ok_resp.status_code == 200
    act = Activity.objects.get(engineer=eng)
    assert act.status == Activity.Status.MANAGER_REVIEW_REQUIRED
    comp = BeforeAfterComparison.objects.get(activity=act)
    assert comp.ai_assessment in {
        BeforeAfterComparison.AIAssessment.FURTHER_PHYSICAL_VERIFICATION_REQUIRED,
        BeforeAfterComparison.AIAssessment.INSUFFICIENT_EVIDENCE,
    }

    # Media & AI analysis are immutable
    media = act.media_items.first()
    analysis = act.latest_analysis
    with pytest.raises(PermissionError):
        media.delete()
    with pytest.raises(PermissionError):
        analysis.summary = "Tampered"
        analysis.save()

    # Auditable revision works cleanly
    rev_resp = c_eng.post(
        reverse("activity_history:revise", kwargs={"pk": act.id}),
        {"reason": "Added exact floor elevation note", "work_location_text": "Level 3 Core"},
    )
    assert rev_resp.status_code == 302
    assert act.revisions.count() == 1

    # Engineer cannot verify/close
    assert (
        c_eng.post(
            reverse("observations:manager_review", kwargs={"pk": act.id}),
            {
                "decision": "VERIFIED_CLOSED",
                "comments": "Self-closing",
                "physical_verification_confirmed": "on",
            },
        ).status_code
        == 403
    )

    # Manager cannot close without confirming physical verification
    c_mgr = Client()
    assert c_mgr.login(email="mgr@orascom.local", password=strong_password)
    c_mgr.post(
        reverse("observations:manager_review", kwargs={"pk": act.id}),
        {"decision": "VERIFIED_CLOSED", "comments": "Looks fine in photo"},
    )
    act.refresh_from_db()
    assert act.status != Activity.Status.CLOSED

    # With physical verification confirmed, Manager closes activity
    c_mgr.post(
        reverse("observations:manager_review", kwargs={"pk": act.id}),
        {
            "decision": "VERIFIED_CLOSED",
            "comments": "Physically inspected guardrail anchors and torque.",
            "physical_verification_confirmed": "on",
        },
    )
    act.refresh_from_db()
    assert act.status == Activity.Status.CLOSED
