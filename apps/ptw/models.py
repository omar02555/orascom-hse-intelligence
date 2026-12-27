"""Permit to Work (PTW) models with configurable permit types and cross-module links."""

from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone


def _default_ptw_ref() -> str:
    return f"PTW-{uuid.uuid4().hex[:8].upper()}"


class PermitTypeConfig(models.Model):
    """Configurable permit category. Seeded categories are drafts until approved per company policy."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(max_length=40, unique=True)
    name = models.CharField(max_length=120)
    description = models.TextField(blank=True, default="")
    requires_gas_test = models.BooleanField(default=False)
    requires_loto = models.BooleanField(default=False)
    default_required_ppe = models.CharField(max_length=255, blank=True, default="")
    approval_status = models.CharField(
        max_length=40, default="DRAFT_CONFIGURABLE"
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class PermitToWork(models.Model):
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        SUBMITTED = "SUBMITTED", "Submitted"
        TECHNICAL_REVIEW = "TECHNICAL_REVIEW", "Technical Review"
        HSE_REVIEW = "HSE_REVIEW", "HSE Review"
        APPROVED = "APPROVED", "Authorized / Approved"
        ACTIVE = "ACTIVE", "Active"
        SUSPENDED = "SUSPENDED", "Suspended"
        EXTENDED = "EXTENDED", "Extended"
        COMPLETED = "COMPLETED", "Completed"
        CLOSED = "CLOSED", "Closed"
        REJECTED = "REJECTED", "Rejected"
        RETURNED_FOR_MODIFICATION = "RETURNED_FOR_MODIFICATION", "Returned for Modification"
        EXPIRED = "EXPIRED", "Expired"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    reference_number = models.CharField(max_length=32, unique=True, default=_default_ptw_ref)
    permit_type = models.ForeignKey(
        PermitTypeConfig, on_delete=models.PROTECT, related_name="permits"
    )
    work_description = models.TextField()
    location = models.CharField(max_length=180)
    work_area = models.CharField(max_length=180, blank=True, default="")
    performing_department = models.CharField(max_length=160, blank=True, default="")
    performing_authority = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="ptw_performing",
    )
    issuing_authority = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="ptw_issuing",
    )
    accepting_authority = models.CharField(max_length=150, blank=True, default="")
    hse_reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="ptw_reviewed",
    )
    work_start = models.DateTimeField()
    work_end = models.DateTimeField()
    # Safety requirements (configurable; no fabricated acceptance thresholds)
    hazards_identified = models.TextField(blank=True, default="")
    required_precautions = models.TextField(blank=True, default="")
    isolation_requirements = models.TextField(blank=True, default="")
    loto_reference = models.CharField(max_length=120, blank=True, default="")
    gas_test_record = models.TextField(blank=True, default="")
    equipment_inspection = models.TextField(blank=True, default="")
    toolbox_talk_confirmed = models.BooleanField(default=False)
    competency_confirmed = models.BooleanField(default=False)
    emergency_arrangements = models.TextField(blank=True, default="")
    required_ppe = models.CharField(max_length=255, blank=True, default="")
    # Cross-module links (acyclic DAG)
    related_simops = models.ForeignKey(
        "simops.SimopsRecord",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="linked_permits",
    )
    related_risk_assessments = models.ManyToManyField(
        "risk_assessment.RiskAssessment", blank=True, related_name="linked_permits"
    )
    related_hazid_studies = models.ManyToManyField(
        "hazid.HazidStudy", blank=True, related_name="linked_permits"
    )
    related_hazop_studies = models.ManyToManyField(
        "hazop.HazopStudy", blank=True, related_name="linked_permits"
    )
    related_chemicals = models.ManyToManyField(
        "chemical_safety.ChemicalRecord", blank=True, related_name="linked_permits"
    )
    related_procedures = models.ManyToManyField(
        "company_procedures.CompanyProcedure", blank=True, related_name="linked_permits"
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
        related_name="approved_permits",
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_permits",
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["status", "work_end"])]

    @property
    def is_expired_by_time(self) -> bool:
        return bool(
            self.work_end < timezone.now()
            and self.status in (self.Status.APPROVED, self.Status.ACTIVE, self.Status.EXTENDED)
        )

    def __str__(self) -> str:
        return f"{self.reference_number} — {self.permit_type.name}"
