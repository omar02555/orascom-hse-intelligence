"""Acceptance tests for YOLO + ORASCOM HSE Intelligence visual hazard detection."""

from __future__ import annotations

from io import BytesIO
import re

import pytest
from PIL import Image, ImageDraw
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from django.urls import reverse

from apps.accounts.models import CustomUser
from apps.ai_analysis.image_annotator import COLOR_BY_CLASSIFICATION, refresh_yolo_run_annotated_image, resolve_effective_box_state
from apps.ai_analysis.models import (
    DetectedHazard,
    DetectionHumanVerification,
    YOLODetectedObject,
    YOLODetectionRun,
)
from apps.ai_analysis.yolo_detector import RawYOLODetection, YOLODetectionOutcome, run_yolo_detection
from apps.audit.models import AuditLog
from apps.observations.models import Activity


def _make_textured_image_bytes(width: int = 640, height: int = 480) -> bytes:
    """Create a crisp textured construction-style RGB JPEG image (passes sharpness check)."""
    img = Image.new("RGB", (width, height), color=(215, 222, 232))
    draw = ImageDraw.Draw(img)
    # High-contrast structural grid & industrial shapes so edge variance >> 6.0
    for x in range(0, width, 40):
        draw.line([(x, 0), (x, height)], fill=(70, 85, 110), width=2)
    for y in range(0, height, 40):
        draw.line([(0, y), (width, y)], fill=(90, 105, 130), width=2)
    draw.rectangle([80, 100, 220, 420], fill=(30, 60, 120), outline=(220, 40, 40), width=4)
    draw.rectangle([320, 180, 560, 420], fill=(210, 150, 30), outline=(20, 20, 20), width=4)
    buf = BytesIO()
    img.save(buf, format="JPEG", quality=92)
    return buf.getvalue()


def _make_blurry_image_bytes(width: int = 320, height: int = 240) -> bytes:
    """Create a completely flat, low-detail blurry RGB JPEG (Laplacian edge variance < 6.0)."""
    img = Image.new("RGB", (width, height), color=(128, 128, 128))
    buf = BytesIO()
    img.save(buf, format="JPEG", quality=75)
    return buf.getvalue()


def _make_users(strong_password: str):
    mgr = CustomUser.objects.create_manager(
        email="yolo.mgr@orascom.local",
        full_name="YOLO HSE Manager",
        password=strong_password,
    )
    eng1 = CustomUser.objects.create_user(
        email="yolo.eng1@orascom.local",
        full_name="YOLO Engineer One",
        password=strong_password,
        created_by=mgr,
        must_change_password=False,
    )
    eng2 = CustomUser.objects.create_user(
        email="yolo.eng2@orascom.local",
        full_name="YOLO Engineer Two",
        password=strong_password,
        created_by=mgr,
        must_change_password=False,
    )
    return mgr, eng1, eng2


def _submit_workspace_photo(client: Client, *, title: str, description: str, analysis_type: str = "UNSAFE_CONDITION", img_bytes: bytes | None = None, conf: float = 0.25) -> Activity:
    raw = img_bytes if img_bytes is not None else _make_textured_image_bytes()
    upload = SimpleUploadedFile("site_evidence.jpg", raw, content_type="image/jpeg")
    resp = client.post(
        reverse("observations:workspace"),
        {
            "photo": upload,
            "analysis_type": analysis_type,
            "title": title,
            "description": description,
            "work_location_text": "North Turbine Floor",
            "yolo_confidence_threshold": f"{conf:.2f}",
        },
        follow=True,
    )
    assert resp.status_code == 200
    return Activity.objects.order_by("-created_at").first()


def _assert_csp_and_no_model_leak(content: bytes) -> None:
    text = content.decode("utf-8", errors="ignore")
    lower = text.lower()
    for forbidden in ("gemini", "hydrogen", "google gemini", "thinking_level"):
        assert forbidden not in lower, f"Forbidden AI model string {forbidden!r} leaked in HTML"
    assert not re.search(r"<script(?![^>]*\bsrc=)", text, re.IGNORECASE), "Inline <script> violates strict CSP!"
    assert "onclick=" not in lower, "Inline onclick= violates strict CSP!"


