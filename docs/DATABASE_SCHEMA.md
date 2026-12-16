# ORASCOM HSE INTELLIGENCE — Database Schema Specification

All models use **PostgreSQL**, **UUID primary keys** (`uuid.uuid4`), `created_at` / `updated_at` timestamps, explicit foreign-key indexes, and relational tables for queryable findings and citations (reserving `JSONField` strictly for variable raw AI structured payloads).

---

## 1. Entity Relationship Overview

```text
CustomUser (UUID, email unique CI, role: HSE_MANAGER|HSE_ENGINEER, account_status)
 ├── 1:1 EngineerProfile (profile_picture private, total_recorded_activities)
 ├── 1:1 ManagerProfile (profile_picture private)
 ├── 1:N Activity (engineer FK, activity_type, status, optional_location_text)
 │    ├── 1:N ActivityMedia (kind: OBSERVATION|NEAR_MISS|BEFORE|AFTER, sha256, immutable)
 │    ├── 1:N ActivityRevision (revision_no, changed_by, reason, snapshot)
 │    ├── 0..1 NearMissReport (what_happened, potential_consequences, immediate_action)
 │    ├── 1:N AIAnalysis (model_id='gemini-4-hydrogen', thinking_level, raw_payload, immutable)
 │    │    ├── 1:N DetectedHazard (category, hazard_name, visual_evidence, inference, unverifiable)
 │    │    ├── 1:N CorrectiveSolution (option_index, control_tier, steps, manager_only_refs)
 │    │    └── 1:N AIAnalysisReference (obligation_tier, standard_clause FK, procedure_excerpt FK, verified)
 │    ├── 1:N SelectedCorrectiveAction (solution FK, action_taken, selected_by)
 │    ├── 0..1 BeforeAfterComparison (before_media FK, after_media FK, ai_assessment)
 │    └── 1:N ManagerReview (reviewer FK, decision, comments, verified_closed_at)
 ├── 1:N EngineerPerformanceSnapshot (period_start, period_end, metrics, summary)
 │    └── 1:N PerformanceInsight (insight_type, supporting_activity_ids, confidence, manager_override)
 ├── 1:N RiskAssessment / HazidStudy / HazopStudy (owner FK)
 └── 1:N Notification & AuditLog
```

---

## 2. Core Relational Tables

### 2.1 `accounts` & `profiles`
- **`accounts_customuser`**: `id (UUID PK)`, `email (EmailField, case-insensitive unique index)`, `full_name`, `role (HSE_MANAGER | HSE_ENGINEER)`, `account_status (ACTIVE | SUSPENDED)`, `is_active`, `is_staff`, `must_change_password (bool, default=True)`, `password_changed_at`, `created_by_id (FK self, nullable)`, `suspended_at`, `suspended_reason`, `last_login`, `created_at`, `updated_at`. *Explicitly absent: `employee_id`, `project_id`, `site_id`, `zone_id`.*
- **`accounts_loginattempt`**: `id (BigAutoField)`, `email_normalized (db_index)`, `ip_address`, `attempted_at (db_index)`.
- **`profiles_engineerprofile`**: `id (UUID PK)`, `user_id (OneToOne CustomUser)`, `profile_picture (private storage path)`, `total_recorded_activities (int >= 0)`, `created_at`, `updated_at`.
- **`profiles_managerprofile`**: `id (UUID PK)`, `user_id (OneToOne CustomUser)`, `profile_picture (private storage path)`, `created_at`, `updated_at`.

### 2.2 `observations`, `near_miss` & `activity_history` (Phases B–C)
- **`observations_activity`**: `id (UUID PK)`, `engineer_id (FK CustomUser)`, `activity_type (PHOTO_ANALYSIS | NEAR_MISS | BEFORE_AFTER)`, `status (DRAFT | UPLOADED | PROCESSING | ANALYSIS_COMPLETED | NEEDS_CLARIFICATION | MANAGER_REVIEW_REQUIRED | ACTION_RECORDED | VERIFIED | CLOSED)`, `title`, `description`, `work_location_text (optional free-text)`, `created_at`, `updated_at`. Indexes on `(engineer_id, -created_at)` and `(activity_type, status)`.
- **`observations_activitymedia`**: `id (UUID PK)`, `activity_id (FK Activity)`, `media_role (PRIMARY | BEFORE | AFTER | EVIDENCE)`, `file_path (PrivateMediaStorage)`, `sha256 (char 64)`, `mime_type`, `width`, `height`, `is_immutable (bool=True)`, `uploaded_at`.
- **`activity_history_activityrevision`**: `id (UUID PK)`, `activity_id (FK Activity)`, `revision_number (int)`, `revised_by_id (FK CustomUser)`, `reason (TextField)`, `previous_state (JSONField)`, `new_state (JSONField)`, `created_at`. Unique `(activity_id, revision_number)`.

