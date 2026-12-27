# ORASCOM HSE Intelligence — Upgrade Architecture Audit

**Branch:** `feat/hse-modules-workflow-email-mobile`  
**Base Commit:** `66cdc06` (`main`)  
**Repository:** `/home/omarradwan/.gemini/antigravity/scratch/orascom-hse-platform` (`https://github.com/omar02555/orascom-hse-intelligence`)  
**Audit Date:** 2026-12-27

## 1. Verified Technology Stack

Contrary to legacy assumptions or separate prototype directories, the active production-oriented Git repository uses:

- **Backend:** Django + Django REST Framework (`config/settings/{base,dev,prod,test}.py`)
- **Database:** PostgreSQL (`DATABASE_URL` / `POSTGRES_*`), with automatic SQLite fallback in `dev.py` (`local_dev.sqlite3`) and `test.py` (`test_db.sqlite3`)
- **Frontend:** Django Templates + HTMX (`htmx.min.js`) + Chart.js + corporate CSS (`static/css/orascom-hse.css`) + modular JS (`static/js/orascom-ui.js`)
- **Async Tasks / Cache:** Celery + Redis (with `CELERY_TASK_ALWAYS_EAGER = True` and `LocMemCache` fallback when Redis is unavailable in dev/test)
- **AI / Vision:** Google Gemini server-side client (`gemini-4-hydrogen`, `thinking_level="high"`, `store=False`, gated by `GEMINI_EXTERNAL_PROCESSING_AUTHORIZED`) + mock mode for tests + YOLO integration hooks
- **Storage:** `config.storage.PrivateMediaStorage` (never exposes public URLs; all private files served via authenticated Django proxy views)
- **Bilingual Support:** English (`en`) / Arabic (`ar`) with RTL direction (`dir="rtl"`) driven by `apps.accounts.i18n` and `role_navigation_context`
- **Exports:** `openpyxl` (Excel) and `reportlab` (PDF)
- **Baseline Test Suite:** `.venv/bin/pytest -q` → **48 passed** (0 failures)

## 2. Existing 16 Django Applications

| App | Responsibility | Upgrade Reuse Strategy |
| --- | --- | --- |
| `audit` | Append-only `AuditLog`, `SecurityHeadersMiddleware` (strict CSP) | Reuse `log_audit_event(...)`; add `manifest-src 'self'; worker-src 'self'` to CSP for PWA |
| `accounts` | `CustomUser`, role auth, manager/engineer views, i18n, nav context | Extend `CustomUser.Role` with least-privilege `SITE_ENGINEER`; add PWA views & i18n strings |
| `profiles` | `EngineerProfile`, `ManagerProfile` (no auto project/site/zone/contractor fields) | Preserve unchanged; do not add unrequested assignment fields |
| `notifications` | Basic in-app `Notification` model | Extend in place with event types, metadata, read tracking + `EmailNotificationLog` & Celery tasks |
| `standards` | Technical/regulatory standards registry | Reference from new modules where applicable |
| `company_procedures` | `CompanyProcedure` controlled docs | Link from SIMOPS, PTW, Environmental Audit, and Chemical Safety |
| `observations` | `Activity`, `ActivityMedia` (immutable), `SelectedCorrectiveAction` | Reuse as primary observation entity; expand visibility for shared `SITE_ENGINEER` records |
| `near_miss` | Near Miss reports | Keep intact; integrate with notifications & workflows |
| `ai_analysis` | Server-side Gemini client (`apps/ai_analysis/client.py`) | Keep server-side only; never auto-approve permits/SIMOPS/chemicals |
| `activity_history` | Historical activity views | Keep intact |
| `performance` | KPI/appraisal tracking | Keep intact |
| `analytics` | Corporate KPI calculations & Chart.js dashboard | Extend with `compute_integrated_modules_kpis()` while keeping existing 12 KPIs & 10 charts |
| `risk_assessment` | `RiskMatrixConfig` (`production_scoring_active=False` pending verification) | Respect `production_scoring_active`; never fabricate risk scores |
| `hazid` | HAZID studies & exports | Link from SIMOPS & PTW |
| `hazop` | HAZOP studies & exports | Link from SIMOPS & PTW (Chemical Safety remains completely independent) |
| `station_diagrams` | Station P&ID & layouts | Keep intact |

## 3. Security & Architecture Invariants Preserved

1. **Strict CSP (`apps/audit/middleware.py`):** `script-src 'self'`, `default-src 'self'`, `frame-ancestors 'none'`. Zero inline `<script>` tags or `onclick=` handlers anywhere in templates.
2. **Private Media Storage:** `private_media_storage.url()` raises `PermissionError`. Every uploaded attachment, SDS PDF, and audit photo is streamed through an authenticated, permission-checked Django proxy view.
3. **No Public Signup:** `/accounts/signup/`, `/accounts/register/`, `/signup/`, and `/register/` remain disabled (`403` + `PUBLIC_SIGNUP_REJECTED` audit log). Accounts are manager-created only.
4. **Backward Compatibility of `CreateEngineerForm`:** Existing tests instantiate `CreateEngineerForm` with 4 fields without `role`. The new `role` field is `required=False` defaulting to `HSE_ENGINEER`.
5. **Least-Privilege `SITE_ENGINEER`:** Cannot access manager dashboard, unshared observations, or self-close HSE corrective actions. Cannot modify user roles or system configuration.
6. **Append-Only Audit Logging:** `AuditLog` forbids update/delete. All new modules and workflows log every state transition, share, export, and email event via `log_audit_event(...)`.
7. **Honest Email & Status Semantics:** SMTP acceptance is recorded as `SENT` (never falsely marked `DELIVERY_CONFIRMED` or read). No hidden open-tracking pixels. Delivery confirmations arrive only via authenticated HMAC-signed webhook callbacks.
8. **No Fabricated Standards/Verdicts:** Chemical compatibility defaults to `PENDING_MANUAL_REVIEW` / `INSUFFICIENT_DATA`; PTW types are configurable drafts; risk scoring honors `RiskMatrixConfig.production_scoring_active`.
9. **Team Credits:** Presentation credit names (**Eng. Nader Mohamed**, **Bishnona Yacoub**, **Youssef Mortada**, **Omar Radwan**) are documented in `docs/MOBILE_EXPERIENCE.md` only; no accounts are auto-created.
10. **Acyclic Migration Graph:**
    - `apps.workflows` links to `observations.Activity` and `SelectedCorrectiveAction` via FK, and to SIMOPS/PTW/Env Audit/Chemical Safety via `(source_module, source_record_id)` to avoid circular migrations.
    - `ptw.PermitToWork` holds nullable FK to `simops.SimopsRecord` and M2M to `chemical_safety.ChemicalRecord`; `simops.SimopsActivity` stores `related_permit_ref` as a string reference.

## 4. Planned New Applications

1. `apps.workflows` (`/workflows/`) — Shared RACI corrective actions, observation sharing, comments, immutable attachments, unified activity timeline, action plan distribution, shared PDF/Excel export helpers.
2. `apps.simops` (`/simops/`) — Simultaneous Operations Management (independent sidebar module).
3. `apps.ptw` (`/ptw/`) — Permit to Work Management (independent sidebar module).
4. `apps.environmental_audit` (`/environmental-audit/`) — Environmental Audit Checklist & Findings (independent sidebar module).
5. `apps.chemical_safety` (`/chemical-safety/`) — Chemical Inventory, SDS, Risk Assessment & Storage Compatibility (independent sidebar module).
