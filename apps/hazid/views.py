from __future__ import annotations

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import HttpResponse, HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from apps.audit.services import log_audit_event
from apps.risk_assessment.engine import (
    MatrixNotActiveError,
    calculate_hse_p04_risk,
    get_or_create_default_matrix,
)
from apps.risk_assessment.models import StudySupportingDocument
from apps.risk_assessment.study_views_helper import (
    handle_study_review_transition,
    launch_autonomous_study_thread,
    save_supporting_documents,
    study_progress_json_response,
)

from .exports import export_hazid_excel_bytes, export_hazid_pdf_bytes
from .models import HazidHazard, HazidStudy


@login_required
def hazid_index_view(request):
    studies = HazidStudy.objects.for_user(request.user).prefetch_related("hazards")
    if request.method == "POST":
        exec_summary = request.POST.get("executive_summary", "").strip()
        purpose = request.POST.get("purpose", "").strip()
        scope = request.POST.get("scope", "").strip()
        raw_title = request.POST.get("title", "").strip()
        derived_title = raw_title or (exec_summary.split(".")[0][:120].strip() if exec_summary else purpose[:120].strip())
        is_ajax = request.headers.get("x-requested-with") == "XMLHttpRequest"
        if len(derived_title) < 3:
            if is_ajax:
                return JsonResponse({"ok": False, "error": "Executive Summary, Purpose, and Scope are required."}, status=400)
            messages.error(request, "Executive Summary, Purpose, and Scope are required.")
            return redirect("hazid:index")
        study = HazidStudy.objects.create(
            owner=request.user,
            title=derived_title[:200],
            executive_summary=exec_summary,
            purpose=purpose,
            scope=scope,
            process_design_parameters=request.POST.get("process_design_parameters", "").strip(),
            material_hazard_data=request.POST.get("material_hazard_data", "").strip(),
            key_instrument_list=request.POST.get("key_instrument_list", "").strip(),
            organizational_context=request.POST.get("organizational_context", "").strip(),
        )
        save_supporting_documents(request, study_type="HAZID", study_id=study.id)
        matrix_choice = request.POST.get("matrix_choice", "6x6").strip()
        launch_res = launch_autonomous_study_thread(study_type="HAZID", study_obj=study, matrix_choice=matrix_choice)
        log_audit_event(
            action="HAZID_STUDY_CREATED",
            actor=request.user,
            target_type="hazid_study",
            target_id=str(study.id),
            request=request,
        )
        if is_ajax:
            if launch_res["error"]:
                return JsonResponse({"ok": False, "error": launch_res["error"]}, status=502)
            return JsonResponse({
                "ok": True,
                "completed": launch_res["completed"],
                "progress_url": reverse("hazid:progress", kwargs={"pk": study.id}),
                "redirect_url": reverse("hazid:detail", kwargs={"pk": study.id}),
            })
        if launch_res["error"]:
            messages.error(request, f"HAZID generation notice: {launch_res['error']}")
        else:
            messages.success(request, f"Autonomous HAZID study '{study.title}' generated.")
        return redirect("hazid:detail", pk=study.id)

    return render(
        request,
        "hazid/index.html",
        {
            "studies": studies[:50],
            "doc_categories": StudySupportingDocument.DocCategory.choices,
        },
    )


@login_required
def hazid_progress_view(request, pk):
    study = get_object_or_404(HazidStudy, pk=pk)
    if not request.user.is_hse_manager and study.owner_id != request.user.id:
        return HttpResponseForbidden("Access denied.")
    return study_progress_json_response(
        study,
        reverse("hazid:detail", kwargs={"pk": study.id}),
    )


@login_required
@require_POST
def hazid_regenerate_view(request, pk):
    study = get_object_or_404(HazidStudy, pk=pk)
    if not request.user.is_hse_manager and study.owner_id != request.user.id:
        return HttpResponseForbidden("Access denied.")
    is_ajax = request.headers.get("x-requested-with") == "XMLHttpRequest"
    launch_res = launch_autonomous_study_thread(study_type="HAZID", study_obj=study, matrix_choice="6x6")
    if is_ajax:
        if launch_res["error"]:
            return JsonResponse({"ok": False, "error": launch_res["error"]}, status=502)
        return JsonResponse({
            "ok": True,
            "completed": launch_res["completed"],
            "progress_url": reverse("hazid:progress", kwargs={"pk": study.id}),
            "redirect_url": reverse("hazid:detail", kwargs={"pk": study.id}),
        })
    if launch_res["error"]:
        messages.error(request, f"Re-run failed: {launch_res['error']}")
    else:
        messages.success(request, "AI HAZID study regenerated.")
    return redirect("hazid:detail", pk=study.id)


@login_required
@require_POST
def hazid_review_status_view(request, pk):
    study = get_object_or_404(HazidStudy, pk=pk)
    if not request.user.is_hse_manager and study.owner_id != request.user.id:
        return HttpResponseForbidden("Access denied.")
    if handle_study_review_transition(request, study, target_type="hazid_study"):
        messages.success(request, f"Study status updated to {study.get_study_status_display()}.")
    else:
        messages.error(request, "Invalid status or insufficient permissions.")
    return redirect("hazid:detail", pk=study.id)


