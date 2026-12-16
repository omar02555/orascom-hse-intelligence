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


CORPORATE_6X6_MATRIX_DEFINITION = {
    "matrix_code": "CORPORATE-6X6-REF-TEMPLATE",
    "grid_size": "6x6",
    "is_reference_template": True,
    "source_document": {
        "document_code": "REF-6X6-MATRIX",
        "document_title": "Corporate 6x6 Semi-Quantitative Risk Matrix (Reference Template)",
        "revision": "Reference",
        "pages": [26],
    },
    "formula": "LIKELIHOOD_MULTIPLIED_BY_SEVERITY_SCORE",
    "likelihood_levels": [
        {"level": 1, "label": "Rare", "description": "Rare / Highly unlikely to occur"},
        {"level": 2, "label": "Unlikely", "description": "Unlikely but possible over facility life"},
        {"level": 3, "label": "Possible", "description": "Possible once during facility life"},
        {"level": 4, "label": "Likely", "description": "Likely to occur several times"},
        {"level": 5, "label": "Very Likely", "description": "Occurs frequently in similar operations"},
        {"level": 6, "label": "Almost Certain", "description": "Expected to occur repeatedly"},
    ],
    "severity_levels": [
        {"level": 1, "code": "F", "label": "Notable", "score": 1, "description": "Negligible / minor operational impact"},
        {"level": 2, "code": "E", "label": "Minor", "score": 2, "description": "First aid / minor localized damage"},
        {"level": 3, "code": "D", "label": "Serious", "score": 3, "description": "Medical treatment / moderate damage"},
        {"level": 4, "code": "C", "label": "Major", "score": 4, "description": "Lost time injury / major asset damage"},
        {"level": 5, "code": "B", "label": "Catastrophic", "score": 5, "description": "Single fatality / permanent disability"},
        {"level": 6, "code": "A", "label": "Disastrous", "score": 6, "description": "Multiple fatalities / catastrophic loss"},
    ],
    "risk_bands": [
        {"band_code": "LOW", "label": "Low / Broadly Acceptable", "min_score": 1, "max_score": 5, "color_hex": "#16a34a"},
        {"band_code": "LEVEL_3_MEDIUM", "label": "Level 3 - Medium / Tolerable if ALARP", "min_score": 6, "max_score": 10, "color_hex": "#eab308"},
        {"band_code": "LEVEL_2_MEDIUM_HIGH", "label": "Level 2 - Medium/High / Tolerable if ALARP", "min_score": 11, "max_score": 16, "color_hex": "#f97316"},
        {"band_code": "LEVEL_1_HIGH", "label": "Level 1 - High / Intolerable", "min_score": 17, "max_score": 36, "color_hex": "#dc2626"},
    ],
}


def get_or_create_corporate_6x6_matrix() -> RiskMatrixConfig:
    config, _ = RiskMatrixConfig.objects.get_or_create(
        matrix_code="CORPORATE-6X6-REF-TEMPLATE",
        defaults={
            "matrix_definition": CORPORATE_6X6_MATRIX_DEFINITION,
            "configuration_status": RiskMatrixConfig.ConfigurationStatus.PENDING_CONTROLLED_COPY_VERIFICATION,
            "production_scoring_active": False,
            "receptor_aggregation_policy": RiskMatrixConfig.ReceptorPolicy.UNRESOLVED,
        },
    )
    return config


@dataclass(frozen=True)
class StudyRiskEvaluation:
    likelihood: int
    severity: int
    score: int
    band_code: str
    band_label: str
    likelihood_label: str
    severity_label: str
    is_provisional: bool
    scoring_status: str


def evaluate_study_risk(
    likelihood: int,
    severity: int,
    matrix: RiskMatrixConfig | None = None,
) -> StudyRiskEvaluation:
    """Evaluate LxS deterministically using active matrix or clearly marked provisional reference template."""
    cfg = matrix or get_or_create_default_matrix()
    defn = cfg.matrix_definition or HSE_P_04_DEFAULT_DEFINITION
    is_6x6 = defn.get("grid_size") == "6x6" or len(defn.get("likelihood_levels", [])) == 6
    max_dim = 6 if is_6x6 else 5
    l_val = max(1, min(max_dim, int(likelihood)))
    s_val = max(1, min(max_dim, int(severity)))
    score = l_val * s_val

    lik_map = {item["level"]: item.get("label") or item.get("description", str(item["level"])) for item in defn.get("likelihood_levels", [])}
    sev_map = {item["level"]: item.get("label", str(item["level"])) for item in defn.get("severity_levels", [])}

    is_active = bool(
        cfg.production_scoring_active
        and cfg.configuration_status == RiskMatrixConfig.ConfigurationStatus.ACTIVE
        and cfg.receptor_aggregation_policy != RiskMatrixConfig.ReceptorPolicy.UNRESOLVED
    )

    bands = sorted(defn.get("risk_bands", []), key=lambda b: b.get("min_score", 0))
    band_code = "MEDIUM"
    band_label = "MEDIUM RISK"
    for b in bands:
        if b.get("min_score", 0) <= score <= b.get("max_score", 999):
            band_code = b["band_code"]
            band_label = b["label"]
            break
    else:
        if bands:
            band_code = bands[-1]["band_code"]
            band_label = bands[-1]["label"]

    status_label = cfg.configuration_status if is_active else "PROVISIONAL_PENDING_APPROVED_MATRIX"
    if not is_active:
        band_label = f"{band_label} (Provisional)"

    return StudyRiskEvaluation(
        likelihood=l_val,
        severity=s_val,
        score=score,
        band_code=band_code,
        band_label=band_label,
        likelihood_label=lik_map.get(l_val, str(l_val)),
        severity_label=sev_map.get(s_val, str(s_val)),
        is_provisional=not is_active,
        scoring_status=status_label,
    )
