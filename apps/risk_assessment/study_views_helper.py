"""Shared controller helpers for autonomous AI study generation, progress polling, and review."""

from __future__ import annotations

import os
import threading
import uuid
from typing import Any

from django.db import connections
from django.http import JsonResponse
from django.utils import timezone
from django.utils.translation import get_language

from apps.ai_analysis.progress import get_analysis_progress, set_analysis_progress
from apps.ai_analysis.study_engine import run_autonomous_study_generation
from apps.audit.services import log_audit_event
from apps.risk_assessment.models import StudySupportingDocument, StudyWorkflowStatus


def save_supporting_documents(request, *, study_type: str, study_id: uuid.UUID) -> int:
    files = request.FILES.getlist("supporting_documents")
    category = request.POST.get("doc_category", StudySupportingDocument.DocCategory.OTHER).strip()
    valid_cats = {c[0] for c in StudySupportingDocument.DocCategory.choices}
    if category not in valid_cats:
        category = StudySupportingDocument.DocCategory.OTHER

    saved = 0
    for f in files[:10]:
        if not f or not getattr(f, "name", ""):
            continue
        StudySupportingDocument.objects.create(
            study_type=study_type,
            study_id=study_id,
            doc_category=category,
            file=f,
            original_filename=f.name[:255],
            uploaded_by=request.user,
        )
        saved += 1
    return saved


def launch_autonomous_study_thread(
    *,
    study_type: str,
    study_obj: Any,
    matrix_choice: str = "5x5",
    selected_diagram_id: str | None = None,
    run_sync: bool | None = None,
) -> dict[str, Any]:
    """Run AI study synchronously on serverless or via background thread locally."""
    progress_key = f"study-{study_type.lower()}-{study_obj.id}-{uuid.uuid4().hex[:8]}"
    if hasattr(study_obj, "generation_progress_key"):
        study_obj.generation_progress_key = progress_key
        study_obj.study_status = StudyWorkflowStatus.GENERATING
        study_obj.save(update_fields=["generation_progress_key", "study_status"])

    set_analysis_progress(
        progress_key,
        percent=4,
        stage_label="Queued for autonomous AI engineering analysis...",
        stage_label_ar="جاري تجهيز الدراسة الهندسية بالذكاء الاصطناعي...",
        state="RUNNING",
    )

    if run_sync is None:
        run_sync = bool(os.getenv("VERCEL"))

    def _run_core() -> dict[str, Any]:
        return run_autonomous_study_generation(
            study_type=study_type,
            study_obj=study_obj,
            progress_key=progress_key,
            matrix_choice=matrix_choice,
            selected_diagram_id=selected_diagram_id,
        )

    if run_sync:
        try:
            _run_core()
            return {"progress_key": progress_key, "completed": True, "error": ""}
        except Exception as exc:
            return {"progress_key": progress_key, "completed": False, "error": str(exc)}

    def _runner():
        try:
            _run_core()
        except Exception:
            pass
        finally:
            connections.close_all()

    t = threading.Thread(target=_runner, daemon=True)
    t.start()
    return {"progress_key": progress_key, "completed": False, "error": ""}


def study_progress_json_response(study_obj: Any, redirect_url: str) -> JsonResponse:
    """Return real progress from cache, falling back safely to persisted DB progress & status."""
    progress_key = getattr(study_obj, "generation_progress_key", "") or ""
    data = get_analysis_progress(progress_key) if progress_key else None
    if data is None:
        qc = getattr(study_obj, "qc_validation_report", None) or {}
        db_prog = qc.get("_progress")
        if isinstance(db_prog, dict) and db_prog.get("state"):
            data = db_prog
        elif getattr(study_obj, "study_status", "") in (
            StudyWorkflowStatus.GENERATED_REVIEW_REQUIRED,
            StudyWorkflowStatus.UNDER_REVIEW,
            StudyWorkflowStatus.APPROVED,
        ):
            data = {
                "state": "COMPLETED",
                "percent": 100,
                "indeterminate_stage": False,
                "stage_label": "Study generation complete",
                "stage_label_ar": "اكتمل إعداد الدراسة",
                "error": "",
            }
        elif getattr(study_obj, "study_status", "") == StudyWorkflowStatus.REQUIRES_REVISION:
            data = {
                "state": "FAILED",
                "percent": 100,
                "indeterminate_stage": False,
                "stage_label": "Study generation failed",
                "stage_label_ar": "تعذر إكمال الدراسة",
                "error": qc.get("qc_summary", "Study generation failed. Please re-run."),
            }
        else:
            data = {
                "state": "RUNNING",
                "percent": 15,
                "indeterminate_stage": True,
                "stage_label": "Analyzing engineering scope, P&IDs & procedures...",
                "stage_label_ar": "جاري تحليل نطاق الدراسة والرسومات والإجراءات...",
                "error": "",
            }

    lang = (get_language() or "en").lower()
    display_stage = data.get("stage_label_ar") if lang.startswith("ar") else data.get("stage_label")
    return JsonResponse({
        "state": data.get("state", "RUNNING"),
        "percent": data.get("percent"),
        "indeterminate_stage": data.get("indeterminate_stage", False),
        "display_stage": display_stage or "",
        "error": data.get("error", ""),
        "redirect_url": redirect_url,
    })


def handle_study_review_transition(request, study_obj: Any, *, target_type: str) -> bool:
    new_status = request.POST.get("new_study_status", "").strip()
    valid = {
        StudyWorkflowStatus.UNDER_REVIEW,
        StudyWorkflowStatus.APPROVED,
        StudyWorkflowStatus.REQUIRES_REVISION,
    }
    if new_status not in valid:
        return False
    if new_status == StudyWorkflowStatus.APPROVED and not getattr(request.user, "is_hse_manager", False):
        return False
    study_obj.study_status = new_status
    study_obj.reviewed_by = request.user
    study_obj.reviewed_at = timezone.now()
    study_obj.save(update_fields=["study_status", "reviewed_by", "reviewed_at"])
    log_audit_event(
        action=f"{target_type.upper()}_STATUS_UPDATED",
        actor=request.user,
        target_type=target_type,
        target_id=str(study_obj.id),
        metadata={"study_status": new_status},
        request=request,
    )
    return True
