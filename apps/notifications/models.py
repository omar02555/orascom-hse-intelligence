"""In-app notifications and persistent outbound email delivery log."""

from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone


class NotificationEventType(models.TextChoices):
    GENERAL = "GENERAL", "General Notification"
    OBSERVATION_SHARED = "OBSERVATION_SHARED", "Observation Shared"
    ACTION_ASSIGNED = "ACTION_ASSIGNED", "Corrective Action Assigned"
    ACTION_DUE_REMINDER = "ACTION_DUE_REMINDER", "Action Due Reminder"
    ACTION_OVERDUE = "ACTION_OVERDUE", "Action Overdue"
    ACTION_STATUS_UPDATED = "ACTION_STATUS_UPDATED", "Action Status Updated"
    ACTION_VERIFIED_CLOSED = "ACTION_VERIFIED_CLOSED", "Action Verified & Closed"
    ACTION_PLAN_DISTRIBUTED = "ACTION_PLAN_DISTRIBUTED", "Action Plan Distributed"
    COMMENT_ADDED = "COMMENT_ADDED", "New Comment / Reply"
    SIMOPS_REVIEW_REQUESTED = "SIMOPS_REVIEW_REQUESTED", "SIMOPS Review Requested"
    SIMOPS_CONFLICT_FLAGGED = "SIMOPS_CONFLICT_FLAGGED", "SIMOPS Conflict Flagged"
    SIMOPS_STATUS_CHANGED = "SIMOPS_STATUS_CHANGED", "SIMOPS Status Changed"
    PTW_REVIEW_REQUESTED = "PTW_REVIEW_REQUESTED", "PTW Review Requested"
    PTW_STATUS_CHANGED = "PTW_STATUS_CHANGED", "PTW Status Changed"
    PTW_EXPIRING = "PTW_EXPIRING", "PTW Expiring / Expired"
    ENV_AUDIT_FINDING = "ENV_AUDIT_FINDING", "Environmental Audit Finding"
    ENV_NCR_SUBMITTED = "ENV_NCR_SUBMITTED", "Environmental NCR Submitted"
    ENV_NCR_RETURNED = "ENV_NCR_RETURNED", "Environmental NCR Returned for Revision"
    ENV_NCR_VERIFIED_CLOSED = "ENV_NCR_VERIFIED_CLOSED", "Environmental NCR Verified & Closed"
    SIMOPS_ACTION_CREATED = "SIMOPS_ACTION_CREATED", "SIMOPS Action Created"
    SIMOPS_ACTION_REASSIGNED = "SIMOPS_ACTION_REASSIGNED", "SIMOPS Action Reassigned"
    CHEMICAL_REVIEW_ALERT = "CHEMICAL_REVIEW_ALERT", "Chemical Safety Review Alert"


class Notification(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications",
    )
    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="sent_notifications",
    )
    event_type = models.CharField(
        max_length=40,
        choices=NotificationEventType.choices,
        default=NotificationEventType.GENERAL,
        db_index=True,
    )
    related_module = models.CharField(max_length=40, blank=True, default="", db_index=True)
    related_record_id = models.CharField(max_length=120, blank=True, default="", db_index=True)
    title = models.CharField(max_length=200)
    message = models.TextField()
    link_url = models.CharField(max_length=300, blank=True, default="")
    is_read = models.BooleanField(default=False, db_index=True)
    read_at = models.DateTimeField(null=True, blank=True)
    dedupe_key = models.CharField(max_length=180, blank=True, default="", db_index=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["recipient", "is_read", "-created_at"]),
            models.Index(fields=["related_module", "related_record_id"]),
        ]

    def mark_read(self) -> None:
        if not self.is_read:
            self.is_read = True
            self.read_at = timezone.now()
            self.save(update_fields=["is_read", "read_at"])

    def __str__(self) -> str:
        return f"[{self.event_type}] {self.title} -> {self.recipient_id}"


def _default_email_ref() -> str:
    return f"EML-{uuid.uuid4().hex[:10].upper()}"


class EmailNotificationLog(models.Model):
    """Tracks outbound email lifecycle honestly.

    SMTP acceptance is recorded as SENT — never falsely marked DELIVERY_CONFIRMED
    or read. DELIVERY_CONFIRMED / BOUNCED are recorded only via authenticated
    provider webhook callbacks. No open-tracking pixels are embedded.
    """

    class Status(models.TextChoices):
        QUEUED = "QUEUED", "Queued"
        SENDING = "SENDING", "Sending"
        SENT = "SENT", "Sent (SMTP/Backend Accepted)"
        FAILED = "FAILED", "Failed"
        DELIVERY_CONFIRMED = "DELIVERY_CONFIRMED", "Delivery Confirmed (Provider Webhook)"
        BOUNCED = "BOUNCED", "Bounced (Provider Webhook)"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email_reference = models.CharField(max_length=32, unique=True, default=_default_email_ref)
    idempotency_key = models.CharField(max_length=200, unique=True)
    notification_type = models.CharField(
        max_length=40,
        choices=NotificationEventType.choices,
        default=NotificationEventType.GENERAL,
        db_index=True,
    )
    related_module = models.CharField(max_length=40, blank=True, default="", db_index=True)
    related_record_id = models.CharField(max_length=120, blank=True, default="")
    related_action_reference = models.CharField(max_length=64, blank=True, default="")
    recipient_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="email_notification_logs",
    )
    recipient_email = models.EmailField(max_length=254, db_index=True)
    cc_emails = models.JSONField(default=list, blank=True)
    subject = models.CharField(max_length=240)
    body_text = models.TextField(blank=True, default="")
    body_html = models.TextField(blank=True, default="")
    attachment_path = models.CharField(max_length=400, blank=True, default="")
    attachment_filename = models.CharField(max_length=255, blank=True, default="")
    status = models.CharField(
        max_length=24,
        choices=Status.choices,
        default=Status.QUEUED,
        db_index=True,
    )
    provider_name = models.CharField(max_length=80, blank=True, default="")
    provider_message_id = models.CharField(max_length=255, blank=True, default="", db_index=True)
    failure_reason = models.TextField(blank=True, default="")
    retry_count = models.PositiveIntegerField(default=0)
    max_retries = models.PositiveIntegerField(default=3)
    queued_at = models.DateTimeField(auto_now_add=True, db_index=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-queued_at"]
        indexes = [
            models.Index(fields=["status", "-queued_at"]),
            models.Index(fields=["notification_type", "-queued_at"]),
        ]

    def __str__(self) -> str:
        return f"{self.email_reference} ({self.status}) -> {self.recipient_email}"
