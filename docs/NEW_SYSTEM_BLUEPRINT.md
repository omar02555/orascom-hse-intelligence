# ORASCOM HSE INTELLIGENCE — New System Blueprint

> **Document Status:** Baseline Architecture (Milestone 1)  
> **Primary Stack:** Python 3.12+ · Django 5 · Django REST Framework · PostgreSQL (`pgvector`) · Celery + Redis · Django Templates + HTMX + Chart.js  
> **AI Engine:** Official `google-genai` Python SDK (`Interactions API`, model `gemini-4-hydrogen`, `thinking_level="high"`, `store=False`)

---

## 1. Executive Purpose & Product Focus

ORASCOM HSE Intelligence is a greenfield, Python-first enterprise safety and engineer-performance platform designed specifically for Orascom Construction HSE operations. Unlike the legacy React/Lovable prototype—which attempted to model an entire generic project-management and permit suite—this platform is strictly focused on **evidence-based site safety intelligence** centered around **two exclusive operational roles**:

1. **`HSE_MANAGER`**: Creates and governs engineer accounts, monitors all site safety submissions, inspects complete AI hazard analyses with verified technical citations, reviews Before/After closure evidence, and evaluates explainable engineer performance analytics.
2. **`HSE_ENGINEER`**: Uses the shared AI Safety Analysis workspace to upload site photographs, report Near Misses, submit Before/After rectification pairs, receive practical step-by-step corrective instructions (without citation clutter), review personal activity history, and access Risk Assessment, HAZID, and HAZOP studios.

---

## 2. Included Scope (14 Core Capabilities)

1. **Two-Role Account & Authentication System**: Email-only login, manager-bootstrap CLI, manager-created engineer accounts, mandatory first-login password change, suspend/reactivate, and password reset.
2. **Individual Engineer & Manager Profiles**: Full Name, Email, Private Profile Picture, Role, Account Status, Creation Date, Last Login, First-Login Password Change Status, and Total Recorded Activities.
3. **Shared AI Safety Analysis Workspace**: Single unified ingestion pipeline for site photos, unsafe conditions/acts, Near Misses, and Before/After evidence.
4. **Image-Based Hazard Detection (`gemini-4-hydrogen`)**: Multimodal perception distinguishing directly observed visual evidence, reasonable safety inference, and conditions requiring physical verification.
5. **Near Miss Photo Reporting**: Dedicated workflow aligned with `HSE-P-52` without mandatory Project/Zone assignments.
6. **Before / After Image Analysis**: Side-by-side comparison returning structured visual resolution status; closure always requires qualified HSE Manager verification.
7. **5+ Safe Corrective Action Recommendations**: Hierarchy-of-controls options (Elimination → Substitution → Engineering → Administrative → PPE) with non-compliant cost-cutting strictly prohibited.
8. **Immutable Individual Engineer Activity History**: Auditable revisions, private evidence isolation, and advanced filters.
9. **HSE Manager Performance Dashboard**: Real-database corporate KPIs, 10 Chart.js visualizations, and engineer/date/type/hazard/status filters.
10. **AI-Assisted Engineer Performance Analysis**: Explainable quality/pattern/recurrence insights linked to supporting records, with Manager override/challenge support and zero automated disciplinary actions.
11. **Risk Assessment**: Deterministic `HSE-P-04` 5×5 matrix engine (gated until controlled copy verification) + Gemini hazard identification.
12. **HAZID**: Preserved ISO 17776 / CCPS workshop schema and Excel/PDF exports.
13. **HAZOP**: Preserved IEC 61882 node/deviation schema and Excel/PDF exports.
14. **Company Working Procedures & Verified International References**: Local ingestion of 83 ORASCOM files (`HSE-P-01`..`HSE-P-82`), hybrid retrieval, and server-side citation verification.

---

## 3. Explicitly Excluded Legacy Modules

To keep the platform focused, auditable, and maintainable, the following modules from the legacy prototype are **permanently excluded**:

- Full Project Management & Project Assignment Management
- Site Assignment Management & Zone Assignment Management
- Contractor Management & Subcontractor Portals
- Permit to Work (PTW) Management
- Full Plant & Equipment Management
- Standalone Document Control Enterprise Suite
- Employee IDs & Organizational Hierarchy Assignments
- Public Self-Registration & Automated Credential/Invitation Email Workflows

---

## 4. Merged Engineering Foundations (`HSE_DEMO-main` Integration)

Validated safety and security primitives from `HSE_DEMO-main` have been integrated into the Django architecture and upgraded to meet enterprise requirements:
- **Metadata-Stripping Photo Normalizer**: Validates magic/format (`JPEG`, `PNG`, `WEBP`, `HEIF`, `MPO`), prevents decompression bombs, applies EXIF orientation, caps dimensions at `2000×2000`, strips all EXIF/GPS/XMP metadata, and re-encodes clean RGB JPEGs.
- **Wire-Safe Gemini Schema Adapter & Safe Diagnostics**: Strips grammar-heavy length constraints on the wire schema while retaining full Pydantic strict validation (`extra='forbid'`) locally; logs only exception class and HTTP status without exposing keys, image bytes, or procedure text.
- **Hybrid Retrieval & Exact-Quote Citation Verification**: Unicode-aware English/Arabic BM25 lexical scoring + local `multilingual-e5-small` embedding RRF with mandatory approval gating and abstention on unverified citations.
- **Brute-Force Lockout & Security Headers**: 8-attempt / 15-minute login throttling, constant-time dummy hash check, strict CSP, `X-Content-Type-Options: nosniff`, `Referrer-Policy: same-origin`, and `Cache-Control: no-store`.
- **Industrial Field Aesthetic**: Calm, high-contrast forest-slate (`#152e2a` / `#204d42`) and warm stone (`#f5f6f2`) visual system adapted for desktop management analytics and mobile field capture.
