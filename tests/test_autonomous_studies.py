from types import SimpleNamespace

import pytest
from django.urls import reverse

from apps.accounts.models import CustomUser
from apps.ai_analysis.progress import get_analysis_progress
from apps.ai_analysis.study_engine import UNVERIFIED_CONTROL_TEXT, run_autonomous_study_generation
from apps.ai_analysis.study_schemas import (
    HazidRowSchema,
    HazidStudyOutputSchema,
    HazopDeviationSchema,
    HazopNodeSchema,
    HazopStudyOutputSchema,
    RiskAssessmentOutputSchema,
    RiskScenarioSchema,
    StudyQCValidationSchema,
)
from apps.hazid.exports import export_hazid_pdf_bytes
from apps.hazid.models import HazidStudy
from apps.hazop.exports import export_hazop_pdf_bytes
from apps.hazop.models import HazopStudy
from apps.risk_assessment.engine import evaluate_study_risk, get_or_create_corporate_6x6_matrix
from apps.risk_assessment.exports import export_risk_pdf_bytes
from apps.risk_assessment.models import RiskAssessment, StudyWorkflowStatus


class _StubStudyGeminiClient:
    def __init__(self, study_output):
        self.study_output = study_output
        self.settings = SimpleNamespace(model_id="gemini-4-hydrogen")

    def create_structured_interaction(self, *, response_schema, **kwargs):
        if response_schema is StudyQCValidationSchema:
            return (
                StudyQCValidationSchema(
                    passed=True,
                    duplicate_count=0,
                    qc_summary="QC verified: scenarios consistent with process parameters.",
                ),
                "resp-qc-1",
            )
        return self.study_output, "resp-study-1"


@pytest.mark.django_db
def test_6x6_matrix_engine_provisional_and_active():
    matrix_6 = get_or_create_corporate_6x6_matrix()
    res = evaluate_study_risk(4, 5, matrix_6)
    assert res.score == 20
    assert res.band_code == "LEVEL_1_HIGH"
    assert res.is_provisional is True
    assert "Provisional" in res.band_label


