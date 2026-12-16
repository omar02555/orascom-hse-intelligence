"""Database model for Ahmed Omar Hashem Station P&ID and engineering floor drawings."""

from __future__ import annotations

import uuid

from django.db import models


class StationDiagram(models.Model):
    class Wing(models.TextChoices):
        NORTH = "NORTH", "North Sector"
        SOUTH = "SOUTH", "South Sector"

    class Floor(models.TextChoices):
        GROUND = "GROUND", "Ground Floor"
        MEZZANINE = "MEZZANINE", "Mezzanine Floor"
        FIRST = "FIRST", "First Floor"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(max_length=40, unique=True)
    slug = models.SlugField(max_length=64, unique=True)
    drawing_number = models.CharField(max_length=64)
    revision = models.CharField(max_length=16, default="01")
    wing = models.CharField(max_length=16, choices=Wing.choices, db_index=True)
    floor = models.CharField(max_length=16, choices=Floor.choices, db_index=True)
    title_en = models.CharField(max_length=200)
    title_ar = models.CharField(max_length=200)
    description_en = models.TextField(blank=True, default="")
    description_ar = models.TextField(blank=True, default="")
    pdf_filename = models.CharField(max_length=160)
    pdf_page_number = models.PositiveSmallIntegerField(default=1)
    image_filename = models.CharField(max_length=160)
    location_tag = models.CharField(max_length=200)
    keywords = models.JSONField(default=list)
    equipment_tags = models.JSONField(default=list)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["wing", "pdf_page_number", "code"]

    def __str__(self) -> str:
        return f"{self.code} — {self.title_en}"
