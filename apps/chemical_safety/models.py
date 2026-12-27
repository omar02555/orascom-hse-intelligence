"""Independent Chemical Safety models: Inventory, SDS, Chemical Risk Assessment, Storage Compatibility."""

from __future__ import annotations

import hashlib
import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone

from config.storage import private_media_storage


def _default_chem_ref() -> str:
    return f"CHEM-{uuid.uuid4().hex[:8].upper()}"


def sds_upload_path(instance, filename: str) -> str:
    safe_ext = ""
    if "." in (filename or ""):
        safe_ext = "." + filename.rsplit(".", 1)[1].lower()[:10]
    return f"chemical_safety/sds/{instance.chemical_id}/{uuid.uuid4()}{safe_ext}"


class ChemicalRecord(models.Model):
    class PhysicalState(models.TextChoices):
        SOLID = "SOLID", "Solid"
        LIQUID = "LIQUID", "Liquid"
        GAS = "GAS", "Gas"
        POWDER = "POWDER", "Powder / Dust"
        AEROSOL = "AEROSOL", "Aerosol"
        OTHER = "OTHER", "Other"

    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        SUBMITTED = "SUBMITTED", "Submitted"
        HSE_REVIEW = "HSE_REVIEW", "HSE Review"
        APPROVED_FOR_USE = "APPROVED_FOR_USE", "Approved for Use"
        ACTIVE = "ACTIVE", "Active"
        REVIEW_REQUIRED = "REVIEW_REQUIRED", "Review Required"
        SUSPENDED = "SUSPENDED", "Suspended"
        WITHDRAWN = "WITHDRAWN", "Withdrawn"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    reference_number = models.CharField(max_length=32, unique=True, default=_default_chem_ref)
    chemical_name = models.CharField(max_length=200)
    trade_name = models.CharField(max_length=200, blank=True, default="")
    manufacturer_supplier = models.CharField(max_length=200, blank=True, default="")
    cas_number = models.CharField(max_length=64, blank=True, default="")
    chemical_identifier = models.CharField(max_length=100, blank=True, default="")
    physical_state = models.CharField(
        max_length=16, choices=PhysicalState.choices, default=PhysicalState.LIQUID
    )
    storage_location = models.CharField(max_length=180, blank=True, default="")
    department_area = models.CharField(max_length=160, blank=True, default="")
    quantity = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    unit = models.CharField(max_length=32, blank=True, default="")
    storage_conditions = models.TextField(blank=True, default="")
    # GHS / Hazard fields (entered from verified SDS — never fabricated)
    ghs_classification = models.TextField(blank=True, default="")
    ghs_pictograms = models.CharField(max_length=255, blank=True, default="")
    hazard_statements = models.TextField(blank=True, default="")
    precautionary_statements = models.TextField(blank=True, default="")
    exposure_routes = models.CharField(max_length=255, blank=True, default="")
    control_measures = models.TextField(blank=True, default="")
    emergency_response = models.TextField(blank=True, default="")
    required_ppe = models.CharField(max_length=255, blank=True, default="")
    status = models.CharField(
        max_length=24, choices=Status.choices, default=Status.DRAFT, db_index=True
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="approved_chemicals",
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_chemicals",
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["chemical_name"]

    @property
    def latest_sds(self):
        return self.sds_documents.order_by("-issue_date", "-uploaded_at").first()

    @property
    def has_current_sds(self) -> bool:
        sds = self.latest_sds
        if not sds:
            return False
        if sds.review_date and sds.review_date < timezone.localdate():
            return False
        return True

    def __str__(self) -> str:
        return f"{self.reference_number} — {self.chemical_name}"


class SafetyDataSheet(models.Model):
    class ReviewStatus(models.TextChoices):
        PENDING_REVIEW = "PENDING_REVIEW", "Pending HSE Review"
        VERIFIED = "VERIFIED", "Verified"
        OUTDATED = "OUTDATED", "Outdated"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    chemical = models.ForeignKey(
        ChemicalRecord, on_delete=models.CASCADE, related_name="sds_documents"
    )
    revision = models.CharField(max_length=40)
    issue_date = models.DateField(null=True, blank=True)
    review_date = models.DateField(null=True, blank=True)
    supplier = models.CharField(max_length=200, blank=True, default="")
    review_status = models.CharField(
        max_length=20, choices=ReviewStatus.choices, default=ReviewStatus.PENDING_REVIEW
    )
    file = models.FileField(upload_to=sds_upload_path, storage=private_media_storage)
    original_filename = models.CharField(max_length=255)
    sha256 = models.CharField(max_length=64, blank=True, default="")
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="uploaded_sds_documents",
    )
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-issue_date", "-uploaded_at"]

    def save(self, *args, **kwargs):
        if self.file and not self.sha256:
            hasher = hashlib.sha256()
            for chunk in self.file.chunks():
                hasher.update(chunk)
            self.sha256 = hasher.hexdigest()
            self.file.seek(0)
        super().save(*args, **kwargs)


class ChemicalRiskAssessment(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    chemical = models.ForeignKey(
        ChemicalRecord, on_delete=models.CASCADE, related_name="risk_assessments"
    )
    task_and_conditions = models.TextField()
    exposure_potential = models.TextField(blank=True, default="")
    existing_safeguards = models.TextField(blank=True, default="")
    additional_controls = models.TextField(blank=True, default="")
    # Respects RiskMatrixConfig.production_scoring_active — never invents scores
    scoring_status = models.CharField(
        max_length=48,
        default="PENDING_CONTROLLED_COPY_VERIFICATION",
    )
    assessed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="chemical_risk_assessments",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class ChemicalCompatibilityReview(models.Model):
    """Manual storage compatibility review. Never auto-declares verdicts without verified SDS data."""

    class Verdict(models.TextChoices):
        PENDING_MANUAL_REVIEW = "PENDING_MANUAL_REVIEW", "Pending Manual Review"
        INSUFFICIENT_DATA = "INSUFFICIENT_DATA", "Insufficient Authoritative Data"
        COMPATIBLE_PER_SDS = "COMPATIBLE_PER_SDS", "Compatible (Per Verified SDS)"
        SEGREGATE_PER_SDS = "SEGREGATE_PER_SDS", "Segregate / Incompatible (Per Verified SDS)"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    chemical_a = models.ForeignKey(
        ChemicalRecord, on_delete=models.CASCADE, related_name="compat_reviews_as_a"
    )
    chemical_b = models.ForeignKey(
        ChemicalRecord, on_delete=models.CASCADE, related_name="compat_reviews_as_b"
    )
    verdict = models.CharField(
        max_length=32,
        choices=Verdict.choices,
        default=Verdict.PENDING_MANUAL_REVIEW,
        db_index=True,
    )
    reference_source = models.CharField(max_length=255, blank=True, default="")
    notes = models.TextField(blank=True, default="")
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="chemical_compat_reviews",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