@pytest.mark.django_db
def test_autonomous_hazid_hazop_ra_pipelines_and_21_section_pdfs(client):
    eng = CustomUser.objects.create_user(
        email="eng-study@orascom-test.local",
        password="Password123!",
        full_name="Eng Study",
        role=CustomUser.Role.HSE_ENGINEER,
        must_change_password=False,
    )
    mgr = CustomUser.objects.create_user(
        email="mgr-study@orascom-test.local",
        password="Password123!",
        full_name="Mgr Study",
        role=CustomUser.Role.HSE_MANAGER,
        must_change_password=False,
    )

    # 1. HAZID Pipeline
    hazid_study = HazidStudy.objects.create(
        owner=eng,
        title="Pumping Station HAZID",
        purpose="Identify major hazards",
        scope="Booster pumps & headers",
        process_design_parameters="15 bar, 85 C, Treated Effluent",
    )
    hazid_out = HazidStudyOutputSchema(
        executive_summary="Comprehensive HAZID for Pumping Station Booster Unit.",
        system_equipment_description="Centrifugal booster pumps P-101A/B and discharge header.",
        conclusions="Close MAH actions prior to hydrotest.",
        hazards=[
            HazidRowSchema(
                h_no=f"H-00{i}",
                guideword="Overpressure",
                hazard_category="Process",
                hazard_description=f"Blocked discharge scenario {i} on P-101A/B",
                source_location="Pump Bay 1",
                possible_causes="Closed discharge isolation valve",
                top_event="Loss of containment",
                consequences="High pressure spray release",
                worst_credible_consequence="Serious injury / equipment rupture",
                mah="Yes" if i == 1 else "No",
                existing_controls="Not verified from supplied evidence — site confirmation required.",
                initial_likelihood=4,
                initial_severity=4,
                current_likelihood=4,
                current_severity=4,
                recommendations=["Install locked-open car seal & pressure transmitter"],
                isd_opportunities="Select pump shutoff head below pipe MAWP",
                action_party="Process Safety",
                residual_likelihood=2,
                residual_severity=4,
            )
            for i in range(1, 7)
        ],
    )
    run_autonomous_study_generation(
        study_type="HAZID",
        study_obj=hazid_study,
        progress_key="prog-hazid-1",
        matrix_choice="6x6",
        client=_StubStudyGeminiClient(hazid_out),
    )
    hazid_study.refresh_from_db()
    assert hazid_study.study_status == StudyWorkflowStatus.GENERATED_REVIEW_REQUIRED
    assert hazid_study.hazards.count() == 6
    assert UNVERIFIED_CONTROL_TEXT in hazid_study.hazards.first().existing_controls
    assert get_analysis_progress("prog-hazid-1")["percent"] == 100
    assert export_hazid_pdf_bytes(hazid_study).startswith(b"%PDF-")

    # 2. HAZOP Pipeline
    hazop_study = HazopStudy.objects.create(
        owner=eng,
        title="Discharge Header HAZOP",
        purpose="Examine process deviations",
        scope_in="Node 1 & Node 2",
        process_design_parameters="15 bar, 120 C",
    )
    hazop_out = HazopStudyOutputSchema(
        executive_summary="IEC 61882 HAZOP for Discharge Header.",
        system_equipment_description="Header piping and flow control loop.",
        conclusions="Verify PSV sizing and complete instrumentation loop checks.",
        nodes=[
            HazopNodeSchema(node_id="N-001", description="Pump Suction Line", design_intent="Deliver fluid at 3 bar"),
            HazopNodeSchema(node_id="N-002", description="Pump Discharge Header", design_intent="Deliver fluid at 15 bar"),
        ],
        deviations=[
            HazopDeviationSchema(
                node_id="N-001" if i <= 3 else "N-002",
                deviation_id=f"D-00{i}",
                parameter="Flow",
                guideword="No",
                deviation=f"No Flow Scenario {i}",
                design_intent="Continuous flow to header",
                causes=["Suction strainer plugged"],
                consequences_unmitigated="Pump cavitation and seal failure",
                existing_safeguards=["Local pressure gauge"],
                recommendations=["Install low-flow trip"],
                initial_likelihood=3,
                initial_severity=4,
                current_likelihood=3,
                current_severity=4,
                residual_likelihood=2,
                residual_severity=4,
                action_party="Instrumentation",
            )
            for i in range(1, 7)
        ],
    )
    run_autonomous_study_generation(
        study_type="HAZOP",
        study_obj=hazop_study,
        progress_key="prog-hazop-1",
        matrix_choice="5x5",
        client=_StubStudyGeminiClient(hazop_out),
    )
    hazop_study.refresh_from_db()
    assert hazop_study.nodes.count() == 2
    assert hazop_study.deviations.count() == 6
    assert export_hazop_pdf_bytes(hazop_study).startswith(b"%PDF-")

    # 3. Semi-Quantitative Risk Assessment Pipeline
    ra = RiskAssessment.objects.create(
        owner=eng,
        title="H-301 Heat Exchanger RA",
        purpose="Semi-quantitative risk evaluation",
        scope="Shell and tube heat exchanger H-301",
        process_design_parameters="15 bar, 120 C",
    )
    ra_out = RiskAssessmentOutputSchema(
        executive_summary="Semi-quantitative Risk Assessment for H-301.",
        system_equipment_description="Shell & tube heat exchanger H-301.",
        conclusions="Implement tube rupture relief protection.",
        scenarios=[
            RiskScenarioSchema(
                risk_ref_no=f"#{i}",
                activity_step=f"H-301 Operation Step {i}",
                potential_hazard=f"Tube rupture / overpressure scenario {i}",
                who_might_be_harmed="Operators and maintenance technicians",
                causes=["Corrosion or thermal shock"],
                consequences="High-pressure gas/liquid release",
                existing_controls="Not verified from supplied evidence — site confirmation required.",
                proposed_controls_with_standards=["Install thermal/tube rupture PSV per ASME BPVC Sec VIII & API 520"],
                initial_likelihood=4,
                initial_severity=5,
                residual_likelihood=2,
                residual_severity=4,
                action_party="Engineering",
            )
            for i in range(1, 7)
        ],
    )
    run_autonomous_study_generation(
        study_type="RISK_ASSESSMENT",
        study_obj=ra,
        progress_key="prog-ra-1",
        matrix_choice="6x6",
        client=_StubStudyGeminiClient(ra_out),
    )
    ra.refresh_from_db()
    assert ra.hazards.count() == 6
    assert export_risk_pdf_bytes(ra).startswith(b"%PDF-")

    # 4. RBAC & HTTP Verification: Engineer cannot approve, Manager can approve, PDF endpoint returns 200
    client.force_login(eng)
    resp_pdf = client.get(reverse("hazid:export_pdf", kwargs={"pk": hazid_study.id}))
    assert resp_pdf.status_code == 200
    assert resp_pdf["Content-Type"] == "application/pdf"

    client.post(reverse("hazid:review_status", kwargs={"pk": hazid_study.id}), {"new_study_status": "APPROVED"})
    hazid_study.refresh_from_db()
    assert hazid_study.study_status != StudyWorkflowStatus.APPROVED

    client.force_login(mgr)
    client.post(reverse("hazid:review_status", kwargs={"pk": hazid_study.id}), {"new_study_status": "APPROVED"})
    hazid_study.refresh_from_db()
    assert hazid_study.study_status == StudyWorkflowStatus.APPROVED

    # 5. Exact 3-field forms & inline row editing
    ra_page = client.get(reverse("risk_assessment:index")).content.decode()
    assert 'name="description"' in ra_page
    assert 'name="activity_type"' in ra_page
    assert 'name="location"' in ra_page
    assert 'name="purpose"' not in ra_page

    hazid_page = client.get(reverse("hazid:index")).content.decode()
    assert 'name="executive_summary"' in hazid_page
    assert 'name="purpose"' in hazid_page
    assert 'name="scope"' in hazid_page
    assert 'name="process_design_parameters"' not in hazid_page

    first_h = hazid_study.hazards.first()
    client.post(
        reverse("hazid:detail", kwargs={"pk": hazid_study.id}),
        {
            "form_action": "edit_row",
            "row_id": str(first_h.id),
            "existing_controls": "Verified PTW-104 active on site",
            "recommendations": "Verify PSV-101 calibration",
            "action_party": "Process Safety Lead",
        },
    )
    first_h.refresh_from_db()
    assert first_h.action_party == "Process Safety Lead"
    assert first_h.review_status == "REVIEWED"

    # 6. GeminiHydrogenClient.from_settings(), resilient schema normalization, extra_scripts, & regenerate endpoint
    from apps.ai_analysis.client import GeminiHydrogenClient

    gh_client = GeminiHydrogenClient.from_settings()
    assert gh_client.settings.model_id == "gemini-4-hydrogen"

    resilient_ra = RiskAssessmentOutputSchema.model_validate({
        "executive_summary": "Short",
        "conclusions": "Done",
        "scenarios": [
            {
                "risk_ref_no": "R-01",
                "activity_step": "Welding pipe tie-in",
                "potential_hazard": "Spark ignition near hydrocarbon line",
                "who_might_be_harmed": "Welders",
                "causes": [],
                "consequences": "Fire/explosion",
                "existing_controls": "",
                "proposed_controls_with_standards": [],
                "initial_likelihood": 99,
                "initial_severity": 0,
                "residual_likelihood": 2,
                "residual_severity": 5,
                "action_party": "",
                "evidence_classification": "UNKNOWN_CLASS",
            }
        ],
    })
    assert len(resilient_ra.scenarios) == 1
    assert resilient_ra.scenarios[0].initial_likelihood == 6
    assert resilient_ra.scenarios[0].initial_severity == 1
    assert UNVERIFIED_CONTROL_TEXT in resilient_ra.scenarios[0].existing_controls
    assert resilient_ra.scenarios[0].evidence_classification == "AI_ENGINEERING_INFERENCE"

    # Script loading verified on all 3 index & detail pages
    assert "analysis-loader.js" in ra_page
    assert "analysis-loader.js" in hazid_page
    hzop_page = client.get(reverse("hazop:index")).content.decode()
    assert "analysis-loader.js" in hzop_page

    # Re-Run endpoint works cleanly
    regen_resp = client.post(
        reverse("risk_assessment:regenerate", kwargs={"pk": ra.id}),
        headers={"X-Requested-With": "XMLHttpRequest"},
    )
    assert regen_resp.status_code == 200
    assert regen_resp.json()["ok"] is True
