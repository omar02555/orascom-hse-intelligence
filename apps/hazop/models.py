"""Preserved IEC 61882 HAZOP Study, ProcessNode, and HazopDeviation models."""

from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models

from apps.risk_assessment.models import StudyQuerySet


class HazopStudy(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="hazop_studies",
    )
    title = models.CharField(max_length=200)
    study_description = models.TextField(blank=True, default="")
    purpose = models.TextField(blank=True, default="")
    scope_in = models.TextField(blank=True, default="")
    scope_out = models.TextField(blank=True, default="")
    facility_type = models.CharField(max_length=200, blank=True, default="")
    lifecycle_phase = models.CharField(max_length=200, blank=True, default="")
    operating_parameters = models.JSONField(default=dict, blank=True)
    pnid_information = models.TextField(blank=True, default="")
    pnid_equipment = models.TextField(blank=True, default="")
    pnid_control_loops = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = StudyQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]


class HazopNode(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    study = models.ForeignKey(
        HazopStudy,
        on_delete=models.CASCADE,
        related_name="nodes",
    )
    node_id = models.CharField(max_length=32)
    description = models.CharField(max_length=300)
    boundary_from = models.CharField(max_length=200, blank=True, default="")
    boundary_to = models.CharField(max_length=200, blank=True, default="")
    operating_mode = models.CharField(max_length=100, default="Normal")

    class Meta:
        ordering = ["node_id"]


class HazopDeviation(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    study = models.ForeignKey(
        HazopStudy,
        on_delete=models.CASCADE,
        related_name="deviations",
    )
    node = models.ForeignKey(
        HazopNode,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="deviations",
    )
    node_id_label = models.CharField(max_length=32)
    node_description = models.CharField(max_length=300)
    deviation_id = models.CharField(max_length=32)
    parameter = models.CharField(max_length=80)
    guideword = models.CharField(max_length=80)
    deviation = models.CharField(max_length=160)
    design_intent = models.TextField()
    causes = models.JSONField(default=list)
    assess_for = models.CharField(max_length=120, default="People, Assets, Environment, Reputation")
    consequences_unmitigated = models.TextField()
    mah_candidate = models.BooleanField(default=False)
    existing_safeguards = models.JSONField(default=list)
    recommendations = models.JSONField(default=list)
    risk_scoring_status = models.CharField(
        max_length=48, default="PENDING_CONTROLLED_COPY_VERIFICATION"
    )
    initial_risk = models.JSONField(default=dict)
    current_risk = models.JSONField(default=dict)
    residual_risk = models.JSONField(default=dict)
    action_party = models.CharField(max_length=150, blank=True, default="")
    remarks = models.TextField(blank=True, default="")
    target_date = models.CharField(max_length=64, default="PENDING_MATRIX_SLA")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["deviation_id", "created_at"]
