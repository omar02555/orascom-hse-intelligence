"""Near Miss reporting model (HSE-P-52 + Official Orascom Near Miss Form fields)."""

from __future__ import annotations

import uuid

from django.db import models

from apps.observations.models import Activity


class NearMissReport(models.Model):
    class RiskPotential(models.TextChoices):
        MINOR = "MINOR", "Minor / بسيط"
        MAJOR = "MAJOR", "Major / عالى"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    activity = models.OneToOneField(
        Activity,
        on_delete=models.CASCADE,
        related_name="near_miss_report",
    )
    project_no = models.CharField(max_length=40, blank=True, default="561")
    project_name = models.CharField(
        max_length=200,
        blank=True,
        default="Ahmed Omar Hashem Station (A.O.H.S)",
    )
    occurred_at = models.DateTimeField(db_index=True)
    optional_work_location = models.CharField(max_length=200, blank=True, default="")
    what_happened = models.TextField()
    potential_consequences = models.TextField()
    immediate_action_taken = models.TextField()
    additional_comments = models.TextField(blank=True, default="")
    risk_potential = models.CharField(
        max_length=16,
        choices=RiskPotential.choices,
        default=RiskPotential.MINOR,
    )
    witness_1_name = models.CharField(max_length=150, blank=True, default="")
    witness_1_contact = models.CharField(max_length=60, blank=True, default="")
    witness_2_name = models.CharField(max_length=150, blank=True, default="")
    witness_2_contact = models.CharField(max_length=60, blank=True, default="")
    investigation_finding = models.TextField(blank=True, default="")
    recommendations = models.TextField(blank=True, default="")
    sr_hse_supervisor_name = models.CharField(max_length=150, blank=True, default="")
    safety_manager_name = models.CharField(
        max_length=150, blank=True, default="Eng. Nader Mohamed"
    )
    site_manager_name = models.CharField(
        max_length=150, blank=True, default="Eng. John Zarif"
    )
    hipo_flagged = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-occurred_at"]

    def __str__(self) -> str:
        return f"NearMiss({self.activity.title})"
