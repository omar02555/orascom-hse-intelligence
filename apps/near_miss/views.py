from __future__ import annotations

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import F
from django.http import HttpResponse, HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from apps.audit.services import log_audit_event
from apps.observations.models import Activity, ActivityMedia
from apps.observations.report_exporter import convert_docx_bytes_to_pdf_bytes
from apps.observations.views import dispatch_safety_analysis_safely
from apps.profiles.models import EngineerProfile

from .exporter import (
    build_official_near_miss_docx,
    resolved_finding_text,
    resolved_recommendations_text,
)
from .forms import NearMissReportForm
from .models import NearMissReport


def _get_accessible_nearmiss_or_403(request, pk):
    report = get_object_or_404(
        NearMissReport.objects.select_related("activity", "activity__engineer"),
        pk=pk,
    )
    if not request.user.is_hse_leadership and report.activity.engineer_id != request.user.id:
        return None
    return report


@login_required
def near_miss_index_view(request):
    reports = (
        NearMissReport.objects.select_related("activity", "activity__engineer")
        .filter(activity__in=Activity.objects.for_user(request.user))
        .order_by("-occurred_at")
    )

    if request.method == "POST":
        form = NearMissReportForm(request.POST, request.FILES)
        if form.is_valid():
            photo_cf = form.cleaned_data["photo"]
            meta = photo_cf._normalized_meta
            loc = (form.cleaned_data.get("optional_work_location") or "").strip()
            risk_pot = (form.cleaned_data.get("risk_potential") or "MINOR").strip() or "MINOR"
            desc = (
                f"What happened: {form.cleaned_data['what_happened'].strip()}\n"
                f"Potential consequences: {form.cleaned_data['potential_consequences'].strip()}\n"
                f"Immediate action: {form.cleaned_data['immediate_action_taken'].strip()}"
            )
            with transaction.atomic():
                activity = Activity.objects.create(
                    engineer=request.user,
                    activity_type=Activity.ActivityType.NEAR_MISS,
                    analysis_type=Activity.AnalysisType.NEAR_MISS_EVIDENCE,
                    status=Activity.Status.UPLOADED,
                    title=form.cleaned_data["title"].strip(),
                    description=desc,
                    work_location_text=loc,
                    is_near_miss=True,
                )
                ActivityMedia.objects.create(
                    activity=activity,
                    media_role=ActivityMedia.MediaRole.NEAR_MISS_EVIDENCE,
                    file=photo_cf,
                    sha256=meta.sha256,
                    width=meta.width,
                    height=meta.height,
                    original_format=meta.original_format,
                )
                nm_report = NearMissReport.objects.create(
                    activity=activity,
                    project_no=(form.cleaned_data.get("project_no") or "561").strip() or "561",
                    project_name=(
                        form.cleaned_data.get("project_name")
                        or "Ahmed Omar Hashem Station (A.O.H.S)"
                    ).strip()
                    or "Ahmed Omar Hashem Station (A.O.H.S)",
                    occurred_at=form.cleaned_data["occurred_at"],
                    optional_work_location=loc,
                    what_happened=form.cleaned_data["what_happened"].strip(),
                    potential_consequences=form.cleaned_data["potential_consequences"].strip(),
                    immediate_action_taken=form.cleaned_data["immediate_action_taken"].strip(),
                    additional_comments=(form.cleaned_data.get("additional_comments") or "").strip(),
                    risk_potential=risk_pot,
                    witness_1_name=(form.cleaned_data.get("witness_1_name") or "").strip(),
                    witness_1_contact=(form.cleaned_data.get("witness_1_contact") or "").strip(),
                    witness_2_name=(form.cleaned_data.get("witness_2_name") or "").strip(),
                    witness_2_contact=(form.cleaned_data.get("witness_2_contact") or "").strip(),
                    investigation_finding=(form.cleaned_data.get("investigation_finding") or "").strip(),
                    recommendations=(form.cleaned_data.get("recommendations") or "").strip(),
                    sr_hse_supervisor_name=(
                        form.cleaned_data.get("sr_hse_supervisor_name") or request.user.full_name
                    ).strip(),
                    safety_manager_name=(
                        form.cleaned_data.get("safety_manager_name") or "Eng. Nader Mohamed"
                    ).strip(),
                    site_manager_name=(
                        form.cleaned_data.get("site_manager_name") or "Eng. John Zarif"
                    ).strip(),
                    hipo_flagged=(risk_pot == "MAJOR"),
                )
                if request.user.is_hse_engineer:
                    EngineerProfile.objects.filter(user=request.user).update(
                        total_recorded_activities=F("total_recorded_activities") + 1
                    )
                log_audit_event(
                    action="NEAR_MISS_REPORTED",
                    actor=request.user,
                    target_type="activity",
                    target_id=str(activity.id),
                    request=request,
                )
            dispatch_safety_analysis_safely(
                request,
                activity,
                success_message="Near Miss report submitted and official print-ready form prepared.",
            )
            # Auto-populate investigation finding / recommendations if left blank
            activity.refresh_from_db()
            updates = []
            if not nm_report.investigation_finding.strip():
                nm_report.investigation_finding = resolved_finding_text(nm_report)
                updates.append("investigation_finding")
            if not nm_report.recommendations.strip():
                nm_report.recommendations = resolved_recommendations_text(nm_report)
                updates.append("recommendations")
            if updates:
                nm_report.save(update_fields=updates)

            if request.headers.get("X-Requested-With") == "XMLHttpRequest":
                target_url = (
                    reverse("near_miss:print_form", args=[nm_report.id])
                    if request.POST.get("open_print_form") == "1"
                    else reverse("observations:detail", args=[activity.id])
                )
                return JsonResponse(
                    {
                        "ok": True,
                        "activity_id": str(activity.id),
                        "progress_url": reverse("observations:analysis_progress", args=[activity.id]),
                        "redirect_url": target_url,
                    },
                    status=200,
                )

            if request.POST.get("open_print_form") == "1":
                return redirect("near_miss:print_form", pk=nm_report.id)
            return redirect("observations:detail", pk=activity.id)

        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            err_parts = [f"{f}: {', '.join(str(e) for e in errs)}" for f, errs in form.errors.items()]
            return JsonResponse(
                {"ok": False, "error": " | ".join(err_parts) or "Please check the Near Miss form fields."},
                status=400,
            )

        return render(
            request,
            "near_miss/index.html",
            {"form": form, "reports": reports},
            status=400,
        )

    initial_loc = (request.GET.get("location") or "").strip()
    initial_data = {
        "project_no": "561",
        "project_name": "Ahmed Omar Hashem Station (A.O.H.S)",
        "sr_hse_supervisor_name": request.user.full_name,
        "safety_manager_name": "Eng. Nader Mohamed",
        "site_manager_name": "Eng. John Zarif",
    }
    if initial_loc:
        initial_data["optional_work_location"] = initial_loc
    return render(
        request,
        "near_miss/index.html",
        {"form": NearMissReportForm(initial=initial_data), "reports": reports},
    )


