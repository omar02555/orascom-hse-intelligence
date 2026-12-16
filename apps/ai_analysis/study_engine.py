"""12-Stage Autonomous AI Engineering Study Pipeline for HAZID, HAZOP, and Risk Assessment."""

from __future__ import annotations

import json
import logging
from io import BytesIO
from typing import Any

from django.db import transaction

from apps.ai_analysis.client import GeminiHydrogenClient
from apps.ai_analysis.progress import set_analysis_progress
from apps.company_procedures.models import ProcedureExcerpt
from apps.hazid.models import HazidHazard, HazidStudy
from apps.hazop.models import HazopDeviation, HazopNode, HazopStudy
from apps.risk_assessment.engine import (
    evaluate_study_risk,
    get_or_create_corporate_6x6_matrix,
    get_or_create_default_matrix,
)
from apps.risk_assessment.models import (
    RiskAssessment,
    RiskAssessmentHazard,
    RiskMatrixConfig,
    StudySupportingDocument,
    StudyWorkflowStatus,
)
from apps.station_diagrams.models import StationDiagram

from .study_prompts import (
    build_hazid_prompt,
    build_hazop_prompt,
    build_qc_prompt,
    build_risk_assessment_prompt,
)
from .study_schemas import (
    HazidStudyOutputSchema,
    HazopStudyOutputSchema,
    RiskAssessmentOutputSchema,
    StudyQCValidationSchema,
)

logger = logging.getLogger(__name__)

UNVERIFIED_CONTROL_TEXT = "Not verified from supplied evidence — site confirmation required."
UNVERIFIED_ACTION_SUFFIX = "Suggested responsible function — confirmation required."


def _progress(
    key: str,
    pct: int,
    en: str,
    ar: str,
    state: str = "RUNNING",
    error: str = "",
    study_obj: Any = None,
) -> None:
    payload = {
        "state": state,
        "percent": pct,
        "stage_label": en,
        "stage_label_ar": ar,
        "error": error,
    }
    if key:
        set_analysis_progress(
            key,
            percent=pct,
            stage_label=en,
            stage_label_ar=ar,
            state=state,
            indeterminate_stage=False,
            error=error,
        )
    if study_obj is not None and hasattr(study_obj, "qc_validation_report"):
        try:
            qc = dict(study_obj.qc_validation_report or {})
            qc["_progress"] = payload
            if error:
                qc["qc_summary"] = f"Generation error: {error}"
            study_obj.qc_validation_report = qc
            study_obj.save(update_fields=["qc_validation_report"])
        except Exception:
            pass


