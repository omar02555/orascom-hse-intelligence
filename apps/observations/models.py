"""Core Activity, immutable ActivityMedia, Corrective Action, Before/After, and ManagerReview models."""

from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models

from config.storage import private_media_storage


def activity_media_upload_path(instance, filename: str) -> str:
    return f"activities/{instance.activity_id}/{instance.media_role.lower()}_{uuid.uuid4()}.jpg"


class ActivityQuerySet(models.QuerySet):
    def for_user(self, user):
        if not user or not getattr(user, "is_authenticated", False):
            return self.none()
        if getattr(user, "is_hse_leadership", False):
            return self
        from django.db.models import Q

        if getattr(user, "is_site_engineer", False):
            return self.filter(
                Q(shares__participants__user=user)
                | Q(workflow_actions__participants__user=user)
            ).distinct()
        return self.filter(
            Q(engineer=user)
            | Q(shares__participants__user=user)
            | Q(workflow_actions__participants__user=user)
        ).distinct()


class Activity(models.Model):
    class ActivityType(models.TextChoices):
        PHOTO_ANALYSIS = "PHOTO_ANALYSIS", "Photo Safety Analysis"
        NEAR_MISS = "NEAR_MISS", "Near Miss Report"
        BEFORE_AFTER = "BEFORE_AFTER", "Before / After Analysis"

    class AnalysisType(models.TextChoices):
        CONSTRUCTION_SITE_PHOTO = "CONSTRUCTION_SITE_PHOTO", "Construction Site Photograph"
        UNSAFE_CONDITION = "UNSAFE_CONDITION", "Unsafe Condition"
        UNSAFE_ACT = "UNSAFE_ACT", "Unsafe Act"
        POTENTIAL_HAZARD = "POTENTIAL_HAZARD", "Potential Hazard"
        NEAR_MISS_EVIDENCE = "NEAR_MISS_EVIDENCE", "Near Miss Evidence"
        BEFORE_AFTER_PHOTO = "BEFORE_AFTER_PHOTO", "Before / After Photographs"
        SAFETY_ASSESSMENT_REQUEST = "SAFETY_ASSESSMENT_REQUEST", "Request for Safety Assessment"

    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        UPLOADED = "UPLOADED", "Uploaded"
        PROCESSING = "PROCESSING", "Processing"
        ANALYSIS_COMPLETED = "ANALYSIS_COMPLETED", "Analysis Completed"
        NEEDS_CLARIFICATION = "NEEDS_CLARIFICATION", "Needs Clarification"
        MANAGER_REVIEW_REQUIRED = "MANAGER_REVIEW_REQUIRED", "Manager Review Required"
        ACTION_RECORDED = "ACTION_RECORDED", "Action Recorded"
        VERIFIED = "VERIFIED", "Verified"
        CLOSED = "CLOSED", "Closed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    engineer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="activities",
    )
    activity_type = models.CharField(
        max_length=24,
        choices=ActivityType.choices,
        default=ActivityType.PHOTO_ANALYSIS,
        db_index=True,
    )
    analysis_type = models.CharField(
        max_length=40,
        choices=AnalysisType.choices,
        default=AnalysisType.CONSTRUCTION_SITE_PHOTO,
    )
    status = models.CharField(
        max_length=32,
        choices=Status.choices,
        default=Status.UPLOADED,
        db_index=True,
    )
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True, default="")
    # Strictly optional free-text per activity; never an account/project assignment.
    work_location_text = models.CharField(max_length=200, blank=True, default="")
    is_near_miss = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ActivityQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["engineer", "-created_at"]),
            models.Index(fields=["activity_type", "status"]),
        ]

    @property
    def latest_analysis(self):
        return self.ai_analyses.order_by("-created_at").first()

    @property
    def latest_yolo_run(self):
        return self.yolo_runs.order_by("-created_at").first()

    def __str__(self) -> str:
        return f"{self.title} ({self.activity_type} / {self.status})"


