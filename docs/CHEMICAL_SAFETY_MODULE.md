# Chemical Safety Module

**Route Prefix:** `/chemical-safety/` (`apps/chemical_safety`)  
**Sidebar Entry:** `Chemical Safety` (independent top-level module — not nested under HAZOP)

## Capabilities
- **KPI Dashboard:** Total Chemicals, Active, Requiring Review, Missing/Outdated SDS, Risk Assessments, Open Actions, and Storage Review Alerts.
- **Chemical Inventory (`ChemicalRecord`):** Tracks chemical name, trade name, supplier, CAS number, physical state, storage location, department/area, quantity/unit, storage conditions, and GHS hazard fields sourced strictly from uploaded/verified SDS documents.
- **Safety Data Sheets (`SafetyDataSheet`):** Private storage (`private_media_storage`) with SHA-256 checksums, revision/issue/review dates, and authenticated download proxy (`/chemical-safety/sds/<id>/download/`). Never exposes public URLs.
- **Chemical Risk Assessments (`ChemicalRiskAssessment`):** Reads `RiskMatrixConfig.production_scoring_active` and records `PENDING_CONTROLLED_COPY_VERIFICATION` whenever official company matrix scoring is not yet activated — never invents numerical risk scores.
- **Storage Compatibility (`ChemicalCompatibilityReview`):** Never auto-declares compatibility or incompatibility. Attempting to record `COMPATIBLE_PER_SDS` or `SEGREGATE_PER_SDS` without citing an authoritative SDS/reference automatically downgrades the verdict to `INSUFFICIENT_DATA`.
- **Workflow:** `DRAFT -> SUBMITTED -> HSE_REVIEW -> APPROVED_FOR_USE -> ACTIVE -> REVIEW_REQUIRED -> SUSPENDED -> WITHDRAWN`. Manager-only approval/activation/suspension/withdrawal.
- **Exports:** Excel and PDF inventory registers.