def _run_deterministic_qc(study_type: str, parsed_output: Any, has_docs: bool) -> dict[str, Any]:
    """Run deterministic Stage-10 consistency, duplicate, and safeguard QC checks in Python."""
    if study_type == "HAZID":
        items = list(parsed_output.hazards)
        names = [(r.hazard_description or "").strip().lower()[:90] for r in items]
        ctrl_getter = lambda r: r.existing_controls
        sev_pair = lambda r: (r.initial_severity, r.residual_severity)
        loc_getter = lambda r: r.source_location
        party_getter = lambda r: r.action_party
    elif study_type == "HAZOP":
        items = list(parsed_output.deviations)
        names = [f"{r.node_id}:{r.deviation}".strip().lower()[:90] for r in items]
        ctrl_getter = lambda r: "; ".join(r.existing_safeguards or [])
        sev_pair = lambda r: (r.initial_severity, r.residual_severity)
        loc_getter = lambda r: r.supporting_pid_ref or r.node_id
        party_getter = lambda r: r.action_party
    else:
        items = list(parsed_output.scenarios)
        names = [(r.potential_hazard or "").strip().lower()[:90] for r in items]
        ctrl_getter = lambda r: r.existing_controls
        sev_pair = lambda r: (r.initial_severity, r.residual_severity)
        loc_getter = lambda r: r.location or r.activity_step
        party_getter = lambda r: r.action_party

    duplicate_count = max(0, len(names) - len(set(names)))
    unsupported_flags: list[str] = []
    severity_warnings: list[str] = []
    missing_refs: list[str] = []

    for idx, item in enumerate(items, start=1):
        ctrl = (ctrl_getter(item) or "").strip()
        if not has_docs and ctrl and "not verified" not in ctrl.lower():
            unsupported_flags.append(f"Row {idx}: existing control requires documentary verification.")
        init_s, res_s = sev_pair(item)
        if res_s < init_s:
            severity_warnings.append(
                f"Row {idx}: residual severity ({res_s}) reduced below initial ({init_s}) — verify physical elimination/substitution."
            )
        if not (loc_getter(item) or "").strip():
            missing_refs.append(f"Row {idx}: missing location or P&ID reference.")
        if not (party_getter(item) or "").strip():
            missing_refs.append(f"Row {idx}: missing action party.")

    if not has_docs:
        missing_refs.append("No uploaded study documents attached; existing controls marked for site confirmation.")

    passed = duplicate_count == 0 and len(unsupported_flags) == 0
    qc_summary = (
        f"Deterministic QC audited {len(items)} rows: {duplicate_count} duplicate(s), "
        f"{len(severity_warnings)} severity-reduction notice(s). Independent engineering review required before approval."
    )
    return {
        "passed": passed,
        "duplicate_count": duplicate_count,
        "unsupported_control_flags": unsupported_flags[:10],
        "severity_reduction_warnings": severity_warnings[:10],
        "missing_context_or_refs": missing_refs[:10],
        "qc_summary": qc_summary,
    }


def _extract_document_text(doc: StudySupportingDocument) -> tuple[str, int, str]:
    """Extract readable text from PDF, DOCX, or plain text supporting documents."""
    name = (doc.original_filename or "").lower()
    try:
        doc.file.open("rb")
        raw = doc.file.read()
    finally:
        try:
            doc.file.close()
        except Exception:
            pass

    if name.endswith(".pdf"):
        try:
            from pypdf import PdfReader

            reader = PdfReader(BytesIO(raw))
            pages_txt = []
            for idx, page in enumerate(reader.pages[:25], start=1):
                txt = (page.extract_text() or "").strip()
                if txt:
                    pages_txt.append(f"[Page {idx}]\n{txt[:2500]}")
            combined = "\n\n".join(pages_txt)
            status = "EXTRACTED" if combined.strip() else "SCANNED_OR_EMPTY"
            return combined[:18000], len(reader.pages), status
        except Exception as exc:
            logger.warning("PDF extraction fallback for %s: %s", doc.original_filename, exc)
            return "", 0, "EXTRACTION_FAILED"

    if name.endswith(".docx"):
        try:
            import docx

            document = docx.Document(BytesIO(raw))
            text = "\n".join(p.text for p in document.paragraphs if p.text.strip())
            return text[:18000], 1, "EXTRACTED" if text.strip() else "EMPTY"
        except Exception as exc:
            logger.warning("DOCX extraction failed for %s: %s", doc.original_filename, exc)
            return "", 0, "EXTRACTION_FAILED"

    if name.endswith((".txt", ".csv", ".md", ".json")):
        decoded = raw.decode("utf-8", errors="ignore")
        return decoded[:18000], 1, "EXTRACTED" if decoded.strip() else "EMPTY"

    if name.endswith((".png", ".jpg", ".jpeg", ".webp")):
        return f"[Image attachment: {doc.original_filename} ({doc.get_doc_category_display()})]", 1, "IMAGE_ATTACHED"

    return "", 0, "UNSUPPORTED_FORMAT"


def _collect_image_bytes(docs: list[StudySupportingDocument]) -> list[bytes]:
    images: list[bytes] = []
    for doc in docs[:3]:
        name = (doc.original_filename or "").lower()
        if name.endswith((".png", ".jpg", ".jpeg", ".webp")):
            try:
                doc.file.open("rb")
                images.append(doc.file.read())
            except Exception:
                pass
            finally:
                try:
                    doc.file.close()
                except Exception:
                    pass
    return images