### 2.3 `ai_analysis` (Phase B)
- **`ai_analysis_aianalysis`**: `id (UUID PK)`, `activity_id (FK Activity)`, `model_id (char, default='gemini-4-hydrogen')`, `thinking_level (char, default='high')`, `interaction_id`, `status`, `overall_summary`, `confidence_level`, `uncertainties (JSONField)`, `raw_structured_output (JSONField)`, `is_immutable (bool=True)`, `analyzed_at`, `created_at`.
- **`ai_analysis_detectedhazard`**: `id (UUID PK)`, `analysis_id (FK AIAnalysis)`, `hazard_name`, `hazard_category`, `directly_observed_evidence`, `reasonable_safety_inference`, `unverifiable_conditions`, `image_region`, `why_dangerous`, `potential_consequences`, `missing_controls`, `immediate_actions`, `verification_requirements`, `confidence_level`, `uncertainties`.
- **`ai_analysis_correctivesolution`**: `id (UUID PK)`, `analysis_id (FK AIAnalysis)`, `hazard_id (FK DetectedHazard, nullable)`, `option_order (int)`, `solution_title`, `control_category (ELIMINATION | SUBSTITUTION | ENGINEERING | ADMINISTRATIVE | TEMPORARY_RISK_REDUCTION | LONG_TERM_PREVENTIVE | PPE)`, `hierarchy_rank (1..5)`, `action_steps`, `required_materials`, `implementation_method`, `expected_safety_benefit`, `limitations`, `relative_cost_level`, `implementation_difficulty`, `permanence (TEMPORARY | PERMANENT)`, `additional_verification_needed`.
- **`ai_analysis_aianalysisreference`**: `id (UUID PK)`, `analysis_id (FK AIAnalysis)`, `solution_id (FK CorrectiveSolution, nullable)`, `obligation_tier`, `standard_clause_id (FK StandardClause, nullable)`, `procedure_excerpt_id (FK ProcedureExcerpt, nullable)`, `applicability_explanation`, `verification_status (VERIFIED | UNVERIFIED_REJECTED)`, `quote_verified (bool)`.

### 2.4 `standards` & `company_procedures` (Phase B)
- **`standards_standardsreference`**: `id (UUID PK)`, `authority (OSHA | ISO | API | IEEE | IEC | NFPA | ASME | ANSI | ILO | EGYPTIAN_LAW | CONTRACTUAL)`, `identifier`, `title`, `edition`, `obligation_tier`, `verification_status`, `copyright_restricted (bool)`.
- **`standards_standardclause`**: `id (UUID PK)`, `standard_id (FK StandardsReference)`, `clause_number`, `page_number`, `heading`, `excerpt_text`, `search_vector`.
- **`company_procedures_companyprocedure`**: `id (UUID PK)`, `document_code (unique, e.g., HSE-P-04)`, `title`, `department`, `applicable_activities`, `language`, `classification`.
- **`company_procedures_procedurerevision`**: `id (UUID PK)`, `procedure_id (FK CompanyProcedure)`, `revision_label`, `issue_date`, `source_filename`, `sha256`, `page_count`, `verification_status (PENDING_CONTROLLED_COPY_VERIFICATION | ACTIVE_CONTROLLED | SUPERSEDED | FLAGGED_DISCREPANCY)`, `is_current_active (bool, default=False)`, `verified_by_id (FK CustomUser, nullable)`, `verified_at`.
- **`company_procedures_procedureexcerpt`**: `id (UUID PK)`, `revision_id (FK ProcedureRevision)`, `page_number`, `section_heading`, `clause_number`, `content`, `content_sha256`, `embedding_vector`, `is_unreadable_flagged (bool)`.

### 2.5 `performance`, `risk_assessment`, `hazid`, `hazop`, `audit`, `notifications`
- **`audit_auditlog`**: `id (UUID PK)`, `actor_id (FK CustomUser, nullable)`, `actor_email`, `actor_role`, `action`, `target_type`, `target_id`, `ip_address`, `metadata (JSONField, sanitized)`, `created_at`. Database/ORM append-only protection.
- **`notifications_notification`**: `id (UUID PK)`, `recipient_id (FK CustomUser)`, `title`, `message`, `link_url`, `is_read`, `created_at`.
- **Migrated Technical Modules (Phase E)**: `RiskMatrixConfig` (seeded with `HSE-P-04` Rev 03 in `PENDING_CONTROLLED_COPY_VERIFICATION`), `RiskAssessment`, `RiskAssessmentHazard`, `HazidStudy`, `HazidHazard`, `HazopStudy`, `HazopNode`, `HazopDeviation`.
