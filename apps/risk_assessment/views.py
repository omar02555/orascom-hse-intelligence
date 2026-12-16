from __future__ import annotations

from io import BytesIO

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import HttpResponse, HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST
import openpyxl

from apps.accounts.permissions import manager_required
from apps.audit.services import log_audit_event

from .engine import (
    MatrixNotActiveError,
    calculate_hse_p04_risk,
    get_or_create_default_matrix,
)
from .exports import export_risk_pdf_bytes
from .models import RiskAssessment, RiskAssessmentHazard, RiskMatrixConfig, StudySupportingDocument
from .study_views_helper import (
    handle_study_review_transition,
    launch_autonomous_study_thread,
    save_supporting_documents,
    study_progress_json_response,
)


@login_required
def risk_index_view(request):
    matrix = get_or_create_default_matrix()
    assessments = RiskAssessment.objects.for_user(request.user).prefetch_related("hazards")

    if request.method == "POST":
        description = request.POST.get("description", "").strip()
        activity_type = request.POST.get("activity_type", "").strip()[:100]
        location = request.POST.get("location", "").strip()[:200]
        selected_diagram_id = request.POST.get("station_diagram_id", "").strip() or None
        is_ajax = request.headers.get("x-requested-with") == "XMLHttpRequest"

        raw_title = request.POST.get("title", "").strip()
        derived_title = raw_title or (f"{activity_type} — {description[:80]}" if activity_type and description else description[:100])
        if len(derived_title.strip()) < 3:
            if is_ajax:
                return JsonResponse({"ok": False, "error": "Description, Activity Type, and Location are required."}, status=400)
            messages.error(request, "Description, Activity Type, and Location are required.")
            return redirect("risk_assessment:index")

        assessment = RiskAssessment.objects.create(
            owner=request.user,
            title=derived_title[:200],
            purpose=request.POST.get("purpose", "").strip() or f"Evaluate {activity_type or 'project'} risks at {location or 'site'}.",
            scope=request.POST.get("scope", "").strip() or description,
            process_design_parameters=request.POST.get("process_design_parameters", "").strip() or f"Activity: {activity_type}. Location: {location}.",
            description=description,
            activity_type=activity_type,
            location=location,
        )
        save_supporting_documents(request, study_type="RISK_ASSESSMENT", study_id=assessment.id)
        matrix_choice = request.POST.get("matrix_choice", "6x6").strip()
        launch_res = launch_autonomous_study_thread(
            study_type="RISK_ASSESSMENT",
            study_obj=assessment,
            matrix_choice=matrix_choice,
            selected_diagram_id=selected_diagram_id,
        )
        log_audit_event(
            action="RISK_ASSESSMENT_CREATED",
            actor=request.user,
            target_type="risk_assessment",
            target_id=str(assessment.id),
            request=request,
        )
        if is_ajax:
            if launch_res["error"]:
                return JsonResponse({"ok": False, "error": launch_res["error"]}, status=502)
            return JsonResponse({
                "ok": True,
                "completed": launch_res["completed"],
                "progress_url": reverse("risk_assessment:progress", kwargs={"pk": assessment.id}),
                "redirect_url": reverse("risk_assessment:detail", kwargs={"pk": assessment.id}),
            })
        if launch_res["error"]:
            messages.error(request, f"Study generation notice: {launch_res['error']}")
        else:
            messages.success(request, f"Autonomous Risk Assessment '{assessment.title}' generated.")
        return redirect("risk_assessment:detail", pk=assessment.id)

    defn = matrix.matrix_definition or {}
    sev_rows_raw = sorted(defn.get("severity_levels", []), key=lambda x: x["level"])
    lik_cols_raw = sorted(defn.get("likelihood_levels", []), key=lambda x: x["level"])

    lik_ar = {
        1: "حدث في الصناعة عموماً",
        2: "وقع في أوراسكوم سابقاً",
        3: "يتكرر مرة سنوياً بأوراسكوم",
        4: "يتكرر عدة مرات سنوياً بأوراسكوم",
        5: "يتكرر عدة مرات سنوياً بالموقع",
    }
    sev_ar = {
        1: ("ضئيل", "أثر صحي طفيف / إسعافات أولية", "تلف طفيف", "أثر محدود", "تأثير بسيط"),
        2: ("متوسط محدود", "علاج طبي / حالة عمل مقيد", "تلف بسيط", "أثر بيئي بسيط", "تأثير محدود"),
        3: ("ملحوظ", "إصابة > ٣ أيام غياب / عجز مؤقت", "تلف موضعي", "أثر موضعي", "تأثير معتبر"),
        4: ("جسيم", "عجز كلي دائم (PTD) / وفاة واحدة", "تلف كبير", "أثر بيئي كبير", "تأثير قومي"),
        5: ("كارثي", "وفيات متعددة / إصابات خطيرة متعددة", "تلف شامل", "أثر بيئي جسيم", "تأثير دولي"),
    }

    lik_cols = [
        {**lik, "description_ar": lik_ar.get(lik["level"], lik["description"])}
        for lik in lik_cols_raw
    ]

    matrix_rows = []
    for sev in sev_rows_raw:
        lvl = sev["level"]
        rec = sev.get("receptors", {})
        ar_tup = sev_ar.get(lvl, (sev.get("label", ""), "", "", "", ""))
        cells = []
        for lik in lik_cols_raw:
            score = lvl * lik["level"]
            if score <= 6:
                band = "LOW"
                css_cls = "risk-cell-low"
            elif score <= 12:
                band = "MEDIUM"
                css_cls = "risk-cell-medium"
            else:
                band = "HIGH_INTOLERABLE"
                css_cls = "risk-cell-high"
            cells.append({"score": score, "band": band, "css_class": css_cls})
        matrix_rows.append(
            {
                "level": lvl,
                "label": sev.get("label", ""),
                "label_ar": ar_tup[0],
                "people": rec.get("people", ""),
                "people_ar": ar_tup[1],
                "assets": rec.get("assets", ""),
                "assets_ar": ar_tup[2],
                "environment": rec.get("environment", ""),
                "environment_ar": ar_tup[3],
                "reputation": rec.get("reputation", ""),
                "reputation_ar": ar_tup[4],
                "cells": cells,
            }
        )

    risk_bands_legend = [
        {
            "range": "1 – 6",
            "title": "LOW RISK",
            "title_ar": "مخاطر منخفضة (مقبولة)",
            "css_class": "risk-cell-low",
            "guidance": "Risk is tolerable when identified control measures are implemented. Manage for continuous improvement.",
            "guidance_ar": "المخاطر مقبولة بشرط تنفيذ إجراءات التحكم المحددة مع الاستمرار في التحسين والمتابعة.",
        },
        {
            "range": "8 – 12",
            "title": "MEDIUM RISK",
            "title_ar": "مخاطر متوسطة (ALARP)",
            "css_class": "risk-cell-medium",
            "guidance": "Acceptable only at ALARP; further risk reduction measures & management corrective plan required.",
            "guidance_ar": "تُقبل فقط عند أدنى مستوى عملي ممكن (ALARP) مع خطة تخفيض ومراجعة إدارية واضحة.",
        },
        {
            "range": "15 – 25",
            "title": "HIGH / INTOLERABLE RISK",
            "title_ar": "مخاطر عالية / غير مقبولة",
            "css_class": "risk-cell-high",
            "guidance": "ACTION MUST BE TAKEN IMMEDIATELY TO LOWER THE RISK. Stop work, seek specialist support, investigate alternatives.",
            "guidance_ar": "ممنوع العمل — يجب التدخل الفوري لإزالة أو تخفيض الخطر والبحث عن بدائل هندسية آمنة.",
        },
    ]

    from apps.station_diagrams.models import StationDiagram

    return render(
        request,
        "risk_assessment/index.html",
        {
            "matrix": matrix,
            "assessments": assessments[:50],
            "matrix_rows": matrix_rows,
            "lik_cols": lik_cols,
            "risk_bands_legend": risk_bands_legend,
            "receptor_policies": RiskMatrixConfig.ReceptorPolicy.choices,
            "doc_categories": StudySupportingDocument.DocCategory.choices,
            "station_diagrams": StationDiagram.objects.all(),
        },
    )


