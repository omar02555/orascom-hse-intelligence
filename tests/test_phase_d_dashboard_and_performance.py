"""Phase D tests: Real-DB Manager Dashboard KPIs, 10 Chart.js feeds, and AI Performance Analysis."""

from __future__ import annotations

import pytest
from django.core.files.base import ContentFile
from django.test import Client
from django.urls import reverse

from apps.accounts.models import CustomUser
from apps.ai_analysis.models import AIAnalysis, DetectedHazard
from apps.ai_analysis.performance_analyzer import (
    LIMITED_DIVERSITY_REQUIRED_STATEMENT,
    analyze_engineer_performance,
)
from apps.analytics.services import compute_corporate_kpis, compute_ten_charts_payload
from apps.observations.models import Activity, ActivityMedia
from apps.performance.models import PerformanceInsight


@pytest.mark.django_db
def test_ai_performance_rules_recurrence_duplicates_and_limited_diversity(strong_password):
    mgr = CustomUser.objects.create_manager(
        email="mgr@orascom.local", full_name="Manager", password=strong_password
    )
    eng = CustomUser.objects.create_user(
        email="eng@orascom.local",
        full_name="Engineer A",
        password=strong_password,
        created_by=mgr,
        must_change_password=False,
    )

    # Create 2 activities in the same hazard category ('electrical') with distinct photos,
    # where the first was CLOSED and the second recurred in the same optional location text.
    a1 = Activity.objects.create(
        engineer=eng,
        title="Broken plug #1",
        description="Removed damaged 3-pin plug",
        work_location_text="Workshop Bay 1",
        status=Activity.Status.CLOSED,
    )
    ActivityMedia.objects.create(
        activity=a1,
        file=ContentFile(b"img1", name="a1.jpg"),
        sha256="a" * 64,
    )
    an1 = AIAnalysis.objects.create(activity=a1, summary="Broken plug")
    DetectedHazard.objects.create(
        analysis=an1,
        hazard_name="Damaged Electrical Plug",
        hazard_category="electrical",
        severity_band="CRITICAL",
        directly_observed_evidence="Cracked plug casing",
        reasonable_safety_inference="Shock risk",
        unverifiable_from_photograph=["Circuit energized state"],
        image_region="Center",
        why_dangerous="Shock",
        potential_consequences="Electrocution",
    )

    a2 = Activity.objects.create(
        engineer=eng,
        title="Broken plug #2",
        description="Another plug failed in same bay",
        work_location_text="Workshop Bay 1",
        status=Activity.Status.ANALYSIS_COMPLETED,
    )
    ActivityMedia.objects.create(
        activity=a2,
        file=ContentFile(b"img2", name="a2.jpg"),
        sha256="b" * 64,
    )
    an2 = AIAnalysis.objects.create(activity=a2, summary="Recurrent plug failure")
    DetectedHazard.objects.create(
        analysis=an2,
        hazard_name="Damaged Electrical Plug",
        hazard_category="electrical",
        severity_band="HIGH",
        directly_observed_evidence="Exposed conductors",
        reasonable_safety_inference="Shock risk",
        unverifiable_from_photograph=["Circuit voltage"],
        image_region="Center",
        why_dangerous="Shock",
        potential_consequences="Electrocution",
    )

    perf = analyze_engineer_performance(eng)
    assert perf["metrics"]["total_activities"] == 2
    assert perf["metrics"]["post_closure_recurrences"] == 1
    assert perf["metrics"]["duplicate_media_count"] == 0
    explanations = "\n".join(i["explanation"] for i in perf["insights"])
    assert LIMITED_DIVERSITY_REQUIRED_STATEMENT in explanations
    assert any(i["insight_type"] == "REPEATED_PATTERN" for i in perf["insights"])

    # Manager dashboard & performance override
    c_mgr = Client()
    assert c_mgr.login(email="mgr@orascom.local", password=strong_password)
    perf_resp = c_mgr.get(
        reverse("performance:engineer_detail", kwargs={"engineer_id": eng.id})
    )
    assert perf_resp.status_code == 200
    insight = PerformanceInsight.objects.first()
    assert insight is not None

    override_resp = c_mgr.post(
        reverse("performance:override_insight", kwargs={"insight_id": insight.id}),
        {
            "override_status": "CHALLENGED",
            "manager_comment": "Engineer was assigned specifically to electrical tool audit this week.",
        },
    )
    assert override_resp.status_code == 302
    insight.refresh_from_db()
    assert insight.override_status == PerformanceInsight.OverrideStatus.CHALLENGED

    # Real DB KPIs & 10 Chart.js feeds
    kpis = compute_corporate_kpis()
    assert kpis["total_activities"] == 2
    assert kpis["verified_closures"] == 1
    assert kpis["critical_findings"] == 1
    charts = compute_ten_charts_payload()
    assert len(charts) == 10
    charts_http = c_mgr.get(reverse("analytics:charts_data"))
    assert charts_http.status_code == 200

    # Engineer cannot access Manager dashboard or charts JSON
    c_eng = Client()
    assert c_eng.login(email="eng@orascom.local", password=strong_password)
    assert c_eng.get(reverse("analytics:charts_data")).status_code == 403
    assert c_eng.get(reverse("performance:manager_index")).status_code == 403
