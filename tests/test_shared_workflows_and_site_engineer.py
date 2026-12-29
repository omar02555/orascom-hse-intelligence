"""Tests for least-privilege SITE_ENGINEER, observation sharing, RACI actions, self-closure prevention, and immutable attachments."""

from __future__ import annotations

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from apps.accounts.models import CustomUser
from apps.observations.models import Activity
from apps.workflows.models import (
    CorrectiveActionItem,
    RaciRole,
    WorkflowAttachment,
    WorkflowModule,
)
from apps.workflows.services import (
    create_corrective_action,
    save_workflow_attachment,
    share_observation_with_participants,
)

pytestmark = pytest.mark.django_db


def test_site_engineer_isolation_sharing_and_no_self_closure(client):
    mgr = CustomUser.objects.create_manager("mgr-wf@test.local", "WF Manager", "StrongPass!12345")
    hse_eng = CustomUser.objects.create_user(
        "hse-wf@test.local", "HSE Eng", "StrongPass!12345", must_change_password=False
    )
    site_a = CustomUser.objects.create_site_engineer(
        "site-a@test.local", "Site A", "StrongPass!12345", must_change_password=False
    )
    site_b = CustomUser.objects.create_site_engineer(
        "site-b@test.local", "Site B", "StrongPass!12345", must_change_password=False
    )

    obs_shared = Activity.objects.create(
        engineer=hse_eng, title="Shared Fall Hazard", work_location_text="Zone 1"
    )
    obs_private = Activity.objects.create(
        engineer=hse_eng, title="Private Unshared Hazard", work_location_text="Zone 9"
    )

    share_observation_with_participants(
        activity=obs_shared,
        shared_by=hse_eng,
        participants=[(site_a, RaciRole.RESPONSIBLE)],
        message="Please install guardrail.",
    )
    action = create_corrective_action(
        title="Install Guardrail Zone 1",
        source_module=WorkflowModule.OBSERVATION,
        source_record_id=str(obs_shared.id),
        activity=obs_shared,
        created_by=hse_eng,
        participants=[(site_a, RaciRole.RESPONSIBLE), (mgr, RaciRole.ACCOUNTABLE)],
    )
    att = save_workflow_attachment(
        module=WorkflowModule.ACTION_ITEM,
        record_id=str(action.id),
        uploaded_file=SimpleUploadedFile("proof.txt", b"evidence", content_type="text/plain"),
        uploaded_by=hse_eng,
    )

    # Attachment immutability
    with pytest.raises(PermissionError):
        att.delete()

    # SITE_ENGINEER A cannot access manager dashboard, unshared observation, or Site B isolation
    client.force_login(site_a)
    assert client.get(reverse("manager:dashboard")).status_code == 403
    assert client.get(reverse("engineer:dashboard")).status_code == 200
    assert client.get(reverse("observations:detail", args=[obs_shared.id])).status_code == 200
    assert client.get(reverse("observations:detail", args=[obs_private.id])).status_code == 403
    assert client.get(reverse("workflows:action_detail", args=[action.id])).status_code == 200
    assert client.get(reverse("workflows:download_attachment", args=[att.id])).status_code == 200

    # SITE_ENGINEER A can move to AWAITING_VERIFICATION but CANNOT self-close
    assert client.post(
        reverse("workflows:action_status", args=[action.id]),
        {"status": CorrectiveActionItem.Status.AWAITING_VERIFICATION, "notes": "Fixed on site"},
    ).status_code == 302
    assert client.post(
        reverse("workflows:action_verify_close", args=[action.id]),
        {"verification_notes": "Trying self close"},
    ).status_code == 403

    # SITE_ENGINEER B cannot access Site A's shared observation, action, or attachment
    client.force_login(site_b)
    assert client.get(reverse("observations:detail", args=[obs_shared.id])).status_code == 403
    assert client.get(reverse("workflows:action_detail", args=[action.id])).status_code == 403
    assert client.get(reverse("workflows:download_attachment", args=[att.id])).status_code == 403

    # Manager verifies and closes the action
    client.force_login(mgr)
    assert client.post(
        reverse("workflows:action_verify_close", args=[action.id]),
        {"verification_notes": "Verified on site walkdown"},
    ).status_code == 302
    action.refresh_from_db()
    assert action.status == CorrectiveActionItem.Status.VERIFIED_CLOSED
    assert action.verified_by == mgr


