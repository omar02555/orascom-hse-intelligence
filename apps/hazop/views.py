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

from .exports import export_hazop_excel_bytes, export_hazop_pdf_bytes
from .models import HazopDeviation, HazopNode, HazopStudy


@login_required
def hazop_index_view(request):
    studies = HazopStudy.objects.for_user(request.user).prefetch_related("nodes", "deviations")
    if request.method == "POST":
        title = request.POST.get("title", "").strip()
        is_ajax = request.headers.get("x-requested-with") == "XMLHttpRequest"
        if len(title) < 3:
            if is_ajax:
                return JsonResponse({"ok": False, "error": "HAZOP study title is required (min 3 characters)."}, status=400)
            messages.error(request, "HAZOP study title is required.")
            return redirect("hazop:index")
        study = HazopStudy.objects.create(
            owner=request.user,
            title=title[:200],
            study_description=request.POST.get("study_description", "").strip(),
            purpose=request.POST.get("purpose", "").strip(),
            scope_in=request.POST.get("scope", "").strip() or request.POST.get("scope_in", "").strip(),
            scope_out=request.POST.get("scope_out", "").strip(),
            process_design_parameters=request.POST.get("process_design_parameters", "").strip(),
            facility_type=request.POST.get("facility_type", "").strip()[:200],
            lifecycle_phase=request.POST.get("lifecycle_phase", "").strip()[:200],
            pnid_information=request.POST.get("pnid_information", "").strip(),
            pnid_equipment=request.POST.get("pnid_equipment", "").strip(),
            pnid_control_loops=request.POST.get("pnid_control_loops", "").strip(),
        )
        save_supporting_documents(request, study_type="HAZOP", study_id=study.id)
        matrix_choice = request.POST.get("matrix_choice", "6x6").strip()
        selected_diagram_id = request.POST.get("station_diagram_id", "").strip() or None
        launch_res = launch_autonomous_study_thread(
            study_type="HAZOP",
            study_obj=study,
            matrix_choice=matrix_choice,
            selected_diagram_id=selected_diagram_id,
        )
        log_audit_event(
            action="HAZOP_STUDY_CREATED",
            actor=request.user,
            target_type="hazop_study",
            target_id=str(study.id),
            request=request,
        )
        if is_ajax:
            if launch_res["error"]:
                return JsonResponse({"ok": False, "error": launch_res["error"]}, status=502)
            return JsonResponse({
                "ok": True,
                "completed": launch_res["completed"],
                "progress_url": reverse("hazop:progress", kwargs={"pk": study.id}),
                "redirect_url": reverse("hazop:detail", kwargs={"pk": study.id}),
            })
        if launch_res["error"]:
            messages.error(request, f"HAZOP generation notice: {launch_res['error']}")
        else:
            messages.success(request, f"Autonomous HAZOP study '{study.title}' generated.")
        return redirect("hazop:detail", pk=study.id)

    from apps.station_diagrams.models import StationDiagram

    return render(
        request,
        "hazop/index.html",
        {
            "studies": studies[:50],
            "doc_categories": StudySupportingDocument.DocCategory.choices,
            "station_diagrams": StationDiagram.objects.all(),
        },
    )


@login_required
def hazop_progress_view(request, pk):
    study = get_object_or_404(HazopStudy, pk=pk)
    if not request.user.is_hse_manager and study.owner_id != request.user.id:
        return HttpResponseForbidden("Access denied.")
    return study_progress_json_response(
        study,
        reverse("hazop:detail", kwargs={"pk": study.id}),
    )