@pytest.mark.django_db
def test_real_yolo11n_inference_capabilities_and_immutability(strong_password):
    """Verify real Ultralytics YOLO11n CPU execution, honest category reporting, and image immutability."""
    _, eng1, _ = _make_users(strong_password)
    img_bytes = _make_textured_image_bytes()

    outcome = run_yolo_detection(img_bytes, conf_threshold=0.25)
    assert outcome.status == "COMPLETED"
    assert outcome.model_name == "YOLO11n"
    assert outcome.image_width == 640
    assert outcome.image_height == 480
    assert "Person" in outcome.supported_categories
    assert "Vehicle" in outcome.supported_categories
    assert "Warning Sign" in outcome.supported_categories
    # COCO checkpoint cannot detect PPE categories -> must report honestly, never fake
    assert "Safety Helmet" in outcome.unsupported_categories
    assert "Safety Vest" in outcome.unsupported_categories
    assert "Safety Harness" in outcome.unsupported_categories

    client = Client()
    assert client.login(email=eng1.email, password=strong_password)
    act = _submit_workspace_photo(
        client,
        title="Scaffold inspection north turbine deck",
        description="Scaffold planking and edge protection check.",
        img_bytes=img_bytes,
    )
    primary_media = act.media_items.first()
    original_sha = primary_media.sha256

    yolo_run = act.latest_yolo_run
    assert yolo_run is not None
    assert yolo_run.status == YOLODetectionRun.RunStatus.COMPLETED
    assert yolo_run.model_name == "YOLO11n"
    assert yolo_run.annotated_image
    assert "Safety Helmet" in yolo_run.unsupported_categories

    # Original uploaded image remains byte-for-byte unchanged
    primary_media.refresh_from_db()
    assert primary_media.sha256 == original_sha


