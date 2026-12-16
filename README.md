# ORASCOM HSE Intelligence Platform

Python/Django AI Safety & Engineer Performance Platform built for **ORASCOM Construction HSE**.

## Core Capabilities
- **Two-Role RBAC & Security**: `HSE_MANAGER` and `HSE_ENGINEER` accounts with mandatory first-login password rotation, account suspension/reactivation, CSP (`script-src 'self'`), private evidence storage, and immutable `AuditLog`.
- **YOLO11n + Multimodal AI Visual Hazard Detection**: Backend `Ultralytics YOLO11n` object detection paired with multimodal safety reasoning (`gemini-4-hydrogen` via ORASCOM HSE Intelligence), interactive 5-color bounding-box annotation viewer, human verification overrides, and manual observations.
- **Safety Modules**: Shared AI Safety Workspace (`/observations/`), Near Miss reporting + formal Word/PDF forms (`/near-miss/`), Before/After verification, Immutable Activity History (`/history/`), Standards & ORASCOM Working Procedures RAG (`/standards/`, `/procedures/`), Risk Assessment, HAZID, HAZOP, Station P&ID Viewer, and Explainable Engineer Performance Analytics.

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
