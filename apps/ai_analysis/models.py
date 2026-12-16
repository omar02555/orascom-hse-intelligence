"""Relational AI analysis, hazard, corrective solution, and verified citation models."""

from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models

from apps.observations.models import Activity
from config.storage import private_media_storage


def ai_annotated_image_upload_path(instance, filename: str) -> str:
    return f"ai_annotated/{instance.activity_id}/{uuid.uuid4()}.jpg"


class AIAnalysis(models.Model):
    class ExecutionMode(models.TextChoices):
        GEMINI_4_HYDROGEN_LIVE = "GEMINI_4_HYDROGEN_LIVE", "Gemini 4 Hydrogen (Live)"
        LOCAL_OFFLINE_ENGINE = "LOCAL_OFFLINE_ENGINE", "Local Offline Safety Engine"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    activity = models.ForeignKey(
        Activity,
        on_delete=models.CASCADE,
        related_name="ai_analyses",
    )
    model_id = models.CharField(max_length=64, default="gemini-4-hydrogen")
    execution_mode = models.CharField(
        max_length=32,
        choices=ExecutionMode.choices,
        default=ExecutionMode.LOCAL_OFFLINE_ENGINE,
    )
    thinking_level = models.CharField(max_length=16, default="high")
    interaction_id = models.CharField(max_length=120, blank=True, default="")
    summary = models.TextField()
    image_quality_adequate = models.BooleanField(default=True)
    persons_ppe = models.JSONField(default=list)
    overall_confidence = models.CharField(max_length=32, default="MEDIUM")
    limitations = models.JSONField(default=list)
    fewer_than_five_justification = models.TextField(blank=True, default="")
    raw_payload = models.JSONField(default=dict)
    ai_annotated_image = models.FileField(
        storage=private_media_storage,
        upload_to=ai_annotated_image_upload_path,
        blank=True,
        null=True,
    )
    is_immutable = models.BooleanField(default=True)
    analyzed_at = models.DateTimeField(auto_now_add=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise PermissionError("AIAnalysis records are immutable.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionError("AIAnalysis records cannot be deleted.")


class DetectedHazard(models.Model):
    class SeverityBand(models.TextChoices):
        CRITICAL = "CRITICAL", "Critical"
        HIGH = "HIGH", "High"
        MEDIUM = "MEDIUM", "Medium"
        LOW = "LOW", "Low"

    class ObservationKind(models.TextChoices):
        UNSAFE_CONDITION = "UNSAFE_CONDITION", "Unsafe Condition"
        UNSAFE_ACT = "UNSAFE_ACT", "Unsafe Act"
        PPE_DEFICIENCY = "PPE_DEFICIENCY", "PPE Deficiency"
        UNCERTAIN = "UNCERTAIN", "Uncertain"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    analysis = models.ForeignKey(
        AIAnalysis,
        on_delete=models.CASCADE,
        related_name="hazards",
    )
    hazard_name = models.CharField(max_length=200)
    hazard_category = models.CharField(max_length=100, db_index=True)
    observation_kind = models.CharField(
        max_length=32,
        choices=ObservationKind.choices,
        default=ObservationKind.UNSAFE_CONDITION,
    )
    severity_band = models.CharField(
        max_length=16,
        choices=SeverityBand.choices,
        default=SeverityBand.MEDIUM,
        db_index=True,
    )
    directly_observed_evidence = models.TextField()
    reasonable_safety_inference = models.TextField()
    unverifiable_from_photograph = models.JSONField(default=list)
    image_region = models.CharField(max_length=300)
    box_2d = models.JSONField(default=list, blank=True)
    why_dangerous = models.TextField()
    potential_consequences = models.TextField()
    missing_controls = models.JSONField(default=list)
    immediate_actions = models.JSONField(default=list)
    recommended_corrective_actions = models.JSONField(default=list)
    verification_requirements = models.JSONField(default=list)
    confidence_level = models.CharField(max_length=32, default="MEDIUM")
    uncertainties = models.JSONField(default=list)

    class Meta:
        ordering = ["hazard_name"]


class CorrectiveSolution(models.Model):
    class SolutionGroup(models.TextChoices):
        STANDARDS_ALIGNED = "STANDARDS_ALIGNED", "A. Standards-Aligned Controls"
        PRACTICAL_SITE = "PRACTICAL_SITE", "B. Practical Site Implementation Options"
        ENGINEERING = "ENGINEERING", "C. Engineering Controls"
        ADMINISTRATIVE = "ADMINISTRATIVE", "D. Administrative Controls"
        TEMPORARY_RISK_REDUCTION = "TEMPORARY_RISK_REDUCTION", "E. Temporary Risk-Reduction Measures"
        LONG_TERM_PREVENTIVE = "LONG_TERM_PREVENTIVE", "F. Long-Term Preventive Solutions"

    class Permanence(models.TextChoices):
        TEMPORARY = "TEMPORARY", "Temporary"
        PERMANENT = "PERMANENT", "Permanent"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    analysis = models.ForeignKey(
        AIAnalysis,
        on_delete=models.CASCADE,
        related_name="solutions",
    )
    hazard = models.ForeignKey(
        DetectedHazard,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="solutions",
    )
    option_order = models.PositiveSmallIntegerField(default=1)
    solution_title = models.CharField(max_length=200)
    solution_group = models.CharField(
        max_length=32,
        choices=SolutionGroup.choices,
        default=SolutionGroup.PRACTICAL_SITE,
    )
    control_category = models.CharField(max_length=32, default="ENGINEERING")
    hierarchy_rank = models.PositiveSmallIntegerField(default=3)
    exact_action_steps = models.JSONField(default=list)
    required_materials = models.JSONField(default=list)
    implementation_method = models.TextField()
    expected_safety_benefit = models.TextField()
    limitations = models.JSONField(default=list)
    relative_cost_level = models.CharField(max_length=32, default="VARIES_BY_SITE")
    implementation_difficulty = models.CharField(max_length=32, default="MEDIUM")
    permanence = models.CharField(
        max_length=16,
        choices=Permanence.choices,
        default=Permanence.PERMANENT,
    )
    additional_verification_needed = models.JSONField(default=list)

    class Meta:
        ordering = ["option_order", "hierarchy_rank"]


class AIAnalysisReference(models.Model):
    class VerificationStatus(models.TextChoices):
        VERIFIED = "VERIFIED", "Verified"
        UNVERIFIED_FLAGGED = "UNVERIFIED_FLAGGED", "Unverified / Flagged"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    analysis = models.ForeignKey(
        AIAnalysis,
        on_delete=models.CASCADE,
        related_name="references",
    )
    solution = models.ForeignKey(
        CorrectiveSolution,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="references",
    )
    obligation_tier = models.CharField(max_length=32, default="COMPANY_PROCEDURE")
    standard_clause = models.ForeignKey(
        "standards.StandardClause",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="ai_references",
    )
    procedure_excerpt = models.ForeignKey(
        "company_procedures.ProcedureExcerpt",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="ai_references",
    )
    verbatim_excerpt = models.TextField()
    applicability_explanation = models.TextField()
    verification_status = models.CharField(
        max_length=24,
        choices=VerificationStatus.choices,
        default=VerificationStatus.VERIFIED,
    )
    ai_confidence = models.CharField(max_length=32, default="HIGH")

    class Meta:
        ordering = ["obligation_tier", "id"]


def annotated_image_upload_path(instance, filename: str) -> str:
    return f"annotated/{instance.activity_id}/{uuid.uuid4()}.jpg"


class YOLODetectionRun(models.Model):
    class RunStatus(models.TextChoices):
        COMPLETED = "COMPLETED", "Completed"
        FAILED = "FAILED", "Failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    activity = models.ForeignKey(
        Activity,
        on_delete=models.CASCADE,
        related_name="yolo_runs",
    )
    source_media = models.ForeignKey(
        "observations.ActivityMedia",
        on_delete=models.PROTECT,
        related_name="yolo_runs",
    )
    annotated_image = models.FileField(
        storage=private_media_storage,
        upload_to=annotated_image_upload_path,
        blank=True,
        null=True,
    )
    model_name = models.CharField(max_length=64, default="YOLO11n")
    model_version = models.CharField(max_length=64, default="")
    weights_identifier = models.CharField(max_length=128, default="yolo11n.pt")
    confidence_threshold = models.FloatField(default=0.25)
    iou_threshold = models.FloatField(default=0.45)
    image_width = models.PositiveIntegerField(default=0)
    image_height = models.PositiveIntegerField(default=0)
    inference_ms = models.FloatField(default=0.0)
    supported_categories = models.JSONField(default=list)
    unsupported_categories = models.JSONField(default=list)
    status = models.CharField(
        max_length=24,
        choices=RunStatus.choices,
        default=RunStatus.COMPLETED,
    )
    error_message = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class YOLODetectedObject(models.Model):
    class Classification(models.TextChoices):
        CONFIRMED_HAZARD = "CONFIRMED_HAZARD", "Confirmed Hazardous Condition"
        POTENTIAL_HAZARD = "POTENTIAL_HAZARD", "Potential Hazard Requiring Verification"
        PPE_ISSUE = "PPE_ISSUE", "Missing or Incorrectly Used PPE"
        DETECTED_OBJECT = "DETECTED_OBJECT", "Detected Object Without Confirmed Hazard"

    class Agreement(models.TextChoices):
        AGREES = "AGREES", "Agrees with YOLO"
        DISAGREES_FALSE_POSITIVE = "DISAGREES_FALSE_POSITIVE", "Disagrees — Possible False Positive"
        UNCERTAIN = "UNCERTAIN", "Uncertain — Needs Verification"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    yolo_run = models.ForeignKey(
        YOLODetectionRun,
        on_delete=models.CASCADE,
        related_name="detections",
    )
    analysis = models.ForeignKey(
        AIAnalysis,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="object_assessments",
    )
    detection_key = models.CharField(max_length=16, db_index=True)
    source_model_slot = models.CharField(max_length=24, default="primary")
    class_id = models.IntegerField(default=0)
    raw_label = models.CharField(max_length=100)
    object_category = models.CharField(max_length=100, db_index=True)
    confidence = models.FloatField(default=0.0)
    x1 = models.FloatField(default=0.0)
    y1 = models.FloatField(default=0.0)
    x2 = models.FloatField(default=0.0)
    y2 = models.FloatField(default=0.0)
    norm_x1 = models.FloatField(default=0.0)
    norm_y1 = models.FloatField(default=0.0)
    norm_x2 = models.FloatField(default=0.0)
    norm_y2 = models.FloatField(default=0.0)

    # AI Hazard Assessment (kept strictly separate from raw YOLO detections)
    ai_classification = models.CharField(
        max_length=32,
        choices=Classification.choices,
        default=Classification.DETECTED_OBJECT,
    )
    ai_yolo_agreement = models.CharField(
        max_length=32,
        choices=Agreement.choices,
        default=Agreement.AGREES,
    )
    ai_disagreement_reason = models.TextField(blank=True, default="")
    ai_short_explanation = models.TextField(blank=True, default="")
    ai_short_explanation_ar = models.TextField(blank=True, default="")
    ai_corrective_action = models.TextField(blank=True, default="")
    ai_corrective_action_ar = models.TextField(blank=True, default="")
    ai_severity = models.CharField(max_length=16, default="LOW")

    class Meta:
        ordering = ["detection_key"]


class DetectionHumanVerification(models.Model):
    class Decision(models.TextChoices):
        CONFIRMED_HAZARD = "CONFIRMED_HAZARD", "Confirm Hazard"
        POTENTIAL_HAZARD = "POTENTIAL_HAZARD", "Potential Hazard (Needs Follow-Up)"
        PPE_ISSUE = "PPE_ISSUE", "Confirm Missing / Improper PPE"
        VERIFIED_SAFE = "VERIFIED_SAFE", "Verify Acceptable Safety Condition"
        UNCERTAIN = "UNCERTAIN", "Mark as Uncertain"
        REJECTED = "REJECTED", "Reject Incorrect Detection"

    class ManualObservationType(models.TextChoices):
        UNSAFE_CONDITION = "UNSAFE_CONDITION", "Unsafe Condition"
        UNSAFE_ACT = "UNSAFE_ACT", "Unsafe Act"
        PPE_ISSUE = "PPE_ISSUE", "PPE Issue"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    activity = models.ForeignKey(
        Activity,
        on_delete=models.CASCADE,
        related_name="detection_verifications",
    )
    detected_object = models.ForeignKey(
        YOLODetectedObject,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="verifications",
    )
    hazard = models.ForeignKey(
        DetectedHazard,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="verifications",
    )
    is_manual_observation = models.BooleanField(default=False)
    decision = models.CharField(max_length=32, choices=Decision.choices)
    manual_title = models.CharField(max_length=200, blank=True, default="")
    manual_observation_type = models.CharField(
        max_length=32,
        choices=ManualObservationType.choices,
        default=ManualObservationType.UNSAFE_CONDITION,
    )
    corrected_description = models.TextField(blank=True, default="")
    corrected_action = models.TextField(blank=True, default="")
    reviewer_notes = models.TextField(blank=True, default="")
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="detection_reviews",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
