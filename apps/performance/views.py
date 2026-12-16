"""Manager-only Individual Engineer Performance Dashboard, Charts API, & Override views."""

from __future__ import annotations

from collections import Counter
from datetime import timedelta

from django.contrib import messages
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.accounts.i18n import get_request_language
from apps.accounts.models import CustomUser
from apps.accounts.permissions import manager_required
from apps.ai_analysis.arabic_normalizer import localize_performance_insight
from apps.ai_analysis.models import DetectedHazard
from apps.ai_analysis.performance_analyzer import analyze_engineer_performance
from apps.audit.services import log_audit_event
from apps.observations.models import Activity

from .models import EngineerPerformanceSnapshot, PerformanceInsight


def build_individual_engineer_charts_data(engineer: CustomUser, lang: str = "en") -> dict:
    """Compute 6 real-DB Chart.js datasets for an individual engineer."""
    is_ar = lang == "ar"
    activities = list(
        Activity.objects.filter(engineer=engineer)
        .prefetch_related("ai_analyses__hazards")
        .order_by("created_at")
    )

    # 1. Daily activity submissions timeline (continuous local dates, min 7-day baseline)
    daily_counts_dt: Counter = Counter(timezone.localtime(act.created_at).date() for act in activities)
    if daily_counts_dt:
        max_day = max(daily_counts_dt.keys())
        min_day = min(min(daily_counts_dt.keys()), max_day - timedelta(days=6))
        all_days = [min_day + timedelta(days=i) for i in range((max_day - min_day).days + 1)]
        timeline_labels = [d.strftime("%Y-%m-%d") for d in all_days]
        timeline_values = [daily_counts_dt.get(d, 0) for d in all_days]
    else:
        today_local = timezone.localdate()
        all_days = [today_local - timedelta(days=i) for i in range(6, -1, -1)]
        timeline_labels = [d.strftime("%Y-%m-%d") for d in all_days]
        timeline_values = [0 for _ in all_days]

    # 2. Activity type breakdown
    type_counts: Counter[str] = Counter(act.activity_type for act in activities)
    type_labels = (
        ["تحليل صور", "حوادث وشيكة", "قبل / بعد"]
        if is_ar
        else ["Photo Analysis", "Near Miss", "Before / After"]
    )
    type_values = [
        type_counts.get(Activity.ActivityType.PHOTO_ANALYSIS, 0),
        type_counts.get(Activity.ActivityType.NEAR_MISS, 0),
        type_counts.get(Activity.ActivityType.BEFORE_AFTER, 0),
    ]

    # 3. Hazard category distribution
    cat_counts: Counter[str] = Counter()
    sev_counts: Counter[str] = Counter()
    for act in activities:
        latest = act.latest_analysis
        if latest:
            for haz in latest.hazards.all():
                cat_counts[haz.hazard_category or "other"] += 1
                sev_counts[haz.severity_band or DetectedHazard.SeverityBand.MEDIUM] += 1

    cat_sorted = cat_counts.most_common(8)
    hazard_labels = [k for k, _ in cat_sorted]
    hazard_values = [v for _, v in cat_sorted]

    # 4. Severity distribution
    sev_keys = [
        DetectedHazard.SeverityBand.CRITICAL,
        DetectedHazard.SeverityBand.HIGH,
        DetectedHazard.SeverityBand.MEDIUM,
        DetectedHazard.SeverityBand.LOW,
    ]
    sev_labels = (
        ["حرج", "مرتفع", "متوسط", "منخفض"]
        if is_ar
        else ["Critical", "High", "Medium", "Low"]
    )
    sev_values = [sev_counts.get(k, 0) for k in sev_keys]

    # 5. Processing & closure pipeline
    status_counts: Counter[str] = Counter(act.status for act in activities)
    pipe_labels = (
        ["قيد التوضيح / مرفوع", "مكتمل التحليل", "تم تسجيل إجراء", "بانتظار مراجعة المدير", "معتمد / مغلق"]
        if is_ar
        else ["Uploaded / Needs Info", "Analysis Completed", "Action Recorded", "Manager Review", "Verified / Closed"]
    )
    pipe_values = [
        status_counts.get(Activity.Status.DRAFT, 0)
        + status_counts.get(Activity.Status.UPLOADED, 0)
        + status_counts.get(Activity.Status.PROCESSING, 0)
        + status_counts.get(Activity.Status.NEEDS_CLARIFICATION, 0),
        status_counts.get(Activity.Status.ANALYSIS_COMPLETED, 0),
        status_counts.get(Activity.Status.ACTION_RECORDED, 0),
        status_counts.get(Activity.Status.MANAGER_REVIEW_REQUIRED, 0),
        status_counts.get(Activity.Status.VERIFIED, 0) + status_counts.get(Activity.Status.CLOSED, 0),
    ]

    # 6. Quality & follow-through profile (%)
    computed = analyze_engineer_performance(engineer)
    m = computed["metrics"]
    total = max(m["total_activities"], 1)
    unique_evidence_rate = round(
        max(0.0, (m["total_activities"] - m["duplicate_media_count"]) / total * 100.0), 1
    ) if m["total_activities"] else 0.0
    quality_labels = (
        ["اكتمال التقارير %", "حلول هندسية فأعلى %", "الإغلاق المعتمد %", "فرادة الأدلة %"]
        if is_ar
        else ["Completeness %", "Engineering+ Controls %", "Verified Closure %", "Unique Evidence %"]
    )
    quality_values = [
        m["completeness_rate"],
        m["hierarchy_engineering_plus_rate"],
        m["verified_closure_rate"],
        unique_evidence_rate,
    ]

    return {
        "activity_timeline": {"labels": timeline_labels, "values": timeline_values},
        "activity_types": {"labels": type_labels, "values": type_values},
        "hazard_categories": {"labels": hazard_labels, "values": hazard_values},
        "severity_split": {"labels": sev_labels, "values": sev_values},
        "status_pipeline": {"labels": pipe_labels, "values": pipe_values},
        "quality_profile": {"labels": quality_labels, "values": quality_values},
    }


