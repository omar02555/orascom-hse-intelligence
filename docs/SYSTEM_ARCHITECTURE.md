# ORASCOM HSE INTELLIGENCE — System Architecture

---

## 1. High-Level Architectural Layers

```text
+-----------------------------------------------------------------------+
|                    Presentation Layer (Django + HTMX)                 |
|  - Role-separated Django Templates (Manager 11-item / Engineer 9-item)|
|  - HTMX partial updates & async Celery job status polling             |
|  - Chart.js management analytics (JSON endpoints)                     |
|  - Strict CSP (script-src 'self'), CSRF tokens, HttpOnly cookies      |
+-----------------------------------+-----------------------------------+
                                    |
+-----------------------------------v-----------------------------------+
|               Application & Security Middleware Layer                 |
|  - SecurityHeadersMiddleware (CSP, nosniff, Referrer-Policy, no-store)|
|  - AccountEnforcementMiddleware (Active check + First-login PW gate)  |
|  - Object-Level Permission Guards & Queryset Isolation                |
|  - Role-Specific DTO Serializers (Engineer vs Manager technical view) |
+-----------------------------------+-----------------------------------+
                                    |
        +---------------------------+---------------------------+
        |                                                       |
+-------v-----------------------+               +---------------v---------------+
|  Synchronous Domain Services  |               |  Asynchronous Celery Workers  |
|  - accounts & profiles        |               |  - ai_analysis vision tasks   |
|  - activity_history           |               |  - before/after comparison    |
|  - risk_assessment (HSE-P-04) |               |  - corrective action RAG      |
|  - hazid / hazop + exports    |               |  - performance pattern batch  |
|  - audit (append-only log)    |               |  Broker/Backend: Redis 7      |
+-------+-----------------------+               +---------------+---------------+
        |                                                       |
        +---------------------------+---------------------------+
                                    |
        +---------------------------+---------------------------+
        |                                                       |
+-------v-----------------------+               +---------------v---------------+
|  PostgreSQL 16 + pgvector     |               |  Private Media & Source Vault |
|  - UUID PKs, strict FKs       |               |  - Dev: local private_media/  |
|  - Full-text GIN + vector idx |               |    (chmod 0700 / 0600 files)  |
|  - Immutable evidence tables  |               |  - Prod: S3 private bucket    |
+-------------------------------+               |  - Authenticated proxy view   |
                                                +-------------------------------+
```

---

## 2. Django Application Modularity (`apps/`)

| App | Responsibility |
|---|---|
| `accounts` | `CustomUser` (email auth, `HSE_MANAGER` / `HSE_ENGINEER`), `LoginAttempt` throttling, `bootstrap_hse_manager`, first-login password enforcement, suspend/reactivate/reset, session revocation. |
| `profiles` | `EngineerProfile`, `ManagerProfile`, private avatar upload/proxy, activity counter maintenance. |
| `ai_analysis` | Dedicated Gemini 4 Hydrogen service (`client.py`, `vision_analyzer.py`, `hazard_detector.py`, `standards_retriever.py`, `procedure_retriever.py`, `corrective_action_generator.py`, `before_after_analyzer.py`, `performance_analyzer.py`, `schemas.py`, `validators.py`, `prompts.py`). |
| `observations` | Shared AI Safety Analysis intake, EXIF-stripping photo normalizer, status lifecycle (`Draft` → `Uploaded` → `Processing` → `Analysis Completed` → ... → `Verified` → `Closed`). |
| `near_miss` | Near Miss intake linked 1:1 to `Activity(activity_type='NEAR_MISS')` and `HSE-P-52` context. |
| `activity_history` | Immutable activity ledger, `ActivityRevision` audit history, role-scoped filters (Date, Type, Hazard Category, Status, Action Status, free-text location search). |
| `performance` | `EngineerPerformanceSnapshot`, `PerformanceInsight`, duplicate/recurrence clustering, Manager challenge/override records. |
| `analytics` | Real-DB corporate KPI aggregations and Chart.js data endpoints (zero hardcoded demo metrics). |
| `standards` | Verified international standards (`OSHA`, `ISO`, `API`, `IEEE`, `IEC`, `NFPA`, `ASME`, `ANSI`, `ILO`, Egyptian laws) with exact clause metadata and obligation tier. |
| `company_procedures` | Local ingestion of ORASCOM procedures (`PDF`/`DOCX`/`DOC`), revision & verification gates (`HSE-P-80`), hybrid BM25 + vector retrieval. |
| `risk_assessment` | Deterministic `HSE-P-04` 5×5 matrix engine + Activity Risk Assessment studio & exports. |
| `hazid` | ISO 17776 / CCPS HAZID study studio, node/guideword records, Excel/PDF exports. |
| `hazop` | IEC 61882 HAZOP process node & deviation studio, Excel/PDF exports. |
| `notifications` | In-app notifications for completed analyses, pending manager reviews, and verification outcomes. |
| `audit` | Append-only `AuditLog` capturing auth events, engineer account lifecycle, data access, AI calls, revisions, and media downloads. |

---

## 3. External AI Boundary & Confidentiality Controls

1. **Server-Side Only**: `GEMINI_API_KEY` resides exclusively in server environment variables. No frontend template, JS bundle, or API payload ever exposes credentials.
2. **Authorization Gate**: `GEMINI_EXTERNAL_PROCESSING_AUTHORIZED` defaults to `False`. Until explicitly authorized by Orascom, no company photograph or confidential procedure excerpt is transmitted to Google Gemini.
3. **Stateless Execution**: All calls to `gemini-4-hydrogen` via the official `google-genai` Interactions API set `store=False` and `generation_config={"thinking_level": "high", "max_output_tokens": 32768}`.
4. **Private Storage Proxy**: Uploaded evidence photos are never placed in `MEDIA_URL` or `STATIC_URL`. All file reads pass through a Django view verifying ownership (`activity.engineer == request.user`) or `HSE_MANAGER` role and recording an `AuditLog` entry.