@login_required
def near_miss_print_view(request, pk):
    report = _get_accessible_nearmiss_or_403(request, pk)
    if report is None:
        return HttpResponseForbidden("Access denied.")
    return render(
        request,
        "near_miss/official_form_print.html",
        {
            "report": report,
            "finding_text": resolved_finding_text(report),
            "recommendations_text": resolved_recommendations_text(report),
            "location_text": (
                report.optional_work_location
                or report.activity.work_location_text
                or "Ahmed Omar Hashem Station (A.O.H.S)"
            ),
        },
    )


@login_required
def near_miss_docx_view(request, pk):
    report = _get_accessible_nearmiss_or_403(request, pk)
    if report is None:
        return HttpResponseForbidden("Access denied.")
    docx_bytes = build_official_near_miss_docx(report)
    resp = HttpResponse(
        docx_bytes,
        content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )
    resp["Content-Disposition"] = f'attachment; filename="Near_Miss_561_{str(report.id)[:8]}.docx"'
    return resp


@login_required
def near_miss_pdf_view(request, pk):
    report = _get_accessible_nearmiss_or_403(request, pk)
    if report is None:
        return HttpResponseForbidden("Access denied.")
    docx_bytes = build_official_near_miss_docx(report)
    pdf_bytes = convert_docx_bytes_to_pdf_bytes(
        docx_bytes,
        fallback_title=f"Near Miss Report - {report.activity.title}",
    )
    resp = HttpResponse(pdf_bytes, content_type="application/pdf")
    resp["Content-Disposition"] = f'inline; filename="Near_Miss_561_{str(report.id)[:8]}.pdf"'
    return resp
