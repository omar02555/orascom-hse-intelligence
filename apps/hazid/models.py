"""Preserved HAZID Study & Hazard models (ISO 17776 / CCPS)."""

from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models

from apps.risk_assessment.models import StudyQuerySet


class HazidStudy(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="hazid_studies",
    )
    title = models.CharField(max_length=200)
    executive_summary = models.TextField(blank=True, default="")
    purpose = models.TextField(blank=True, default="")
    scope = models.TextField(blank=True, default="")
    process_design_parameters = models.TextField(blank=True, default="")
    material_hazard_data = models.TextField(blank=True, default="")
    key_instrument_list = models.TextField(blank=True, default="")
    organizational_context = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = StudyQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]


class HazidHazard(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    study = models.ForeignKey(
        HazidStudy,
        on_delete=models.CASCADE,
        related_name="hazards",
    )
    h_no = models.CharField(max_length=32)
    guideword = models.CharField(max_length=120)
    hazard_description = models.TextField()
    source_location = models.CharField(max_length=250)
    company_specific_source = models.CharField(max_length=250, blank=True, default="")
    possible_causes = models.TextField()
    top_event = models.CharField(max_length=250)
    consequences = models.TextField()
    assess_for = models.CharField(max_length=120, default="People, Assets, Environment, Reputation")
    mah = models.CharField(max_length=8, default="No")
    existing_controls = models.TextField(blank=True, default="")
    recommendations = models.JSONField(default=list)
    risk_scoring_status = models.CharField(
        max_length=48, default="PENDING_CONTROLLED_COPY_VERIFICATION"
    )
    initial_likelihood = models.PositiveSmallIntegerField(null=True, blank=True)
    initial_severity = models.PositiveSmallIntegerField(null=True, blank=True)
    initial_ranking = models.CharField(max_length=40, default="NOT_CONFIGURED")
    current_likelihood = models.PositiveSmallIntegerField(null=True, blank=True)
    current_severity = models.PositiveSmallIntegerField(null=True, blank=True)
    current_ranking = models.CharField(max_length=40, default="NOT_CONFIGURED")
    residual_likelihood = models.PositiveSmallIntegerField(null=True, blank=True)
    residual_severity = models.PositiveSmallIntegerField(null=True, blank=True)
    residual_ranking = models.CharField(max_length=40, default="NOT_CONFIGURED")
    action_party = models.CharField(max_length=150, blank=True, default="")
    target_date = models.CharField(max_length=64, default="PENDING_MATRIX_SLA")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["h_no", "created_at"]
