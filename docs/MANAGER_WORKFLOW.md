# ORASCOM HSE INTELLIGENCE — Manager Workflow Specification

---

## 1. Bootstrap & Login

1. **Initial Bootstrap**: Created via `python manage.py bootstrap_hse_manager --email <manager_email> --full-name "<Name>"` (password read securely via `HSE_MANAGER_INITIAL_PASSWORD` or interactive prompt).
2. **Login**: Email + password at `/accounts/login/` redirects to `/manager/dashboard/`.

---

## 2. Manager Navigation (11 Items)

1. Overview Dashboard
2. Manage Engineers
3. Engineer Performance
4. All Activities
5. AI Safety Analysis
6. Near Miss Reports
7. Standards & Procedures
8. Risk Assessment
9. HAZID
10. HAZOP
11. System Settings

---

## 3. Engineer Account Management (`Manage Engineers`)

- **Create Engineer**: Enters `Full Name`, `Email`, `Initial Password`, `Confirm Initial Password`. Password is hashed immediately via Django PBKDF2, never stored plaintext, and never shown again after submission.
- **Suspend / Reactivate**: Instantly sets `account_status = SUSPENDED`, `is_active = False`, revokes all active Django sessions for that engineer, and records an immutable `AuditLog`.
- **Reset Password**: Sets a temporary password, revokes active sessions, and re-arms `must_change_password = True` so the engineer must rotate it on next login.

---

## 4. Technical Review, Verification & Intelligence Workflows

1. **Corporate Overview Dashboard**: Real-database KPIs (Total Active Engineers, Total/Daily/Weekly/Monthly Activities, Total Hazards, Critical Findings, Near Misses, Corrective Actions Recorded, Verified Closures, Overdue/Unverified Actions, Repeated Hazard Patterns) + 10 Chart.js charts filtered by Engineer, Date Range, Activity Type, Hazard Category, and Review Status.
2. **Manager-Only Technical Reference View**: For every activity, the Manager inspects the Original Image, complete `gemini-4-hydrogen` analysis, Visual Evidence vs. Inference vs. Non-Visual checks, 5+ Corrective Options, Selected Action, Before/After comparison, AI Confidence, Uncertainties, Verified Standard Authorities/Identifiers/Editions/Clauses/Pages, ORASCOM Procedure & Revision excerpts, Revisions, and Final Verification sign-off.
3. **Verification & Closure Gate**: Only a qualified `HSE_MANAGER` can transition an activity or Before/After comparison to `Verified` / `Closed`.
4. **Individual Engineer Performance Profile**: Reviews Profile, Activity Summary, Explainable Analytics, and AI Insights linked directly to supporting `Activity` UUIDs, with full ability to challenge or override any AI conclusion and log managerial review notes.
