# ORASCOM HSE INTELLIGENCE — Engineer Workflow Specification

---

## 1. Account Onboarding & First Login

1. **No Self-Registration**: Public signup routes return HTTP `403`.
2. **Account Provisioning**: The HSE Manager creates the engineer account (`Full Name`, `Email`, `Initial Password`, `Confirm Initial Password`) and communicates credentials out-of-band.
3. **First-Login Password Enforcement**:
   - Engineer signs in at `/accounts/login/` using email and initial password.
   - `AccountEnforcementMiddleware` detects `must_change_password=True` and redirects all protected requests to `/accounts/first-login-password/`.
   - Engineer enters temporary password + new password (minimum 12 characters, cannot match temporary password) + confirmation.
   - Upon success, `must_change_password` clears and the engineer lands on `/engineer/dashboard/`.

---

## 2. Engineer Dashboard & Navigation

**Navigation (9 items):**
1. My Dashboard
2. New Photo Analysis
3. Report Near Miss
4. Before / After Analysis
5. My Activity History
6. Risk Assessment
7. HAZID
8. HAZOP
9. My Profile

**Dashboard Cards:** Welcome Message, Profile Summary, Total Activities, Submitted Observations, Near Miss Reports, AI Analyses Completed, Corrective Actions Recorded, Before/After Submissions, Recent Activities, Pending Reviews, Personal Activity Timeline, plus prominent `NEW AI SAFETY ANALYSIS` and `REPORT NEAR MISS` actions. No project, site, or zone selection is required.

---

## 3. Shared AI Safety Analysis & Near Miss Workflows

1. **New Photo Analysis**: Upload or capture photo (JPEG/PNG/WEBP/HEIF up to 8 MB) → select analysis type → optional description & optional free-text work location → optionally mark Near Miss → press Analyze.
2. **Photo Sanitization & Background Processing**: Backend strips EXIF/GPS/XMP metadata, saves immutable evidence to private storage, and dispatches a Celery task (`gemini-4-hydrogen`, `thinking_level="high"`, `store=False`). HTMX polls live status (`Uploaded` → `Processing` → `Analysis Completed`).
3. **Practical Output (Engineer View)**: Engineer receives clear hazard descriptions, directly observed visual cues, non-visual physical checks required, and 5+ actionable corrective steps ordered by the Hierarchy of Controls — **without** OSHA/ISO/API clause citations or internal document paths.
4. **Action Selection & Before / After**: Engineer records the implemented corrective action and uploads the **After** photograph. Gemini compares Before/After images (`Visually Addressed`, `Partially Addressed`, `Not Visually Addressed`, `Insufficient Evidence`, `Further Physical Verification Required`). Final closure waits for HSE Manager verification.
5. **Near Miss Reporting**: Dedicated intake capturing Image/Evidence, Description, Date & Time, Optional Work Location, What Happened, Potential Consequences, Immediate Action Taken, and Additional Comments.
