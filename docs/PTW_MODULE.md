# Permit to Work (PTW) Module

**Route Prefix:** `/ptw/` (`apps/ptw`)  
**Sidebar Entry:** `Permit to Work (PTW)` (independent top-level module)

## Capabilities
- **KPI Dashboard:** Total, Draft, Pending Review, Approved, Active, Suspended, Expiring (24h), and Closed permits.
- **Configurable Permit Types (`PermitTypeConfig`):** Seeds 9 configurable draft categories (`HOT_WORK`, `COLD_WORK`, `CONFINED_SPACE`, `WORK_AT_HEIGHT`, `ELECTRICAL_WORK`, `EXCAVATION`, `LIFTING_OPERATIONS`, `ISOLATION_LOTO`, `OTHER`) marked `DRAFT_CONFIGURABLE`. Managers can add/customize types at `/ptw/types/`.
- **Safety Requirements:** Captures hazards, precautions, isolations, LOTO references, gas test records, equipment inspection, Toolbox Talk & competency checkboxes, emergency arrangements, and required PPE. No company-specific numerical thresholds are fabricated.
- **Workflow & Expiry:** `DRAFT -> SUBMITTED -> TECHNICAL_REVIEW -> HSE_REVIEW -> APPROVED -> ACTIVE -> SUSPENDED/EXTENDED -> COMPLETED -> CLOSED` (plus `REJECTED`, `RETURNED_FOR_MODIFICATION`, `EXPIRED`). `sync_expired_permits()` automatically marks past-due active permits `EXPIRED` and sends notifications.
- **Cross-Module Integration:** Links to `SimopsRecord` (surfacing open SIMOPS conflicts directly on the permit detail view), `RiskAssessment`, `HazidStudy`, `HazopStudy`, `ChemicalRecord`, and `CompanyProcedure`.
- **Exports:** Excel and PDF registers.

## Governance Guardrails
- Permits are never auto-approved. Only `HSE_MANAGER` may authorize, activate, suspend, extend, reject, or close permits.