def _retrieve_procedures_and_pid_context(query_text: str, selected_diagram_id: str | None = None) -> str:
    """Retrieve verified local company procedure excerpts and Station P&IDs."""
    from django.db.models import Q

    chunks: list[str] = []
    diagrams_qs = StationDiagram.objects.all()
    if selected_diagram_id:
        selected = list(diagrams_qs.filter(id=selected_diagram_id))
        others = list(diagrams_qs.exclude(id=selected_diagram_id)[:4])
        diagrams = selected + others
    else:
        diagrams = list(diagrams_qs[:6])

    if diagrams:
        chunks.append("REPOSITORY P&ID & LOCATION DRAWINGS (Use ONLY verified drawing numbers, revisions, pages, and tags below; do NOT invent tags):")
        for d in diagrams:
            tags = ", ".join((d.equipment_tags or [])[:12])
            chunks.append(
                f"- P&ID Drawing: {d.drawing_number} | Rev: {d.revision} | Page: {d.pdf_page_number} | "
                f"Physical Location/Floor: {d.floor} ({d.location_tag}) | Title: {d.title_en} | Tags: {tags}"
            )

    keywords = [w.strip(",.;:()").lower() for w in query_text.split() if len(w.strip(",.;:()")) >= 4][:8]
    q_filter = Q()
    for kw in keywords:
        q_filter |= (
            Q(content__icontains=kw)
            | Q(section_heading__icontains=kw)
            | Q(revision__procedure__title__icontains=kw)
        )

    base_qs = ProcedureExcerpt.objects.select_related("revision__procedure").filter(
        revision__is_current_active=True
    )
    excerpts = list((base_qs.filter(q_filter) if q_filter else base_qs)[:8])
    if not excerpts:
        excerpts = list(base_qs[:4])

    if excerpts:
        chunks.append("\nVERIFIED ACTIVE ORASCOM WORKING PROCEDURES:")
        for ex in excerpts:
            rev = ex.revision
            proc = rev.procedure
            chunks.append(
                f"- {proc.document_code} | {proc.title} | Rev {rev.revision_label} ({rev.verification_status}) "
                f"| Page {ex.page_number} | Clause/Section: {ex.clause_number or ex.section_heading or 'N/A'} "
                f"| Excerpt: {ex.content[:300]}"
            )
    else:
        chunks.append(
            "\nORASCOM WORKING PROCEDURES STATUS:\n"
            "No applicable ORASCOM Working Procedure was verified in the available document repository."
        )
    return "\n".join(chunks)


def _normalize_existing_controls(text: str, has_docs: bool) -> str:
    cleaned = (text or "").strip()
    if not cleaned:
        return UNVERIFIED_CONTROL_TEXT
    if not has_docs and "not verified" not in cleaned.lower():
        return f"{cleaned} — ({UNVERIFIED_CONTROL_TEXT})"
    return cleaned


def _normalize_action_party(party: str) -> str:
    cleaned = (party or "").strip() or "Engineering"
    if "confirmation required" not in cleaned.lower():
        return f"{cleaned} — {UNVERIFIED_ACTION_SUFFIX}"
    return cleaned


