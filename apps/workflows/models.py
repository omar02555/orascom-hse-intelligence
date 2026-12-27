"""Shared HSE workflow models: RACI corrective actions, sharing, comments, immutable attachments, timeline, and distribution."""

from __future__ import annotations

import hashlib
import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone

from config.storage import private_media_storage


class WorkflowModule(models.TextChoices):
    OBSERVATION = "OBSERVATION", "Site Observation"
    SIMOPS = "SIMOPS", "SIMOPS"
    PTW = "PTW", "Permit to Work"
    ENV_AUDIT = "ENV_AUDIT", "Environmental Audit"
    CHEMICAL_SAFETY = "CHEMICAL_SAFETY", "Chemical Safety"
    ACTION_ITEM = "ACTION_ITEM", "Corrective Action"


class RaciRole(models.TextChoices):
    RESPONSIBLE = "RESPONSIBLE", "Responsible (Executes Action)"
    ACCOUNTABLE = "ACCOUNTABLE", "Accountable (Owns Outcome)"
    CONSULTED = "CONSULTED", "Consulted (Technical Input)"
    INFORMED = "INFORMED", "Informed (Receives Updates)"


def _default_ca_ref() -> str:
    return f"CAPA-{uuid.uuid4().hex[:8].upper()}"


class CorrectiveActionItem(models.Model):
    class Priority(models.TextChoices):
        LOW = "LOW", "Low"
        MEDIUM = "MEDIUM", "Medium"
        HIGH = "HIGH", "High"
        CRITICAL = "CRITICAL", "Critical"

    class Status(models.TextChoices):
        OPEN = "OPEN", "Open"
        IN_PROGRESS = "IN_PROGRESS", "In Progress"
        ON_HOLD = "ON_HOLD", "On Hold"
        AWAITING_VERIFICATION = "AWAITING_VERIFICATION", "Awaiting HSE Verification"
        RETURNED = "RETURNED", "Returned for Rework"
        VERIFIED_CLOSED = "VERIFIED_CLOSED", "Verified Closed"
        CANCELLED = "CANCELLED", "Cancelled"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    reference_number = models.CharField(max_length=32, unique=True, default=_default_ca_ref)
    title = models.CharField(max_length=220)
    description = models.TextField(blank=True, default="")
    source_module = models.CharField(
        max_length=32,
        choices=WorkflowModule.choices,
        default=WorkflowModule.OBSERVATION,
        db_index=True,
    )
    source_record_id = models.CharField(max_length=120, blank=True, default="", db_index=True)
    activity = models.ForeignKey(
        "observations.Activity",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="workflow_actions",
    )
    selected_action = models.ForeignKey(
        "observations.SelectedCorrectiveAction",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="workflow_items",
    )
    simops_record = models.ForeignKey(
        "simops.SimopsRecord",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="corrective_actions",
    )
    simops_activity = models.ForeignKey(
        "simops.SimopsActivity",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="corrective_actions",
    )
    priority = models.CharField(
        max_length=16, choices=Priority.choices, default=Priority.MEDIUM, db_index=True
    )
    status = models.CharField(
        max_length=28, choices=Status.choices, default=Status.OPEN, db_index=True
    )
    due_date = models.DateField(null=True, blank=True, db_index=True)
    completion_notes = models.TextField(blank=True, default="")
    verification_notes = models.TextField(blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_workflow_actions",
    )
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="verified_workflow_actions",
    )
    verified_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["source_module", "source_record_id"]),
            models.Index(fields=["status", "due_date"]),
        ]

    @property
    def is_overdue(self) -> bool:
        return bool(
            self.due_date
            and self.due_date < timezone.localdate()
            and self.status not in (self.Status.VERIFIED_CLOSED, self.Status.CANCELLED)
        )

    @property
    def is_completed_pending_verification(self) -> bool:
        return self.status == self.Status.AWAITING_VERIFICATION

    @property
    def is_verified_closed(self) -> bool:
        return self.status == self.Status.VERIFIED_CLOSED

    @property
    def responsible_users(self) -> list:
        return [p.user for p in self.participants.all() if p.raci_role == RaciRole.RESPONSIBLE]

    @property
    def accountable_users(self) -> list:
        return [p.user for p in self.participants.all() if p.raci_role == RaciRole.ACCOUNTABLE]

    def __str__(self) -> str:
        return f"{self.reference_number} — {self.title}"


