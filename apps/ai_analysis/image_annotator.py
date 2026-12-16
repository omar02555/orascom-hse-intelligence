"""Visual bounding-box annotator & 5-color state resolver for YOLO + AI + Human verification."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
from typing import Any

from django.core.files.base import ContentFile
from PIL import Image, ImageDraw, ImageFont

from .hazard_detector import classify_severity_band

FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/dejavu-sans-fonts/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
)

COLOR_BY_CLASSIFICATION: dict[str, dict[str, Any]] = {
    "CONFIRMED_HAZARD": {
        "hex": "#dc2626",
        "rgb": (220, 38, 38),
        "label_en": "Confirmed Hazard",
        "label_ar": "خطر مؤكد",
        "color_name": "Red",
    },
    "POTENTIAL_HAZARD": {
        "hex": "#ea580c",
        "rgb": (234, 88, 12),
        "label_en": "Potential Hazard (Needs Verification)",
        "label_ar": "خطر محتمل (يحتاج تحقق)",
        "color_name": "Orange",
    },
    "PPE_ISSUE": {
        "hex": "#eab308",
        "rgb": (234, 179, 8),
        "label_en": "Missing / Incorrect PPE",
        "label_ar": "نقص أو سوء استخدام مهمات الوقاية",
        "color_name": "Yellow",
    },
    "DETECTED_OBJECT": {
        "hex": "#0071e3",
        "rgb": (0, 113, 227),
        "label_en": "Detected Object (No Confirmed Hazard)",
        "label_ar": "عنصر مرصود بدون خطر مؤكد",
        "color_name": "Blue",
    },
    "VERIFIED_SAFE": {
        "hex": "#16a34a",
        "rgb": (22, 163, 74),
        "label_en": "Verified Acceptable Condition",
        "label_ar": "حالة آمنة معتمدة بشرياً",
        "color_name": "Green",
    },
}


def resolve_effective_box_state(det_obj, lang: str = "en") -> dict[str, Any]:
    """Combine immutable raw YOLO + AI assessment + latest Human Verification cleanly."""
    latest_human = det_obj.verifications.select_related("reviewed_by").first()
    raw_yolo = {
        "detection_id": det_obj.detection_key,
        "source_model_slot": det_obj.source_model_slot,
        "class_id": det_obj.class_id,
        "raw_label": det_obj.raw_label,
        "object_category": det_obj.object_category,
        "confidence": det_obj.confidence,
        "confidence_pct": round(det_obj.confidence * 100.0, 1),
        "bbox_xyxy": [det_obj.x1, det_obj.y1, det_obj.x2, det_obj.y2],
        "bbox_norm": [det_obj.norm_x1, det_obj.norm_y1, det_obj.norm_x2, det_obj.norm_y2],
    }

    ai_explanation = (
        (det_obj.ai_short_explanation_ar or det_obj.ai_short_explanation)
        if lang == "ar"
        else det_obj.ai_short_explanation
    )
    ai_action = (
        (det_obj.ai_corrective_action_ar or det_obj.ai_corrective_action)
        if lang == "ar"
        else det_obj.ai_corrective_action
    )

    ai_assessment = {
        "classification": det_obj.ai_classification,
        "yolo_agreement": det_obj.ai_yolo_agreement,
        "disagreement_reason": det_obj.ai_disagreement_reason,
        "short_explanation": ai_explanation,
        "corrective_action": ai_action,
        "severity": det_obj.ai_severity,
    }

    human_verification = None
    hidden = False
    effective_cls = det_obj.ai_classification
    verification_status = "PENDING_HUMAN_REVIEW"
    effective_explanation = ai_explanation
    effective_action = ai_action

    if latest_human is not None:
        verification_status = latest_human.decision
        human_verification = {
            "id": str(latest_human.id),
            "decision": latest_human.decision,
            "decision_label": latest_human.get_decision_display(),
            "corrected_description": latest_human.corrected_description,
            "corrected_action": latest_human.corrected_action,
            "reviewer_notes": latest_human.reviewer_notes,
            "reviewed_by": latest_human.reviewed_by.full_name,
            "reviewed_at": latest_human.created_at.strftime("%Y-%m-%d %H:%M"),
        }
        if latest_human.decision == "REJECTED":
            hidden = True
        elif latest_human.decision == "UNCERTAIN":
            effective_cls = "POTENTIAL_HAZARD"
        elif latest_human.decision in COLOR_BY_CLASSIFICATION:
            effective_cls = latest_human.decision

        if latest_human.corrected_description.strip():
            effective_explanation = latest_human.corrected_description.strip()
        if latest_human.corrected_action.strip():
            effective_action = latest_human.corrected_action.strip()

    # Enforce rule: Green ONLY when positively verified safe by human reviewer
    if effective_cls == "VERIFIED_SAFE" and verification_status != "VERIFIED_SAFE":
        effective_cls = "DETECTED_OBJECT"

    palette = COLOR_BY_CLASSIFICATION.get(
        effective_cls,
        COLOR_BY_CLASSIFICATION["DETECTED_OBJECT"],
    )

    return {
        "id": str(det_obj.id),
        "detection_key": det_obj.detection_key,
        "raw_yolo": raw_yolo,
        "ai_assessment": ai_assessment,
        "human_verification": human_verification,
        "effective_state": {
            "hidden": hidden,
            "classification": effective_cls,
            "classification_label": palette["label_ar"] if lang == "ar" else palette["label_en"],
            "color_hex": palette["hex"],
            "color_rgb": palette["rgb"],
            "color_name": palette["color_name"],
            "explanation": effective_explanation,
            "recommended_action": effective_action,
            "verification_status": verification_status,
        },
    }


def render_annotated_jpeg(original_bytes: bytes, resolved_boxes: list[dict[str, Any]]) -> bytes:
    """Draw actual YOLO boxes onto a copy of original_bytes (original file stays untouched)."""
    with Image.open(BytesIO(original_bytes)) as src:
        canvas = src.convert("RGB")
        draw = ImageDraw.Draw(canvas)
        width, height = canvas.size
        line_w = max(2, min(6, width // 220))
        font = ImageFont.load_default()

        for box in resolved_boxes:
            eff = box["effective_state"]
            if eff["hidden"]:
                continue
            raw = box["raw_yolo"]
            x1, y1, x2, y2 = raw["bbox_xyxy"]
            color = eff["color_rgb"]

            # Outer contrast halo + sharp colored bounding box
            draw.rectangle([x1, y1, x2, y2], outline=(255, 255, 255), width=line_w + 2)
            draw.rectangle([x1, y1, x2, y2], outline=color, width=line_w)

            tag_text = f"{raw['detection_id']} {raw['object_category']} {int(round(raw['confidence'] * 100))}%"
            text_bbox = draw.textbbox((0, 0), tag_text, font=font)
            tw = text_bbox[2] - text_bbox[0] + 10
            th = text_bbox[3] - text_bbox[1] + 6
            pill_y0 = max(0.0, y1 - th - 2)
            pill_x0 = max(0.0, min(width - tw, x1))
            draw.rectangle(
                [pill_x0, pill_y0, pill_x0 + tw, pill_y0 + th],
                fill=color,
            )
            text_color = (15, 23, 42) if eff["classification"] == "PPE_ISSUE" else (255, 255, 255)
            draw.text((pill_x0 + 5, pill_y0 + 3), tag_text, fill=text_color, font=font)

        out = BytesIO()
        canvas.save(out, format="JPEG", quality=92)
        return out.getvalue()


def refresh_yolo_run_annotated_image(yolo_run) -> None:
    """Re-render and persist the private annotated image after YOLO run or human review."""
    with yolo_run.source_media.file.open("rb") as fh:
        orig_bytes = fh.read()
    boxes = [
        resolve_effective_box_state(det, lang="en")
        for det in yolo_run.detections.all()
    ]
    annotated_bytes = render_annotated_jpeg(orig_bytes, boxes)
    yolo_run.annotated_image.save(
        f"annotated_{yolo_run.activity_id}.jpg",
        ContentFile(annotated_bytes),
        save=True,
    )


def _load_annotation_font(font_size: int) -> ImageFont.ImageFont | ImageFont.FreeTypeFont:
    for candidate in FONT_CANDIDATES:
        if Path(candidate).is_file():
            try:
                return ImageFont.truetype(candidate, size=font_size)
            except Exception:
                continue
    return ImageFont.load_default()


def normalize_box_2d(
    box_2d: Any,
    width: int,
    height: int,
) -> tuple[list[float], list[float]] | None:
    """Validate [ymin, xmin, ymax, xmax] scaled 0..1000 and convert to pixel + normalized xyxy."""
    if not isinstance(box_2d, (list, tuple)) or len(box_2d) != 4:
        return None
    if width <= 0 or height <= 0:
        return None
    try:
        ymin, xmin, ymax, xmax = (float(v) for v in box_2d)
    except (TypeError, ValueError):
        return None

    ymin = max(0.0, min(1000.0, ymin))
    ymax = max(0.0, min(1000.0, ymax))
    xmin = max(0.0, min(1000.0, xmin))
    xmax = max(0.0, min(1000.0, xmax))
    if ymin > ymax:
        ymin, ymax = ymax, ymin
    if xmin > xmax:
        xmin, xmax = xmax, xmin
    if (xmax - xmin) < 4.0 or (ymax - ymin) < 4.0:
        return None

    nx1, ny1, nx2, ny2 = xmin / 1000.0, ymin / 1000.0, xmax / 1000.0, ymax / 1000.0
    x1, y1, x2, y2 = nx1 * width, ny1 * height, nx2 * width, ny2 * height
    return ([round(x1, 1), round(y1, 1), round(x2, 1), round(y2, 1)], [round(nx1, 5), round(ny1, 5), round(nx2, 5), round(ny2, 5)])


def _box_iou_norm(a: list[float], b: list[float]) -> float:
    ix1, iy1 = max(a[0], b[0]), max(a[1], b[1])
    ix2, iy2 = min(a[2], b[2]), min(a[3], b[3])
    iw, ih = max(0.0, ix2 - ix1), max(0.0, iy2 - iy1)
    inter = iw * ih
    if inter <= 0.0:
        return 0.0
    area_a = max(0.0, a[2] - a[0]) * max(0.0, a[3] - a[1])
    area_b = max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])
    union = area_a + area_b - inter
    return inter / union if union > 0.0 else 0.0


def _hazard_classification(obs_kind: str, severity_band: str) -> str:
    if obs_kind == "PPE_DEFICIENCY":
        return "PPE_ISSUE"
    if obs_kind == "UNCERTAIN":
        return "POTENTIAL_HAZARD"
    if severity_band in ("CRITICAL", "HIGH"):
        return "CONFIRMED_HAZARD"
    return "POTENTIAL_HAZARD"


def build_ai_hazard_boxes_from_result(
    vision_res_or_analysis: Any,
    width: int,
    height: int,
    *,
    lang: str = "en",
    raw_hazards: list[dict] | None = None,
) -> list[dict[str, Any]]:
    """Extract renderable AI spatial boxes (HZ-xx / PPE-xx) from VisionSafetyAnalysisResult or AIAnalysis."""
    boxes: list[dict[str, Any]] = []
    if width <= 0 or height <= 0:
        return boxes

    # Support either Pydantic VisionSafetyAnalysisResult or Django AIAnalysis instance
    is_model_instance = hasattr(vision_res_or_analysis, "_meta")
    if is_model_instance:
        hazards_iter = list(vision_res_or_analysis.hazards.all())
        persons_iter = list(vision_res_or_analysis.persons_ppe or [])
        if raw_hazards is None:
            raw_hazards = (vision_res_or_analysis.raw_payload or {}).get("hazards") or []
    else:
        hazards_iter = list(getattr(vision_res_or_analysis, "hazards", []) or [])
        persons_iter = list(getattr(vision_res_or_analysis, "persons", []) or [])
        raw_hazards = raw_hazards or []

    ppe_norms: list[list[float]] = []

    for idx, haz in enumerate(hazards_iter, start=1):
        raw_h = raw_hazards[idx - 1] if idx - 1 < len(raw_hazards) else {}
        box_raw = getattr(haz, "box_2d", None) or raw_h.get("box_2d")
        norm_pair = normalize_box_2d(box_raw, width, height)
        if norm_pair is None:
            continue
        xyxy, norm = norm_pair

        obs_kind = getattr(haz, "observation_kind", "UNSAFE_CONDITION")
        sev = getattr(haz, "severity_band", None) or classify_severity_band(haz)
        cls_key = _hazard_classification(obs_kind, sev)
        palette = COLOR_BY_CLASSIFICATION[cls_key]

        name_en = getattr(haz, "hazard_name", "") or "Safety Hazard"
        name_ar = getattr(haz, "hazard_name_ar", "") or raw_h.get("hazard_name_ar") or name_en
        why_en = getattr(haz, "why_dangerous", None) or getattr(haz, "why_it_is_dangerous", "")
        why_ar = getattr(haz, "why_it_is_dangerous_ar", "") or raw_h.get("why_it_is_dangerous_ar") or why_en
        imm_en = list(getattr(haz, "immediate_actions", []) or [])
        imm_ar = list(getattr(haz, "immediate_actions_ar", []) or raw_h.get("immediate_actions_ar") or imm_en)

        title = name_ar if lang == "ar" else name_en
        explanation = why_ar if lang == "ar" else why_en
        action = "; ".join(imm_ar if lang == "ar" else imm_en)

        if obs_kind == "PPE_DEFICIENCY":
            ppe_norms.append(norm)

        boxes.append(
            {
                "box_id": f"HZ-{idx:02d}",
                "kind": "HAZARD",
                "title": title,
                "title_en": name_en,
                "category": getattr(haz, "hazard_category", ""),
                "observation_kind": obs_kind,
                "severity": sev,
                "classification": cls_key,
                "classification_label": palette["label_ar"] if lang == "ar" else palette["label_en"],
                "color_hex": palette["hex"],
                "color_rgb": palette["rgb"],
                "bbox_xyxy": xyxy,
                "bbox_norm": norm,
                "explanation": explanation,
                "recommended_action": action,
            }
        )

    ppe_idx = 0
    for person in persons_iter:
        p_dict = person if isinstance(person, dict) else person.model_dump()
        norm_pair = normalize_box_2d(p_dict.get("box_2d"), width, height)
        if norm_pair is None:
            continue
        xyxy, norm = norm_pair

        missing_items = [
            item
            for item, label in (
                ("helmet", "Helmet"),
                ("vest", "Hi-Vis Vest"),
                ("footwear", "Safety Footwear"),
                ("gloves", "Gloves"),
                ("eye_protection", "Eye Protection"),
            )
            if p_dict.get(item) == "suspected_missing"
        ]
        if not missing_items:
            continue
        if any(_box_iou_norm(norm, existing) > 0.72 for existing in ppe_norms):
            continue

        ppe_idx += 1
        palette = COLOR_BY_CLASSIFICATION["PPE_ISSUE"]
        person_label = p_dict.get("person_label") or f"Person {ppe_idx}"
        missing_str = ", ".join(missing_items)
        title_en = f"{person_label}: Missing {missing_str}"
        title_ar = f"{person_label}: نقص مهمات وقاية ({missing_str})"

        boxes.append(
            {
                "box_id": f"PPE-{ppe_idx:02d}",
                "kind": "PPE",
                "title": title_ar if lang == "ar" else title_en,
                "title_en": title_en,
                "category": "ppe",
                "observation_kind": "PPE_DEFICIENCY",
                "severity": "HIGH",
                "classification": "PPE_ISSUE",
                "classification_label": palette["label_ar"] if lang == "ar" else palette["label_en"],
                "color_hex": palette["hex"],
                "color_rgb": palette["rgb"],
                "bbox_xyxy": xyxy,
                "bbox_norm": norm,
                "explanation": p_dict.get("evidence") or title_en,
                "recommended_action": f"Provide and verify required PPE ({missing_str}) before work continues.",
            }
        )

    return boxes


def render_ai_hazard_annotated_jpeg(original_bytes: bytes, ai_boxes: list[dict[str, Any]]) -> bytes:
    """Render AI-detected hazard & PPE bounding boxes onto a copy of original_bytes."""
    with Image.open(BytesIO(original_bytes)) as src:
        base = src.convert("RGBA")
        width, height = base.size
        overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        overlay_draw = ImageDraw.Draw(overlay)

        line_w = max(3, min(7, width // 180))
        font_size = max(12, min(22, width // 46))
        font = _load_annotation_font(font_size)

        for box in ai_boxes:
            x1, y1, x2, y2 = box["bbox_xyxy"]
            r, g, b = box["color_rgb"]
            overlay_draw.rectangle([x1, y1, x2, y2], fill=(r, g, b, 34))

        canvas = Image.alpha_composite(base, overlay).convert("RGB")
        draw = ImageDraw.Draw(canvas)

        for box in ai_boxes:
            x1, y1, x2, y2 = box["bbox_xyxy"]
            color = tuple(box["color_rgb"])

            # High-contrast white halo + colored hazard frame
            draw.rectangle([x1, y1, x2, y2], outline=(255, 255, 255), width=line_w + 2)
            draw.rectangle([x1, y1, x2, y2], outline=color, width=line_w)

            short_title = (box.get("title_en") or box.get("title") or "Hazard")[:38]
            tag_text = f"{box['box_id']} · {short_title}"
            text_bbox = draw.textbbox((0, 0), tag_text, font=font)
            tw = text_bbox[2] - text_bbox[0] + 14
            th = text_bbox[3] - text_bbox[1] + 8
            pill_y0 = max(2.0, y1 - th - 3)
            pill_x0 = max(2.0, min(width - tw - 2, x1))
            draw.rectangle(
                [pill_x0, pill_y0, pill_x0 + tw, pill_y0 + th],
                fill=color,
                outline=(255, 255, 255),
                width=1,
            )
            text_color = (15, 23, 42) if box["classification"] == "PPE_ISSUE" else (255, 255, 255)
            draw.text((pill_x0 + 7, pill_y0 + 3), tag_text, fill=text_color, font=font)

        out = BytesIO()
        canvas.save(out, format="JPEG", quality=92)
        return out.getvalue()
