"""Relational models for Explainable AI Engineer Performance Snapshots & Manager Overrides."""

from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models


class EngineerPerformanceSnapshot(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    engineer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="performance_snapshots",
    )
    generated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="generated_performance_snapshots",
    )
    metrics = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]


class PerformanceInsight(models.Model):
    class OverrideStatus(models.TextChoices):
        NONE = "NONE", "AI Generated (Pending Review)"
        ENDORSED = "ENDORSED", "Manager Endorsed"
        CHALLENGED = "CHALLENGED", "Manager Challenged"
        OVERRIDDEN = "OVERRIDDEN", "Manager Overridden"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    snapshot = models.ForeignKey(
        EngineerPerformanceSnapshot,
        on_delete=models.CASCADE,
        related_name="insights",
    )
    insight_type = models.CharField(max_length=64)
    title = models.CharField(max_length=250)
    explanation = models.TextField()
    supporting_activity_ids = models.JSONField(default=list)
    confidence_level = models.CharField(max_length=32, default="MEDIUM")
    limitations = models.TextField()
    override_status = models.CharField(
        max_length=24,
        choices=OverrideStatus.choices,
        default=OverrideStatus.NONE,
    )
    manager_comment = models.TextField(blank=True, default="")
    overridden_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="overridden_insights",
    )
    overridden_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