@pytest.mark.django_db
def test_nine_acceptance_scenarios_visual_classification_and_controls(strong_password, monkeypatch):
    """Run all 9 safety image acceptance scenarios cleanly end-to-end."""
    _, eng1, _ = _make_users(strong_password)
    client = Client()
    assert client.login(email=eng1.email, password=strong_password)

    # Helper to inject realistic YOLO bounding boxes for scenarios 1..8 (deterministic coordinates)
    def fake_yolo_factory(detections: list[RawYOLODetection]):
        def _fake(image_bytes: bytes, *, conf_threshold=None, iou_threshold=None):
            return YOLODetectionOutcome(
                status="COMPLETED",
                model_name="YOLO11n",
                model_version="ultralytics-test",
                weights_identifier="yolo11n.pt",
                confidence_threshold=float(conf_threshold or 0.25),
                iou_threshold=0.45,
                image_width=640,
                image_height=480,
                inference_ms=14.2,
                supported_categories=["Person", "Warning Sign", "Vehicle"],
                unsupported_categories=["Safety Helmet", "Safety Vest", "Electrical Cable", "Scaffolding"],
                detections=detections,
            )
        return _fake

    # Scenario 1: Worker wearing complete PPE -> DETECTED_OBJECT (Blue #0071e3), NEVER auto-Green
    monkeypatch.setattr(
        "apps.ai_analysis.tasks.run_yolo_detection",
        fake_yolo_factory([
            RawYOLODetection("DET-001", "primary", 0, "person", "Person", 0.91, 100.0, 80.0, 260.0, 420.0, 100/640, 80/480, 260/640, 420/480),
        ]),
    )
    act1 = _submit_workspace_photo(
        client,
        title="Worker wearing complete PPE inspection",
        description="Worker verified wearing complete PPE: safety helmet, vest, gloves, and boots cleanly.",
    )
    det1 = act1.latest_yolo_run.detections.get(detection_key="DET-001")
    state1 = resolve_effective_box_state(det1)
    assert state1["effective_state"]["classification"] == "DETECTED_OBJECT"
    assert state1["effective_state"]["color_hex"] == "#0071e3"
    assert state1["raw_yolo"]["bbox_xyxy"] == [100.0, 80.0, 260.0, 420.0]

    # Scenario 2: Worker without safety helmet -> PPE_ISSUE (Yellow #eab308)
    act2 = _submit_workspace_photo(
        client,
        title="Worker without safety helmet",
        description="Worker standing near concrete pour without safety helmet.",
        analysis_type="UNSAFE_ACT",
    )
    det2 = act2.latest_yolo_run.detections.get(detection_key="DET-001")
    assert resolve_effective_box_state(det2)["effective_state"]["classification"] == "PPE_ISSUE"
    assert resolve_effective_box_state(det2)["effective_state"]["color_hex"] == "#eab308"

    # Scenario 3: Worker without safety vest -> PPE_ISSUE (Yellow #eab308)
    act3 = _submit_workspace_photo(
        client,
        title="Worker without high visibility vest",
        description="Worker spotted near access road missing safety vest.",
        analysis_type="UNSAFE_ACT",
    )
    det3 = act3.latest_yolo_run.detections.get(detection_key="DET-001")
    assert resolve_effective_box_state(det3)["effective_state"]["classification"] == "PPE_ISSUE"

    # Scenario 4: Worker working at height -> CONFIRMED_HAZARD (Red #dc2626) + Fall hazard
    act4 = _submit_workspace_photo(
        client,
        title="Worker working at height without edge protection",
        description="Worker standing on elevated roof edge near unprotected opening.",
    )
    det4 = act4.latest_yolo_run.detections.get(detection_key="DET-001")
    assert resolve_effective_box_state(det4)["effective_state"]["classification"] == "CONFIRMED_HAZARD"
    assert resolve_effective_box_state(det4)["effective_state"]["color_hex"] == "#dc2626"
    assert act4.latest_analysis.hazards.filter(hazard_category="work_at_height").exists()

    # Scenario 5: Exposed electrical cable -> Zero fake cable bbox when unsupported, AI identifies electrical hazard
    monkeypatch.setattr("apps.ai_analysis.tasks.run_yolo_detection", fake_yolo_factory([]))
    act5 = _submit_workspace_photo(
        client,
        title="Exposed electrical cable on damp floor",
        description="Damaged electrical cable lying near water puddle by distribution panel.",
    )
    assert act5.latest_yolo_run.detections.count() == 0  # Never invents unsupported bounding boxes
    assert "Electrical Cable" in act5.latest_yolo_run.unsupported_categories
    assert act5.latest_analysis.hazards.filter(hazard_category="electrical").exists()

    # Scenario 6: Unsafe scaffolding -> Scaffold fall hazard + corrective options
    act6 = _submit_workspace_photo(
        client,
        title="Unsafe scaffolding without mid-rail or toe-board",
        description="Incomplete scaffolding platform missing guardrails and red tag check.",
    )
    assert act6.latest_analysis.hazards.filter(hazard_category="work_at_height").exists()
    assert act6.latest_analysis.solutions.count() >= 5

    # Scenario 7: Heavy equipment operating near workers -> Spatial proximity check triggers CONFIRMED_HAZARD
    monkeypatch.setattr(
        "apps.ai_analysis.tasks.run_yolo_detection",
        fake_yolo_factory([
            RawYOLODetection("DET-001", "primary", 0, "person", "Person", 0.89, 120.0, 150.0, 210.0, 410.0, 120/640, 150/480, 210/640, 410/480),
            RawYOLODetection("DET-002", "primary", 7, "truck", "Vehicle", 0.92, 180.0, 120.0, 460.0, 420.0, 180/640, 120/480, 460/640, 420/480),
        ]),
    )
    act7 = _submit_workspace_photo(
        client,
        title="Heavy equipment excavator backing near workers",
        description="Loader truck operating beside pedestrian path.",
    )
    assert act7.latest_yolo_run.detections.count() == 2
    for det in act7.latest_yolo_run.detections.all():
        assert resolve_effective_box_state(det)["effective_state"]["classification"] in (
            "CONFIRMED_HAZARD",
            "POTENTIAL_HAZARD",
        )

    # Scenario 8: Clean image containing no identifiable hazards
    monkeypatch.setattr("apps.ai_analysis.tasks.run_yolo_detection", fake_yolo_factory([]))
    act8 = _submit_workspace_photo(
        client,
        title="Clean perimeter walkway check",
        description="Clear organized walkway routine inspection.",
    )
    assert act8.latest_analysis.hazards.count() == 0
    assert act8.latest_yolo_run.detections.count() == 0

    # Scenario 9: Blurry / low-quality image -> UNCERTAIN + NEEDS_CLARIFICATION
    monkeypatch.setattr("apps.ai_analysis.tasks.run_yolo_detection", run_yolo_detection)
    act9 = _submit_workspace_photo(
        client,
        title="Out of focus low light photo",
        description="Routine picture.",
        img_bytes=_make_blurry_image_bytes(),
    )
    assert act9.status == Activity.Status.NEEDS_CLARIFICATION
    assert act9.latest_analysis.overall_confidence in ("INSUFFICIENT_EVIDENCE", "UNCERTAIN")
    assert "uncertain" in act9.latest_analysis.summary.lower()

    # Verify detail HTML CSP compliance & no AI model name leakage
    detail_resp = client.get(reverse("observations:detail", args=[act7.id]))
    assert detail_resp.status_code == 200
    _assert_csp_and_no_model_leak(detail_resp.content)
    assert b"annotated-viewer.js" in detail_resp.content
    assert b"YOLO11n" in detail_resp.content


