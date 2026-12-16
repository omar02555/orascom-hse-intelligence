"""Phase E tests: Preserved Risk Assessment (HSE-P-04), HAZID, and HAZOP modules."""

from __future__ import annotations

import pytest
from django.test import Client
from django.urls import reverse

from apps.accounts.models import CustomUser
from apps.hazid.models import HazidStudy
from apps.hazop.models import HazopStudy
from apps.risk_assessment.engine import (
    MatrixNotActiveError,
    calculate_hse_p04_risk,
    get_or_create_default_matrix,
)
from apps.risk_assessment.models import RiskAssessment, RiskMatrixConfig


@pytest.mark.django_db
def test_hse_p04_deterministic_5x5_matrix_locked_until_verified_then_exact():
    matrix = get_or_create_default_matrix()
    assert matrix.production_scoring_active is False

    with pytest.raises(MatrixNotActiveError):
        calculate_hse_p04_risk(3, 4, matrix)

    matrix.configuration_status = RiskMatrixConfig.ConfigurationStatus.ACTIVE
    matrix.production_scoring_active = True
    matrix.receptor_aggregation_policy = RiskMatrixConfig.ReceptorPolicy.MAX_WORST_CASE
    matrix.save()

    # Validate all 25 cells match HSE-P-04 Rev 03 bands
    for l in range(1, 6):
        for s in range(1, 6):
            res = calculate_hse_p04_risk(l, s, matrix)
            assert res.score == l * s
            if l * s <= 6:
                assert res.band_code == "LOW"
            elif l * s <= 12:
                assert res.band_code == "MEDIUM"
            else:
                assert res.band_code == "HIGH_INTOLERABLE"
                assert res.work_permitted is False

    with pytest.raises(ValueError):
        calculate_hse_p04_risk(6, 1, matrix)


@pytest.mark.django_db
def test_hazid_and_hazop_crud_role_isolation_and_excel_pdf_exports(strong_password):
    mgr = CustomUser.objects.create_manager(
        email="mgr@orascom.local", full_name="Manager", password=strong_password
    )
    eng1 = CustomUser.objects.create_user(
        email="eng1@orascom.local",
        full_name="Eng 1",
        password=strong_password,
        created_by=mgr,
        must_change_password=False,
    )
    eng2 = CustomUser.objects.create_user(
        email="eng2@orascom.local",
        full_name="Eng 2",
        password=strong_password,
        created_by=mgr,
        must_change_password=False,
    )

    c1 = Client()
    assert c1.login(email="eng1@orascom.local", password=strong_password)

    # Create Risk Assessment + Excel export
    c1.post(
        reverse("risk_assessment:index"),
        {"title": "Tower Crane Erection", "activity_type": "Lifting"},
    )
    ra = RiskAssessment.objects.get(owner=eng1)
    c1.post(
        reverse("risk_assessment:detail", kwargs={"pk": ra.id}),
        {
            "activity_step": "Lift mast section",
            "potential_hazard": "Dropped load",
            "recommended_control": "Barricade swing radius",
        },
    )
    assert c1.get(reverse("risk_assessment:export_excel", kwargs={"pk": ra.id})).status_code == 200

    # Create HAZID + hazard + Excel & PDF export
    c1.post(reverse("hazid:index"), {"title": "Substation Civil Works HAZID"})
    hz = HazidStudy.objects.get(owner=eng1)
    c1.post(
        reverse("hazid:detail", kwargs={"pk": hz.id}),
        {
            "guideword": "Dropped Object",
            "source_location": "Crane Bay",
            "hazard_description": "Hoisting switchgear cabinet",
            "top_event": "Rigging failure",
        },
    )
    assert c1.get(reverse("hazid:export_excel", kwargs={"pk": hz.id})).status_code == 200
    pdf_resp = c1.get(reverse("hazid:export_pdf", kwargs={"pk": hz.id}))
    assert pdf_resp.status_code == 200
    assert pdf_resp["Content-Type"] == "application/pdf"

    # Create HAZOP + node + deviation + Excel & PDF export
    c1.post(reverse("hazop:index"), {"title": "Fuel Transfer Line HAZOP", "facility_type": "Depot"})
    hp = HazopStudy.objects.get(owner=eng1)
    c1.post(
        reverse("hazop:detail", kwargs={"pk": hp.id}),
        {"form_action": "add_node", "node_description": "Pump Discharge Header"},
    )
    c1.post(
        reverse("hazop:detail", kwargs={"pk": hp.id}),
        {
            "form_action": "add_deviation",
            "parameter": "Pressure",
            "guideword": "More",
            "design_intent": "Transfer diesel at 4 bar",
        },
    )
    assert c1.get(reverse("hazop:export_excel", kwargs={"pk": hp.id})).status_code == 200
    assert c1.get(reverse("hazop:export_pdf", kwargs={"pk": hp.id})).status_code == 200

    # Eng2 cannot access Eng1's HAZID or HAZOP studies
    c2 = Client()
    assert c2.login(email="eng2@orascom.local", password=strong_password)
    assert c2.get(reverse("hazid:detail", kwargs={"pk": hz.id})).status_code == 403
    assert c2.get(reverse("hazop:detail", kwargs={"pk": hp.id})).status_code == 403
