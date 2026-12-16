# ORASCOM Unresolved Document Requirements & Discrepancy Register

> **Governance Rule:** Zero missing documents, form templates, scoring weights, or unverified revisions may be fabricated or assumed. Every item below remains flagged until resolved by Orascom Corporate HSE / Document Control.

---

## 1. Missing Corporate Procedures & Appendices

| Missing Item | Referenced In | Platform Impact | Status |
|---|---|---|---|
| `HSE-P-78` — *Medical Dep. Plan* | `HSE-P-01` §7.5 Master List | Occupational health reference gaps | `MISSING_SOURCE_FILE` |
| `HSE-P-12(A)` — *Subcontractors Penalty List* | `HSE-P-01` §7.5 Master List | Subcontractor penalty reference gaps | `MISSING_SOURCE_FILE` |
| `HSE-PI-35` — *Compressed Gas Cylinders MAS* | `HSE-P-35` §7.6.8 | Detailed cylinder technical limits | `MISSING_SOURCE_FILE` |
| `PRO-EQM-01` / `EQMP-01` | `HSE-P-07` §7.3.1, `HSE-P-80` | Equipment management cross-reference | `MISSING_SOURCE_FILE` |
| *OC Document of Applicable Clauses in Laws* | `HSE-P-57` §7.1 | Egyptian statutory clause lookup | `MISSING_SOURCE_FILE` |
| *Energized Electrical Work Permit Appendix* | `HSE-P-28` §7.9.3 | `HSE-P-28` ends at p. 21 without Appendix | `MISSING_APPENDIX` |

---

## 2. Missing Form Templates (0 Standalone Forms Supplied; 96 Codes Referenced)

Critical missing templates impacting core platform modules:
- **`F/HSE/001` (*Risk Assessment Form*)** — `HSE-P-04` §6: Needed to verify official HIRAC printable/export column sign-offs.
- **`F/HSE/003` (*Non-Conformity Report*)** — `HSE-P-06`, `HSE-P-20`, `HSE-P-73`: Official NCR numbering and severity fields.
- **`F/HSE/059`–`F/HSE/063` (*Incident / Near Miss Forms*)** — `HSE-P-52`: `F/HSE/059` Investigation Report, `F/HSE/060` Witness Statement, `F/HSE/061` Monthly Tracking, `F/HSE/062` 60-Min Notification, `F/HSE/063` Lessons Learned.
- **`F/HSE/070` vs `F/HSE-P-74/01` (*Monthly Statistics Report*)** — `HSE-P-74`: Internal code conflict between §3 (`F/HSE-P-74/01`) and §6 (`F/HSE/070`).
- **`F/HSE/077` (*Monthly Evaluation Sheet for Site Engineers*) & `F/HSE/083` (*Performance Appraisal for HSE Staff*)** — `HSE-P-74` §6: Templates & scoring weights absent; kept strictly isolated from AI performance analytics.

---

## 3. Revision, Technical & Format Discrepancies

1. **Uncontrolled Copy Footer Across All 80 PDFs:** Every PDF bears the uncontrolled-copy disclaimer. All 83 files remain `PENDING_CONTROLLED_COPY_VERIFICATION` until verified by an authorized manager/document controller.
2. **`HSE-P-57` Three-Way Revision Conflict:** Filename `rev. 3` vs. Cover `Issue 06 (May 2024)` vs. Running header `Rev 07`.
3. **`HSE-P-19` Date Conflict:** Cover `Issue 05 (Nov. 2024)` vs. Running header `Rev 05 | November 2022`.
4. **`HSE-P-32` & `HSE-P-77` Filename/Body Mismatches:** `P-32` filename `rev. 3` vs. `Rev 04` inside; `P-77` filename `rev. 3` vs. `Rev 02` inside.
5. **`HSE-P-62` Duplicate Files:** `P-62 Vibration Management (rev. 3).pdf` and `... (2).pdf` have identical text (8-second XMP export timestamp difference).
6. **`HSE-P-10` (Rev 04) vs `HSE-P-75` (Rev 03) Technical Conflict:** `HSE-P-10` specifies `18 mm` plywood for hole covers and `1.1 m` top guardrail; `HSE-P-75` specifies `9 mm` plywood and `>= 1.0 m` top guardrail. Both are flagged for Corporate HSE resolution.
7. **Unpaginated Word Files (3 files):** `P-02` (`.docx`), `P-03 rev. 5` (`.docx`), and `P-03 arabic` (`.doc`, no revision/date block) lack fixed PDF pagination and are flagged for controlled PDF conversion before page-level citation.
8. **`HSE-P-04` Risk Matrix Governance Gaps:** `HSE-P-04` Rev 03 defines 4 severity receptors (*People, Assets, Environment, Reputation*) without defining composite multi-receptor aggregation (e.g., worst-case vs. per-receptor), and lacks QRA/LOPA numerical calibration for HAZOP. Deterministic scoring remains disabled until Corporate HSE resolves these rules.