@pytest.mark.django_db
def test_human_verification_false_positive_rejection_manual_obs_and_rbac(strong_password, monkeypatch):
    """Verify false-positive flagging, human Reject/Safe overrides, manual observations, and RBAC."""
    mgr, eng1, eng2 = _make_users(strong_password)

    monkeypatch.setattr(
        "apps.ai_analysis.tasks.run_yolo_detection",
        lambda *_args, **_kw: YOLODetectionOutcome(
            status="COMPLETED",
            model_name="YOLO11n",
            model_version="ultralytics-test",
            weights_identifier="yolo11n.pt",
            confidence_threshold=0.25,
            iou_threshold=0.45,
            image_width=640,
            image_height=480,
            inference_ms=11.0,
            supported_categories=["Person", "Vehicle"],
            unsupported_categories=["Safety Helmet"],
            detections=[
                RawYOLODetection("DET-001", "primary", 0, "person", "Person", 0.31, 40.0, 50.0, 160.0, 320.0, 40/640, 50/480, 160/640, 320/480),
                RawYOLODetection("DET-002", "primary", 0, "person", "Person", 0.88, 300.0, 90.0, 420.0, 400.0, 300/640, 90/480, 420/640, 400/480),
            ],
        ),
    )

    c1 = Client()
    assert c1.login(email=eng1.email, password=strong_password)
    act = _submit_workspace_photo(
        c1,
        title="Worker check near switchgear",
        description="Clean room general check.",
    )
    det1 = act.latest_yolo_run.detections.get(detection_key="DET-001")
    det2 = act.latest_yolo_run.detections.get(detection_key="DET-002")

    # Detection JSON endpoint check
    json_resp = c1.get(reverse("observations:detection_data", args=[act.id]))
    assert json_resp.status_code == 200
    payload = json_resp.json()
    assert payload["yolo_model"]["model_name"] == "YOLO11n"
    assert len(payload["detected_objects"]) == 2
    assert COLOR_BY_CLASSIFICATION["VERIFIED_SAFE"]["hex"] == "#16a34a"

    # Cross-engineer isolation: eng2 MUST get 403 on all detection & image endpoints
    c2 = Client()
    assert c2.login(email=eng2.email, password=strong_password)
    assert c2.get(reverse("observations:annotated_image", args=[act.id])).status_code == 403
    assert c2.get(reverse("observations:detection_data", args=[act.id])).status_code == 403
    assert c2.post(
        reverse("observations:verify_detection", args=[act.id]),
        {"detected_object_id": str(det1.id), "decision": "REJECTED"},
    ).status_code == 403
    assert c2.post(
        reverse("observations:manual_observation", args=[act.id]),
        {"manual_title": "Test", "manual_observation_type": "UNSAFE_CONDITION", "corrected_description": "Test"},
    ).status_code == 403

    # eng1 rejects DET-001 (false positive) & marks DET-002 as VERIFIED_SAFE (Green)
    resp_rej = c1.post(
        reverse("observations:verify_detection", args=[act.id]),
        {"detected_object_id": str(det1.id), "decision": "REJECTED", "reviewer_notes": "Shadow artifact"},
        follow=True,
    )
    assert resp_rej.status_code == 200
    assert YOLODetectedObject.objects.filter(pk=det1.id).exists()  # Immutable raw YOLO kept!
    state1 = resolve_effective_box_state(det1)
    assert state1["effective_state"]["hidden"] is True

    # Manager verifies DET-002 as acceptable safety condition -> Green #16a34a, activity NOT auto-closed
    cmgr = Client()
    assert cmgr.login(email=mgr.email, password=strong_password)
    resp_safe = cmgr.post(
        reverse("observations:verify_detection", args=[act.id]),
        {"detected_object_id": str(det2.id), "decision": "VERIFIED_SAFE", "reviewer_notes": "Full PPE confirmed on site"},
        follow=True,
    )
    assert resp_safe.status_code == 200
    state2 = resolve_effective_box_state(det2)
    assert state2["effective_state"]["classification"] == "VERIFIED_SAFE"
    assert state2["effective_state"]["color_hex"] == "#16a34a"

    # Add manual observation
    resp_man = cmgr.post(
        reverse("observations:manual_observation", args=[act.id]),
        {
            "manual_title": "Missing fire extinguisher beside panel",
            "manual_observation_type": "UNSAFE_CONDITION",
            "corrected_description": "Extinguisher cabinet is empty next to MCC-02.",
            "corrected_action": "Place inspected CO2 extinguisher immediately.",
        },
        follow=True,
    )
    assert resp_man.status_code == 200
    assert DetectionHumanVerification.objects.filter(activity=act, is_manual_observation=True).count() == 1
    assert AuditLog.objects.filter(action="DETECTION_HUMAN_VERIFIED").exists()
    assert AuditLog.objects.filter(action="MANUAL_OBSERVATION_ADDED").exists()

    # Annotated image download returns real JPEG bytes
    dl_resp = cmgr.get(reverse("observations:annotated_image", args=[act.id]) + "?download=1")
    assert dl_resp.status_code == 200
    assert dl_resp["Content-Type"] == "image/jpeg"
    assert b"attachment" in dl_resp["Content-Disposition"].encode()

    # Activity never auto-closed by AI or box verification
    act.refresh_from_db()
    assert act.status != Activity.Status.CLOSED
