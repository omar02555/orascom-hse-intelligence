from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import CustomUser
from apps.ai_analysis.models import AIAnalysis, DetectedHazard
from apps.analytics.services import compute_corporate_kpis, compute_ten_charts_payload
from apps.observations.models import Activity


@pytest.mark.django_db
def test_analytics_disambiguates_engineers_fills_continuous_days_and_avoids_fake_quality(client):
    manager = CustomUser.objects.create_user(
        email="mgr@orascom-test.local",
        password="Password123!",
        full_name="Omar Radwan",
        role=CustomUser.Role.HSE_MANAGER,
        must_change_password=False,
    )
    eng1 = CustomUser.objects.create_user(
        email="eng1@orascom-test.local",
        password="Password123!",
        full_name="Omar Radwan",
        role=CustomUser.Role.HSE_ENGINEER,
    )
    eng2 = CustomUser.objects.create_user(
        email="eng2@orascom-test.local",
        password="Password123!",
        full_name="Khaled Samir",
        role=CustomUser.Role.HSE_ENGINEER,
    )

    now = timezone.now()
    two_days_ago = now - timedelta(days=2)

    a1 = Activity.objects.create(
        engineer=eng1,
        activity_type=Activity.ActivityType.PHOTO_ANALYSIS,
        description="Scaffold missing guardrail",
        status=Activity.Status.ANALYSIS_COMPLETED,
    )
    Activity.objects.filter(pk=a1.pk).update(created_at=two_days_ago)

    a2 = Activity.objects.create(
        engineer=eng2,
        activity_type=Activity.ActivityType.NEAR_MISS,
        is_near_miss=True,
        description="Dropped wrench near trench",
        status=Activity.Status.VERIFIED,
    )
    Activity.objects.filter(pk=a2.pk).update(created_at=now)

    res1 = AIAnalysis.objects.create(activity=a1)
    DetectedHazard.objects.create(
        analysis=res1,
        hazard_name="Missing PPE",
        hazard_category="ppe_deficiency",
        severity_band=DetectedHazard.SeverityBand.CRITICAL,
    )

    kpis = compute_corporate_kpis({})
    assert kpis["total_activities"] == 2
    assert kpis["near_miss_reports"] == 1
    assert kpis["verified_closures"] == 1

    charts = compute_ten_charts_payload({})
    assert len(charts) == 10
    # Duplicate full_name "Omar Radwan" vs "Khaled Samir" -> 2 distinct entries
    assert sum(charts["engineer_comparison"]["values"]) == 2
    assert len(charts["engineer_comparison"]["labels"]) == 2
    assert "Khaled Samir" in charts["engineer_comparison"]["labels"]

    # Continuous 7-day baseline with 0 on gap days and None (not 0.0%) on empty quality days
    assert len(charts["activity_timeline"]["labels"]) == 7
    assert charts["activity_timeline"]["values"][-3:] == [1, 0, 1]
    assert charts["cumulative_volume"]["values"][-3:] == [1, 1, 2]
    assert charts["near_miss_trends"]["values"][-3:] == [0, 0, 1]
    assert charts["observation_quality"]["values"][-2] is None
    assert charts["hazard_categories"]["labels"] == ["PPE Deficiency"]

    # Manager HTTP endpoint returns identical 10 keys
    client.force_login(manager)
    resp = client.get(reverse("analytics:charts_data"))
    assert resp.status_code == 200
    assert set(resp.json().keys()) == set(charts.keys())