@login_required
def risk_progress_view(request, pk):
    assessment = get_object_or_404(RiskAssessment, pk=pk)
    if not request.user.is_hse_manager and assessment.owner_id != request.user.id:
        return HttpResponseForbidden("Access denied.")
    return study_progress_json_response(
        assessment,
        reverse("risk_assessment:detail", kwargs={"pk": assessment.id}),
    )


@login_required
@require_POST
def risk_regenerate_view(request, pk):
    assessment = get_object_or_404(RiskAssessment, pk=pk)
    if not request.user.is_hse_manager and assessment.owner_id != request.user.id:
        return HttpResponseForbidden("Access denied.")
    is_ajax = request.headers.get("x-requested-with") == "XMLHttpRequest"
    launch_res = launch_autonomous_study_thread(
        study_type="RISK_ASSESSMENT",
        study_obj=assessment,
        matrix_choice="6x6",
    )
    if is_ajax:
        if launch_res["error"]:
            return JsonResponse({"ok": False, "error": launch_res["error"]}, status=502)
        return JsonResponse({
            "ok": True,
            "completed": launch_res["completed"],
            "progress_url": reverse("risk_assessment:progress", kwargs={"pk": assessment.id}),
            "redirect_url": reverse("risk_assessment:detail", kwargs={"pk": assessment.id}),
        })
    if launch_res["error"]:
        messages.error(request, f"Re-run failed: {launch_res['error']}")
    else:
        messages.success(request, "AI Risk Assessment regenerated.")
    return redirect("risk_assessment:detail", pk=assessment.id)


