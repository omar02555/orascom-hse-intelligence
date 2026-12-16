# ORASCOM HSE INTELLIGENCE — AI Performance Methodology

---

## 1. Core Principles & Ethical Guardrails

1. **Decision-Support Only**: AI performance analytics is an operational decision-support tool for the HSE Manager—**never** an automated employee evaluation, disciplinary, or termination engine.
2. **Strict Isolation from HR Appraisals (`HSE-P-74`)**: Formal HR appraisal forms (`F/HSE/077` and `F/HSE/083`, whose templates/weights are absent from the source corpus) remain completely separate from AI activity analytics. Zero arbitrary point scores or weights are fabricated.
3. **No Volume-Only Scoring & No Novelty Bias**: Engineers are never ranked by raw upload count or penalized for reporting legitimate recurring hazards.
4. **No Project/Zone Opportunity Assumptions**: Because engineers have no predefined site or zone assignments, the analyzer never assumes an engineer had equal exposure to every hazard category (e.g., never concludes an engineer ignored electrical hazards simply because no cable photo was uploaded).

---

## 2. Analytical Dimensions (`performance_analyzer.py`)

| Dimension | Deterministic & AI Signals | Guardrail / Fair Interpretation |
|---|---|---|
| **Hazard Identification Quality** | Clarity of description, alignment between photo evidence and reported concern, non-trivial hazard capture. | Evaluates evidence richness, not photo count. |
| **Observation Completeness** | Presence of description, optional location context, timely action selection, and follow-up documentation. | Optional fields are noted as missing context rather than failures. |
| **Hazard Category Coverage** | Distribution across Electrical, Fall/Height, Scaffolding, Lifting, Excavation, Fire/Hot Work, Housekeeping, PPE, etc. | When narrow, reports: *"Limited hazard-category diversity in the submitted activity history. Additional contextual information is required before concluding that hazard coverage is inadequate."* |
| **Recurrence vs. Duplicate Clustering** | Distinguishes (a) different items in same category (e.g., multiple broken plugs removed), (b) same item re-submitted before closure, and (c) hazard recurring *after* verified closure (signaling systemic equipment/maintenance issue). | Never penalizes repeated legitimate hazard reporting. |
| **Corrective Action & Closure Quality** | Alignment of selected action with Hierarchy of Controls + Before/After follow-up submission + Manager-verified closure rate. | Separates self-reported action from verified closure. |

---

## 3. Explainability, Evidence Linking & Manager Override

- Every generated `PerformanceInsight` (Demonstrated Strengths, Potential Knowledge Gaps, Repeated Activity Patterns, Possible Reporting Gaps, Improvement Opportunities, Training Recommendations) must store:
  - `supporting_activity_ids`: explicit list of `Activity` UUIDs substantiating the insight.
  - `confidence_level` and `limitations`: explicit statement of sample size and missing inspection context.
- **Manager Challenge / Override**: The HSE Manager can record `override_status` (`ENDORSED | CHALLENGED | OVERRIDDEN`) and `manager_comment`, preserved immutably in `PerformanceInsight` and `AuditLog`.