class ActivityMedia(models.Model):
    class MediaRole(models.TextChoices):
        PRIMARY = "PRIMARY", "Primary Evidence"
        BEFORE = "BEFORE", "Before Condition"
        AFTER = "AFTER", "After Condition"
        NEAR_MISS_EVIDENCE = "NEAR_MISS_EVIDENCE", "Near Miss Evidence"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    activity = models.ForeignKey(
        Activity,
        on_delete=models.CASCADE,
        related_name="media_items",
    )
    media_role = models.CharField(
        max_length=24,
        choices=MediaRole.choices,
        default=MediaRole.PRIMARY,
    )
    file = models.FileField(storage=private_media_storage, upload_to=activity_media_upload_path)
    sha256 = models.CharField(max_length=64, db_index=True)
    width = models.PositiveIntegerField(default=0)
    height = models.PositiveIntegerField(default=0)
    original_format = models.CharField(max_length=20, blank=True, default="JPEG")
    is_immutable = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise PermissionError("Original ActivityMedia evidence is immutable.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionError("Original ActivityMedia evidence cannot be deleted.")


class SelectedCorrectiveAction(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    activity = models.ForeignKey(
        Activity,
        on_delete=models.CASCADE,
        related_name="selected_actions",
    )
    solution = models.ForeignKey(
        "ai_analysis.CorrectiveSolution",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="selections",
    )
    selected_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="recorded_corrective_actions",
    )
    action_taken = models.TextField()
    implementation_notes = models.TextField(blank=True, default="")
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-recorded_at"]


class BeforeAfterComparison(models.Model):
    class AIAssessment(models.TextChoices):
        VISUALLY_ADDRESSED = "VISUALLY_ADDRESSED", "Visually Addressed"
        PARTIALLY_ADDRESSED = "PARTIALLY_ADDRESSED", "Partially Addressed"
        NOT_VISUALLY_ADDRESSED = "NOT_VISUALLY_ADDRESSED", "Not Visually Addressed"
        INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE", "Insufficient Evidence"
        FURTHER_PHYSICAL_VERIFICATION_REQUIRED = (
            "FURTHER_PHYSICAL_VERIFICATION_REQUIRED",
            "Further Physical Verification Required",
        )

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    activity = models.OneToOneField(
        Activity,
        on_delete=models.CASCADE,
        related_name="before_after_comparison",
    )
    before_media = models.ForeignKey(
        ActivityMedia,
        on_delete=models.PROTECT,
        related_name="as_before_comparisons",
    )
    after_media = models.ForeignKey(
        ActivityMedia,
        on_delete=models.PROTECT,
        related_name="as_after_comparisons",
    )
    reported_action_taken = models.TextField()
    original_hazard = models.TextField()
    visible_before_condition = models.TextField()
    visible_after_condition = models.TextField()
    differences_between_images = models.JSONField(default=list)
    remaining_visible_hazards = models.JSONField(default=list)
    new_potential_hazards = models.JSONField(default=list)
    missing_evidence = models.JSONField(default=list)
    recommended_further_action = models.JSONField(default=list)
    ai_assessment = models.CharField(
        max_length=48,
        choices=AIAssessment.choices,
        default=AIAssessment.FURTHER_PHYSICAL_VERIFICATION_REQUIRED,
    )
    confidence_level = models.CharField(max_length=32, default="MEDIUM")
    limitations = models.JSONField(default=list)
    model_id = models.CharField(max_length=64, default="gemini-4-hydrogen")
    execution_mode = models.CharField(max_length=32, default="LOCAL_OFFLINE_ENGINE")
    analyzed_at = models.DateTimeField(auto_now_add=True)


class ManagerReview(models.Model):
    class Decision(models.TextChoices):
        VERIFIED_CLOSED = "VERIFIED_CLOSED", "Verified & Closed"
        VERIFIED_OPEN = "VERIFIED_OPEN", "Verified (Keep Monitoring)"
        NEEDS_CLARIFICATION = "NEEDS_CLARIFICATION", "Needs Clarification / Further Action"
        REJECTED_REOPENED = "REJECTED_REOPENED", "Rejected — Reopen Action"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    activity = models.ForeignKey(
        Activity,
        on_delete=models.CASCADE,
        related_name="manager_reviews",
    )
    reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="conducted_reviews",
    )
    decision = models.CharField(max_length=32, choices=Decision.choices)
    comments = models.TextField()
    physical_verification_confirmed = models.BooleanField(default=False)
    reviewed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-reviewed_at"]