@login_required
@require_POST
def risk_review_status_view(request, pk):
    assessment = get_object_or_404(RiskAssessment, pk=pk)
    if not request.user.is_hse_manager and assessment.owner_id != request.user.id:
        return HttpResponseForbidden("Access denied.")
    if handle_study_review_transition(request, assessment, target_type="risk_assessment"):
        messages.success(request, f"Study status updated to {assessment.get_study_status_display()}.")
    else:
        messages.error(request, "Invalid status or insufficient permissions.")
    return redirect("risk_assessment:detail", pk=assessment.id)


@manager_required
@require_POST
def activate_matrix_view(request):
    matrix = get_or_create_default_matrix()
    policy = request.POST.get("receptor_aggregation_policy", "").strip()
    confirmed = request.POST.get("controlled_copy_confirmed") == "on"
    if not confirmed or policy not in {
        RiskMatrixConfig.ReceptorPolicy.MAX_WORST_CASE,
        RiskMatrixConfig.ReceptorPolicy.SINGLE_SELECTED_SEVERITY,
    }:
        messages.error(
            request,
            "Confirm controlled-copy verification and select a valid receptor aggregation policy before activation.",
        )
        return redirect("risk_assessment:index")

    matrix.configuration_status = RiskMatrixConfig.ConfigurationStatus.ACTIVE
    matrix.production_scoring_active = True
    matrix.receptor_aggregation_policy = policy
    matrix.verified_by = request.user
    matrix.verified_at = timezone.now()
    matrix.save()
    log_audit_event(
        action="HSE_P_04_MATRIX_ACTIVATED",
        actor=request.user,
        target_type="risk_matrix_config",
        target_id=str(matrix.id),
        request=request,
        metadata={"policy": policy},
    )
    messages.success(request, "HSE-P-04 Rev 03 deterministic 5x5 risk scoring activated.")
    return redirect("risk_assessment:index")