def run_autonomous_study_generation(
    *,
    study_type: str,
    study_obj: HazidStudy | HazopStudy | RiskAssessment,
    progress_key: str,
    matrix_choice: str = "5x5",
    selected_diagram_id: str | None = None,
    client: GeminiHydrogenClient | None = None,
) -> dict[str, Any]:
    """Execute the 12-stage observable AI pipeline and persist validated results atomically."""
    try:
        # Stage 1: Input Validation
        _progress(progress_key, 8, "Stage 1/12: Validating study scope & design inputs", "المرحلة 1/12: التحقق من مدخلات الدراسة", study_obj=study_obj)
        title = study_obj.title
        purpose = getattr(study_obj, "purpose", "") or ""
        if study_type == "HAZOP":
            scope = f"{getattr(study_obj, 'scope_in', '')} {getattr(study_obj, 'scope_out', '')}".strip()
        else:
            scope = getattr(study_obj, "scope", "") or getattr(study_obj, "description", "")
        design_params = getattr(study_obj, "process_design_parameters", "") or ""

        # Stage 2: Document Extraction
        _progress(progress_key, 16, "Stage 2/12: Extracting uploaded P&IDs & technical documents", "المرحلة 2/12: استخراج نصوص الرسومات والمستندات", study_obj=study_obj)
        docs = list(
            StudySupportingDocument.objects.filter(
                study_type=study_type,
                study_id=study_obj.id,
            )
        )
        doc_texts: list[str] = []
        docs_meta: list[dict[str, Any]] = []
        for doc in docs:
            txt, pages, status = _extract_document_text(doc)
            doc.extracted_text = txt
            doc.page_count = pages
            doc.extraction_status = status
            doc.save(update_fields=["extracted_text", "page_count", "extraction_status"])
            docs_meta.append({
                "filename": doc.original_filename,
                "category": doc.get_doc_category_display(),
                "pages": pages,
                "status": status,
            })
            if txt:
                doc_texts.append(f"=== {doc.original_filename} ({doc.get_doc_category_display()}) ===\n{txt}")
        docs_context = "\n\n".join(doc_texts)
        images_bytes = _collect_image_bytes(docs)

        # Stage 3: Process & Equipment Understanding
        _progress(progress_key, 25, "Stage 3/12: Analyzing process & equipment boundaries", "المرحلة 3/12: تحليل العمليات والمعدات", study_obj=study_obj)
        matrix: RiskMatrixConfig = (
            get_or_create_corporate_6x6_matrix() if matrix_choice == "6x6" else get_or_create_default_matrix()
        )
        grid_dim = 6 if matrix_choice == "6x6" else 5

        # Stage 4 & 5 & 6: Hazard/Node Identification + Scenario Generation + Safeguard Retrieval
        _progress(progress_key, 42, "Stage 4-6/12: Retrieving safeguards & generating technical scenarios", "المرحلة 4-6/12: استرجاع الضوابط وتوليد السيناريوهات الهندسية", study_obj=study_obj)
        loc_text = getattr(study_obj, "location", "") or ""
        procedures_context = _retrieve_procedures_and_pid_context(
            f"{title} {scope} {design_params} {loc_text}",
            selected_diagram_id=selected_diagram_id,
        )

        ai_client = client or GeminiHydrogenClient()
        system_instruction = (
            "You are ORASCOM HSE Intelligence Principal Process Safety Architect. "
            "Never fabricate existing safeguards, P&ID tags, clause numbers, or employee names. "
            "Output strictly valid JSON matching the schema."
        )

        if study_type == "HAZID":
            prompt = build_hazid_prompt(title, purpose, scope, design_params, docs_context, procedures_context, grid_dim)
            schema_cls = HazidStudyOutputSchema
        elif study_type == "HAZOP":
            prompt = build_hazop_prompt(title, purpose, scope, design_params, docs_context, procedures_context, grid_dim)
            schema_cls = HazopStudyOutputSchema
        else:
            prompt = build_risk_assessment_prompt(title, purpose, scope, design_params, docs_context, procedures_context, grid_dim)
            schema_cls = RiskAssessmentOutputSchema

        # Stage 7-9: AI Generation & Deterministic Risk Matrix Evaluation
        _progress(progress_key, 66, "Stage 7-9/12: Evaluating initial & residual risk on matrix", "المرحلة 7-9/12: تقييم المخاطر الأولية والمتبقية", study_obj=study_obj)
        parsed_output, _resp_id = ai_client.create_structured_interaction(
            system_instruction=system_instruction,
            prompt_text=prompt,
            response_schema=schema_cls,
            images_jpeg=images_bytes or None,
            includes_confidential_standards=False,
            purpose=f"Autonomous {study_type} Study Generation",
        )

        # Stage 10: Technical Consistency Validation (QC — deterministic Python audit)
        _progress(progress_key, 86, "Stage 10/12: Running technical consistency & QC audit", "المرحلة 10/12: فحص الجودة والاتساق الفني", study_obj=study_obj)
        has_docs = bool(docs)
        qc_dict = _run_deterministic_qc(study_type, parsed_output, has_docs)

        # Stage 11 & 12: Report Metadata & Atomic Database Persistence
        _progress(progress_key, 95, "Stage 11-12/12: Persisting validated study register to database", "المرحلة 11-12/12: حفظ سجل الدراسة في قاعدة البيانات", study_obj=study_obj)
        assumptions = list(parsed_output.assumptions_and_limitations or [])
        if not has_docs:
            assumptions.insert(0, "No supporting P&ID/process documents uploaded; existing site safeguards require field verification.")
        if not matrix.production_scoring_active:
            assumptions.append("Risk scores are provisional pending HSE Manager activation of the approved company Risk Matrix.")

        used_model = getattr(ai_client, "last_used_model_id", ai_client.settings.model_id)
        qc_dict["_progress"] = {
            "state": "COMPLETED",
            "percent": 100,
            "stage_label": "Study generation complete — Technical review required",
            "stage_label_ar": "اكتمل إعداد الدراسة — يتطلب المراجعة الفنية",
            "error": "",
        }
        with transaction.atomic():
            if study_type == "HAZID":
                _persist_hazid(study_obj, parsed_output, matrix, docs_meta, assumptions, qc_dict, has_docs, used_model)
            elif study_type == "HAZOP":
                _persist_hazop(study_obj, parsed_output, matrix, docs_meta, assumptions, qc_dict, has_docs, used_model)
            else:
                _persist_risk_assessment(study_obj, parsed_output, matrix, docs_meta, assumptions, qc_dict, has_docs, used_model)

        _progress(progress_key, 100, "Study generation complete — Technical review required", "اكتمل إعداد الدراسة — يتطلب المراجعة الفنية", state="COMPLETED", study_obj=study_obj)
        return {"status": "COMPLETED", "qc": qc_dict}

    except Exception as exc:
        logger.exception("Autonomous %s study generation failed: %s", study_type, exc)
        if hasattr(study_obj, "study_status"):
            study_obj.study_status = StudyWorkflowStatus.REQUIRES_REVISION
            study_obj.save(update_fields=["study_status"])
        _progress(progress_key, 100, "Study generation failed", "تعذر إكمال الدراسة", state="FAILED", error=str(exc), study_obj=study_obj)
        raise


