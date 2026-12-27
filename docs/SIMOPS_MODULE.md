# SIMOPS Module — Simultaneous Operations & Central RACI Action Integration

**Route Prefix:** `/simops/` (`apps/simops`)  
**Sidebar Entry:** `SIMOPS` (independent top-level module)

## Capabilities
- **SIMOPS Register & Dashboard KPIs:** Total SIMOPS, Active, Planned, Under Review, Open Conflicts, Suspended / Closed — plus clickable **Central RACI Linked Action KPIs**: `Total Linked Actions`, `Pending Actions`, `In Progress`, `Awaiting Verification`, `Verified / Closed`, and `Overdue Actions`.
- **Two-Way Central RACI Integration (`apps/workflows`):**
  - `CorrectiveActionItem` holds real relational foreign keys `simops_record` and `simops_activity` (acyclic DAG).
  - Creating or updating an action inside `/simops/<id>/` updates the exact same central `CorrectiveActionItem` row shown at `/workflows/actions/<id>/` (zero duplication).
  - Clearly distinguishes **COMPLETED BY RESPONSIBLE (Pending HSE Verification)** from **VERIFIED & CLOSED BY HSE**. Responsible action owners cannot self-close.
  - Inline action creation (`POST /simops/<id>/actions/create/`), status updates, and timeline synchronization in both directions.
- **Safe Backfill & Reconciliation:** Idempotent management command `python manage.py reconcile_simops_actions` links existing SIMOPS actions ONLY on exact UUID matches. Unmatched records are preserved intact and surfaced to HSE Managers in the **Admin Reconciliation** panel on `/simops/` (`POST /simops/reconcile-action/`).
- **Concurrent Activities & Overlap Detection:** Deterministic `detect_simops_overlaps` flags time, location/boundary, shared-equipment, and common-system interactions for human review.
- **Contextual Email History:** Embeds `EMAIL & NOTIFICATION HISTORY` directly inside `/simops/<id>/` for HSE Managers.
- **Exports:** Excel (`openpyxl`) and PDF (`reportlab`) exports with audit logging.
