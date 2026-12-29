"""End-to-end tests for Field Environmental Inspection, camera/gallery evidence, F-HSE-0003 Rev. 07 PDF, submission, email & manager review."""

from __future__ import annotations

import io

import pytest
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from apps.accounts.models import CustomUser
from apps.environmental_audit.models import (
    EnvironmentalAudit,
    EnvironmentalFinding,
    EnvironmentalNcrReportVersion,
)
from apps.notifications.models import EmailNotificationLog, Notification, NotificationEventType

pytestmark = pytest.mark.django_db


def _make_jpeg_bytes(color=(180, 60, 40), size=(320, 240)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, format="JPEG")
    return buf.getvalue()


def test_field_ncr_lifecycle_pdf_versioning_email_and_manager_review(client, django_capture_on_commit_callbacks):
    mgr = CustomUser.objects.create_manager("mgr-ncr@test.local", "Eng. Nader Test", "StrongPass!12345")
    auditor = CustomUser.objects.create_user(
        "auditor-ncr@test.local", "Omar Auditor", "StrongPass!12345", must_change_password=False
    )
    owner = CustomUser.objects.create_site_engineer(
        "owner-ncr@test.local", "Site Owner", "StrongPass!12345", must_change_password=False
    )
    concerned = CustomUser.objects.create_user(
        "cp-ncr@test.local", "Concerned Eng", "StrongPass!12345", must_change_password=False
    )
    mail.outbox.clear()

    # Auditor starts a mobile-first field inspection (identity locked to authenticated user)
    client.force_login(auditor)
    resp = client.post(
        reverse("environmental_audit:field_new"),
        {
            "title": "South Yard Chemical Bund Inspection",
            "inspection_type": "FIELD_NCR",
            "project_site": "HSR Green Line Project #561",
            "station_facility": "Ahmed Omar Hashem Station",
            "audit_location": "Chemical Store B",
            "auditee_contractor": "Subcontractor X",
            "inspection_date": timezone.localdate().strftime("%Y-%m-%d"),
            "inspection_time": "10:15",
            "reviewer": str(mgr.id),
        },
    )
    assert resp.status_code == 302
    audit = EnvironmentalAudit.objects.get(title="South Yard Chemical Bund Inspection")
    assert audit.auditor == auditor
    assert audit.template is None
    assert audit.status == EnvironmentalAudit.Status.DRAFT

    # Attempt submitting before adding findings -> rejected cleanly
    client.post(reverse("environmental_audit:submit_ncr", args=[audit.id]))
    audit.refresh_from_db()
    assert audit.status == EnvironmentalAudit.Status.DRAFT

    # Add 1st manual finding with camera photo + gallery photo
    cam_photo = SimpleUploadedFile("cam1.jpg", _make_jpeg_bytes((200, 30, 30)), content_type="image/jpeg")
    gal_photo = SimpleUploadedFile("gal2.jpg", _make_jpeg_bytes((30, 140, 200)), content_type="image/jpeg")
    due_str = (timezone.localdate() + timezone.timedelta(days=5)).strftime("%Y-%m-%d")
    r_f = client.post(
        reverse("environmental_audit:add_finding", args=[audit.id]),
        {
            "title": "Damaged Secondary Containment Bund",
            "environmental_aspect": "SPILL_PREVENTION",
            "severity": "MAJOR",
            "exact_location": "Fuel Bund South Corner",
            "applicable_requirement": "ISO 14001 clause 8.1",
            "observed_condition": "Crack observed along concrete bund wall.",
            "description": "Oil containment bund integrity compromised, risking soil contamination.",
            "root_causes": ["LACK_OF_SUPERVISION", "OTHER"],
            "root_cause_other": "Impact damage",
            "immediate_action_taken": "Placed spill tray underneath.",
            "required_corrective_action": "Seal bund crack with chemical-resistant mortar and re-inspect.",
            "responsible_department": "Civil / HSE",
            "responsible_user": str(owner.id),
            "accountable_reviewer": str(mgr.id),
            "concerned_parties": [str(concerned.id)],
            "due_date": due_str,
            "camera_photos": cam_photo,
            "gallery_photos": gal_photo,
        },
    )
    assert r_f.status_code == 302
    finding = EnvironmentalFinding.objects.get(audit=audit)
    assert finding.photos.count() == 2
    assert finding.linked_action is not None

    # Add 2nd manual finding with photo (multi-finding NCR)
    cam_photo2 = SimpleUploadedFile("cam3.jpg", _make_jpeg_bytes((40, 180, 60)), content_type="image/jpeg")
    client.post(
        reverse("environmental_audit:add_finding", args=[audit.id]),
        {
            "title": "Unlabelled Hazardous Waste Drum",
            "environmental_aspect": "HAZARDOUS_WASTE",
            "severity": "MINOR",
            "exact_location": "Waste Area C",
            "description": "Drum missing hazard label.",
            "required_corrective_action": "Apply GHS hazard label immediately.",
            "responsible_user": str(owner.id),
            "due_date": due_str,
            "camera_photos": cam_photo2,
        },
    )
    assert audit.findings.count() == 2

    # Preview Form F-HSE-0003 Rev. 07 PDF before submission
    prev = client.get(reverse("environmental_audit:ncr_pdf_preview", args=[audit.id]))
    assert prev.status_code == 200
    assert prev["Content-Type"] == "application/pdf"
    assert prev.content.startswith(b"%PDF")

    # Submit NCR report -> generates unique NCR-ENV-YYYY-XXXX, immutable PDF v1, notifies manager + concerned party, queues email with PDF
    with django_capture_on_commit_callbacks(execute=True):
        r_sub = client.post(reverse("environmental_audit:submit_ncr", args=[audit.id]))
    assert r_sub.status_code == 302
    audit.refresh_from_db()
    assert audit.status == EnvironmentalAudit.Status.SUBMITTED
    assert audit.ncr_reference.startswith(f"NCR-ENV-{timezone.localdate().year}-")
    v1 = EnvironmentalNcrReportVersion.objects.get(audit=audit, version_number=1)
    assert v1.is_submitted_snapshot is True

    # Immutable report version guard
    with pytest.raises(PermissionError):
        v1.delete()

    # Evidence photo cannot be deleted after submission
    first_photo = finding.photos.first()
    assert client.post(reverse("environmental_audit:delete_finding_photo", args=[first_photo.id])).status_code == 403

    # Check in-app notification & outbound email with PDF attachment
    assert Notification.objects.filter(recipient=mgr, event_type=NotificationEventType.ENV_NCR_SUBMITTED).exists()
    mgr_email = EmailNotificationLog.objects.filter(recipient_user=mgr, notification_type=NotificationEventType.ENV_NCR_SUBMITTED).first()
    assert mgr_email is not None
    assert mgr_email.status == EmailNotificationLog.Status.SENT
    assert audit.ncr_reference in mgr_email.subject
    assert mgr_email.attachment_filename.endswith(".pdf")
    assert any(len(m.attachments) == 1 for m in mail.outbox if mgr.email in m.to)

    # Auditor can download versioned PDF
    dl = client.get(reverse("environmental_audit:ncr_version_download", args=[v1.id]))
    assert dl.status_code == 200

    # HSE Manager reviews -> cannot skip straight to CLOSED from SUBMITTED
    client.force_login(mgr)
    q_resp = client.get(reverse("environmental_audit:manager_review_queue"))
    assert q_resp.status_code == 200
    assert audit.ncr_reference.encode() in q_resp.content

    det_resp = client.get(reverse("environmental_audit:detail", args=[audit.id]))
    assert det_resp.status_code == 200
    assert b"EMAIL &amp; NOTIFICATION HISTORY" in det_resp.content or b"EMAIL & NOTIFICATION HISTORY" in det_resp.content
    assert mgr.email.encode() in det_resp.content

    # Attempting to skip review stage directly to CLOSED must fail
    client.post(
        reverse("environmental_audit:manager_review_action", args=[audit.id]),
        {"decision": "CLOSED", "notes": "Skipping stages"},
    )
    audit.refresh_from_db()
    assert audit.status == EnvironmentalAudit.Status.SUBMITTED

    # Unauthorized non-manager cannot execute manager review or transition to CLOSED
    client.force_login(auditor)
    assert (
        client.post(
            reverse("environmental_audit:manager_review_action", args=[audit.id]),
            {"decision": "HSE_MANAGER_REVIEW", "notes": "No authority"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            reverse("environmental_audit:transition", args=[audit.id]),
            {"target_status": "CLOSED", "notes": "No authority"},
        ).status_code
        == 403
    )

    # Return for revision -> auditor edits finding & resubmits (no duplicate CAPAs, v1 PDF preserved)
    client.force_login(mgr)
    client.post(
        reverse("environmental_audit:manager_review_action", args=[audit.id]),
        {"decision": "RETURNED_FOR_REVISION", "notes": "Clarify bund dimensions"},
    )
    audit.refresh_from_db()
    assert audit.status == EnvironmentalAudit.Status.RETURNED_FOR_REVISION
    # Cannot close directly from RETURNED_FOR_REVISION
    client.post(
        reverse("environmental_audit:manager_review_action", args=[audit.id]),
        {"decision": "CLOSED", "notes": "Invalid jump"},
    )
    audit.refresh_from_db()
    assert audit.status == EnvironmentalAudit.Status.RETURNED_FOR_REVISION

    from apps.workflows.models import CorrectiveActionItem

    ca_count_before = CorrectiveActionItem.objects.count()
    client.force_login(auditor)
    client.post(
        reverse("environmental_audit:edit_finding", args=[audit.id, finding.id]),
        {
            "title": finding.title,
            "description": finding.description + " (Wall crack length: 1.2m).",
            "required_corrective_action": finding.required_corrective_action,
        },
    )
    with django_capture_on_commit_callbacks(execute=True):
        client.post(reverse("environmental_audit:submit_ncr", args=[audit.id]))
    audit.refresh_from_db()
    assert audit.status == EnvironmentalAudit.Status.SUBMITTED
    assert CorrectiveActionItem.objects.count() == ca_count_before  # No duplicate RACI actions!
    v1.refresh_from_db()
    assert v1.is_submitted_snapshot is True
    assert audit.ncr_versions.count() == 2  # v1 preserved + v2 resubmission snapshot

    # Manager review -> HSE_MANAGER_REVIEW -> ACTIONS_ASSIGNED
    client.force_login(mgr)
    client.post(
        reverse("environmental_audit:manager_review_action", args=[audit.id]),
        {"decision": "HSE_MANAGER_REVIEW", "notes": "Accepted resubmission for review."},
    )
    audit.refresh_from_db()
    assert audit.status == EnvironmentalAudit.Status.HSE_MANAGER_REVIEW

    client.post(
        reverse("environmental_audit:manager_review_action", args=[audit.id]),
        {"decision": "ACTIONS_ASSIGNED", "notes": "Confirmed action owners."},
    )
    audit.refresh_from_db()
    assert audit.status == EnvironmentalAudit.Status.ACTIONS_ASSIGNED

    # Attempting to close NCR while linked RACI actions are still OPEN must fail!
    client.post(
        reverse("environmental_audit:manager_review_action", args=[audit.id]),
        {"decision": "CLOSED", "notes": "Trying premature closure"},
    )
    audit.refresh_from_db()
    assert audit.status == EnvironmentalAudit.Status.ACTIONS_ASSIGNED
    assert audit.findings.filter(status=EnvironmentalFinding.Status.VERIFIED_CLOSED).count() == 0

    # Action owner moves both linked actions to AWAITING_VERIFICATION (still NOT closed!)
    findings_all = list(audit.findings.select_related("linked_action"))
    client.force_login(owner)
    for f in findings_all:
        client.post(
            reverse("workflows:action_status", args=[f.linked_action_id]),
            {"status": CorrectiveActionItem.Status.AWAITING_VERIFICATION, "notes": "Repaired"},
        )
    # Still blocked because actions are AWAITING_VERIFICATION, not VERIFIED_CLOSED
    client.force_login(mgr)
    client.post(
        reverse("environmental_audit:manager_review_action", args=[audit.id]),
        {"decision": "CLOSED", "notes": "Still pending action verification"},
    )
    audit.refresh_from_db()
    assert audit.status == EnvironmentalAudit.Status.ACTIONS_ASSIGNED

    # Verify first action only -> finding 1 syncs to VERIFIED_CLOSED, NCR closure still blocked by finding 2!
    client.post(
        reverse("workflows:action_verify_close", args=[findings_all[0].linked_action_id]),
        {"verification_notes": "Bund mortar repair verified."},
    )
    findings_all[0].refresh_from_db()
    findings_all[1].refresh_from_db()
    assert findings_all[0].status == EnvironmentalFinding.Status.VERIFIED_CLOSED
    assert findings_all[1].status != EnvironmentalFinding.Status.VERIFIED_CLOSED
    client.post(
        reverse("environmental_audit:manager_review_action", args=[audit.id]),
        {"decision": "CLOSED", "notes": "One action still open"},
    )
    audit.refresh_from_db()
    assert audit.status == EnvironmentalAudit.Status.ACTIONS_ASSIGNED

    # Verify second action -> now ALL linked actions are VERIFIED_CLOSED with verifier & timestamp
    client.post(
        reverse("workflows:action_verify_close", args=[findings_all[1].linked_action_id]),
        {"verification_notes": "GHS hazard label verified."},
    )
    # Final closure succeeds via manager decision with verification notes
    client.post(
        reverse("environmental_audit:manager_review_action", args=[audit.id]),
        {"decision": "CLOSED", "notes": "Verified repair, labels, and bund tightness test."},
    )
    audit.refresh_from_db()
    assert audit.status == EnvironmentalAudit.Status.CLOSED
    assert audit.verified_by == mgr
    assert audit.verified_at is not None
    assert audit.ncr_versions.count() == 3  # v1 submit + v2 resubmit + v3 closure snapshot
    assert all(
        f.status == EnvironmentalFinding.Status.VERIFIED_CLOSED for f in audit.findings.all()
    )


def test_field_new_is_photo_first_and_supports_one_step_submit(client):
    mgr = CustomUser.objects.create_manager("mgr-pf@test.local", "PF Manager", "StrongPass!12345")
    auditor = CustomUser.objects.create_user(
        "aud-pf@test.local", "PF Auditor", "StrongPass!12345", must_change_password=False
    )
    owner = CustomUser.objects.create_site_engineer(
        "own-pf@test.local", "PF Owner", "StrongPass!12345", must_change_password=False
    )
    mail.outbox.clear()

    client.force_login(auditor)
    page = client.get(reverse("environmental_audit:field_new"))
    assert page.status_code == 200
    html = page.content.decode()
    # Camera capture MUST appear before the text inputs (photo-first UX)
    cam_pos = html.find('capture="environment"')
    title_pos = html.find('name="title"')
    desc_pos = html.find('name="description"')
    assert 0 < cam_pos < desc_pos < title_pos

    due_str = (timezone.localdate() + timezone.timedelta(days=3)).strftime("%Y-%m-%d")
    cam = SimpleUploadedFile("first_cam.jpg", _make_jpeg_bytes((220, 90, 20)), content_type="image/jpeg")
    resp = client.post(
        reverse("environmental_audit:field_new"),
        {
            "camera_photos": cam,
            "photo_caption": "Initial evidence",
            "finding_title": "Oil spill beside generator",
            "environmental_aspect": "SPILL_PREVENTION",
            "severity": "MAJOR",
            "exact_location": "Generator Pad 2",
            "description": "Diesel sheen observed on unlined soil beside generator.",
            "required_corrective_action": "Contain spill with absorbent pads and place secondary drip tray.",
            "responsible_user": str(owner.id),
            "due_date": due_str,
            "title": "Generator Pad Quick NCR",
            "audit_location": "Generator Pad 2",
            "reviewer": str(mgr.id),
            "submit_action": "submit",
        },
    )
    assert resp.status_code == 302
    audit = EnvironmentalAudit.objects.get(title="Generator Pad Quick NCR")
    assert audit.status == EnvironmentalAudit.Status.SUBMITTED
    assert audit.ncr_reference is not None
    assert audit.findings.count() == 1
    assert audit.findings.first().photos.count() == 1
    assert audit.ncr_versions.count() == 1
    assert Notification.objects.filter(recipient=mgr, event_type=NotificationEventType.ENV_NCR_SUBMITTED).exists()