def _persist_hazid(
    study: HazidStudy,
    out: HazidStudyOutputSchema,
    matrix: RiskMatrixConfig,
    docs_meta: list[dict[str, Any]],
    assumptions: list[str],
    qc_dict: dict[str, Any],
    has_docs: bool,
    model_id: str,
) -> None:
    study.hazards.all().delete()
    study.executive_summary = out.executive_summary
    study.material_hazard_data = out.material_hazard_data or study.material_hazard_data
    study.key_instrument_list = out.key_instrument_list or study.key_instrument_list
    study.study_status = StudyWorkflowStatus.GENERATED_REVIEW_REQUIRED
    study.ai_model_id = model_id
    study.assumptions_and_limitations = assumptions
    study.source_documents_meta = docs_meta
    study.qc_validation_report = qc_dict
    study.save()

    for idx, row in enumerate(out.hazards, start=1):
        i_ev = evaluate_study_risk(row.initial_likelihood, row.initial_severity, matrix)
        c_ev = evaluate_study_risk(row.current_likelihood, row.current_severity, matrix)
        r_ev = evaluate_study_risk(row.residual_likelihood, row.residual_severity, matrix)
        HazidHazard.objects.create(
            study=study,
            h_no=row.h_no or f"H-{idx:03d}",
            guideword=row.guideword[:120],
            hazard_category=row.hazard_category[:120],
            hazard_description=row.hazard_description,
            source_location=row.source_location[:250],
            company_specific_source=row.company_specific_source[:250],
            possible_causes=row.possible_causes,
            top_event=row.top_event[:250],
            consequences=row.consequences,
            worst_credible_consequence=row.worst_credible_consequence,
            assess_for=row.assess_for[:120],
            mah=row.mah,
            existing_controls=_normalize_existing_controls(row.existing_controls, has_docs),
            barrier_type=row.barrier_type[:120],
            recommendations=row.recommendations,
            isd_opportunities=row.isd_opportunities,
            risk_scoring_status=i_ev.scoring_status,
            initial_likelihood=i_ev.likelihood,
            initial_severity=i_ev.severity,
            initial_ranking=f"{i_ev.score} ({i_ev.band_code})",
            initial_risk_level=i_ev.band_label[:64],
            current_likelihood=c_ev.likelihood,
            current_severity=c_ev.severity,
            current_ranking=f"{c_ev.score} ({c_ev.band_code})",
            current_risk_level=c_ev.band_label[:64],
            residual_likelihood=r_ev.likelihood,
            residual_severity=r_ev.severity,
            residual_ranking=f"{r_ev.score} ({r_ev.band_code})",
            residual_risk_level=r_ev.band_label[:64],
            action_party=_normalize_action_party(row.action_party)[:150],
            remarks_evidence=row.remarks_evidence,
            evidence_classification=row.evidence_classification,
        )


