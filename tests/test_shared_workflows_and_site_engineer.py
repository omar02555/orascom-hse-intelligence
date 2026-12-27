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