@manager_required
def manager_performance_index_view(request):
    engineers = CustomUser.objects.filter(
        role=CustomUser.Role.HSE_ENGINEER
    ).select_related("engineer_profile").order_by("full_name")

    rows = []
    for eng in engineers:
        result = analyze_engineer_performance(eng)
        rows.append({"engineer": eng, "metrics": result["metrics"]})

    return render(
        request,
        "performance/index.html",
        {"engineer_rows": rows},
    )


@manager_required
def performance_overview_charts_data_view(request):
    engineers = list(
        CustomUser.objects.filter(role=CustomUser.Role.HSE_ENGINEER).order_by("full_name")
    )
    name_counts = Counter(e.full_name for e in engineers)
    labels: list[str] = []
    activities_vals: list[int] = []
    actions_vals: list[int] = []
    closures_vals: list[int] = []
    for eng in engineers:
        m = analyze_engineer_performance(eng)["metrics"]
        lbl = f"{eng.full_name} ({eng.email})" if name_counts[eng.full_name] > 1 else eng.full_name
        labels.append(lbl)
        activities_vals.append(m["total_activities"])
        actions_vals.append(m["corrective_actions_recorded"])
        closures_vals.append(m["verified_closures"])

    return JsonResponse(
        {
            "labels": labels,
            "activities": activities_vals,
            "actions_recorded": actions_vals,
            "verified_closures": closures_vals,
        }
    )


@manager_required
def engineer_performance_charts_data_view(request, engineer_id):
    engineer = get_object_or_404(
        CustomUser,
        pk=engineer_id,
        role=CustomUser.Role.HSE_ENGINEER,
    )
    lang = get_request_language(request)
    return JsonResponse(build_individual_engineer_charts_data(engineer, lang=lang))


