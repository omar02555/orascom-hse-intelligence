"""Real-database corporate KPIs and 10-chart aggregation engine for HSE Manager Dashboard."""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import timedelta

from django.db.models import Count
from django.utils import timezone

from apps.accounts.models import CustomUser
from apps.ai_analysis.models import DetectedHazard
from apps.observations.models import Activity, BeforeAfterComparison


def filter_manager_activities(params):
    qs = Activity.objects.select_related("engineer").prefetch_related(
        "ai_analyses__hazards",
        "selected_actions",
        "before_after_comparison",
    )
    engineer_id = (params.get("engineer") or "").strip()
    date_from = (params.get("date_from") or "").strip()
    date_to = (params.get("date_to") or "").strip()
    activity_type = (params.get("activity_type") or "").strip()
    hazard_category = (params.get("hazard_category") or "").strip()
    status = (params.get("status") or "").strip()
    location_q = (params.get("location_q") or "").strip()

    if engineer_id:
        qs = qs.filter(engineer_id=engineer_id)
    if date_from:
        qs = qs.filter(created_at__date__gte=date_from)
    if date_to:
        qs = qs.filter(created_at__date__lte=date_to)
    if activity_type:
        qs = qs.filter(activity_type=activity_type)
    if hazard_category:
        qs = qs.filter(ai_analyses__hazards__hazard_category__iexact=hazard_category).distinct()
    if status:
        qs = qs.filter(status=status)
    if location_q:
        qs = qs.filter(work_location_text__icontains=location_q)
    return qs


def compute_corporate_kpis(params=None) -> dict:
    params = params or {}
    now = timezone.now()
    qs = filter_manager_activities(params)
    activities = list(qs)

    active_engineers = CustomUser.objects.filter(
        role=CustomUser.Role.HSE_ENGINEER,
        account_status=CustomUser.AccountStatus.ACTIVE,
        is_active=True,
    ).count()

    total_activities = len(activities)
    daily_activities = sum(1 for a in activities if a.created_at >= now - timedelta(days=1))
    weekly_activities = sum(1 for a in activities if a.created_at >= now - timedelta(days=7))
    monthly_activities = sum(1 for a in activities if a.created_at >= now - timedelta(days=30))

    hazards = list(
        DetectedHazard.objects.filter(analysis__activity__in=qs)
    )
    total_hazards = len(hazards)
    critical_findings = sum(
        1 for h in hazards if h.severity_band == DetectedHazard.SeverityBand.CRITICAL
    )
    near_miss_reports = sum(
        1
        for a in activities
        if a.activity_type == Activity.ActivityType.NEAR_MISS or a.is_near_miss
    )
    corrective_actions_recorded = sum(1 for a in activities if a.selected_actions.exists())
    verified_closures = sum(
        1 for a in activities if a.status in (Activity.Status.VERIFIED, Activity.Status.CLOSED)
    )
    overdue_or_unverified = sum(
        1
        for a in activities
        if a.status not in (Activity.Status.VERIFIED, Activity.Status.CLOSED)
    )

    cat_counts = Counter(h.hazard_category for h in hazards)
    repeated_hazard_patterns = sum(1 for _, c in cat_counts.items() if c >= 2)

    return {
        "active_engineers": active_engineers,
        "total_activities": total_activities,
        "daily_activities": daily_activities,
        "weekly_activities": weekly_activities,
        "monthly_activities": monthly_activities,
        "total_hazards": total_hazards,
        "critical_findings": critical_findings,
        "near_miss_reports": near_miss_reports,
        "corrective_actions_recorded": corrective_actions_recorded,
        "verified_closures": verified_closures,
        "overdue_or_unverified": overdue_or_unverified,
        "repeated_hazard_patterns": repeated_hazard_patterns,
    }


