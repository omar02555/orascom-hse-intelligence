# Environmental Audit Checklist & Field NCR Inspection Module

**Route Prefix:** `/environmental-audit/` (`apps/environmental_audit`)  
**Sidebar Entry:** `Environmental Audit Checklist` (independent top-level module)

## Core Field Workflow
`SITE INSPECTION -> TAKE SITE PHOTO / GALLERY -> MANUAL FINDING & ACTION -> OFFICIAL F-HSE-0003 REV. 07 NCR PDF -> SUBMIT NCR REPORT -> NOTIFY HSE MANAGER (IN-APP + EMAIL PDF) -> CENTRAL RACI ACTION TRACKING -> HSE MANAGER VERIFY & CLOSE`

- **Auditor-Authored Only:** Findings, non-conformity descriptions, root causes, and required corrective actions are written manually by the authenticated Auditor — never pre-filled or invented by AI.
- **Mobile-First Camera Capture:** Prominent `+ NEW FIELD ENVIRONMENTAL INSPECTION` (`/environmental-audit/field/new/`), rear camera capture (`<input type="file" accept="image/*" capture="environment" multiple>` labeled **TAKE SITE PHOTO**), gallery upload, client-side multi-photo previews with remove-before-submit, and XHR upload progress indicator (`static/js/orascom-ui.js`, zero inline scripts).
- **Private Sanitized Evidence (`EnvironmentalFindingPhoto`):** Validated via Pillow, EXIF-oriented, EXIF-stripped preserving visible pixels, SHA-256 checksummed, stored in `private_media_storage`, served via `/environmental-audit/finding-photos/<id>/`, and immutable once parent NCR is submitted.
- **Official NCR PDF (`apps/environmental_audit/ncr_pdf.py`):** Structured, searchable-text ReportLab PDF replicating the supplied ORASCOM **Form `F-HSE-0003` Rev. `07`** reference document (`HSE Non-Conformity Report`, A4 portrait, 3-column header with ORASCOM logo & `Form Ref.: F-HSE-0003` / `Form Rev.: 07` / `Page: X of Y`, footer `Form issue/update date: 1/2022`, severity & root-cause vector checkboxes, red non-conformity highlight, side-by-side action & evidence photo box, signature tables, multi-finding continuation pages, and numbered photo annex pages).
- **Dynamic NCR Numbering & Versioning:** Atomic `NCR-ENV-<YYYY>-<0001>` sequence; immutable `EnvironmentalNcrReportVersion` snapshots saved on submission and closure. Traceable new revisions never overwrite submitted originals.
- **Notifications & Email:** Submitting queues in-app + background email (`New Environmental NCR Submitted — [NCR Ref] — [Site]`) with PDF attachment (`NCR_EMAIL_ATTACH_PDF=true`) to all active `HSE_MANAGER` accounts dynamically (never hardcoded) plus concerned parties.
- **Manager Review Queue:** Dedicated `/environmental-audit/manager-review/` view supporting `HSE_MANAGER_REVIEW`, `ACTIONS_ASSIGNED`, `RETURNED_FOR_REVISION`, `ON_HOLD`, `REJECTED`, `VERIFIED`, and `CLOSED`.
- **Contextual History:** Embeds `EMAIL & NOTIFICATION HISTORY` directly inside each inspection/NCR record.
- **Retained Checklist Audits:** Configurable templates (`/environmental-audit/templates/`), checklist item execution, and Excel/PDF register exports.
