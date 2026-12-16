"""Risk Assessment models preserving HSE-P-04 Rev 03 governance & object-level isolation."""

from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models


class StudyQuerySet(models.QuerySet):
    def for_user(self, user):
        if not user or not getattr(user, "is_authenticated", False):
            return self.none()
        if getattr(user, "is_hse_manager", False):
            return self
        return self.filter(owner=user)


class RiskMatrixConfig(models.Model):
    class ConfigurationStatus(models.TextChoices):
        PENDING_CONTROLLED_COPY_VERIFICATION = (
            "PENDING_CONTROLLED_COPY_VERIFICATION",
            "Pending Controlled Copy Verification",
        )
        ACTIVE = "ACTIVE", "Active (Verified Controlled Copy)"

    class ReceptorPolicy(models.TextChoices):
        UNRESOLVED = "UNRESOLVED", "Unresolved (Requires Corporate HSE Decision)"
        MAX_WORST_CASE = "MAX_WORST_CASE", "Worst-Case Max Across Receptors"
        SINGLE_SELECTED_SEVERITY = "SINGLE_SELECTED_SEVERITY", "Assessor-Selected Composite Severity"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    matrix_code = models.CharField(max_length=64, unique=True, default="OC-HIRAC-HSE-P-04-REV03")
    title = models.CharField(
        max_length=200,
        default="Orascom Construction Risk Assessment Matrix (HSE-P-04 Rev 03)",
    )
    configuration_status = models.CharField(
        max_length=48,
        choices=ConfigurationStatus.choices,
        default=ConfigurationStatus.PENDING_CONTROLLED_COPY_VERIFICATION,
    )
    production_scoring_active = models.BooleanField(default=False)
    receptor_aggregation_policy = models.CharField(
        max_length=40,
        choices=ReceptorPolicy.choices,
        default=ReceptorPolicy.UNRESOLVED,
    )
    matrix_definition = models.JSONField(default=dict)
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    verified_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)


class RiskAssessment(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="risk_assessments",
    )
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True, default="")
    activity_type = models.CharField(max_length=100, blank=True, default="")
    location = models.CharField(max_length=200, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = StudyQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]


class RiskAssessmentHazard(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    assessment = models.ForeignKey(
        RiskAssessment,
        on_delete=models.CASCADE,
        related_name="hazards",
    )
    activity_step = models.CharField(max_length=250)
    potential_hazard = models.TextField()
    causes = models.JSONField(default=list)
    consequences = models.TextField()
    existing_controls = models.TextField(blank=True, default="")
    recommended_control = models.TextField()
    risk_scoring_status = models.CharField(
        max_length=48, default="PENDING_CONTROLLED_COPY_VERIFICATION"
    )
    unmitigated_likelihood = models.PositiveSmallIntegerField(null=True, blank=True)
    unmitigated_severity = models.PositiveSmallIntegerField(null=True, blank=True)
    unmitigated_score = models.PositiveSmallIntegerField(null=True, blank=True)
    unmitigated_band = models.CharField(max_length=32, blank=True, default="")
    controlled_likelihood = models.PositiveSmallIntegerField(null=True, blank=True)
    controlled_severity = models.PositiveSmallIntegerField(null=True, blank=True)
    controlled_score = models.PositiveSmallIntegerField(null=True, blank=True)
    controlled_band = models.CharField(max_length=32, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
