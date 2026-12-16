"""Deterministic HSE-P-04 Rev 03 5x5 Risk Matrix Engine.

- Preserves exact HSE-P-04 Rev 03 (May 2024, pp. 7-9) coordinates, definitions,
  formula (Likelihood x Consequence), and bands (1-6 LOW, 8-12 MEDIUM, 15-25 HIGH_INTOLERABLE).
- Refuses to compute production scores until RiskMatrixConfig.production_scoring_active=True
  and receptor_aggregation_policy != UNRESOLVED.
"""

from __future__ import annotations

from dataclasses import dataclass

from .models import RiskMatrixConfig

HSE_P_04_DEFAULT_DEFINITION = {
    "matrix_code": "OC-HIRAC-HSE-P-04-REV03",
    "source_document": {
        "document_code": "HSE-P-04",
        "document_title": "Hazard Identification, Risk Assessment and Control",
        "revision": "03",
        "document_date": "May 2024",
        "pages": [7, 8, 9],
    },
    "formula": "LIKELIHOOD_MULTIPLIED_BY_CONSEQUENCE",
    "likelihood_levels": [
        {"level": 1, "description": "Has occurred in industry"},
        {"level": 2, "description": "Incident has occurred in OC"},
        {"level": 3, "description": "Occurs once a year in OC"},
        {"level": 4, "description": "Occurs several times per year in OC"},
        {"level": 5, "description": "Occurs several times per year in a location"},
    ],
    "severity_levels": [
        {
            "level": 1,
            "label": "NEGLIGIBLE",
            "receptors": {
                "people": "Slight health effect / First aid injury",
                "assets": "Slight damage",
                "environment": "Slight effect",
                "reputation": "Slight impact",
            },
        },
        {
            "level": 2,
            "label": "MODERATE",
            "receptors": {
                "people": "Minor health effect / Medical treatment / Restricted work case",
                "assets": "Minor damage",
                "environment": "Minor effect",
                "reputation": "Limited impact",
            },
        },
        {
            "level": 3,
            "label": "SIGNIFICANT",
            "receptors": {
                "people": "Major health effect / >3days away from work / Temp. or Partial disability",
                "assets": "Localized damage",
                "environment": "Localized effect",
                "reputation": "Considerable Impact",
            },
        },
        {
            "level": 4,
            "label": "SEVERE",
            "receptors": {
                "people": "PTD* (Permanent total disability) / Single fatality",
                "assets": "Major damage",
                "environment": "Major effect",
                "reputation": "National impact",
            },
        },
        {
            "level": 5,
            "label": "CATASTROPHIC",
            "receptors": {
                "people": "Multiple fatalities / Multiple serious injuries",
                "assets": "Extensive damage",
                "environment": "Massive effect",
                "reputation": "International impact",
            },
        },
    ],
    "risk_bands": [
        {
            "band_code": "LOW",
            "label": "LOW RISK",
            "min_score": 1,
            "max_score": 6,
            "color_hex": "#00FF00",
            "guidance": "Low Risk - acceptable without required further action.",
        },
        {
            "band_code": "MEDIUM",
            "label": "MEDIUM RISK",
            "min_score": 8,
            "max_score": 12,
            "color_hex": "#FFFF00",
            "guidance": "Medium Risk - Acceptable but must be managed at ALARP; management formulate a corrective action plan.",
        },
        {
            "band_code": "HIGH_INTOLERABLE",
            "label": "HIGH / INTOLERABLE RISK",
            "min_score": 15,
            "max_score": 25,
            "color_hex": "#FF0000",
            "guidance": "High Risk - Unacceptably high; ACTION MUST BE TAKEN IMMEDIATELY TO LOWER THE RISK.",
        },
    ],
}


class MatrixNotActiveError(RuntimeError):
    """Raised when deterministic risk scoring is attempted before matrix activation."""


@dataclass(frozen=True)
class DeterministicRiskResult:
    likelihood: int
    severity: int
    score: int
    band_code: str
    band_label: str
    guidance: str
    work_permitted: bool


def get_or_create_default_matrix() -> RiskMatrixConfig:
    config, _ = RiskMatrixConfig.objects.get_or_create(
        matrix_code="OC-HIRAC-HSE-P-04-REV03",
        defaults={
            "matrix_definition": HSE_P_04_DEFAULT_DEFINITION,
            "configuration_status": RiskMatrixConfig.ConfigurationStatus.PENDING_CONTROLLED_COPY_VERIFICATION,
            "production_scoring_active": False,
            "receptor_aggregation_policy": RiskMatrixConfig.ReceptorPolicy.UNRESOLVED,
        },
    )
    return config


def calculate_hse_p04_risk(
    likelihood: int,
    severity: int,
    matrix: RiskMatrixConfig | None = None,
) -> DeterministicRiskResult:
    """Deterministically compute Likelihood x Consequence on the verified HSE-P-04 5x5 grid."""
    cfg = matrix or get_or_create_default_matrix()
    if (
        not cfg.production_scoring_active
        or cfg.configuration_status != RiskMatrixConfig.ConfigurationStatus.ACTIVE
        or cfg.receptor_aggregation_policy == RiskMatrixConfig.ReceptorPolicy.UNRESOLVED
    ):
        raise MatrixNotActiveError(
            "Production risk scoring is disabled until HSE-P-04 Rev 03 controlled copy verification "
            "and receptor aggregation policy are activated by the HSE Manager."
        )

    if not isinstance(likelihood, int) or not isinstance(severity, int):
        raise ValueError("Likelihood and Severity must be integers between 1 and 5.")
    if not (1 <= likelihood <= 5) or not (1 <= severity <= 5):
        raise ValueError("HSE-P-04 5x5 matrix accepts Likelihood and Severity values from 1 to 5 only.")

    score = likelihood * severity
    if score <= 6:
        return DeterministicRiskResult(
            likelihood=likelihood,
            severity=severity,
            score=score,
            band_code="LOW",
            band_label="LOW RISK",
            guidance="Low Risk - acceptable without required further action.",
            work_permitted=True,
        )
    if score <= 12:
        return DeterministicRiskResult(
            likelihood=likelihood,
            severity=severity,
            score=score,
            band_code="MEDIUM",
            band_label="MEDIUM RISK",
            guidance="Medium Risk - Acceptable but must be managed at ALARP; formulate a corrective action plan.",
            work_permitted=True,
        )
    return DeterministicRiskResult(
        likelihood=likelihood,
        severity=severity,
        score=score,
        band_code="HIGH_INTOLERABLE",
        band_label="HIGH / INTOLERABLE RISK",
        guidance="High Risk - Unacceptably high; ACTION MUST BE TAKEN IMMEDIATELY TO LOWER THE RISK.",
        work_permitted=False,
    )
