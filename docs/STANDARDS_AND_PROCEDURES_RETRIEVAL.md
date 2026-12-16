# ORASCOM HSE INTELLIGENCE — Standards & Procedures Retrieval Architecture

---

## 1. Dual-Corpus Knowledge Architecture

1. **ORASCOM Company Procedures (`apps/company_procedures`)**:
   - Local repository: `source_documents/orascom/working_procedures/` (83 files: 80 PDFs across 1,132 pages, 2 `.docx`, 1 `.doc`).
   - Every revision starts as `PENDING_CONTROLLED_COPY_VERIFICATION` per `HSE-P-80`. Filename revision tokens never override verified internal approval tables.
   - Only revisions explicitly promoted to `ACTIVE_CONTROLLED` by an authorized `HSE_MANAGER` participate in production AI grounding (Managers may run local-only pending previews without invoking Gemini).
2. **Verified International & Statutory References (`apps/standards`)**:
   - Supports `OSHA`, `ISO`, `API`, `IEEE`, `IEC`, `NFPA`, `ASME`, `ANSI`, `ILO`, Egyptian legislation, and approved contractual requirements.
   - Respects copyright: licensed/copyrighted full standards texts are never scraped or reproduced without authorization; only verified metadata and authorized excerpts are stored.

---

## 2. Five-Tier Obligation Hierarchy

Every retrieved or cited reference is classified into one of five tiers:
1. `MANDATORY_LEGAL` — Applicable statutory/Egyptian legislation.
2. `CONTRACTUAL` — Approved client/contractual requirements.
3. `COMPANY_PROCEDURE` — Verified current ORASCOM Working Procedures.
4. `INTERNATIONAL_STANDARD` — Consensus codes (`ISO`, `IEC`, `OSHA`, `NFPA`, `API`, `ASME`, `ANSI`, `IEEE`, `ILO`).
5. `TECHNICAL_GUIDANCE` — Advisory best practice.

---

## 3. Hybrid Retrieval & Citation Verification Engine

1. **Unicode Lexical BM25 (`retrieval.py`)**: Supports both English and Arabic queries (`re.findall(r'[^\W_]+', text.lower(), re.UNICODE)`), crucial for Egyptian legal references and Arabic procedure `HSE-P-03 (AR)`.
2. **Local Semantic Vector Search (`intfloat/multilingual-e5-small` + `pgvector`)**: Runs locally on CPU/Postgres without external embedding API keys; keys cached vectors by `content_sha256` + model ID so stale or superseded revisions are excluded automatically.
3. **Reciprocal Rank Fusion (RRF)**: Combines semantic similarity (conservative threshold) with BM25 lexical rank and hazard-topic boost, capping per-page duplicates to diversify retrieved evidence.
4. **Server-Side Citation Validator (`validators.py`)**: Confirms that every AI-cited `document_code`, `revision`, `clause_number`, `page_number`, and verbatim quote matches the retrieved PostgreSQL excerpt. Any mismatch triggers abstention/downgrade rather than surfacing an unverified citation.
5. **Role-Based Presentation**:
   - **HSE Engineer**: Receives actionable practical corrective steps only.
   - **HSE Manager**: Receives full authority, identifier, edition, exact clause, page, ORASCOM procedure & revision, verbatim excerpt, applicability note, and verification status.
