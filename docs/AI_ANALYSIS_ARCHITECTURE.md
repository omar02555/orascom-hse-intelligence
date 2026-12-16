# ORASCOM HSE INTELLIGENCE — AI Analysis Architecture (`gemini-4-hydrogen`)

---

## 1. SDK, Model & Wire Contract

- **Official SDK**: `google-genai >= 3.8.0` (Python) using the **Interactions API** (`client.interactions.create`).
- **Mandatory Model ID**: `gemini-4-hydrogen` (validated at config load; deprecated models `gemini-2.5-*`, `gemini-2.0-*`, `gemini-1.5-*`, `gemini-4-argon` and unauthorized substitutions are rejected).
- **Generation Configuration**:
  - `thinking_level="high"` by default for complex safety analysis (`"minimal"` and deprecated `thinking_budget`, `temperature`, `top_p`, `top_k` are strictly forbidden).
  - `max_output_tokens=32768`.
  - `store=False` (stateless confidential execution; asynchronous orchestration handled by Celery + Redis).
- **Structured Outputs**: Top-level `response_format={"type": "text", "mime_type": "application/json", "schema": provider_schema(PydanticSchema)}`. Wire schemas strip nested length/item-count keywords (`minLength`, `maxLength`, `minItems`, `maxItems`, `minProperties`, `maxProperties`) to prevent grammar-state HTTP 400 errors, while full strict Pydantic validation (`ConfigDict(extra='forbid')`) runs server-side on `response.output_text`.
- **Authorization Gate**: `GEMINI_EXTERNAL_PROCESSING_AUTHORIZED` (default `False`) blocks external transmission of company photos; `GEMINI_STANDARDS_EXTERNAL_AUTHORIZED` (default `False`) blocks external transmission of confidential procedure excerpts.

---

## 2. Two-Stage Retrieval-First Safety Pipeline (`apps/ai_analysis/`)

```text
[Sanitized EXIF-free JPEG]
        │
        ▼
1. vision_analyzer.py / hazard_detector.py (gemini-4-hydrogen, thinking_level=high)
   - Extracts candidate hazards, anonymous Person A/B PPE states, visual cues
   - Strictly separates:
     (A) Directly Observed Visual Evidence
     (B) Reasonable Safety Inference
     (C) Conditions Unverifiable from a Photograph
   - Never claims structural/electrical/scaffold compliance from appearance
        │
        ▼
2. procedure_retriever.py & standards_retriever.py (Local Postgres + Hybrid BM25/E5)
   - Queries active verified ORASCOM ProcedureExcerpts & StandardClauses
   - Returns top relevant excerpts with revision, page, clause, and obligation tier
        │
        ▼
3. corrective_action_generator.py (gemini-4-hydrogen, minimal excerpt context)
   - Generates >= 5 genuinely distinct, safe corrective options (or explains fewer)
   - Ordered by Hierarchy of Controls (Elimination -> Substitution -> Engineering -> Admin -> PPE)
   - Never suggests non-compliant cost-cutting alternatives
        │
        ▼
4. validators.py (Deterministic Server-Side Citation & Quote Verifier)
   - Verifies every cited (document_code, revision, clause, page, quote) against Postgres
   - Rejects/flags unverified citations; abstains when evidence cannot be verified
        │
        ▼
5. Role-Separated Persistence & DTOs
   - Immutable AIAnalysis + relational DetectedHazard / CorrectiveSolution / AIAnalysisReference
   - Engineer View: practical steps only (citations & internal paths stripped)
   - Manager View: full technical reference trail, confidence, uncertainties, audit log
```

---

## 3. Privacy, Anti-Bias & Before/After Guardrails

- **No Biometrics / Worker Identification**: Prompts and schemas forbid facial recognition, person identification, or inferring employee emotions/personality/disciplinary blame. Visible workers are referenced solely as anonymous `Person A`, `Person B`, etc.
- **Before / After Comparison (`before_after_analyzer.py`)**: Evaluates Original Hazard, Visible Before Condition, Reported Action Taken, Visible After Condition, Differences, Remaining Hazards, New Hazards, Missing Evidence, and Recommended Further Action, outputting one of five bounded statuses (`VISUALLY_ADDRESSED`, `PARTIALLY_ADDRESSED`, `NOT_VISUALLY_ADDRESSED`, `INSUFFICIENT_EVIDENCE`, `FURTHER_PHYSICAL_VERIFICATION_REQUIRED`). Never treats visual comparison as proof of structural strength or regulatory compliance.
