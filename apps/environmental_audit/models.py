"""Environmental Audit Checklist & Field NCR Inspection models."""

from __future__ import annotations

import hashlib
import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone

from config.storage import private_media_storage


def _default_audit_ref() -> str:
    return f"ENV-{uuid.uuid4().hex[:8].upper()}"


def _default_finding_ref() -> str:
    return f"ENVF-{uuid.uuid4().hex[:8].upper()}"


def env_photo_upload_path(instance, filename: str) -> str:
    safe_ext = ""
    if "." in (filename or ""):
        safe_ext = "." + filename.rsplit(".", 1)[1].lower()[:10]
    return f"env_audit/{instance.audit_id}/{uuid.uuid4()}{safe_ext}"


def env_finding_photo_upload_path(instance, filename: str) -> str:
    safe_ext = ""
    if "." in (filename or ""):
        safe_ext = "." + filename.rsplit(".", 1)[1].lower()[:10]
    return f"env_audit/fp/{uuid.uuid4()}{safe_ext}"


def env_ncr_pdf_upload_path(instance, filename: str) -> str:
    return f"env_audit/ncr/{instance.ncr_reference}_v{instance.version_number}.pdf"


class EnvironmentalCategory(models.TextChoices):
    WASTE_MANAGEMENT = "WASTE_MANAGEMENT", "Waste Management"
    HAZARDOUS_WASTE = "HAZARDOUS_WASTE", "Hazardous Waste"
    CHEMICAL_STORAGE = "CHEMICAL_STORAGE", "Chemical Storage"
    SPILL_PREVENTION = "SPILL_PREVENTION", "Spill Prevention"
    AIR_EMISSIONS = "AIR_EMISSIONS", "Air Emissions"
    WASTEWATER = "WASTEWATER", "Wastewater Management"
    WATER_MANAGEMENT = "WATER_MANAGEMENT", "Water Management"
    NOISE = "NOISE", "Noise"
    HOUSEKEEPING = "HOUSEKEEPING", "Environmental Housekeeping"
    OTHER = "OTHER", "Other Environmental Aspect"


class NcrRootCauseChoices(models.TextChoices):
    LACK_OF_TRAINING = "LACK_OF_TRAINING", "Lack of Training"
    LACK_OF_SUPERVISION = "LACK_OF_SUPERVISION", "Lack of Supervision"
    LACK_OF_RESOURCES = "LACK_OF_RESOURCES", "Lack of Resources"
    MANAGEMENT = "MANAGEMENT", "Management"
    OTHER = "OTHER", "Other"


