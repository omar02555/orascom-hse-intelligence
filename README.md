# ORASCOM HSE Intelligence Platform

Python/Django AI Safety & Engineer Performance Platform built for **ORASCOM Construction HSE**.

## Core Capabilities
- **Multi-Tier RBAC & Security**: `HSE_MANAGER`, `HSE_TEAM_LEADER`, `SENIOR_HSE_SUPERVISOR`, `HSE_ENGINEER`, and least-privilege `SITE_ENGINEER` (scoped strictly to shared/assigned records and read-only source context, no self-closure) with mandatory first-login password rotation, account suspension/reactivation, CSP (`script-src 'self'`, `manifest-src 'self'`, `worker-src 'self'`), private evidence storage, and immutable `AuditLog`.
- **Independent Operational HSE Modules**:
  - **SIMOPS** (`/simops/`): Simultaneous operations coordination, concurrent activities, deterministic overlap/conflict flagging, manager-authorized workflow, Excel/PDF export.
  - **Permit to Work (PTW)** (`/ptw/`): Configurable permit types, completeness advisories, expiry sync, SIMOPS conflict linking, Excel/PDF export.
  - **Environmental Audit Checklist** (`/environmental-audit/`): Custom templates, photo-evidenced execution, findings auto-linked to CAPA items, Excel/PDF export.
  - **Chemical Safety** (`/chemical-safety/`): Inventory, private SDS storage with SHA-256 + proxy download, guarded compatibility reviews, Excel/PDF export.
- **Shared Workflows & Notifications**: RACI Corrective Actions (`/workflows/actions/`), observation sharing, comments, immutable attachments, action plan distribution, in-app notification center (`/notifications/`), and contextual `EMAIL & NOTIFICATION HISTORY` (Manager-only inside `/notifications/`, Environmental NCR records, Corrective Actions, SIMOPS records, and Observation details) backed by transaction-safe Celery dispatch, retry controls, and HMAC-SHA256 webhook verification.
- **Mobile-First & Installable PWA**: RTL-safe mobile drawer, `/manifest.webmanifest`, conservative `/sw.js` (static assets only).
- **YOLO11n + Multimodal AI Visual Hazard Detection**: Backend `Ultralytics YOLO11n` object detection paired with multimodal safety reasoning (`gemini-4-hydrogen` via ORASCOM HSE Intelligence), interactive 5-color bounding-box annotation viewer, human verification overrides, and manual observations.
- **Safety Modules**: Shared AI Safety Workspace (`/observations/`), Near Miss reporting + formal Word/PDF forms (`/near-miss/`), Before/After verification, Immutable Activity History (`/history/`), Standards & ORASCOM Working Procedures RAG (`/standards/`, `/procedures/`), Risk Assessment, HAZID, HAZOP, Station P&ID Viewer, and Explainable Engineer Performance Analytics.

## Upgrade Documentation
- [UPGRADE_ARCHITECTURE_AUDIT.md](docs/UPGRADE_ARCHITECTURE_AUDIT.md)
- [SIMOPS_MODULE.md](docs/SIMOPS_MODULE.md)
- [PTW_MODULE.md](docs/PTW_MODULE.md)
- [ENVIRONMENTAL_AUDIT_MODULE.md](docs/ENVIRONMENTAL_AUDIT_MODULE.md)
- [CHEMICAL_SAFETY_MODULE.md](docs/CHEMICAL_SAFETY_MODULE.md)
- [NOTIFICATIONS_AND_EMAIL_WORKFLOW.md](docs/NOTIFICATIONS_AND_EMAIL_WORKFLOW.md)
- [MOBILE_EXPERIENCE.md](docs/MOBILE_EXPERIENCE.md)
- [UPGRADE_TEST_REPORT.md](docs/UPGRADE_TEST_REPORT.md)

## Stack
- **Backend**: Python 3.12+, Django 5, PostgreSQL (`DATABASE_URL` / Neon), Celery + Redis (or eager fallback), WhiteNoise, Gunicorn.
- **Vision & AI**: Ultralytics `YOLO11n` (CPU), OpenCV headless, Google Gen AI SDK (`google-genai`).
- **Cloud Architecture**: Container Image deployment on Vercel (`Dockerfile.vercel`), Neon Postgres, Vercel Private Blob Storage, and Cloudflare Edge Worker gateway.

## Local Quickstart
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env  # or configure environment variables securely
python manage.py migrate
python manage.py seed_verified_standards
python manage.py runserver 127.0.0.1:8000
```

## Verification
```bash
DJANGO_SETTINGS_MODULE=config.settings.test pytest -v
```
