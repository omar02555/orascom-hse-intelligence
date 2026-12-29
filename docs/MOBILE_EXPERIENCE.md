# Mobile Experience, Installable PWA & Presentation Guide

## Mobile-First Responsive Experience
- **Collapsible Navigation Drawer:** Activated via the topbar hamburger toggle (`#mobile-menu-toggle`) on viewports `<= 960px`.
- **RTL-Safe Layout:** `html[dir="rtl"] .sidebar` slides cleanly from the right edge (`inset-inline-start: 0`).
- **CSP-Compliant JavaScript:** Drawer toggling, backdrop dismissal, `Escape` closing, and service worker registration live in `static/js/orascom-ui.js` — zero inline scripts or `onclick=` handlers.
- **Scrollable Data Tables:** `.table-wrap` supports horizontal touch scrolling on small screens while grids stack cleanly to single-column cards.

## Installable Progressive Web App (PWA)
- **Web App Manifest:** `GET /manifest.webmanifest` (`192x192` and `512x512` maskable icons in `static/img/pwa-{192,512}.png`).
- **Service Worker:** `GET /sw.js` with `Service-Worker-Allowed: /`.
- **CSP Directives:** Added `manifest-src 'self'; worker-src 'self'` to `apps/audit/middleware.py`.
- **Honest Offline Policy:** The service worker caches **only public `/static/` assets**. Authenticated HTML pages, private media, and POST/API mutations remain strictly network-only and display an honest offline notice if disconnected. No fake offline approvals, queued mutations, or fabricated sync confirmations occur.

## Native Mobile App Integration Architecture (Future Option)
The existing Django REST Framework (`rest_framework`) session/API layer, `private_media_storage` proxy pattern, and typed `NotificationEventType` model are structured to support a future React Native / Flutter client using token-based authentication (e.g., short-lived OAuth2/JWT) paired with FCM/APNs push notifications without duplicating business logic or bypassing server-side role/record checks.

## Presentation Screenshot Routes (Mask PII Before Sharing)
Capture screenshots from a seeded local instance using non-production data and mask real emails/names before external distribution:

1. `/accounts/login/` — Enterprise Sign-In (public signup disabled)
2. `/manager/dashboard/` — HSE Manager Dashboard (12 core KPIs + Integrated Module KPI cards + 10 Chart.js charts)
3. `/observations/` — AI Safety Analysis Workspace
4. `/station-pid/` — Station P&ID & Engineering Layouts Hub
5. `/simops/` — SIMOPS Register & Dashboard
6. `/simops/<id>/` — SIMOPS Detail & Conflict Assessment
7. `/ptw/` — Permit to Work (PTW) Register & Dashboard
8. `/environmental-audit/` — Environmental Audit Checklist Dashboard
9. `/chemical-safety/` — Chemical Safety Inventory & SDS Status
10. `/workflows/actions/` — Shared Corrective Actions (RACI) & Action Plan Distribution
11. `/notifications/` — Notification Center & Contextual Email History (Manager-only email history section; standalone email-log page retired)

## Project Presentation Team Credits
> Note: These credits are documentation metadata only. No user accounts or permissions are automatically created for these names.

- **HSE Manager:** Eng. Nader Mohamed
- **Project / Team Members:** Bishnona Yacoub, Youssef Mortada, Omar Radwan
