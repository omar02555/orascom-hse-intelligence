"""Immutable auditable revision records for Engineer/Manager activity corrections."""

from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models

from apps.observations.models import Activity


class ActivityRevision(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    activity = models.ForeignKey(
        Activity,
        on_delete=models.CASCADE,
        related_name="revisions",
    )
    revision_number = models.PositiveIntegerField()
    revised_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="activity_revisions",
    )
    reason = models.TextField()
    previous_snapshot = models.JSONField(default=dict)
    new_snapshot = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-revision_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["activity", "revision_number"],
                name="activity_revision_number_uniq",
            )
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise PermissionError("ActivityRevision records are immutable.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionError("ActivityRevision records cannot be deleted.")