def _persist_hazop(
    study: HazopStudy,
    out: HazopStudyOutputSchema,
    matrix: RiskMatrixConfig,
    docs_meta: list[dict[str, Any]],
    assumptions: list[str],
    qc_dict: dict[str, Any],
    has_docs: bool,
    model_id: str,
) -> None:
    study.deviations.all().delete()
    study.nodes.all().delete()
    study.study_description = out.executive_summary
    study.pnid_equipment = out.pnid_equipment or study.pnid_equipment
    study.pnid_control_loops = out.pnid_control_loops or study.pnid_control_loops
    study.study_status = StudyWorkflowStatus.GENERATED_REVIEW_REQUIRED
    study.ai_model_id = model_id
    study.assumptions_and_limitations = assumptions
    study.source_documents_meta = docs_meta
    study.qc_validation_report = qc_dict
    study.save()

    node_map: dict[str, HazopNode] = {}
    for n in out.nodes:
        node_obj = HazopNode.objects.create(
            study=study,
            node_id=n.node_id[:32],
            description=n.description[:300],
            boundary_from=n.boundary_from[:200],
            boundary_to=n.boundary_to[:200],
            operating_mode=n.operating_mode[:100],
            design_intent=n.design_intent,
            expected_operating_conditions=n.expected_operating_conditions,
            drawing_number=n.drawing_number[:120],
            drawing_revision=n.drawing_revision[:64],
            page_number=n.page_number[:32],
        )
        node_map[n.node_id] = node_obj

    for idx, dev in enumerate(out.deviations, start=1):
        node_obj = node_map.get(dev.node_id) or next(iter(node_map.values()), None)
        i_ev = evaluate_study_risk(dev.initial_likelihood, dev.initial_severity, matrix)
        c_ev = evaluate_study_risk(dev.current_likelihood, dev.current_severity, matrix)
        r_ev = evaluate_study_risk(dev.residual_likelihood, dev.residual_severity, matrix)
        safeguards = dev.existing_safeguards if has_docs and dev.existing_safeguards else [UNVERIFIED_CONTROL_TEXT]
        HazopDeviation.objects.create(
            study=study,
            node=node_obj,
            node_id_label=(node_obj.node_id if node_obj else dev.node_id)[:32],
            node_description=(node_obj.description if node_obj else dev.node_id)[:300],
            deviation_id=dev.deviation_id or f"D-{idx:03d}",
            parameter=dev.parameter[:80],
            guideword=dev.guideword[:80],
            deviation=dev.deviation[:160],
            design_intent=dev.design_intent,
            causes=dev.causes,
            assess_for=dev.assess_for[:120],
            consequences_unmitigated=dev.consequences_unmitigated,
            mah_candidate=dev.mah_candidate,
            existing_safeguards=safeguards,
            recommendations=dev.recommendations,
            additional_safeguards=dev.additional_safeguards,
            risk_scoring_status=i_ev.scoring_status,
            initial_risk={"likelihood": i_ev.likelihood, "severity": i_ev.severity, "risk": i_ev.score, "level": i_ev.band_label},
            current_risk={"likelihood": c_ev.likelihood, "severity": c_ev.severity, "risk": c_ev.score, "level": c_ev.band_label},
            residual_risk={"likelihood": r_ev.likelihood, "severity": r_ev.severity, "risk": r_ev.score, "level": r_ev.band_label},
            action_party=_normalize_action_party(dev.action_party)[:150],
            supporting_pid_ref=dev.supporting_pid_ref[:150],
            page_number=dev.page_number[:32],
            evidence_assumptions=dev.evidence_assumptions,
            remarks=dev.remarks,
            evidence_classification=dev.evidence_classification,
        )


