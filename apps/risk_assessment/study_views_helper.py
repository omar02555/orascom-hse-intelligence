"""Shared controller helpers for autonomous AI study generation, progress polling, and review."""

from __future__ import annotations

import threading
import uuid
from typing import Any

from django.http import JsonResponse
from django.urls import reverse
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
    run_sync: bool = False,
) -> str:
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

    def _runner():
        try:
            run_autonomous_study_generation(
                study_type=study_type,
                study_obj=study_obj,
                progress_key=progress_key,
                matrix_choice=matrix_choice,
                selected_diagram_id=selected_diagram_id,
            )
        except Exception:
            pass

    if run_sync:
        _runner()
    else:
        t = threading.Thread(target=_runner, daemon=True)
        t.start()
    return progress_key


def study_progress_json_response(progress_key: str, redirect_url: str) -> JsonResponse:
    data = get_analysis_progress(progress_key) or {
        "state": "RUNNING",
        "percent": 5,
        "indeterminate_stage": True,
        "stage_label": "Initializing AI study pipeline...",
        "stage_label_ar": "جاري بدء محرك الدراسات...",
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
