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


class StudyWorkflowStatus(models.TextChoices):
    GENERATING = "GENERATING", "Generating"
    GENERATED_REVIEW_REQUIRED = "GENERATED_REVIEW_REQUIRED", "Generated — Technical Review Required"
    UNDER_REVIEW = "UNDER_REVIEW", "Under Review"
    APPROVED = "APPROVED", "Approved"
    REQUIRES_REVISION = "REQUIRES_REVISION", "Rejected / Requires Revision"


class RiskAssessment(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="risk_assessments",
    )
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True, default="")
    purpose = models.TextField(blank=True, default="")
    scope = models.TextField(blank=True, default="")
    process_design_parameters = models.TextField(blank=True, default="")
    activity_type = models.CharField(max_length=100, blank=True, default="")
    location = models.CharField(max_length=200, blank=True, default="")
    matrix_config = models.ForeignKey(
        RiskMatrixConfig,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="risk_assessments",
    )
    study_status = models.CharField(
        max_length=36,
        choices=StudyWorkflowStatus.choices,
        default=StudyWorkflowStatus.GENERATED_REVIEW_REQUIRED,
    )
    ai_model_id = models.CharField(max_length=100, blank=True, default="")
    methodology_version = models.CharField(max_length=64, blank=True, default="ORASCOM-AI-STUDY-v2")
    assumptions_and_limitations = models.JSONField(default=list, blank=True)
    source_documents_meta = models.JSONField(default=list, blank=True)
    qc_validation_report = models.JSONField(default=dict, blank=True)
    generation_progress_key = models.CharField(max_length=100, blank=True, default="")
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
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
    risk_ref_no = models.CharField(max_length=24, blank=True, default="")
    location = models.CharField(max_length=200, blank=True, default="")
    who_might_be_harmed = models.CharField(max_length=250, blank=True, default="")
    initial_likelihood_label = models.CharField(max_length=64, blank=True, default="")
    initial_severity_label = models.CharField(max_length=64, blank=True, default="")
    proposed_controls_with_standards = models.JSONField(default=list, blank=True)
    residual_likelihood_label = models.CharField(max_length=64, blank=True, default="")
    residual_severity_label = models.CharField(max_length=64, blank=True, default="")
    action_party = models.CharField(max_length=150, blank=True, default="")
    evidence_references = models.TextField(blank=True, default="")
    assumptions_data_gaps = models.TextField(blank=True, default="")
    evidence_classification = models.CharField(max_length=64, blank=True, default="AI_ENGINEERING_INFERENCE")
    review_status = models.CharField(max_length=32, blank=True, default="PENDING_REVIEW")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["risk_ref_no", "created_at"]


def study_supporting_upload_path(instance, filename: str) -> str:
    return f"study_docs/{instance.study_type.lower()}/{instance.study_id}/{filename}"


class StudySupportingDocument(models.Model):
    class StudyType(models.TextChoices):
        HAZID = "HAZID", "HAZID"
        HAZOP = "HAZOP", "HAZOP"
        RISK_ASSESSMENT = "RISK_ASSESSMENT", "Risk Assessment"

    class DocCategory(models.TextChoices):
        PID = "PID", "P&ID"
        PFD = "PFD", "PFD"
        DATASHEET = "DATASHEET", "Equipment Datasheet"
        PROCESS_DESC = "PROCESS_DESC", "Process Description"
        LAYOUT = "LAYOUT", "Layout Drawing"
        PROCEDURE = "PROCEDURE", "Company Procedure"
        PREVIOUS_STUDY = "PREVIOUS_STUDY", "Previous Risk Study"
        RISK_MATRIX = "RISK_MATRIX", "Approved Risk Matrix"
        OTHER = "OTHER", "Other Technical Document"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    study_type = models.CharField(max_length=24, choices=StudyType.choices)
    study_id = models.UUIDField(db_index=True)
    doc_category = models.CharField(max_length=24, choices=DocCategory.choices, default=DocCategory.OTHER)
    file = models.FileField(upload_to=study_supporting_upload_path)
    original_filename = models.CharField(max_length=255)
    extracted_text = models.TextField(blank=True, default="")
    extraction_status = models.CharField(max_length=32, default="PENDING")
    page_count = models.PositiveIntegerField(default=0)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