def _persist_risk_assessment(
    study: RiskAssessment,
    out: RiskAssessmentOutputSchema,
    matrix: RiskMatrixConfig,
    docs_meta: list[dict[str, Any]],
    assumptions: list[str],
    qc_dict: dict[str, Any],
    has_docs: bool,
    model_id: str,
) -> None:
    study.hazards.all().delete()
    study.description = out.executive_summary
    study.matrix_config = matrix
    study.study_status = StudyWorkflowStatus.GENERATED_REVIEW_REQUIRED
    study.ai_model_id = model_id
    study.assumptions_and_limitations = assumptions
    study.source_documents_meta = docs_meta
    study.qc_validation_report = qc_dict
    study.save()

    for idx, row in enumerate(out.scenarios, start=1):
        i_ev = evaluate_study_risk(row.initial_likelihood, row.initial_severity, matrix)
        r_ev = evaluate_study_risk(row.residual_likelihood, row.residual_severity, matrix)
        RiskAssessmentHazard.objects.create(
            assessment=study,
            risk_ref_no=row.risk_ref_no or f"#{idx}",
            activity_step=row.activity_step[:250],
            potential_hazard=row.potential_hazard,
            location=(row.location or study.location)[:200],
            who_might_be_harmed=row.who_might_be_harmed[:250],
            causes=row.causes,
            consequences=row.consequences,
            existing_controls=_normalize_existing_controls(row.existing_controls, has_docs),
            recommended_control="\n".join(row.proposed_controls_with_standards),
            proposed_controls_with_standards=row.proposed_controls_with_standards,
            risk_scoring_status=i_ev.scoring_status,
            unmitigated_likelihood=i_ev.likelihood,
            unmitigated_severity=i_ev.severity,
            unmitigated_score=i_ev.score,
            unmitigated_band=i_ev.band_label[:32],
            initial_likelihood_label=i_ev.likelihood_label[:64],
            initial_severity_label=i_ev.severity_label[:64],
            controlled_likelihood=r_ev.likelihood,
            controlled_severity=r_ev.severity,
            controlled_score=r_ev.score,
            controlled_band=r_ev.band_label[:32],
            residual_likelihood_label=r_ev.likelihood_label[:64],
            residual_severity_label=r_ev.severity_label[:64],
            action_party=_normalize_action_party(row.action_party)[:150],
            evidence_references=row.evidence_references,
            assumptions_data_gaps=row.assumptions_data_gaps,
            evidence_classification=row.evidence_classification,
        )
