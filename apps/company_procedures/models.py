"""Models for locally ingested ORASCOM Working Procedures and indexed excerpts."""

from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models


class CompanyProcedure(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    document_code = models.CharField(max_length=40, unique=True, db_index=True)
    title = models.CharField(max_length=300)
    department = models.CharField(max_length=150, blank=True, default="Corporate HSE Department")
    applicable_activities = models.TextField(blank=True, default="")
    category = models.CharField(max_length=64, db_index=True, default="other")
    language = models.CharField(max_length=64, blank=True, default="English")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["document_code"]

    def __str__(self) -> str:
        return f"{self.document_code} — {self.title}"


class ProcedureRevision(models.Model):
    class VerificationStatus(models.TextChoices):
        PENDING_CONTROLLED_COPY_VERIFICATION = (
            "PENDING_CONTROLLED_COPY_VERIFICATION",
            "Pending Controlled Copy Verification",
        )
        ACTIVE_CONTROLLED = "ACTIVE_CONTROLLED", "Active Controlled Copy"
        SUPERSEDED = "SUPERSEDED", "Superseded"
        FLAGGED_DISCREPANCY = "FLAGGED_DISCREPANCY", "Flagged Discrepancy"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    procedure = models.ForeignKey(
        CompanyProcedure,
        on_delete=models.CASCADE,
        related_name="revisions",
    )
    revision_label = models.CharField(max_length=80)
    issue_date_label = models.CharField(max_length=120, blank=True, default="")
    source_filename = models.CharField(max_length=255)
    sha256 = models.CharField(max_length=64, unique=True)
    page_count = models.PositiveIntegerField(null=True, blank=True)
    empty_page_count = models.PositiveIntegerField(default=0)
    extraction_status = models.CharField(max_length=64)
    verification_status = models.CharField(
        max_length=48,
        choices=VerificationStatus.choices,
        default=VerificationStatus.PENDING_CONTROLLED_COPY_VERIFICATION,
        db_index=True,
    )
    is_current_active = models.BooleanField(default=False, db_index=True)
    discrepancy_note = models.TextField(blank=True, default="")
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="verified_procedure_revisions",
    )
    verified_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["procedure__document_code", "-created_at"]
        indexes = [
            models.Index(fields=["is_current_active", "verification_status"]),
        ]

    def __str__(self) -> str:
        return f"{self.procedure.document_code} Rev {self.revision_label} ({self.verification_status})"


class ProcedureExcerpt(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    revision = models.ForeignKey(
        ProcedureRevision,
        on_delete=models.CASCADE,
        related_name="excerpts",
    )
    page_number = models.PositiveIntegerField(default=0, db_index=True)
    chunk_index = models.PositiveIntegerField(default=0)
    section_heading = models.CharField(max_length=250, blank=True, default="")
    clause_number = models.CharField(max_length=80, blank=True, default="")
    content = models.TextField()
    content_sha256 = models.CharField(max_length=64, db_index=True)
    embedding_bytes = models.BinaryField(null=True, blank=True)
    embedding_model = models.CharField(max_length=80, blank=True, default="")
    is_unreadable_flagged = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["revision__procedure__document_code", "page_number", "chunk_index"]
        indexes = [
            models.Index(fields=["revision", "page_number"]),
        ]

    def __str__(self) -> str:
        return f"{self.revision.procedure.document_code} p.{self.page_number} #{self.chunk_index}"