@login_required
@require_POST
def hazop_regenerate_view(request, pk):
    study = get_object_or_404(HazopStudy, pk=pk)
    if not request.user.is_hse_manager and study.owner_id != request.user.id:
        return HttpResponseForbidden("Access denied.")
    is_ajax = request.headers.get("x-requested-with") == "XMLHttpRequest"
    launch_res = launch_autonomous_study_thread(study_type="HAZOP", study_obj=study, matrix_choice="6x6")
    if is_ajax:
        if launch_res["error"]:
            return JsonResponse({"ok": False, "error": launch_res["error"]}, status=502)
        return JsonResponse({
            "ok": True,
            "completed": launch_res["completed"],
            "progress_url": reverse("hazop:progress", kwargs={"pk": study.id}),
            "redirect_url": reverse("hazop:detail", kwargs={"pk": study.id}),
        })
    if launch_res["error"]:
        messages.error(request, f"Re-run failed: {launch_res['error']}")
    else:
        messages.success(request, "AI HAZOP study regenerated.")
    return redirect("hazop:detail", pk=study.id)


@login_required
@require_POST
def hazop_review_status_view(request, pk):
    study = get_object_or_404(HazopStudy, pk=pk)
    if not request.user.is_hse_manager and study.owner_id != request.user.id:
        return HttpResponseForbidden("Access denied.")
    if handle_study_review_transition(request, study, target_type="hazop_study"):
        messages.success(request, f"Study status updated to {study.get_study_status_display()}.")
    else:
        messages.error(request, "Invalid status or insufficient permissions.")
    return redirect("hazop:detail", pk=study.id)


