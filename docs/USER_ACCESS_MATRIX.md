# ORASCOM HSE INTELLIGENCE — User Access Matrix

> **Enforcement Rule:** Every permission below is enforced in **Django backend decorators, DRF permission classes, and ORM queryset filters** (`for_user(request.user)`). Frontend template visibility is secondary only.

---

## 1. Roles Overview

| Role Code | Display Name | Creation Mechanism | Public Signup |
|---|---|---|---|
| `HSE_MANAGER` | HSE Manager | `python manage.py bootstrap_hse_manager` | **Disabled (HTTP 403)** |
| `HSE_ENGINEER` | HSE Engineer | Created exclusively by `HSE_MANAGER` via `/manager/engineers/create/` | **Disabled (HTTP 403)** |

---

## 2. Capability & Data Access Matrix

| Capability / Resource | `HSE_MANAGER` | `HSE_ENGINEER` (Own Records) | `HSE_ENGINEER` (Other Engineers' Records) | Unauthenticated / Suspended |
|---|---|---|---|---|
| Login with Email + Password | Allowed | Allowed | N/A | Denied (`401`/`403`) |
| Mandatory First-Login Password Change | Enforced if flagged | **Enforced before any protected page** | N/A | Denied |
| Create / Suspend / Reactivate Engineer Accounts | **Allowed** | **Denied (`403`)** | **Denied (`403`)** | Denied |
| Reset Engineer Password | **Allowed** (re-arms first-login change) | **Denied (`403`)** | **Denied (`403`)** | Denied |
| View Manager Overview Dashboard (`/manager/dashboard/`) | **Allowed** | **Denied (`403`)** | **Denied (`403`)** | Denied |
| View All Engineer Profiles (`/manager/engineers/`) | **Allowed** | **Denied (`403`)** | **Denied (`403`)** | Denied |
| View / Update Own Profile (`/engineer/profile/`) | Own Manager Profile | **Allowed** (Full Name & Avatar) | **Denied (`403`/`404`)** | Denied |
| Access Private Media / Avatars (`/profiles/<id>/avatar/`, `/media/...`) | **Allowed (all)** | **Allowed (own only)** | **Denied (`403`/`404`)** | Denied |
| Submit Photo Safety Analysis / Near Miss / Before-After | **Allowed** | **Allowed** | N/A | Denied |
| View Activity History | **All engineers** | **Own activities only** | **Denied (`404`/`403`)** | Denied |
| View Practical Corrective Instructions | **Allowed** | **Allowed** | **Denied (`404`/`403`)** | Denied |
| View Exact Standard Clauses, Editions, Pages & Internal Procedure Paths | **Allowed (Manager Technical Reference View)** | **Stripped at Backend Serializer** | **Denied (`403`)** | Denied |
| Verify & Close Activity / Before-After Comparison | **Allowed** | **Denied (`403`)** | **Denied (`403`)** | Denied |
| View Individual Engineer Performance & AI Insights | **Allowed (all)** | **Denied (`403`)** | **Denied (`403`)** | Denied |
| Override / Challenge AI Performance Conclusion | **Allowed** | **Denied (`403`)** | **Denied (`403`)** | Denied |
| Access Risk Assessment, HAZID, HAZOP | **Allowed (all + review)** | **Allowed (own studies)** | **Denied (`404`/`403`)** | Denied |
| View Audit Trail (`/audit/`) | **Allowed** | **Denied (`403`)** | **Denied (`403`)** | Denied |
| Modify Original Uploaded Images or AI Analysis Output | **Immutable** (auditable revision only) | **Immutable** (auditable revision only) | **Denied** | Denied |

---

## 3. Navigation Separation

- **Manager Navigation (11 items):** Overview Dashboard, Manage Engineers, Engineer Performance, All Activities, AI Safety Analysis, Near Miss Reports, Standards & Procedures, Risk Assessment, HAZID, HAZOP, System Settings.
- **Engineer Navigation (9 items):** My Dashboard, New Photo Analysis, Report Near Miss, Before / After Analysis, My Activity History, Risk Assessment, HAZID, HAZOP, My Profile.