class CorrectiveActionParticipant(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    action = models.ForeignKey(
        CorrectiveActionItem, on_delete=models.CASCADE, related_name="participants"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="raci_action_assignments",
    )
    raci_role = models.CharField(
        max_length=16, choices=RaciRole.choices, default=RaciRole.RESPONSIBLE
    )
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_raci_participants",
    )
    assigned_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["action", "user", "raci_role"],
                name="workflows_action_user_raci_uniq",
            )
        ]

    def __str__(self) -> str:
        return f"{self.action.reference_number}: {self.user_id} ({self.raci_role})"


class ObservationShare(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    activity = models.ForeignKey(
        "observations.Activity",
        on_delete=models.CASCADE,
        related_name="shares",
    )
    shared_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_observation_shares",
    )
    message = models.TextField(blank=True, default="")
    due_date = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]


class ObservationShareParticipant(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    share = models.ForeignKey(
        ObservationShare, on_delete=models.CASCADE, related_name="participants"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="shared_observation_entries",
    )
    raci_role = models.CharField(
        max_length=16, choices=RaciRole.choices, default=RaciRole.INFORMED
    )
    acknowledged_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["share", "user"],
                name="workflows_share_user_uniq",
            )
        ]


class WorkflowComment(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    module = models.CharField(max_length=32, choices=WorkflowModule.choices, db_index=True)
    record_id = models.CharField(max_length=120, db_index=True)
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="workflow_comments",
    )
    body = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["created_at"]
        indexes = [models.Index(fields=["module", "record_id", "created_at"])]


def workflow_attachment_upload_path(instance, filename: str) -> str:
    safe_ext = ""
    if "." in (filename or ""):
        safe_ext = "." + filename.rsplit(".", 1)[1].lower()[:10]
    return f"workflows/{instance.module.lower()}/{instance.record_id}/{uuid.uuid4()}{safe_ext}"


class WorkflowAttachment(models.Model):
    """Strictly immutable private attachment served only via authenticated proxy."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    module = models.CharField(max_length=32, choices=WorkflowModule.choices, db_index=True)
    record_id = models.CharField(max_length=120, db_index=True)
    file = models.FileField(
        upload_to=workflow_attachment_upload_path,
        storage=private_media_storage,
    )
    original_filename = models.CharField(max_length=255)
    content_type = models.CharField(max_length=120, blank=True, default="application/octet-stream")
    file_size = models.PositiveBigIntegerField(default=0)
    sha256 = models.CharField(max_length=64, blank=True, default="")
    caption = models.CharField(max_length=240, blank=True, default="")
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="workflow_attachments",
    )
    uploaded_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-uploaded_at"]
        indexes = [models.Index(fields=["module", "record_id"])]

    def save(self, *args, **kwargs):
        if self.pk and WorkflowAttachment.objects.filter(pk=self.pk).exists():
            raise PermissionError("WorkflowAttachment records are immutable and cannot be modified.")
        if self.file and not self.sha256:
            hasher = hashlib.sha256()
            for chunk in self.file.chunks():
                hasher.update(chunk)
            self.sha256 = hasher.hexdigest()
            self.file.seek(0)
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionError("WorkflowAttachment records are immutable and cannot be deleted.")


class WorkflowTimelineEvent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    module = models.CharField(max_length=32, choices=WorkflowModule.choices, db_index=True)
    record_id = models.CharField(max_length=120, db_index=True)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="workflow_timeline_events",
    )
    event_type = models.CharField(max_length=60)
    summary = models.CharField(max_length=300)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["module", "record_id", "-created_at"])]


class ActionPlanDistribution(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    title = models.CharField(max_length=220)
    message = models.TextField(blank=True, default="")
    distributed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="distributed_action_plans",
    )
    actions = models.ManyToManyField(CorrectiveActionItem, related_name="distributions")
    recipients = models.ManyToManyField(
        settings.AUTH_USER_MODEL, related_name="received_action_plans"
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
