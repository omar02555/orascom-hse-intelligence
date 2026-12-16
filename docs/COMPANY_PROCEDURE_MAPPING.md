# ORASCOM Company Procedure Mapping

This document maps all **83 local ORASCOM source files** (`81` distinct procedures `HSE-P-01`..`HSE-P-82` plus `2` missing master-list procedures) to the **focused ORASCOM HSE Intelligence Platform** scope.

> **Scope Boundary:** Modules intentionally excluded from this platform (Contractor Portal, Permit to Work, Plant/Equipment Fleet, Standalone Document Control) are mapped to **`REFERENCE_ONLY (RAG Evidence)`** so their safety requirements remain retrievable during photo/hazard analysis without recreating excluded UI modules.

---

## 1. Direct Core Platform Mappings

| Procedure Code | Title | Verified Rev (Pending Controlled Copy Check) | Primary Platform Module(s) | RAG Hazard Category |
|---|---|---|---|---|
| `HSE-P-01` | HSE Management System | 03 (May 2024) | Standards & Procedures / Governance | `governance` |
| `HSE-P-04` | Hazard Identification, Risk Assessment and Control | 03 (May 2024) | **Risk Assessment** (`5×5` Matrix pp. 7–9), HAZID, HAZOP | `risk_assessment` |
| `HSE-P-06` | HSE Monitoring & Measurement | 03 (May 2024) | Shared AI Safety Analysis & Observations | `monitoring` |
| `HSE-P-10` | Fall Protection & Working at Heights | 04 (Nov 2025) | **AI Vision Analysis** + RAG (`HSE-P-10` vs `HSE-P-75` flagged) | `work_at_height` |
| `HSE-P-11` | Scaffolding | 03 (May 2024) | **AI Vision Analysis** + RAG | `work_at_height` |
| `HSE-P-13` | Lifting Operations | 03 (May 2024) | **AI Vision Analysis** + RAG | `lifting` |
| `HSE-P-22` | Excavation Safety | 03 (May 2024) | **AI Vision Analysis** + RAG | `excavation` |
| `HSE-P-25` | Portable Ladder Safety | 03 (May 2024) | **AI Vision Analysis** + RAG | `work_at_height` |
| `HSE-P-27` | Welding and Cutting Safety | 03 (May 2024) | **AI Vision Analysis** + RAG | `fire_hot_work` |
| `HSE-P-28` | Electrical Safety | 03 (May 2024) | **AI Vision Analysis** + RAG | `electrical` |
| `HSE-P-34` | Housekeeping & Material Storage | 03 (May 2024) | **AI Vision Analysis** + RAG | `housekeeping` |
| `HSE-P-35` | Fire Prevention & Protection | 03 (May 2024) | **AI Vision Analysis** + RAG | `fire_hot_work` |
| `HSE-P-37` | Personal Protective Equipment | 03 (May 2024) | **AI Vision Analysis** + RAG | `ppe` |
| `HSE-P-38` | Hand and Power Tools | 03 (May 2024) | **AI Vision Analysis** + RAG | `tools_equipment` |
| `HSE-P-40` | STARRT / JHA | 03 (May 2024) | Risk Assessment & Pre-Task Control Guidance | `risk_assessment` |
| `HSE-P-41` | Traffic Management Control | 03 (May 2024) | **AI Vision Analysis** + RAG | `plant_traffic` |
| `HSE-P-52` | Accident / Incident Investigation | 04 (Nov 2025) | **Near Miss Reporting** & Escalation Reference | `near_miss` |
| `HSE-P-53` | Color Code System and Safety Signs | 03 (May 2024) | **AI Vision Analysis** (Quarterly Tape & Signage) | `signage_color_code` |
| `HSE-P-73` | Nonconformity, Corrective & Preventive Action | 03 (May 2024) | **Corrective Actions** & Manager Verification | `capa` |
| `HSE-P-74` | OC HSE Key Performance Indicators | 05 (May 2024) | **Manager KPI Dashboard** (HR `F/HSE/077`/`083` isolated) | `performance_kpis` |
| `HSE-P-75` | Protection of Holes and Voids | 03 (May 2024) | **AI Vision Analysis** & Before/After Analysis | `work_at_height` |
| `HSE-P-80` | Control of Documented Information | 03 (May 2024) | **Company Procedures Vault** (Revision & Verification Gate) | `document_control` |

---

## 2. Reference-Only Procedures (RAG Grounding Support)

All remaining present procedures (`HSE-P-02`, `03`, `03-AR`, `05`, `07`, `08`, `09`, `12`, `14`, `15`, `16`, `17`, `18`, `19`, `20`, `21`, `23`, `24`, `26`, `29`, `30`, `31`, `32`, `33`, `36`, `39`, `42`–`51`, `54`–`72`, `76`, `77`, `79`, `81`, `82`) are ingested locally as `REFERENCE_ONLY (RAG Evidence)` so that if an engineer photographs confined space work (`HSE-P-17`), LOTO (`HSE-P-18`), pressure testing (`HSE-P-24`), demolition (`HSE-P-36`), formwork stripping (`HSE-P-77`), piling (`HSE-P-46`), tunnelling (`HSE-P-48`), or hazardous chemicals (`HSE-P-49`), the Manager receives exact, verified clause citations without creating standalone excluded management modules.

---

## 3. Missing Master-List Procedures

- `HSE-P-78` (*Medical Dep. Plan*): Referenced in `HSE-P-01` §7.5 — **MISSING** from `source_documents/`.
- `HSE-P-12(A)` (*Subcontractors Penalty List*): Referenced in `HSE-P-01` §7.5 — **MISSING** from `source_documents/`.