@login_required
def hazop_detail_view(request, pk):
    study = get_object_or_404(HazopStudy.objects.select_related("owner"), pk=pk)
    if not request.user.is_hse_manager and study.owner_id != request.user.id:
        return HttpResponseForbidden("Access denied.")
    matrix = get_or_create_default_matrix()

    if request.method == "POST":
        action_mode = request.POST.get("form_action", "add_deviation")
        if action_mode == "edit_row":
            row_id = request.POST.get("row_id", "").strip()
            row = get_object_or_404(HazopDeviation, pk=row_id, study=study)
            sg_raw = request.POST.get("existing_safeguards", "").strip()
            if sg_raw:
                row.existing_safeguards = [s.strip() for s in sg_raw.splitlines() if s.strip()]
            recs_raw = request.POST.get("recommendations", "").strip()
            if recs_raw:
                row.recommendations = [r.strip() for r in recs_raw.splitlines() if r.strip()]
            row.action_party = request.POST.get("action_party", row.action_party).strip()[:150]
            row.review_status = request.POST.get("review_status", "").strip()[:32] or "REVIEWED"
            row.save(update_fields=["existing_safeguards", "recommendations", "action_party", "review_status"])
            messages.success(request, f"Updated HAZOP deviation {row.deviation_id}.")
            return redirect("hazop:detail", pk=study.id)
        if action_mode == "add_node":
            desc = request.POST.get("node_description", "").strip()
            if not desc:
                messages.error(request, "Node description is required.")
                return redirect("hazop:detail", pk=study.id)
            next_n = study.nodes.count() + 1
            HazopNode.objects.create(
                study=study,
                node_id=f"N-{next_n:03d}",
                description=desc[:300],
                boundary_from=request.POST.get("boundary_from", "").strip()[:200],
                boundary_to=request.POST.get("boundary_to", "").strip()[:200],
                operating_mode=request.POST.get("operating_mode", "").strip() or "Normal",
            )
            messages.success(request, f"Process node N-{next_n:03d} added.")
            return redirect("hazop:detail", pk=study.id)

        parameter = request.POST.get("parameter", "").strip()
        guideword = request.POST.get("guideword", "").strip()
        design_intent = request.POST.get("design_intent", "").strip()
        if not parameter or not guideword or not design_intent:
            messages.error(request, "Parameter, Guideword, and Design Intent are required.")
            return redirect("hazop:detail", pk=study.id)

        node_obj = None
        node_pk = request.POST.get("node_pk", "").strip()
        if node_pk:
            node_obj = study.nodes.filter(pk=node_pk).first()

        next_d = study.deviations.count() + 1
        d_id = f"D-{next_d:03d}"
        unconfigured = {"likelihood": None, "severity": "NOT_CONFIGURED", "risk": "NOT_CONFIGURED", "level": "NOT_CONFIGURED"}
        initial_risk = dict(unconfigured)
        current_risk = dict(unconfigured)
        residual_risk = dict(unconfigured)

        if matrix.production_scoring_active:
            try:
                i_l = int(request.POST.get("initial_likelihood", "0"))
                i_s = int(request.POST.get("initial_severity", "0"))
                r_l = int(request.POST.get("residual_likelihood", "0"))
                r_s = int(request.POST.get("residual_severity", "0"))
                i_res = calculate_hse_p04_risk(i_l, i_s, matrix)
                r_res = calculate_hse_p04_risk(r_l, r_s, matrix)
                initial_risk = {"likelihood": i_res.likelihood, "severity": str(i_res.severity), "risk": str(i_res.score), "level": i_res.band_code}
                current_risk = dict(initial_risk)
                residual_risk = {"likelihood": r_res.likelihood, "severity": str(r_res.severity), "risk": str(r_res.score), "level": r_res.band_code}
            except (ValueError, MatrixNotActiveError) as exc:
                messages.error(request, str(exc))
                return redirect("hazop:detail", pk=study.id)

        HazopDeviation.objects.create(
            study=study,
            node=node_obj,
            node_id_label=node_obj.node_id if node_obj else "N-001",
            node_description=node_obj.description if node_obj else "Primary Process Node",
            deviation_id=d_id,
            parameter=parameter[:80],
            guideword=guideword[:80],
            deviation=f"{guideword} {parameter}".strip()[:160],
            design_intent=design_intent,
            causes=[c.strip() for c in request.POST.get("causes", "").splitlines() if c.strip()] or ["Deviation cause"],
            consequences_unmitigated=request.POST.get("consequences_unmitigated", "").strip() or "Unmitigated consequence",
            mah_candidate=request.POST.get("mah_candidate") == "on",
            existing_safeguards=[s.strip() for s in request.POST.get("existing_safeguards", "").splitlines() if s.strip()],
            recommendations=[r.strip() for r in request.POST.get("recommendations", "").splitlines() if r.strip()] or ["Add engineered safeguard"],
            risk_scoring_status=matrix.configuration_status,
            initial_risk=initial_risk,
            current_risk=current_risk,
            residual_risk=residual_risk,
            action_party=request.POST.get("action_party", "").strip(),
            remarks=request.POST.get("remarks", "").strip(),
        )
        messages.success(request, f"HAZOP deviation {d_id} added.")
        return redirect("hazop:detail", pk=study.id)

    deviations_qs = study.deviations.all()
    q = request.GET.get("q", "").strip()
    if q:
        deviations_qs = deviations_qs.filter(
            Q(node_id_label__icontains=q)
            | Q(deviation_id__icontains=q)
            | Q(deviation__icontains=q)
            | Q(parameter__icontains=q)
            | Q(action_party__icontains=q)
        )
    supporting_docs = StudySupportingDocument.objects.filter(study_type="HAZOP", study_id=study.id)
    return render(
        request,
        "hazop/detail.html",
        {
            "study": study,
            "nodes": study.nodes.all(),
            "deviations": deviations_qs,
            "matrix": matrix,
            "q": q,
            "supporting_docs": supporting_docs,
        },
    )


@login_required
def hazop_export_excel_view(request, pk):
    study = get_object_or_404(HazopStudy, pk=pk)
    if not request.user.is_hse_manager and study.owner_id != request.user.id:
        return HttpResponseForbidden("Access denied.")
    data = export_hazop_excel_bytes(study)
    resp = HttpResponse(
        data,
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    resp["Content-Disposition"] = f'attachment; filename="HAZOP_{study.id}.xlsx"'
    return resp


@login_required
def hazop_export_pdf_view(request, pk):
    study = get_object_or_404(HazopStudy, pk=pk)
    if not request.user.is_hse_manager and study.owner_id != request.user.id:
        return HttpResponseForbidden("Access denied.")
    data = export_hazop_pdf_bytes(study)
    resp = HttpResponse(data, content_type="application/pdf")
    resp["Content-Disposition"] = f'attachment; filename="HAZOP_{study.id}.pdf"'
    return resp
