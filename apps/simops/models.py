"""SIMOPS (Simultaneous Operations Management) models."""

from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models


def _default_simops_ref() -> str:
    return f"SIMOPS-{uuid.uuid4().hex[:8].upper()}"


class SimopsRecord(models.Model):
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        SUBMITTED_FOR_REVIEW = "SUBMITTED_FOR_REVIEW", "Submitted for Review"
        COORDINATION_REVIEW = "COORDINATION_REVIEW", "Coordination Review"
        APPROVED = "APPROVED", "Approved / Authorized"
        ACTIVE = "ACTIVE", "Active"
        SUSPENDED = "SUSPENDED", "Suspended"
        COMPLETED = "COMPLETED", "Completed"
        CLOSED = "CLOSED", "Closed"
        REJECTED = "REJECTED", "Rejected"
        RETURNED_FOR_REVISION = "RETURNED_FOR_REVISION", "Returned for Revision"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    reference_number = models.CharField(max_length=32, unique=True, default=_default_simops_ref)
    title = models.CharField(max_length=220)
    site_station = models.CharField(max_length=160)
    work_area = models.CharField(max_length=180)
    description = models.TextField(blank=True, default="")
    planned_start = models.DateTimeField()
    planned_end = models.DateTimeField()
    responsible_department = models.CharField(max_length=160, blank=True, default="")
    coordinator = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="coordinated_simops",
    )
    hse_reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_simops",
    )
    participating_engineers = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        blank=True,
        related_name="participating_simops",
    )
    related_risk_assessments = models.ManyToManyField(
        "risk_assessment.RiskAssessment", blank=True, related_name="simops_records"
    )
    related_hazid_studies = models.ManyToManyField(
        "hazid.HazidStudy", blank=True, related_name="simops_records"
    )
    related_hazop_studies = models.ManyToManyField(
        "hazop.HazopStudy", blank=True, related_name="simops_records"
    )
    related_procedures = models.ManyToManyField(
        "company_procedures.CompanyProcedure", blank=True, related_name="simops_records"
    )
    status = models.CharField(
        max_length=28, choices=Status.choices, default=Status.DRAFT, db_index=True
    )
    decision_notes = models.TextField(blank=True, default="")
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="approved_simops",
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_simops",
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["status", "planned_start"])]

    def __str__(self) -> str:
        return f"{self.reference_number} — {self.title}"


class SimopsActivity(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    simops = models.ForeignKey(
        SimopsRecord, on_delete=models.CASCADE, related_name="activities"
    )
    activity_title = models.CharField(max_length=200)
    work_location = models.CharField(max_length=180)
    responsible_person = models.CharField(max_length=150, blank=True, default="")
    planned_start = models.DateTimeField()
    planned_end = models.DateTimeField()
    # String reference avoids circular FK migrations with apps.ptw
    related_permit_ref = models.CharField(max_length=64, blank=True, default="")
    shared_equipment = models.CharField(max_length=200, blank=True, default="")
    common_system = models.CharField(max_length=180, blank=True, default="")
    main_hazards = models.TextField(blank=True, default="")
    required_controls = models.TextField(blank=True, default="")
    coordination_requirements = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["planned_start", "activity_title"]

    def __str__(self) -> str:
        return f"{self.simops.reference_number}: {self.activity_title}"


class SimopsInterfaceConflict(models.Model):
    class OverlapDimension(models.TextChoices):
        TIME = "TIME", "Time Overlap"
        LOCATION = "LOCATION", "Location / Work Boundary"
        SHARED_EQUIPMENT = "SHARED_EQUIPMENT", "Shared Equipment"
        COMMON_SYSTEM = "COMMON_SYSTEM", "Common Operating System"
        PERSONNEL_EXPOSURE = "PERSONNEL_EXPOSURE", "Personnel Exposure"
        OPERATIONAL_CONFLICT = "OPERATIONAL_CONFLICT", "Conflicting Operation"

    class ReviewStatus(models.TextChoices):
        OPEN = "OPEN", "Open — Requires Review"
        COORDINATED = "COORDINATED", "Coordinated with Controls"
        ESCALATED = "ESCALATED", "Escalated"
        RESOLVED = "RESOLVED", "Resolved"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    simops = models.ForeignKey(
        SimopsRecord, on_delete=models.CASCADE, related_name="conflicts"
    )
    activity_a = models.ForeignKey(
        SimopsActivity, on_delete=models.CASCADE, related_name="conflicts_as_a"
    )
    activity_b = models.ForeignKey(
        SimopsActivity,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="conflicts_as_b",
    )
    overlap_dimension = models.CharField(
        max_length=28, choices=OverlapDimension.choices, default=OverlapDimension.TIME
    )
    potential_interaction = models.TextField()
    associated_risk = models.TextField(blank=True, default="")
    existing_controls = models.TextField(blank=True, default="")
    coordination_requirements = models.TextField(blank=True, default="")
    responsible_person = models.CharField(max_length=150, blank=True, default="")
    review_status = models.CharField(
        max_length=20, choices=ReviewStatus.choices, default=ReviewStatus.OPEN, db_index=True
    )
    auto_detected = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
