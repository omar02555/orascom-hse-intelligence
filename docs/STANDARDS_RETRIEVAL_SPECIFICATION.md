# ORASCOM Standards Retrieval Specification

---

## 1. Supported Reference Authorities

The retrieval and citation subsystem (`apps/standards` + `apps/company_procedures`) supports structured verification across:
- `OSHA`, `ISO`, `API`, `IEEE`, `IEC`, `NFPA`, `ASME`, `ANSI`, `ILO`
- Applicable **Egyptian Legislation** (e.g., Labor Law / Environmental Law references cited in `HSE-P-57`)
- **ORASCOM Working Procedures** (`HSE-P-01` through `HSE-P-82`)
- **Approved Contractual / Client Requirements** (when uploaded and verified)

---

## 2. Five-Tier Obligation Classification

1. **`MANDATORY_LEGAL`**: Binding statutory and host-country legal requirements.
2. **`CONTRACTUAL`**: Approved project/client contractual HSE specifications.
3. **`COMPANY_PROCEDURE`**: Verified active ORASCOM corporate HSE Working Procedures.
4. **`INTERNATIONAL_STANDARD`**: Consensus engineering and safety standards (`OSHA`, `ISO`, `IEC`, `NFPA`, `API`, `ASME`, `ANSI`, `IEEE`, `ILO`).
5. **`TECHNICAL_GUIDANCE`**: Advisory industry technical guidance.

---

## 3. Licensing, Copyright & Anti-Fabrication Controls

1. **Copyright Compliance**: Copyrighted standards texts are never scraped from the internet or reproduced without authorization. Only verified bibliographic metadata (`authority`, `identifier`, `edition`) and explicitly authorized excerpts are indexed in `StandardClause`.
2. **No Invented Citations**: Gemini is strictly prohibited from guessing clause numbers, page numbers, editions, or verbatim quotations.
3. **Revision Currency Gate**: Company procedures are retrieved **only** when `ProcedureRevision.is_current_active=True` and `verification_status='ACTIVE_CONTROLLED'`. Pending revisions are never surfaced to Engineers or sent to Gemini in production queries.
4. **External Transmission Guard**: Retrieved confidential excerpts are sent to `gemini-4-hydrogen` **only** when `GEMINI_STANDARDS_EXTERNAL_AUTHORIZED=True` (and `GEMINI_EXTERNAL_PROCESSING_AUTHORIZED=True`), capped to the minimal top-ranked excerpts needed.

---

## 4. Retrieval Pipeline & Role Split

- **Step 1**: Hazard perception extracts hazard category + query cues.
- **Step 2**: Hybrid retrieval (Unicode BM25 + `intfloat/multilingual-e5-small` cosine similarity with RRF) fetches candidate `ProcedureExcerpt` and `StandardClause` rows.
- **Step 3**: Grounded corrective action generation (when authorized) cites exact `citation_id` values and contiguous verbatim quotes.
- **Step 4**: Deterministic `validators.py` verifies `citation_id`, `document_code`, `revision`, `page_number`, and substring quote match against PostgreSQL. Failures trigger abstention or downgrade to `UNVERIFIED_REJECTED`.
- **Step 5 (Backend Role Split)**:
  - `HSE_ENGINEER`: Sees practical corrective steps and physical verification checks **only** (clause IDs, editions, page numbers, and internal file paths stripped server-side).
  - `HSE_MANAGER`: Sees complete technical basis, authority, identifier, edition, exact clause, page, ORASCOM procedure/revision, verbatim excerpt, applicability note, and verification status.
