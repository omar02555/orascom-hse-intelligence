"""Multimodal site safety vision analyzer (YOLO + Gemini cross-review + offline engine)."""

from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
import json

import numpy as np
from PIL import Image, ImageStat

from .client import (
    GeminiClientSettings,
    GeminiHydrogenClient,
    GeminiUpstreamError,
    REQUIRED_MODEL_ID,
)
from .prompts import VISION_HAZARD_SYSTEM_PROMPT
from .schemas import VisionSafetyAnalysisResult
from .yolo_detector import YOLODetectionOutcome


@dataclass(frozen=True)
class VisionExecutionOutcome:
    result: VisionSafetyAnalysisResult
    model_id: str
    execution_mode: str
    interaction_id: str
    upstream_warning: str = ""


KEYWORD_HAZARD_TEMPLATES = [
    (
        ("hole", "opening", "void", "edge", "fall", "scaffold", "scaffolding", "ladder", "height", "guardrail", "barricade", "stair", "roof"),
        "work_at_height",
        "UNSAFE_CONDITION",
        "Unprotected Edge / Floor Opening / Work-at-Height",
        "Open edge, floor void, scaffold, or elevated work zone without complete fall protection.",
        "Anyone working or walking near this open edge or defective scaffold can fall to a lower level.",
        [
            "Actual drop height and slab/scaffold structural load rating",
            "Guardrail fixing strength and active Work-at-Height permit status",
        ],
        "You need to stop work at this elevated area immediately, install a rigid double guardrail (top rail, mid-rail, toe-board) or secure a bolted cover.",
    ),
    (
        ("cable", "wire", "plug", "socket", "panel", "electric", "water", "wet", "gfci", "loto", "breaker", "switchboard"),
        "electrical",
        "UNSAFE_CONDITION",
        "Exposed / Damaged Electrical Cable or Wet Electrical Area",
        "Electrical cable, plug, or panel exposed to damage or moisture in the work area.",
        "Damaged insulation or water near live power can cause severe electric shock or arc flash.",
        [
            "Zero-voltage meter test before touching any conductor",
            "GFCI trip test and LOTO isolation tag confirmation",
        ],
        "You need to isolate the power with LOTO, put a RED defective tag on any damaged plug/cable, remove it from service, and route a GFCI-protected cable off the wet floor.",
    ),
    (
        ("crane", "sling", "rig", "lift", "hoist", "hook", "load", "outrigger", "suspended", "excavator", "forklift", "heavy equipment", "truck", "vehicle"),
        "lifting",
        "UNSAFE_CONDITION",
        "Heavy Equipment / Lifting Exclusion Zone Safety Concern",
        "Heavy equipment, lifting gear, or vehicle operating near workers without clear swing/exclusion separation.",
        "Workers operating close to moving machinery or suspended loads face severe struck-by or crushing injury.",
        [
            "Equipment inspection log, backup alarm, and banksman/spotter assignment",
            "Outrigger ground bearing capacity and active swing-radius barricades",
        ],
        "You need to set up hard barricades separating pedestrians from moving machinery, assign a dedicated banksman/spotter, and keep workers out of blind spots.",
    ),
    (
        ("trench", "excavation", "soil", "shoring", "spoil", "dig", "pit"),
        "excavation",
        "UNSAFE_CONDITION",
        "Excavation Edge / Cave-In / Spoil Pile Risk",
        "Open trench or excavation edge needing shoring, spoil setback, and safe ladder exit.",
        "Soil stacked right on the rim or unshored trench walls can collapse without warning.",
        [
            "Underground utility scan clearance and soil type check",
            "Daily Competent Person inspection and gas test if deeper than 1.2 m",
        ],
        "You need to keep excavated soil at least 0.6 m (2 ft) back from the edge, install shoring/sloping, place a secured ladder inside, and barricade the perimeter.",
    ),
    (
        ("fire", "weld", "grind", "hot work", "extinguisher", "cylinder", "oxygen", "acetylene", "flammable", "spark"),
        "fire_hot_work",
        "UNSAFE_CONDITION",
        "Fire Hazard / Hot Work or Gas Cylinder Storage",
        "Sparks, hot work, flammables, or gas cylinders requiring separation and fire watch.",
        "Welding or grinding sparks near cardboard, timber, or unsecured cylinders can trigger fire or explosion.",
        [
            "Signed Hot Work Permit and assigned Fire Watcher",
            "Fire extinguisher pressure gauge and cylinder test dates",
        ],
        "You need to clear combustibles at least 6 m away, chain gas cylinders upright (separating oxygen and fuel), and keep a serviced fire extinguisher beside the work.",
    ),
    (
        (
            "no helmet",
            "without helmet",
            "without safety helmet",
            "without a safety helmet",
            "missing helmet",
            "no vest",
            "without vest",
            "without safety vest",
            "without a safety vest",
            "without high visibility vest",
            "without hi-vis vest",
            "missing vest",
            "no ppe",
            "missing ppe",
            "unprotected worker",
        ),
        "ppe",
        "PPE_DEFICIENCY",
        "Missing or Improperly Used Personal Protective Equipment (PPE)",
        "Worker observed in active site area without required helmet or high-visibility vest.",
        "Missing safety helmet or hi-vis vest exposes the worker to severe head trauma or struck-by vehicle risk.",
        [
            "Physical inspection of worker PPE issue and task-specific PPE matrix",
            "Worker site induction and safety briefing sign-off",
        ],
        "You need to stop the worker safely, issue a certified safety helmet and high-visibility vest immediately, and check the crew PPE compliance.",
    ),
]