class EnvironmentalChecklistTemplate(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    title = models.CharField(max_length=200)
    audit_scope = models.CharField(max_length=200, blank=True, default="")
    category = models.CharField(
        max_length=32, choices=EnvironmentalCategory.choices, default=EnvironmentalCategory.WASTE_MANAGEMENT
    )
    applicable_department = models.CharField(max_length=160, blank=True, default="")
    reference_procedure = models.CharField(max_length=160, blank=True, default="")
    approval_status = models.CharField(max_length=40, default="DRAFT_CONFIGURABLE")
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="env_templates",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["title"]

    def __str__(self) -> str:
        return self.title


class EnvironmentalChecklistItem(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    template = models.ForeignKey(
        EnvironmentalChecklistTemplate, on_delete=models.CASCADE, related_name="items"
    )
    order = models.PositiveIntegerField(default=1)
    category = models.CharField(
        max_length=32, choices=EnvironmentalCategory.choices, default=EnvironmentalCategory.WASTE_MANAGEMENT
    )
    question = models.TextField()
    evidence_requirement = models.CharField(max_length=220, blank=True, default="")
    reference_procedure = models.CharField(max_length=160, blank=True, default="")

    class Meta:
        ordering = ["order", "id"]


class EnvironmentalAudit(models.Model):
    class InspectionType(models.TextChoices):
        FIELD_NCR = "FIELD_NCR", "Field Environmental Inspection / NCR"
        ROUTINE_AUDIT = "ROUTINE_AUDIT", "Routine Environmental Audit"
        FOLLOW_UP = "FOLLOW_UP", "Follow-Up Inspection"
        SPECIAL_INSPECTION = "SPECIAL_INSPECTION", "Special Inspection"

    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        SCHEDULED = "SCHEDULED", "Scheduled"
        IN_PROGRESS = "IN_PROGRESS", "In Progress"
        SUBMITTED = "SUBMITTED", "Submitted"
        SUBMITTED_FOR_REVIEW = "SUBMITTED_FOR_REVIEW", "Submitted for Review"
        HSE_MANAGER_REVIEW = "HSE_MANAGER_REVIEW", "HSE Manager Review"
        REVIEWED = "REVIEWED", "Reviewed"
        ACTIONS_ASSIGNED = "ACTIONS_ASSIGNED", "Action Assigned"
        FOLLOW_UP = "FOLLOW_UP", "Follow-Up"
        AWAITING_VERIFICATION = "AWAITING_VERIFICATION", "Awaiting Verification"
        RETURNED_FOR_REVISION = "RETURNED_FOR_REVISION", "Returned for Revision"
        ON_HOLD = "ON_HOLD", "On Hold"
        REJECTED = "REJECTED", "Rejected"
        VERIFIED = "VERIFIED", "Verified"
        CLOSED = "CLOSED", "Verified / Closed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    reference_number = models.CharField(max_length=32, unique=True, default=_default_audit_ref)
    ncr_reference = models.CharField(max_length=40, unique=True, null=True, blank=True, db_index=True)
    title = models.CharField(max_length=220)
    inspection_type = models.CharField(
        max_length=24, choices=InspectionType.choices, default=InspectionType.FIELD_NCR, db_index=True
    )
    template = models.ForeignKey(
        EnvironmentalChecklistTemplate,
        on_delete=models.PROTECT,
        related_name="audits",
        null=True,
        blank=True,
    )
    project_site = models.CharField(max_length=220, blank=True, default="")
    station_facility = models.CharField(max_length=180, blank=True, default="")
    audit_location = models.CharField(max_length=180)
    auditee_contractor = models.CharField(max_length=180, blank=True, default="")
    department = models.CharField(max_length=160, blank=True, default="")
    inspection_date = models.DateField(default=timezone.localdate)
    inspection_time = models.TimeField(null=True, blank=True)
    scheduled_date = models.DateField(null=True, blank=True)
    auditor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="conducted_env_audits",
    )
    reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_env_audits",
    )
    status = models.CharField(
        max_length=28, choices=Status.choices, default=Status.DRAFT, db_index=True
    )
    summary_notes = models.TextField(blank=True, default="")
    submitted_at = models.DateTimeField(null=True, blank=True)
    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="submitted_env_ncrs",
    )
    manager_decision_notes = models.TextField(blank=True, default="")
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="verified_env_ncrs",
    )
    verified_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    @property
    def is_editable_by_auditor(self) -> bool:
        return self.status in (
            self.Status.DRAFT,
            self.Status.SCHEDULED,
            self.Status.IN_PROGRESS,
            self.Status.RETURNED_FOR_REVISION,
        )

    @property
    def latest_ncr_version(self):
        return self.ncr_versions.order_by("-version_number").first()

    @property
    def is_overdue(self) -> bool:
        if self.status in (self.Status.VERIFIED, self.Status.CLOSED, self.Status.REJECTED):
            return False
        today = timezone.localdate()
        return self.findings.filter(due_date__lt=today).exclude(
            status=EnvironmentalFinding.Status.VERIFIED_CLOSED
        ).exists()

    def __str__(self) -> str:
        return f"{self.ncr_reference or self.reference_number} — {self.title}"


class EnvironmentalAuditResponse(models.Model):
    class ResponseChoice(models.TextChoices):
        COMPLIANT = "COMPLIANT", "Compliant"
        NON_COMPLIANT = "NON_COMPLIANT", "Non-Compliant"
        NOT_APPLICABLE = "NOT_APPLICABLE", "Not Applicable"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    audit = models.ForeignKey(
        EnvironmentalAudit, on_delete=models.CASCADE, related_name="responses"
    )
    item = models.ForeignKey(
        EnvironmentalChecklistItem, on_delete=models.CASCADE, related_name="responses"
    )
    response = models.CharField(
        max_length=20, choices=ResponseChoice.choices, default=ResponseChoice.NOT_APPLICABLE
    )
    observation = models.TextField(blank=True, default="")
    photo = models.FileField(
        upload_to=env_photo_upload_path,
        storage=private_media_storage,
        null=True,
        blank=True,
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["audit", "item"], name="env_audit_item_response_uniq"
            )
        ]