def compute_ten_charts_payload(params=None) -> dict:
    """Build real-DB datasets for all 10 Chart.js visualizations (Part 14.2)."""
    params = params or {}
    qs = filter_manager_activities(params)
    activities = list(qs)
    hazards = list(DetectedHazard.objects.filter(analysis__activity__in=qs).select_related("analysis__activity"))

    # 1. Engineer Activity Comparison (group by engineer_id; disambiguate shared full names)
    name_to_ids = defaultdict(set)
    eng_names = {}
    eng_id_counts = Counter()
    for a in activities:
        name_to_ids[a.engineer.full_name].add(a.engineer_id)
        eng_names[a.engineer_id] = (a.engineer.full_name, a.engineer.email)
        eng_id_counts[a.engineer_id] += 1
    eng_counts = {}
    for eng_id, count in eng_id_counts.items():
        full_name, email = eng_names[eng_id]
        label = f"{full_name} ({email})" if len(name_to_ids[full_name]) > 1 else full_name
        eng_counts[label] = count
    # 2. Engineer Activity Timeline (by local day, minimum 7-day continuous baseline)
    day_counts = Counter(timezone.localtime(a.created_at).date() for a in activities)
    if day_counts:
        max_day = max(day_counts.keys())
        min_day = min(min(day_counts.keys()), max_day - timedelta(days=6))
        span_days = (max_day - min_day).days
        all_days_dt = [min_day + timedelta(days=i) for i in range(span_days + 1)]
        sorted_days = [d.strftime("%Y-%m-%d") for d in all_days_dt]
        day_counts_str = {d.strftime("%Y-%m-%d"): day_counts.get(d, 0) for d in all_days_dt}
    else:
        today_local = timezone.localdate()
        all_days_dt = [today_local - timedelta(days=i) for i in range(6, -1, -1)]
        sorted_days = [d.strftime("%Y-%m-%d") for d in all_days_dt]
        day_counts_str = {d: 0 for d in sorted_days}
    day_counts = day_counts_str
    # 3. Hazard Category Distribution (normalize snake_case / casing cleanly)
    def _norm_cat(raw_cat: str) -> str:
        c = (raw_cat or "other").strip()
        text = c.replace("_", " ").title() if "_" in c else c.title()
        for acr in ("PPE", "LOTO", "MEWP", "PTW", "HSE"):
            text = text.replace(acr.title(), acr)
        return text

    cat_counts = Counter(_norm_cat(h.hazard_category) for h in hazards)
    # 4. Critical vs Non-Critical Findings
    critical_n = sum(1 for h in hazards if h.severity_band == DetectedHazard.SeverityBand.CRITICAL)
    non_critical_n = len(hazards) - critical_n
    # 5. Near Miss Trends (by day)
    nm_days = Counter(
        timezone.localtime(a.created_at).strftime("%Y-%m-%d")
        for a in activities
        if a.activity_type == Activity.ActivityType.NEAR_MISS or a.is_near_miss
    )
    # 6. Corrective Action Effectiveness (Recorded vs Verified Closed vs Open)
    verified_n = sum(1 for a in activities if a.status in (Activity.Status.VERIFIED, Activity.Status.CLOSED))
    action_only_n = sum(
        1
        for a in activities
        if a.selected_actions.exists() and a.status not in (Activity.Status.VERIFIED, Activity.Status.CLOSED)
    )
    no_action_n = max(len(activities) - verified_n - action_only_n, 0)
    # 7. Before / After Outcomes
    ba_counts = Counter(
        BeforeAfterComparison.objects.filter(activity__in=qs).values_list("ai_assessment", flat=True)
    )
    # 8. Repeated Hazard Trends (categories appearing >= 2 times)
    repeated_cats = {k: v for k, v in cat_counts.items() if v >= 2}
    # 9. Observation Quality Trends (completeness rate by day)
    day_complete = defaultdict(lambda: [0, 0])
    for a in activities:
        d = timezone.localtime(a.created_at).strftime("%Y-%m-%d")
        day_complete[d][1] += 1
        if a.description.strip() and a.media_items.exists():
            day_complete[d][0] += 1
    quality_series = [
        round((day_complete[d][0] / day_complete[d][1]) * 100.0, 1) if day_complete[d][1] else None
        for d in sorted_days
    ]
    # 10. Activity Volume Over Time (cumulative)
    cumulative = []
    running = 0
    for d in sorted_days:
        running += day_counts[d]
        cumulative.append(running)

    return {
        "engineer_comparison": {
            "labels": list(eng_counts.keys()),
            "values": list(eng_counts.values()),
        },
        "activity_timeline": {
            "labels": sorted_days,
            "values": [day_counts[d] for d in sorted_days],
        },
        "hazard_categories": {
            "labels": list(cat_counts.keys()),
            "values": list(cat_counts.values()),
        },
        "critical_vs_non_critical": {
            "labels": ["Critical", "Non-Critical"],
            "values": [critical_n, non_critical_n],
        },
        "near_miss_trends": {
            "labels": sorted_days,
            "values": [nm_days.get(d, 0) for d in sorted_days],
        },
        "action_effectiveness": {
            "labels": ["Verified Closed", "Action Recorded (Pending Verification)", "No Action Recorded"],
            "values": [verified_n, action_only_n, no_action_n],
        },
        "before_after_outcomes": {
            "labels": list(ba_counts.keys()) or ["No Before/After Submissions"],
            "values": list(ba_counts.values()) or [0],
        },
        "repeated_hazards": {
            "labels": list(repeated_cats.keys()) or ["No Repeated Patterns Yet"],
            "values": list(repeated_cats.values()) or [0],
        },
        "observation_quality": {
            "labels": sorted_days,
            "values": quality_series,
        },
        "cumulative_volume": {
            "labels": sorted_days,
            "values": cumulative,
        },
    }


def compute_integrated_modules_kpis() -> dict:
    """Real-database KPI summary cards for the 4 new modules and shared workflows."""
    from apps.chemical_safety.models import ChemicalRecord
    from apps.environmental_audit.models import EnvironmentalAudit, EnvironmentalFinding
    from apps.ptw.models import PermitToWork
    from apps.simops.models import SimopsInterfaceConflict, SimopsRecord
    from apps.workflows.models import CorrectiveActionItem

    all_chems = list(ChemicalRecord.objects.prefetch_related("sds_documents").all())
    return {
        "simops_active": SimopsRecord.objects.filter(status=SimopsRecord.Status.ACTIVE).count(),
        "simops_open_conflicts": SimopsInterfaceConflict.objects.filter(
            review_status__in=["OPEN", "ESCALATED"]
        ).count(),
        "ptw_active": PermitToWork.objects.filter(status=PermitToWork.Status.ACTIVE).count(),
        "ptw_pending": PermitToWork.objects.filter(
            status__in=["SUBMITTED", "TECHNICAL_REVIEW", "HSE_REVIEW"]
        ).count(),
        "env_audits_total": EnvironmentalAudit.objects.count(),
        "env_open_findings": EnvironmentalFinding.objects.exclude(
            status=EnvironmentalFinding.Status.VERIFIED_CLOSED
        ).count(),
        "chemicals_total": len(all_chems),
        "chemicals_missing_sds": sum(1 for c in all_chems if not c.has_current_sds),
        "capa_open": CorrectiveActionItem.objects.exclude(
            status__in=[
                CorrectiveActionItem.Status.VERIFIED_CLOSED,
                CorrectiveActionItem.Status.CANCELLED,
            ]
        ).count(),
    }
