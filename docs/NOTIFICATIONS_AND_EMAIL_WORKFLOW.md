# Notifications & Contextual Email Workflow

**App:** `apps/notifications` · **Shared Workflows:** `apps/workflows`

## Retirement of Standalone Email Delivery Log Page
- The standalone `Email Delivery Log` sidebar entry and `/notifications/email-log/` route have been **removed** (`404`).
- **No emails or historical logs were deleted**, and the underlying Celery/email sending, retry, idempotency, and HMAC-SHA256 webhook services remain fully active.

## Where `EMAIL & NOTIFICATION HISTORY` Is Now Displayed (Manager-Only)
Rendered via shared partial `templates/notifications/partials/email_history_card.html`:
1. **Notification Center** (`/notifications/`) — latest 30 outbound email events + Retry buttons
2. **Environmental NCR Records** (`/environmental-audit/<id>/`) — emails for that NCR & linked findings/CAPAs
3. **Corrective Action Details** (`/workflows/actions/<id>/`) — emails for that CAPA reference
4. **SIMOPS Records** (`/simops/<id>/`) — emails for that SIMOPS record & linked actions
5. **Observation Details** (`/observations/<id>/`) — emails for that observation & linked actions

## Supported Event Types
Covers all observation, RACI corrective action, due/overdue reminder, `ENV_NCR_SUBMITTED`, `ENV_NCR_RETURNED`, `ENV_NCR_VERIFIED_CLOSED`, `SIMOPS_ACTION_CREATED`, `SIMOPS_ACTION_REASSIGNED`, `SIMOPS_*`, `PTW_*`, and `CHEMICAL_REVIEW_ALERT` events.

## Honest Status Model & PDF Attachments
- `QUEUED`, `SENDING`, `SENT` (SMTP/backend accepted — never falsely marked delivered/read), `FAILED` (with retry button), `DELIVERY_CONFIRMED` / `BOUNCED` (only via HMAC-SHA256 signed `POST /notifications/webhooks/email-delivery/`).
- No open-tracking pixels.
- Supports authorized private-storage PDF attachments (e.g., Environmental NCR `F-HSE-0003` Rev. `07` PDF) controlled by `NCR_EMAIL_ATTACH_PDF=true` without exposing public file URLs.