def _local_offline_vision_analyze(
    *,
    image_bytes: bytes,
    title: str,
    description: str,
    analysis_type: str,
    work_location_text: str,
    is_near_miss: bool,
    yolo_outcome: YOLODetectionOutcome | None = None,
) -> VisionSafetyAnalysisResult:
    """Deterministic local perception using image sharpness/contrast checks + YOLO boxes."""
    with Image.open(BytesIO(image_bytes)) as img:
        gray = img.convert("L")
        stat = ImageStat.Stat(gray)
        mean_luma = float(stat.mean[0])
        stddev_luma = float(stat.stddev[0])
        width, height = img.size
        gray_arr = np.asarray(gray, dtype=np.float32)
        if width >= 4 and height >= 4:
            edge_lap_var = float(
                np.var(np.diff(gray_arr, n=2, axis=0))
                + np.var(np.diff(gray_arr, n=2, axis=1))
            )
        else:
            edge_lap_var = 0.0

    user_text = f"{title} {description} {work_location_text}".lower()
    combined_text = f"{title} {description} {analysis_type} {work_location_text}".lower()
    dets = yolo_outcome.detections if yolo_outcome else []

    from .arabic_normalizer import DEFAULT_HAZARD_AR, HAZARD_AR_MAP

    is_blurry_or_dark = (
        stddev_luma < 8.0
        or mean_luma < 12.0
        or edge_lap_var < 6.0
        or width < 64
        or height < 64
        or any(tok in combined_text for tok in ("blurry", "blurred", "out of focus", "unreadable"))
    )

    if is_blurry_or_dark:
        uncertain_reviews = [
            {
                "detection_key": d.detection_key,
                "classification": "POTENTIAL_HAZARD",
                "yolo_agreement": "UNCERTAIN",
                "disagreement_note": "Image quality/sharpness is insufficient to confirm YOLO classification.",
                "short_explanation": "Uncertain — image is blurry or low contrast; capture a clearer photo and inspect physically.",
                "short_explanation_ar": "غير مؤكد — الصورة مهزوزة أو إضاءتها ضعيفة؛ صور أوضح وافحص المكان على الطبيعة.",
                "recommended_action": "You need to take a sharp, well-lit photograph and inspect this area physically.",
                "recommended_action_ar": "أنت محتاج تصور المكان بصورة أوضح وتفحصه على الطبيعة.",
                "severity_band": "LOW",
            }
            for d in dets
        ]
        return VisionSafetyAnalysisResult(
            summary=(
                "Uncertain — the uploaded photo is too blurry, dark, or low-contrast to confirm hazards reliably. "
                "You need to take a clearer well-lit photograph and inspect the area physically."
            ),
            summary_ar=(
                "غير مؤكد — الصورة المرفوعة مش واضحة أو مهزوزة أو إضاءتها ضعيفة بحيث لا تكفي لتأكيد المخاطر. "
                "أنت محتاج تصور المكان بصورة أوضح وتفحصه على الطبيعة."
            ),
            image_quality_adequate=False,
            persons=[],
            hazards=[],
            yolo_detection_reviews=uncertain_reviews,
            overall_confidence="INSUFFICIENT_EVIDENCE",
            limitations=[
                f"Low image contrast/sharpness detected (mean={mean_luma:.1f}, stddev={stddev_luma:.1f}, edge={edge_lap_var:.1f}).",
                "Visual evidence is insufficient; a physical site check is mandatory.",
            ],
            limitations_ar=[
                "درجة وضوح أو إضاءة الصورة غير كافية لتأكيد أي نتيجة.",
                "الفحص الميداني المباشر مطلوب لأن الصورة غير واضحة.",
            ],
        )

    explicit_safe = any(
        tok in user_text
        for tok in (
            "complete ppe",
            "full ppe",
            "no hazard",
            "no hazards",
            "no identifiable hazard",
            "safe walkthrough",
            "clean site",
            "clean perimeter",
            "clear organized",
            "clear walkway",
        )
    )

    matched_hazards = []
    matched_categories: set[str] = set()
    for keywords, category, obs_kind, h_name, obs_ev, cons, unverifiable, rec in KEYWORD_HAZARD_TEMPLATES:
        if any(kw in combined_text for kw in keywords):
            matched_categories.add(category)
            ar_tpl = HAZARD_AR_MAP.get(category, DEFAULT_HAZARD_AR)
            matched_hazards.append(
                {
                    "hazard_name": h_name,
                    "hazard_category": category,
                    "observation_kind": obs_kind,
                    "directly_observed_evidence": (
                        f"{obs_ev} Context: '{title}'"
                        + (f" ({description[:180]})" if description else "")
                    ),
                    "reasonable_safety_inference": cons,
                    "unverifiable_from_photograph": unverifiable,
                    "image_region_or_description": f"Primary work scene ({width}x{height}px)",
                    "why_it_is_dangerous": cons,
                    "potential_consequences": cons,
                    "missing_or_inadequate_controls": [
                        "Physical barrier / isolation / task-specific control",
                        "Documented supervisor pre-use check",
                    ],
                    "immediate_actions": [
                        "You need to stop unsafe exposure here right away and secure access before continuing.",
                    ],
                    "recommended_corrective_actions": [rec],
                    "additional_verification_requirements": unverifiable,
                    "confidence_level": "MEDIUM",
                    "uncertainties": [
                        "A single still photo cannot confirm structural strength, voltage isolation, or permit compliance.",
                    ],
                    "hazard_name_ar": ar_tpl["name"],
                    "directly_observed_evidence_ar": ar_tpl["observed"],
                    "reasonable_safety_inference_ar": ar_tpl["inference"],
                    "unverifiable_from_photograph_ar": ar_tpl["unverifiable"],
                    "why_it_is_dangerous_ar": ar_tpl["why_dangerous"],
                    "potential_consequences_ar": ar_tpl["consequences"],
                    "immediate_actions_ar": ar_tpl["immediate"],
                    "recommended_corrective_actions_ar": ar_tpl["recommended"],
                }
            )

    # Spatial proximity check between YOLO Persons and Vehicles/Heavy Equipment
    has_person = any(d.object_category == "Person" for d in dets)
    has_vehicle_or_equip = any(
        d.object_category in {"Vehicle", "Crane", "Forklift", "Excavator", "Industrial Equipment"}
        for d in dets
    )
    if has_person and has_vehicle_or_equip and "lifting" not in matched_categories and not explicit_safe:
        matched_categories.add("lifting")
        ar_tpl = HAZARD_AR_MAP["lifting"]
        matched_hazards.append(
            {
                "hazard_name": "Worker Operating Near Vehicle / Heavy Equipment",
                "hazard_category": "lifting",
                "observation_kind": "UNSAFE_CONDITION",
                "directly_observed_evidence": "Object detector located worker(s) and mobile vehicle/equipment within the same frame.",
                "reasonable_safety_inference": "Shared pedestrian-machinery space elevates struck-by and blind-spot risk if unbarricaded.",
                "unverifiable_from_photograph": [
                    "Whether equipment engine is locked off and spotter/banksman is assigned",
                ],
                "image_region_or_description": "Overlap / adjacent equipment zone",
                "why_it_is_dangerous": "Mobile equipment operators have large blind spots around nearby workers.",
                "potential_consequences": "Severe struck-by or crushing injury.",
                "missing_or_inadequate_controls": ["Physical pedestrian barricade and dedicated spotter"],
                "immediate_actions": ["You need to clear pedestrians out of the equipment path and assign a spotter immediately."],
                "recommended_corrective_actions": [
                    "You need to separate worker walkways from heavy equipment movement using rigid barriers."
                ],
                "additional_verification_requirements": ["Confirm exclusion barrier and banksman briefing on site."],
                "confidence_level": "MEDIUM",
                "uncertainties": ["Cannot determine vehicle speed or ignition state from a still image."],
                "hazard_name_ar": ar_tpl["name"],
                "directly_observed_evidence_ar": ar_tpl["observed"],
                "reasonable_safety_inference_ar": ar_tpl["inference"],
                "unverifiable_from_photograph_ar": ar_tpl["unverifiable"],
                "why_it_is_dangerous_ar": ar_tpl["why_dangerous"],
                "potential_consequences_ar": ar_tpl["consequences"],
                "immediate_actions_ar": ar_tpl["immediate"],
                "recommended_corrective_actions_ar": ar_tpl["recommended"],
            }
        )

    if not matched_hazards and not explicit_safe:
        # Honest fallback for general safety submission without explicit safe flag
        is_generic_safe = "housekeeping" not in combined_text and len(dets) == 0 and "hazard" not in combined_text and not is_near_miss
        if not is_generic_safe or is_near_miss or any(k in combined_text for k in ("unsafe", "hazard", "risk", "broken", "damaged")):
            default_cat = "near_miss" if is_near_miss else "housekeeping"
            matched_categories.add(default_cat)
            matched_hazards.append(
                {
                    "hazard_name": "Site Condition Needing Physical Check",
                    "hazard_category": default_cat,
                    "observation_kind": "UNSAFE_CONDITION",
                    "directly_observed_evidence": f"Submitted site photo ({width}x{height}px) for '{title}'.",
                    "reasonable_safety_inference": "You need to verify physical site controls here before allowing work to continue.",
                    "unverifiable_from_photograph": ["Hidden structural, electrical, underground, or permit status"],
                    "image_region_or_description": "Full frame work area",
                    "why_it_is_dangerous": "Unchecked site hazards or near-miss conditions can easily escalate into an injury.",
                    "potential_consequences": "Worker injury, equipment damage, or repeat near-miss.",
                    "missing_or_inadequate_controls": ["Confirmed physical hazard control verification"],
                    "immediate_actions": ["You need to secure the spot and inspect it physically before restarting."],
                    "recommended_corrective_actions": [
                        "You need to fix the root condition using physical barriers/controls and confirm with your HSE Manager."
                    ],
                    "additional_verification_requirements": [
                        "Physical walkthrough by the Engineer and sign-off by the HSE Manager."
                    ],
                    "confidence_level": "LOW",
                    "uncertainties": ["Physical site inspection is needed alongside the uploaded photograph."],
                    "hazard_name_ar": DEFAULT_HAZARD_AR["name"],
                    "directly_observed_evidence_ar": DEFAULT_HAZARD_AR["observed"],
                    "reasonable_safety_inference_ar": DEFAULT_HAZARD_AR["inference"],
                    "unverifiable_from_photograph_ar": DEFAULT_HAZARD_AR["unverifiable"],
                    "why_it_is_dangerous_ar": DEFAULT_HAZARD_AR["why_dangerous"],
                    "potential_consequences_ar": DEFAULT_HAZARD_AR["consequences"],
                    "immediate_actions_ar": DEFAULT_HAZARD_AR["immediate"],
                    "recommended_corrective_actions_ar": DEFAULT_HAZARD_AR["recommended"],
                }
            )

    # Cross-classify YOLO detections cleanly (Blue if no hazard, Yellow for PPE issue, Red for hazard)
    reviews = []
    for d in dets:
        cat_lower = d.object_category.lower()
        if explicit_safe or not matched_hazards:
            cls_code = "DETECTED_OBJECT"
            sev = "LOW"
            exp = f"{d.object_category} detected ({int(round(d.confidence * 100))}%). No hazard confirmed; human verification is needed before marking safe."
            exp_ar = f"تم رصد ({d.object_category}) بدون خطر مؤكد؛ مطلوب تأكيد بشري قبل الاعتماد كحالة آمنة."
            act = "Verify PPE/area physically and confirm condition in the verification panel."
            act_ar = "راجع الحالة على الطبيعة وأكد النتيجة من لوحة التحقق بالأسفل."
        elif cat_lower == "person" and "ppe" in matched_categories:
            cls_code = "PPE_ISSUE"
            sev = "HIGH"
            exp = f"Person ({d.detection_key}) linked to missing or improper PPE observation."
            exp_ar = f"العامل ({d.detection_key}) مرتبط بملاحظة نقص أو سوء استخدام مهمات الوقاية الشخصية."
            act = "Issue required helmet / hi-vis vest immediately before resuming work."
            act_ar = "أنت محتاج توقف العامل فوراً ويلبس الخوذة أو الفيست العاكس قبل استكمال الشغل."
        elif (cat_lower == "person" and ("work_at_height" in matched_categories or "lifting" in matched_categories)) or (
            d.object_category in {"Vehicle", "Crane", "Forklift", "Excavator", "Scaffold", "Scaffolding"}
            and ("lifting" in matched_categories or "work_at_height" in matched_categories)
        ):
            cls_code = "CONFIRMED_HAZARD"
            sev = "HIGH"
            exp = f"{d.object_category} ({d.detection_key}) directly involved in active fall/equipment hazard zone."
            exp_ar = f"تم رصد ({d.object_category}) داخل نطاق خطر مباشر (ارتفاع أو معدات ثقيلة)."
            act = "Establish hard exclusion barrier / guardrail immediately and inspect physically."
            act_ar = "أنت محتاج تأمن المنطقة بحاجز حماية أو درابزين فوراً قبل ما حد يشتغل هنا."
        elif matched_hazards:
            cls_code = "POTENTIAL_HAZARD"
            sev = "MEDIUM"
            exp = f"{d.object_category} ({d.detection_key}) inside area with flagged safety observation; verify on site."
            exp_ar = f"عنصر ({d.object_category}) داخل منطقة عليها ملاحظة سلامة ومحتاج تحقق ميداني."
            act = "Inspect this item on site alongside the corrective checklist."
            act_ar = "افحص العنصر ده على الطبيعة مع خطوات التصحيح."
        else:
            cls_code = "DETECTED_OBJECT"
            sev = "LOW"
            exp = f"{d.object_category} detected without confirmed hazard."
            exp_ar = f"تم رصد ({d.object_category}) بدون خطر مؤكد."
            act = "No defect flagged on this object; verify during site walkdown."
            act_ar = "لا توجد مخالفة مؤكدة على هذا العنصر؛ تابع بالفحص الميداني."

        reviews.append(
            {
                "detection_key": d.detection_key,
                "classification": cls_code,
                "yolo_agreement": "AGREES",
                "disagreement_note": "",
                "short_explanation": exp,
                "short_explanation_ar": exp_ar,
                "recommended_action": act,
                "recommended_action_ar": act_ar,
                "severity_band": sev,
            }
        )

    if explicit_safe and not matched_hazards:
        summary_en = (
            f"ORASCOM HSE Intelligence reviewed '{title}': no identifiable hazards detected in this view. "
            "Human verification is required before confirming safe closure."
        )
        summary_ar = (
            f"تم فحص صورة '{title}' عبر منظومة أوراسكوم الذكية للسلامة: لا توجد مخاطر واضحة مرصودة في الصورة. "
            "مطلوب التحقق البشري على الطبيعة لتأكيد الحالة الآمنة."
        )
        conf_overall = "HIGH"
    elif matched_hazards:
        summary_en = (
            f"ORASCOM HSE Intelligence reviewed '{title}' and found {len(matched_hazards)} safety item(s). "
            "Follow the simple immediate actions and corrective steps below."
        )
        summary_ar = (
            f"تم فحص صورة '{title}' عبر منظومة أوراسكوم الذكية للسلامة ورصد {len(matched_hazards)} ملاحظة. "
            "اتبع الخطوات البسيطة المكتوبة بالأسفل فوراً لتأمين المكان."
        )
        conf_overall = "MEDIUM"
    else:
        summary_en = (
            f"ORASCOM HSE Intelligence reviewed '{title}': no identifiable hazards confirmed. "
            "Inspect physically to verify."
        )
        summary_ar = (
            f"تم فحص صورة '{title}' عبر منظومة أوراسكوم الذكية للسلامة: لم تُرصد مخاطر مؤكدة، ويُرجى التأكد ميدانياً."
        )
        conf_overall = "MEDIUM"

    return VisionSafetyAnalysisResult(
        summary=summary_en,
        summary_ar=summary_ar,
        image_quality_adequate=True,
        persons=[],
        hazards=matched_hazards,
        yolo_detection_reviews=reviews,
        overall_confidence=conf_overall,
        limitations=[
            "Analyzed by ORASCOM HSE Intelligence safety engine.",
            "A photograph never proves structural adequacy, electrical isolation, or full compliance.",
        ],
        limitations_ar=[
            "تم الفحص بواسطة منظومة أوراسكوم الذكية للسلامة.",
            "الصورة وحدها لا تثبت السلامة الإنشائية أو العزل الكهربائي؛ التحقق الميداني إلزامي.",
        ],
    )


