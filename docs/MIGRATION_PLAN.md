# ORASCOM HSE INTELLIGENCE — Migration Plan

This document governs two migrations into the greenfield Python/Django platform (`orascom-hse-platform`):
1. **Selective migration of the 3 preserved legacy modules** from the React/Supabase prototype (`orascom-hse-intelligence`).
2. **Integration of validated Python modules and industrial UI patterns** from `HSE_DEMO-main`.

---

## 1. Legacy Prototype (`orascom-hse-intelligence`) Selective Migration

### 1.1 Preserved & Reimplemented in Python/Django (Phase E)
| Legacy Module | Source Reference | Target Django App | Migration Rules |
|---|---|---|---|
| **Risk Assessment** | `src/pages/RiskManagementPage.tsx`, `Index.tsx`, `supabase/seed/draft_risk_matrix_hse_p_04.json`, `assess-risk` | `apps/risk_assessment` | Preserve `HSE-P-04` Rev 03 5×5 `Likelihood × Consequence` matrix (`1–6 LOW`, `8–12 MEDIUM`, `15–25 HIGH/INTOLERABLE`) in `PENDING_CONTROLLED_COPY_VERIFICATION` state. Scoring computed deterministically in Python only after Manager verification and resolution of the multi-receptor severity policy. Gemini assists with hazard/control identification only. |
| **HAZID** | `src/pages/HazidStudy.tsx`, `HazidForm.tsx`, `HazidResults.tsx`, `exportHazidToExcel.ts`, `hazid-study` | `apps/hazid` | Preserve study context fields (`title`, `executive_summary`, `purpose`, `scope`, `process_design_parameters`, `material_hazard_data`, `key_instrument_list`, `organizational_context`) and sequential hazard fields (`H-001+`, `guideword`, `top_event`, `mah`, `initial/current/residual` risk slots). Reimplement Excel (`openpyxl`) and PDF (`reportlab`) exports in Python. |
| **HAZOP** | `src/pages/HazopStudy.tsx`, `HazopForm.tsx`, `HazopResults.tsx`, `exportHazopToExcel.ts`, `hazop-study` | `apps/hazop` | Preserve IEC 61882 study fields (`facility_type`, `lifecycle_phase`, `scope_in/out`, `operating_parameters`, `pnid_*`), `ProcessNode` (`node_id`, `boundary_from/to`, `operating_mode`), and `HazopDeviation` (`D-001+`, `parameter`, `guideword`, `design_intent`, `causes`, `consequences_unmitigated`, `existing_safeguards`, `recommendations`, `initial/current/residual` risk slots). Reimplement merged-header Excel and PDF exports in Python. |

### 1.2 Permanently Dropped Legacy Components
- React/Vite/TypeScript frontend, Supabase Auth/Edge Functions/Deno runtime.
- Multi-project, site, zone, contractor, PTW, equipment, and standalone document-control modules.
- Public signup, invitation tokens, automated credential emails, and `employee_id` fields.
- Any hardcoded 6×6 matrix assumptions (`1–6 × A–F`) that conflicted with `HSE-P-04`.

---

## 2. `HSE_DEMO-main` Python Core Merge (Milestone 1 / Phase A–B)

| `HSE_DEMO-main` Component | Target Location in `orascom-hse-platform` | Enhancements Applied During Merge |
|---|---|---|
| `src/hse_ai/images.py` | `apps/observations/image_normalizer.py` | Preserved Pillow/HEIF decoding, decompression-bomb protection, EXIF transpose, `2000×2000` resize, and full EXIF/GPS/XMP metadata stripping; added SHA-256 digest and graceful fallback when `pillow_heif` is optional. |
| `src/hse_ai/gemini.py` & `vision.py` | `apps/ai_analysis/client.py`, `schemas.py` | Preserved `provider_schema` wire simplification + `failure_message` safe diagnostics; upgraded from `gemini-3.1-flash-lite` to mandatory **`gemini-4-hydrogen`** (`thinking_level="high"`, `store=False`, `max_output_tokens=32768`) + Part 8.2 / Part 10 structured schemas. |
| `src/hse_ai/retrieval.py` & `rag.py` | `apps/company_procedures/retrieval.py` & `apps/ai_analysis/validators.py` | Preserved Unicode BM25, `multilingual-e5-small` RRF design, approval gating, and exact-quote verification; integrated with Django ORM + role-separated serialization. |
| `src/hse_ai/app.py` (security) | `apps/audit/middleware.py`, `apps/accounts/` | Migrated 8-attempt/15-min lockout, dummy-hash timing guard, strict CSP, `nosniff`, `no-store`; replaced SQLite/Employee-ID auth with Django `CustomUser` (Email + `HSE_MANAGER`/`HSE_ENGINEER` + mandatory first-login password change). |
| `src/hse_ai/static/style.css` | `static/css/orascom-hse.css` & `templates/` | Adapted forest-slate (`#152e2a` / `#204d42`) & warm stone (`#f5f6f2`) industrial design system to server-rendered Django Templates + HTMX + Chart.js. |