@login_required
def risk_detail_view(request, pk):
    assessment = get_object_or_404(RiskAssessment.objects.select_related("owner"), pk=pk)
    if not request.user.is_hse_manager and assessment.owner_id != request.user.id:
        return HttpResponseForbidden("Access denied.")
    matrix = get_or_create_default_matrix()

    if request.method == "POST":
        if request.POST.get("form_action") == "edit_row":
            row_id = request.POST.get("row_id", "").strip()
            row = get_object_or_404(RiskAssessmentHazard, pk=row_id, assessment=assessment)
            row.existing_controls = request.POST.get("existing_controls", row.existing_controls).strip()
            recs_raw = request.POST.get("recommended_control", "").strip()
            if recs_raw:
                row.recommended_control = recs_raw
                row.proposed_controls_with_standards = [r.strip() for r in recs_raw.splitlines() if r.strip()]
            row.action_party = request.POST.get("action_party", row.action_party).strip()[:150]
            row.review_status = request.POST.get("review_status", "").strip()[:32] or "REVIEWED"
            row.save(update_fields=[
                "existing_controls", "recommended_control", "proposed_controls_with_standards",
                "action_party", "review_status",
            ])
            messages.success(request, f"Updated Risk Scenario {row.risk_ref_no or row.id}.")
            return redirect("risk_assessment:detail", pk=assessment.id)

        step = request.POST.get("activity_step", "").strip()
        hazard_txt = request.POST.get("potential_hazard", "").strip()
        rec_ctrl = request.POST.get("recommended_control", "").strip()
        if not step or not hazard_txt or not rec_ctrl:
            messages.error(request, "Activity step, potential hazard, and recommended control are required.")
            return redirect("risk_assessment:detail", pk=assessment.id)

        causes = [c.strip() for c in request.POST.get("causes", "").splitlines() if c.strip()] or ["Operational deviation"]
        kwargs = {
            "assessment": assessment,
            "activity_step": step[:250],
            "potential_hazard": hazard_txt,
            "causes": causes,
            "consequences": request.POST.get("consequences", "").strip() or "Potential injury / damage",
            "existing_controls": request.POST.get("existing_controls", "").strip(),
            "recommended_control": rec_ctrl,
            "risk_scoring_status": matrix.configuration_status,
        }

        if matrix.production_scoring_active:
            try:
                u_l = int(request.POST.get("unmitigated_likelihood", "0"))
                u_s = int(request.POST.get("unmitigated_severity", "0"))
                c_l = int(request.POST.get("controlled_likelihood", "0"))
                c_s = int(request.POST.get("controlled_severity", "0"))
                u_res = calculate_hse_p04_risk(u_l, u_s, matrix)
                c_res = calculate_hse_p04_risk(c_l, c_s, matrix)
                kwargs.update(
                    {
                        "unmitigated_likelihood": u_res.likelihood,
                        "unmitigated_severity": u_res.severity,
                        "unmitigated_score": u_res.score,
                        "unmitigated_band": u_res.band_code,
                        "controlled_likelihood": c_res.likelihood,
                        "controlled_severity": c_res.severity,
                        "controlled_score": c_res.score,
                        "controlled_band": c_res.band_code,
                    }
                )
            except (ValueError, MatrixNotActiveError) as exc:
                messages.error(request, str(exc))
                return redirect("risk_assessment:detail", pk=assessment.id)

        RiskAssessmentHazard.objects.create(**kwargs)
        messages.success(request, "Hazard row added to Risk Assessment.")
        return redirect("risk_assessment:detail", pk=assessment.id)

    hazards_qs = assessment.hazards.all()
    q = request.GET.get("q", "").strip()
    if q:
        hazards_qs = hazards_qs.filter(
            Q(risk_ref_no__icontains=q)
            | Q(activity_step__icontains=q)
            | Q(potential_hazard__icontains=q)
            | Q(action_party__icontains=q)
        )
    supporting_docs = StudySupportingDocument.objects.filter(study_type="RISK_ASSESSMENT", study_id=assessment.id)
    return render(
        request,
        "risk_assessment/detail.html",
        {
            "assessment": assessment,
            "hazards": hazards_qs,
            "matrix": matrix,
            "q": q,
            "supporting_docs": supporting_docs,
        },
    )


@login_required
def export_risk_excel_view(request, pk):
    assessment = get_object_or_404(RiskAssessment, pk=pk)
    if not request.user.is_hse_manager and assessment.owner_id != request.user.id:
        return HttpResponseForbidden("Access denied.")

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Risk Assessment"
    ws.append([
        "Activity Step",
        "Potential Hazard",
        "Causes",
        "Consequences",
        "Existing Controls",
        "Recommended Control",
        "Risk Scoring Status",
        "Unmitigated L",
        "Unmitigated S",
        "Unmitigated Score",
        "Unmitigated Band",
        "Controlled L",
        "Controlled S",
        "Controlled Score",
        "Controlled Band",
    ])
    for h in assessment.hazards.all():
        ws.append([
            h.activity_step,
            h.potential_hazard,
            "; ".join(h.causes),
            h.consequences,
            h.existing_controls,
            h.recommended_control,
            h.risk_scoring_status,
            h.unmitigated_likelihood or "",
            h.unmitigated_severity or "",
            h.unmitigated_score or "",
            h.unmitigated_band,
            h.controlled_likelihood or "",
            h.controlled_severity or "",
            h.controlled_score or "",
            h.controlled_band,
        ])

    buf = BytesIO()
    wb.save(buf)
    resp = HttpResponse(
        buf.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    resp["Content-Disposition"] = f'attachment; filename="RiskAssessment_{assessment.id}.xlsx"'
    return resp


@login_required
def export_risk_pdf_view(request, pk):
    assessment = get_object_or_404(RiskAssessment, pk=pk)
    if not request.user.is_hse_manager and assessment.owner_id != request.user.id:
        return HttpResponseForbidden("Access denied.")
    data = export_risk_pdf_bytes(assessment)
    resp = HttpResponse(data, content_type="application/pdf")
    resp["Content-Disposition"] = f'attachment; filename="RiskAssessment_{assessment.id}.pdf"'
    return resp
