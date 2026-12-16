"""Verified International Standards and Statutory References catalog."""

from __future__ import annotations

import uuid

from django.db import models


class StandardsReference(models.Model):
    class Authority(models.TextChoices):
        OSHA = "OSHA", "OSHA"
        ISO = "ISO", "ISO"
        API = "API", "API"
        IEEE = "IEEE", "IEEE"
        IEC = "IEC", "IEC"
        NFPA = "NFPA", "NFPA"
        ASME = "ASME", "ASME"
        ANSI = "ANSI", "ANSI"
        ILO = "ILO", "ILO"
        EGYPTIAN_LAW = "EGYPTIAN_LAW", "Egyptian Legislation"
        CONTRACTUAL = "CONTRACTUAL", "Contractual / Client Requirement"

    class ObligationTier(models.TextChoices):
        MANDATORY_LEGAL = "MANDATORY_LEGAL", "Applicable Legal Requirement"
        CONTRACTUAL = "CONTRACTUAL", "Contractual Requirement"
        COMPANY_PROCEDURE = "COMPANY_PROCEDURE", "Company Requirement"
        INTERNATIONAL_STANDARD = "INTERNATIONAL_STANDARD", "International Standard"
        TECHNICAL_GUIDANCE = "TECHNICAL_GUIDANCE", "Technical Guidance"

    class VerificationStatus(models.TextChoices):
        VERIFIED = "VERIFIED", "Verified"
        PENDING_REVIEW = "PENDING_REVIEW", "Pending Review"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    authority = models.CharField(max_length=32, choices=Authority.choices, db_index=True)
    identifier = models.CharField(max_length=120)
    title = models.CharField(max_length=300)
    edition = models.CharField(max_length=64, blank=True, default="")
    obligation_tier = models.CharField(
        max_length=32,
        choices=ObligationTier.choices,
        default=ObligationTier.INTERNATIONAL_STANDARD,
    )
    verification_status = models.CharField(
        max_length=32,
        choices=VerificationStatus.choices,
        default=VerificationStatus.VERIFIED,
        db_index=True,
    )
    copyright_restricted = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["authority", "identifier"]
        constraints = [
            models.UniqueConstraint(
                fields=["authority", "identifier", "edition"],
                name="standards_ref_auth_id_edition_uniq",
            )
        ]

    def __str__(self) -> str:
        ed = f" ({self.edition})" if self.edition else ""
        return f"{self.authority} {self.identifier}{ed}"


class StandardClause(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    standard = models.ForeignKey(
        StandardsReference,
        on_delete=models.CASCADE,
        related_name="clauses",
    )
    clause_number = models.CharField(max_length=80)
    page_number = models.PositiveIntegerField(null=True, blank=True)
    section_heading = models.CharField(max_length=250)
    technical_scope_excerpt = models.TextField()
    category = models.CharField(max_length=64, db_index=True, default="other")
    approved = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["standard__authority", "standard__identifier", "clause_number"]
        indexes = [models.Index(fields=["category", "approved"])]

    def __str__(self) -> str:
        return f"{self.standard.identifier} §{self.clause_number}"