@manager_required
def engineer_performance_detail_view(request, engineer_id):
    engineer = get_object_or_404(
        CustomUser.objects.select_related("engineer_profile"),
        pk=engineer_id,
        role=CustomUser.Role.HSE_ENGINEER,
    )
    latest_snapshot = engineer.performance_snapshots.prefetch_related("insights").first()

    if latest_snapshot is None or request.GET.get("refresh") == "1":
        computed = analyze_engineer_performance(engineer)
        with transaction.atomic():
            latest_snapshot = EngineerPerformanceSnapshot.objects.create(
                engineer=engineer,
                generated_by=request.user,
                metrics=computed["metrics"],
            )
            for item in computed["insights"]:
                PerformanceInsight.objects.create(
                    snapshot=latest_snapshot,
                    insight_type=item["insight_type"],
                    title=item["title"],
                    explanation=item["explanation"],
                    supporting_activity_ids=item["supporting_activity_ids"],
                    confidence_level=item["confidence_level"],
                    limitations=item["limitations"],
                )
        log_audit_event(
            action="ENGINEER_PERFORMANCE_ANALYZED",
            actor=request.user,
            target_type="custom_user",
            target_id=str(engineer.id),
            request=request,
        )

    lang = get_request_language(request)
    raw_insights = latest_snapshot.insights.select_related("overridden_by").all()
    insights = []
    for ins in raw_insights:
        loc = localize_performance_insight(ins, lang)
        insights.append(
            {
                "id": ins.id,
                "title": loc["title"],
                "explanation": loc["explanation"],
                "limitations": loc["limitations"],
                "supporting_activity_ids": ins.supporting_activity_ids,
                "override_status": ins.override_status,
                "get_override_status_display": ins.get_override_status_display(),
                "confidence_level": ins.confidence_level,
                "manager_comment": ins.manager_comment,
                "overridden_by": ins.overridden_by,
            }
        )
    recent_activities = engineer.activities.all()[:15]

    return render(
        request,
        "performance/engineer_detail.html",
        {
            "engineer": engineer,
            "profile": getattr(engineer, "engineer_profile", None),
            "snapshot": latest_snapshot,
            "metrics": latest_snapshot.metrics,
            "insights": insights,
            "recent_activities": recent_activities,
            "override_choices": PerformanceInsight.OverrideStatus.choices,
        },
    )


@manager_required
@require_POST
def override_insight_view(request, insight_id):
    insight = get_object_or_404(
        PerformanceInsight.objects.select_related("snapshot__engineer"),
        pk=insight_id,
    )
    status = request.POST.get("override_status", "").strip()
    comment = request.POST.get("manager_comment", "").strip()
    valid_statuses = {c[0] for c in PerformanceInsight.OverrideStatus.choices}
    if status not in valid_statuses or len(comment) < 3:
        messages.error(request, "Select a valid review status and provide a managerial comment.")
        return redirect(
            "performance:engineer_detail",
            engineer_id=insight.snapshot.engineer.id,
        )

    insight.override_status = status
    insight.manager_comment = comment
    insight.overridden_by = request.user
    insight.overridden_at = timezone.now()
    insight.save(
        update_fields=[
            "override_status",
            "manager_comment",
            "overridden_by",
            "overridden_at",
        ]
    )
    log_audit_event(
        action="AI_PERFORMANCE_INSIGHT_REVIEWED",
        actor=request.user,
        target_type="performance_insight",
        target_id=str(insight.id),
        request=request,
        metadata={"override_status": status, "engineer_id": str(insight.snapshot.engineer.id)},
    )
    messages.success(request, "Manager review recorded on AI performance insight.")
    return redirect(
        "performance:engineer_detail",
        engineer_id=insight.snapshot.engineer.id,
    )