def test_site_engineer_least_privilege_simops_and_multi_finding_ncr_isolation(client):
    import io
    from datetime import timedelta

    from django.utils import timezone
    from PIL import Image

    from apps.environmental_audit.models import (
        EnvironmentalAudit,
        EnvironmentalFinding,
    )
    from apps.environmental_audit.services import attach_finding_photos
    from apps.simops.models import SimopsRecord

    def _jpg(color):
        buf = io.BytesIO()
        Image.new("RGB", (64, 64), color).save(buf, format="JPEG")
        return SimpleUploadedFile("evidence.jpg", buf.getvalue(), content_type="image/jpeg")

    mgr = CustomUser.objects.create_manager("mgr-lp@test.local", "LP Manager", "StrongPass!12345")
    hse_eng = CustomUser.objects.create_user(
        "hse-lp@test.local", "LP HSE Eng", "StrongPass!12345", must_change_password=False
    )
    site_a = CustomUser.objects.create_site_engineer(
        "site-a-lp@test.local", "Site A LP", "StrongPass!12345", must_change_password=False
    )
    site_b = CustomUser.objects.create_site_engineer(
        "site-b-lp@test.local", "Site B LP", "StrongPass!12345", must_change_password=False
    )
    site_c = CustomUser.objects.create_site_engineer(
        "site-c-lp@test.local", "Site C Unassigned", "StrongPass!12345", must_change_password=False
    )

    # --- SIMOPS least-privilege ---
    now = timezone.now()
    simops = SimopsRecord.objects.create(
        title="Crane & Excavation SIMOPS",
        site_station="Station Alpha",
        work_area="North Pit",
        planned_start=now,
        planned_end=now + timedelta(hours=4),
        coordinator=hse_eng,
        created_by=hse_eng,
    )
    simops_action = create_corrective_action(
        title="Install Pit Exclusion Barrier",
        source_module=WorkflowModule.SIMOPS,
        source_record_id=str(simops.id),
        simops_record=simops,
        created_by=hse_eng,
        participants=[(site_a, RaciRole.RESPONSIBLE), (mgr, RaciRole.ACCOUNTABLE)],
    )

    # Assigned Site Engineer A sees read-only SIMOPS context & assigned action
    client.force_login(site_a)
    act_det = client.get(reverse("workflows:action_detail", args=[simops_action.id]))
    assert act_det.status_code == 200
    assert simops.reference_number.encode() in act_det.content

    sim_det = client.get(reverse("simops:detail", args=[simops.id]))
    assert sim_det.status_code == 200
    assert b"READ-ONLY ASSIGNED CONTEXT" in sim_det.content
    assert b"Add Concurrent Activity" not in sim_det.content
    assert b"Apply Transition" not in sim_det.content

    # Register & all mutating SIMOPS routes are strictly forbidden
    assert client.get(reverse("simops:index")).status_code == 403
    assert client.get(reverse("simops:edit", args=[simops.id])).status_code == 403
    assert client.post(reverse("simops:transition", args=[simops.id]), {"target_status": "APPROVED"}).status_code == 403
    assert client.post(reverse("simops:add_activity", args=[simops.id]), {}).status_code == 403
    assert client.post(reverse("simops:create_action", args=[simops.id]), {"title": "No"}).status_code == 403
    assert client.post(reverse("simops:detect_conflicts", args=[simops.id])).status_code == 403

    # Unassigned Site Engineer B receives 403 on SIMOPS detail
    client.force_login(site_b)
    assert client.get(reverse("simops:detail", args=[simops.id])).status_code == 403

    # --- Multi-finding Environmental NCR isolation ---
    audit = EnvironmentalAudit.objects.create(
        title="Multi-Finding Yard NCR",
        audit_location="Yard Sector 4",
        auditor=hse_eng,
        reviewer=mgr,
        ncr_reference="NCR-ENV-2026-9901",
        status=EnvironmentalAudit.Status.ACTIONS_ASSIGNED,
    )
    ca_a = create_corrective_action(
        title="Seal Spill Bund A",
        source_module=WorkflowModule.ENV_AUDIT,
        source_record_id=str(audit.id),
        created_by=hse_eng,
        participants=[(site_a, RaciRole.RESPONSIBLE), (mgr, RaciRole.ACCOUNTABLE)],
    )
    ca_b = create_corrective_action(
        title="Relabel Drum B",
        source_module=WorkflowModule.ENV_AUDIT,
        source_record_id=str(audit.id),
        created_by=hse_eng,
        participants=[(site_b, RaciRole.RESPONSIBLE), (mgr, RaciRole.ACCOUNTABLE)],
    )
    f_a = EnvironmentalFinding.objects.create(
        audit=audit,
        title="Finding Alpha Exclusive",
        description="SECRET_ALPHA_DESCRIPTION bund leak",
        required_corrective_action="Repair bund wall",
        responsible_user=site_a,
        linked_action=ca_a,
        status=EnvironmentalFinding.Status.ACTION_ASSIGNED,
    )
    f_b = EnvironmentalFinding.objects.create(
        audit=audit,
        title="Finding Beta Exclusive",
        description="SECRET_BETA_DESCRIPTION drum label",
        required_corrective_action="Apply GHS label",
        responsible_user=site_b,
        linked_action=ca_b,
        status=EnvironmentalFinding.Status.ACTION_ASSIGNED,
    )
    photo_a = attach_finding_photos(f_a, [_jpg((200, 10, 10))], uploaded_by=hse_eng)[0]
    photo_b = attach_finding_photos(f_b, [_jpg((10, 10, 200))], uploaded_by=hse_eng)[0]
    audit_att = save_workflow_attachment(
        module=WorkflowModule.ENV_AUDIT,
        record_id=str(audit.id),
        uploaded_file=SimpleUploadedFile("whole_audit.txt", b"confidential", content_type="text/plain"),
        uploaded_by=hse_eng,
    )

    # Site A sees Finding A + Photo A, NOT Finding B / Photo B / whole-audit attachment / NCR register / PDF
    client.force_login(site_a)
    ca_det = client.get(reverse("workflows:action_detail", args=[ca_a.id]))
    assert ca_det.status_code == 200
    assert f_a.reference_number.encode() in ca_det.content
    assert f_b.reference_number.encode() not in ca_det.content

    env_det = client.get(reverse("environmental_audit:detail", args=[audit.id]))
    assert env_det.status_code == 200
    assert b"SECRET_ALPHA_DESCRIPTION" in env_det.content
    assert b"SECRET_BETA_DESCRIPTION" not in env_det.content
    assert f_b.reference_number.encode() not in env_det.content
    assert client.get(reverse("environmental_audit:finding_photo", args=[photo_a.id])).status_code == 200
    assert client.get(reverse("environmental_audit:finding_photo", args=[photo_b.id])).status_code == 403
    assert client.get(reverse("workflows:download_attachment", args=[audit_att.id])).status_code == 403
    assert client.get(reverse("environmental_audit:index")).status_code == 403
    assert client.get(reverse("environmental_audit:ncr_pdf_preview", args=[audit.id])).status_code == 403
    assert client.post(reverse("environmental_audit:manager_review_action", args=[audit.id]), {"decision": "CLOSED"}).status_code == 403
    assert client.post(reverse("environmental_audit:transition", args=[audit.id]), {"target_status": "CLOSED"}).status_code == 403
    assert client.post(reverse("environmental_audit:submit_ncr", args=[audit.id])).status_code == 403
    assert client.post(reverse("environmental_audit:add_finding", args=[audit.id]), {"description": "No"}).status_code == 403
    # Action update allowed, self-closure forbidden
    assert client.post(
        reverse("workflows:action_status", args=[ca_a.id]),
        {"status": CorrectiveActionItem.Status.AWAITING_VERIFICATION, "notes": "Sealed"},
    ).status_code == 302
    assert client.post(reverse("workflows:action_verify_close", args=[ca_a.id])).status_code == 403

    # Unassigned Site C receives 403 on everything
    client.force_login(site_c)
    assert client.get(reverse("environmental_audit:detail", args=[audit.id])).status_code == 403
    assert client.get(reverse("environmental_audit:finding_photo", args=[photo_a.id])).status_code == 403
    assert client.get(reverse("environmental_audit:finding_photo", args=[photo_b.id])).status_code == 403
    assert client.get(reverse("workflows:action_detail", args=[ca_a.id])).status_code == 403

    # HSE Manager still sees ALL findings and photos on the NCR
    client.force_login(mgr)
    mgr_env = client.get(reverse("environmental_audit:detail", args=[audit.id]))
    assert mgr_env.status_code == 200
    assert b"SECRET_ALPHA_DESCRIPTION" in mgr_env.content
    assert b"SECRET_BETA_DESCRIPTION" in mgr_env.content
    assert client.get(reverse("environmental_audit:finding_photo", args=[photo_a.id])).status_code == 200
    assert client.get(reverse("environmental_audit:finding_photo", args=[photo_b.id])).status_code == 200
