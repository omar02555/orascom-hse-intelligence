"""Profile models for HSE Engineers and HSE Managers.

No Employee ID, no project/site/zone/contractor/supervisor assignments.
"""

from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models

from config.storage import private_media_storage


def avatar_upload_path(instance, filename: str) -> str:
    return f"avatars/{instance.user_id}/{uuid.uuid4()}.jpg"


class EngineerProfile(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="engineer_profile",
    )
    profile_picture = models.FileField(
        storage=private_media_storage,
        upload_to=avatar_upload_path,
        blank=True,
        null=True,
    )
    total_recorded_activities = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"EngineerProfile({self.user.email})"


class ManagerProfile(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="manager_profile",
    )
    profile_picture = models.FileField(
        storage=private_media_storage,
        upload_to=avatar_upload_path,
        blank=True,
        null=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"ManagerProfile({self.user.email})"