class EnvironmentalFinding(models.Model):
    class Severity(models.TextChoices):
        MINOR = "MINOR", "Minor"
        MAJOR = "MAJOR", "Major"
        SERIOUS = "SERIOUS", "Serious"

    # Backward-compatible classification alias kept for existing tests/templates
    class Classification(models.TextChoices):
        OBSERVATION = "OBSERVATION", "Observation"
        MINOR = "MINOR", "Minor Non-Conformity"
        MAJOR = "MAJOR", "Major Non-Conformity"
        SERIOUS = "SERIOUS", "Serious Non-Conformity"

    class Status(models.TextChoices):
        OPEN = "OPEN", "Open"
        ACTION_ASSIGNED = "ACTION_ASSIGNED", "Action Assigned"
        VERIFIED_CLOSED = "VERIFIED_CLOSED", "Verified Closed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    reference_number = models.CharField(max_length=32, unique=True, default=_default_finding_ref)
    audit = models.ForeignKey(
        EnvironmentalAudit, on_delete=models.CASCADE, related_name="findings"
    )
    checklist_item = models.ForeignKey(
        EnvironmentalChecklistItem,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="findings",
    )
    title = models.CharField(max_length=220, blank=True, default="")
    environmental_aspect = models.CharField(
        max_length=32, choices=EnvironmentalCategory.choices, default=EnvironmentalCategory.OTHER
    )
    exact_location = models.CharField(max_length=200, blank=True, default="")
    observed_condition = models.TextField(blank=True, default="")
    description = models.TextField()  # Non-Conformity description (manual)
    applicable_requirement = models.CharField(max_length=280, blank=True, default="")
    severity = models.CharField(
        max_length=16, choices=Severity.choices, default=Severity.MAJOR, db_index=True
    )
    classification = models.CharField(
        max_length=20, choices=Classification.choices, default=Classification.MAJOR, db_index=True
    )
    root_causes = models.JSONField(default=list, blank=True)
    root_cause_other = models.CharField(max_length=200, blank=True, default="")
    immediate_action_taken = models.TextField(blank=True, default="")
    required_corrective_action = models.TextField(blank=True, default="")
    evidence = models.TextField(blank=True, default="")
    responsible_department = models.CharField(max_length=160, blank=True, default="")
    responsible_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="env_findings",
    )
    accountable_reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="accountable_env_findings",
    )
    concerned_parties = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        blank=True,
        related_name="concerned_env_findings",
    )
    due_date = models.DateField(null=True, blank=True)
    auditor_comments = models.TextField(blank=True, default="")
    linked_action = models.ForeignKey(
        "workflows.CorrectiveActionItem",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="env_findings",
    )
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.OPEN, db_index=True
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"{self.reference_number} — {self.title or self.description[:50]}"


class EnvironmentalFindingPhoto(models.Model):
    """Private finding-linked photographic evidence (immutable after parent NCR submission)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    finding = models.ForeignKey(
        EnvironmentalFinding, on_delete=models.CASCADE, related_name="photos"
    )
    file = models.FileField(
        upload_to=env_finding_photo_upload_path,
        storage=private_media_storage,
        max_length=255,
    )
    original_filename = models.CharField(max_length=255)
    content_type = models.CharField(max_length=80, default="image/jpeg")
    file_size = models.PositiveBigIntegerField(default=0)
    sha256 = models.CharField(max_length=64, blank=True, default="")
    caption = models.CharField(max_length=240, blank=True, default="")
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="env_finding_photos",
    )
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["uploaded_at"]

    def save(self, *args, **kwargs):
        if self.file and not self.sha256:
            hasher = hashlib.sha256()
            for chunk in self.file.chunks():
                hasher.update(chunk)
            self.sha256 = hasher.hexdigest()
            self.file.seek(0)
        super().save(*args, **kwargs)


class EnvironmentalNcrReportVersion(models.Model):
    """Immutable versioned PDF snapshots matching ORASCOM Form F-HSE-0003 Rev. 07."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    audit = models.ForeignKey(
        EnvironmentalAudit, on_delete=models.CASCADE, related_name="ncr_versions"
    )
    version_number = models.PositiveIntegerField(default=1)
    ncr_reference = models.CharField(max_length=40)
    file = models.FileField(
        upload_to=env_ncr_pdf_upload_path,
        storage=private_media_storage,
        max_length=255,
    )
    sha256 = models.CharField(max_length=64, blank=True, default="")
    is_submitted_snapshot = models.BooleanField(default=False)
    revision_reason = models.CharField(max_length=255, blank=True, default="")
    generated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="generated_ncr_versions",
    )
    generated_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-version_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["audit", "version_number"],
                name="env_ncr_audit_version_uniq",
            )
        ]

    def save(self, *args, **kwargs):
        if self.pk and EnvironmentalNcrReportVersion.objects.filter(pk=self.pk).exists():
            raise PermissionError("Submitted NCR report versions are immutable.")
        if self.file and not self.sha256:
            hasher = hashlib.sha256()
            for chunk in self.file.chunks():
                hasher.update(chunk)
            self.sha256 = hasher.hexdigest()
            self.file.seek(0)
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionError("NCR report versions are immutable and cannot be deleted.")