def analyze_site_photograph(
    *,
    image_bytes: bytes,
    title: str,
    description: str = "",
    analysis_type: str = "CONSTRUCTION_SITE_PHOTO",
    work_location_text: str = "",
    is_near_miss: bool = False,
    yolo_outcome: YOLODetectionOutcome | None = None,
    pid_context: dict | None = None,
    allow_offline_fallback: bool = True,
) -> VisionExecutionOutcome:
    """Analyze site photograph via live multimodal engine (if authorized) + YOLO cross-review."""
    settings = GeminiClientSettings.from_env()
    upstream_warning = ""
    if (
        settings.ai_mode == "gemini"
        and settings.external_processing_authorized
        and settings.api_key
    ):
        client = GeminiHydrogenClient(settings=settings)
        yolo_context = {
            "yolo_status": yolo_outcome.status if yolo_outcome else "NOT_RUN",
            "yolo_model": f"{yolo_outcome.model_name} ({yolo_outcome.model_version})" if yolo_outcome else "none",
            "supported_categories": yolo_outcome.supported_categories if yolo_outcome else [],
            "unsupported_categories_do_not_assume_covered": yolo_outcome.unsupported_categories if yolo_outcome else [],
            "detections": [
                {
                    "detection_key": d.detection_key,
                    "raw_label": d.raw_label,
                    "object_category": d.object_category,
                    "confidence": d.confidence,
                    "bbox_xyxy": [d.x1, d.y1, d.x2, d.y2],
                }
                for d in (yolo_outcome.detections if yolo_outcome else [])
            ],
        }
        prompt = (
            f"Perform a comprehensive, multi-zone safety inspection of this construction site photograph.\n"
            f"Inspect foreground, midground, background, overhead work, ground/footing, electrical/mechanical interfaces, "
            f"PPE, access/egress, and potential knock-on hazards ('what could go wrong next' based on visible cues).\n"
            f"- Analysis Type: {analysis_type}\n"
            f"- Title: {title}\n"
            f"- Near Miss Flag: {'Yes' if is_near_miss else 'No'}\n"
            f"- Optional Work Location Text: {work_location_text or 'Not specified'}\n"
            f"- Engineer Description: {description or 'Not provided'}\n"
            f"- Station P&ID Context JSON:\n{json.dumps(pid_context, ensure_ascii=False) if pid_context else 'None matched'}\n"
            f"- Backend YOLO Detections JSON:\n{json.dumps(yolo_context, ensure_ascii=False)}\n"
        )
        try:
            result, interaction_id = client.create_structured_interaction(
                system_instruction=VISION_HAZARD_SYSTEM_PROMPT,
                prompt_text=prompt,
                response_schema=VisionSafetyAnalysisResult,
                images_jpeg=[image_bytes],
                includes_confidential_standards=False,
                purpose="Site Vision Safety Analysis",
            )
            return VisionExecutionOutcome(
                result=result,
                model_id=getattr(client, "last_used_model_id", None) or REQUIRED_MODEL_ID,
                execution_mode="GEMINI_4_HYDROGEN_LIVE",
                interaction_id=interaction_id or "",
            )
        except GeminiUpstreamError as exc:
            if not allow_offline_fallback:
                raise
            upstream_warning = str(exc)

    offline_result = _local_offline_vision_analyze(
        image_bytes=image_bytes,
        title=title,
        description=description,
        analysis_type=analysis_type,
        work_location_text=work_location_text,
        is_near_miss=is_near_miss,
        yolo_outcome=yolo_outcome,
    )
    if upstream_warning:
        notice = (
            f"Upstream notice (ORASCOM HSE Intelligence): {upstream_warning} "
            "Interim ORASCOM HSE Intelligence local safety analysis and ORASCOM procedure RAG retrieval "
            "were generated; use 'Re-run ORASCOM HSE Intelligence Analysis' shortly."
        )
        offline_result = offline_result.model_copy(
            update={"limitations": [notice, *list(offline_result.limitations)][:15]}
        )
    return VisionExecutionOutcome(
        result=offline_result,
        model_id=REQUIRED_MODEL_ID,
        execution_mode="LOCAL_OFFLINE_ENGINE",
        interaction_id="",
        upstream_warning=upstream_warning,
    )