@login_required
def hazid_detail_view(request, pk):
    study = get_object_or_404(HazidStudy.objects.select_related("owner"), pk=pk)
    if not request.user.is_hse_manager and study.owner_id != request.user.id:
        return HttpResponseForbidden("Access denied.")
    matrix = get_or_create_default_matrix()

    if request.method == "POST":
        if request.POST.get("form_action") == "edit_row":
            row_id = request.POST.get("row_id", "").strip()
            row = get_object_or_404(HazidHazard, pk=row_id, study=study)
            row.existing_controls = request.POST.get("existing_controls", row.existing_controls).strip()
            recs_raw = request.POST.get("recommendations", "").strip()
            if recs_raw:
                row.recommendations = [r.strip() for r in recs_raw.splitlines() if r.strip()]
            row.action_party = request.POST.get("action_party", row.action_party).strip()[:150]
            row.review_status = request.POST.get("review_status", "").strip()[:32] or "REVIEWED"
            row.save(update_fields=["existing_controls", "recommendations", "action_party", "review_status"])
            messages.success(request, f"Updated HAZID row {row.h_no}.")
            return redirect("hazid:detail", pk=study.id)

        guideword = request.POST.get("guideword", "").strip()
        desc = request.POST.get("hazard_description", "").strip()
        if not guideword or not desc:
            messages.error(request, "Guideword and Hazard Description are required.")
            return redirect("hazid:detail", pk=study.id)

        next_num = study.hazards.count() + 1
        h_no = f"H-{next_num:03d}"
        recs = [r.strip() for r in request.POST.get("recommendations", "").splitlines() if r.strip()] or ["Verify safeguards"]

        kwargs = {
            "study": study,
            "h_no": h_no,
            "guideword": guideword[:120],
            "hazard_description": desc,
            "source_location": request.POST.get("source_location", "").strip() or "Site Work Area",
            "company_specific_source": request.POST.get("company_specific_source", "").strip(),
            "possible_causes": request.POST.get("possible_causes", "").strip() or "Operational deviation",
            "top_event": request.POST.get("top_event", "").strip() or "Loss of control",
            "consequences": request.POST.get("consequences", "").strip() or "Potential harm",
            "assess_for": request.POST.get("assess_for", "").strip() or "People, Assets",
            "mah": "Yes" if request.POST.get("mah") == "Yes" else "No",
            "existing_controls": request.POST.get("existing_controls", "").strip(),
            "recommendations": recs,
            "action_party": request.POST.get("action_party", "").strip(),
            "risk_scoring_status": matrix.configuration_status,
        }

        if matrix.production_scoring_active:
            try:
                i_l = int(request.POST.get("initial_likelihood", "0"))
                i_s = int(request.POST.get("initial_severity", "0"))
                r_l = int(request.POST.get("residual_likelihood", "0"))
                r_s = int(request.POST.get("residual_severity", "0"))
                i_res = calculate_hse_p04_risk(i_l, i_s, matrix)
                r_res = calculate_hse_p04_risk(r_l, r_s, matrix)
                kwargs.update({
                    "initial_likelihood": i_res.likelihood,
                    "initial_severity": i_res.severity,
                    "initial_ranking": f"{i_res.score} ({i_res.band_code})",
                    "current_likelihood": i_res.likelihood,
                    "current_severity": i_res.severity,
                    "current_ranking": f"{i_res.score} ({i_res.band_code})",
                    "residual_likelihood": r_res.likelihood,
                    "residual_severity": r_res.severity,
                    "residual_ranking": f"{r_res.score} ({r_res.band_code})",
                })
            except (ValueError, MatrixNotActiveError) as exc:
                messages.error(request, str(exc))
                return redirect("hazid:detail", pk=study.id)

        HazidHazard.objects.create(**kwargs)
        messages.success(request, f"HAZID entry {h_no} added.")
        return redirect("hazid:detail", pk=study.id)

    hazards_qs = study.hazards.all()
    q = request.GET.get("q", "").strip()
    if q:
        hazards_qs = hazards_qs.filter(
            Q(h_no__icontains=q)
            | Q(guideword__icontains=q)
            | Q(hazard_description__icontains=q)
            | Q(top_event__icontains=q)
            | Q(action_party__icontains=q)
        )
    supporting_docs = StudySupportingDocument.objects.filter(study_type="HAZID", study_id=study.id)
    return render(
        request,
        "hazid/detail.html",
        {
            "study": study,
            "hazards": hazards_qs,
            "matrix": matrix,
            "q": q,
            "supporting_docs": supporting_docs,
        },
    )


@login_required
def hazid_export_excel_view(request, pk):
    study = get_object_or_404(HazidStudy, pk=pk)
    if not request.user.is_hse_manager and study.owner_id != request.user.id:
        return HttpResponseForbidden("Access denied.")
    data = export_hazid_excel_bytes(study)
    resp = HttpResponse(
        data,
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    resp["Content-Disposition"] = f'attachment; filename="HAZID_{study.id}.xlsx"'
    return resp


@login_required
def hazid_export_pdf_view(request, pk):
    study = get_object_or_404(HazidStudy, pk=pk)
    if not request.user.is_hse_manager and study.owner_id != request.user.id:
        return HttpResponseForbidden("Access denied.")
    data = export_hazid_pdf_bytes(study)
    resp = HttpResponse(data, content_type="application/pdf")
    resp["Content-Disposition"] = f'attachment; filename="HAZID_{study.id}.pdf"'
    return resp
