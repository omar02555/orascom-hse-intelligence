"""Hazard normalization & severity classification helpers."""

from __future__ import annotations

from .schemas import DetectedHazardSchema

CRITICAL_KEYWORDS = (
    "fall",
    "hole",
    "edge",
    "scaffold",
    "electrocution",
    "energized",
    "live cable",
    "arc",
    "water",
    "crane",
    "suspended",
    "trench",
    "cave-in",
    "confined space",
    "fire",
    "explosion",
    "cylinder",
)


def classify_severity_band(hazard: DetectedHazardSchema) -> str:
    text = f"{hazard.hazard_name} {hazard.hazard_category} {hazard.potential_consequences}".lower()
    if any(k in text for k in ("fatality", "electrocution", "collapse", "cave-in", "suspended load", "fall")):
        return "CRITICAL"
    if any(k in text for k in CRITICAL_KEYWORDS):
        return "HIGH"
    if hazard.confidence_level == "LOW":
        return "LOW"
    return "MEDIUM"
