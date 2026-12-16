"""Backend Ultralytics YOLO object detection service for ORASCOM HSE Intelligence.

Design guarantees:
- Inference runs exclusively on the Django/Celery backend (never exposes weights to browser).
- Introspects loaded checkpoint `model.names` dynamically and reports exact
  `supported_categories` vs `unsupported_categories` (never invents fake PPE detections).
- Clamps exact bounding box coordinates strictly to image pixel dimensions.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from io import BytesIO
import logging
import os
from pathlib import Path
import threading
import time
from typing import Any

from django.conf import settings
from PIL import Image

_ORIGINAL_PIL_OPEN = Image.open

logger = logging.getLogger(__name__)

TARGET_HSE_CATEGORIES: list[str] = [
    # People and PPE
    "Person",
    "Safety Helmet",
    "Safety Vest",
    "Safety Goggles",
    "Safety Gloves",
    "Safety Shoes",
    "Safety Harness",
    # Equipment and Site Objects
    "Ladder",
    "Scaffolding",
    "Crane",
    "Forklift",
    "Excavator",
    "Electrical Cable",
    "Fire Extinguisher",
    "Safety Barrier",
    "Warning Sign",
    "Vehicle",
    "Industrial Equipment",
]

RAW_LABEL_TO_HSE_CATEGORY: dict[str, str] = {
    # People
    "person": "Person",
    "worker": "Person",
    # PPE (supported when a fine-tuned PPE model checkpoint is configured)
    "helmet": "Safety Helmet",
    "hard hat": "Safety Helmet",
    "hardhat": "Safety Helmet",
    "safety helmet": "Safety Helmet",
    "vest": "Safety Vest",
    "safety vest": "Safety Vest",
    "goggles": "Safety Goggles",
    "safety goggles": "Safety Goggles",
    "gloves": "Safety Gloves",
    "safety gloves": "Safety Gloves",
    "boots": "Safety Shoes",
    "safety shoes": "Safety Shoes",
    "harness": "Safety Harness",
    "safety harness": "Safety Harness",
    # Site & Equipment
    "ladder": "Ladder",
    "scaffold": "Scaffolding",
    "scaffolding": "Scaffolding",
    "crane": "Crane",
    "forklift": "Forklift",
    "excavator": "Excavator",
    "cable": "Electrical Cable",
    "electrical cable": "Electrical Cable",
    "fire extinguisher": "Fire Extinguisher",
    "barrier": "Safety Barrier",
    "safety barrier": "Safety Barrier",
    "stop sign": "Warning Sign",
    "warning sign": "Warning Sign",
    "sign": "Warning Sign",
    "car": "Vehicle",
    "truck": "Vehicle",
    "bus": "Vehicle",
    "motorcycle": "Vehicle",
    "bicycle": "Vehicle",
    "vehicle": "Vehicle",
    "machinery": "Industrial Equipment",
    "industrial equipment": "Industrial Equipment",
}

_MODEL_LOCK = threading.Lock()
_LOADED_MODELS: dict[str, Any] = {}


@dataclass(frozen=True)
class RawYOLODetection:
    detection_key: str
    source_model_slot: str
    class_id: int
    raw_label: str
    object_category: str
    confidence: float
    x1: float
    y1: float
    x2: float
    y2: float
    norm_x1: float
    norm_y1: float
    norm_x2: float
    norm_y2: float


@dataclass(frozen=True)
class YOLODetectionOutcome:
    status: str
    model_name: str
    model_version: str
    weights_identifier: str
    confidence_threshold: float
    iou_threshold: float
    image_width: int
    image_height: int
    inference_ms: float
    supported_categories: list[str] = field(default_factory=list)
    unsupported_categories: list[str] = field(default_factory=list)
    detections: list[RawYOLODetection] = field(default_factory=list)
    error_message: str = ""


def default_yolo_weights_path() -> Path:
    configured = os.getenv("HSE_YOLO_MODEL_PATH", "").strip()
    if configured:
        p = Path(configured)
        return p if p.is_absolute() else (Path(settings.BASE_DIR) / p)
    return Path(settings.PRIVATE_MEDIA_ROOT) / "models" / "yolo11n.pt"


def optional_ppe_weights_path() -> Path | None:
    configured = os.getenv("HSE_YOLO_PPE_MODEL_PATH", "").strip()
    if not configured:
        return None
    p = Path(configured)
    resolved = p if p.is_absolute() else (Path(settings.BASE_DIR) / p)
    return resolved if resolved.is_file() else None


def inspect_supported_categories(class_names: list[str]) -> tuple[list[str], list[str]]:
    """Return exact (supported_categories, unsupported_categories) from checkpoint class names."""
    supported_set: set[str] = set()
    for raw in class_names:
        mapped = RAW_LABEL_TO_HSE_CATEGORY.get(str(raw).strip().lower())
        if mapped:
            supported_set.add(mapped)
    supported = [cat for cat in TARGET_HSE_CATEGORIES if cat in supported_set]
    unsupported = [cat for cat in TARGET_HSE_CATEGORIES if cat not in supported_set]
    return supported, unsupported


def _load_yolo_model(weights_path: Path):
    key = str(weights_path.resolve())
    with _MODEL_LOCK:
        if key not in _LOADED_MODELS:
            try:
                from ultralytics import YOLO

                _LOADED_MODELS[key] = YOLO(key)
            finally:
                Image.open = _ORIGINAL_PIL_OPEN
        return _LOADED_MODELS[key]


def _extract_names_list(model) -> list[str]:
    names = getattr(model, "names", {}) or {}
    if isinstance(names, dict):
        return [str(v) for _, v in sorted(names.items())]
    return [str(v) for v in names]


def _predict_with_model(
    *,
    model,
    pil_image: Image.Image,
    slot_name: str,
    conf_threshold: float,
    iou_threshold: float,
    width: int,
    height: int,
    start_index: int,
) -> tuple[list[RawYOLODetection], list[str]]:
    results = model.predict(
        source=pil_image,
        conf=conf_threshold,
        iou=iou_threshold,
        device="cpu",
        verbose=False,
    )
    names_map = getattr(model, "names", {}) or {}
    names_list = _extract_names_list(model)
    out: list[RawYOLODetection] = []
    counter = start_index
    for res in results or []:
        boxes = getattr(res, "boxes", None)
        if boxes is None or len(boxes) == 0:
            continue
        xyxy_rows = boxes.xyxy.tolist()
        conf_rows = boxes.conf.tolist()
        cls_rows = boxes.cls.tolist()
        for coords, conf_val, cls_val in zip(xyxy_rows, conf_rows, cls_rows):
            cls_id = int(cls_val)
            if isinstance(names_map, dict):
                raw_label = str(names_map.get(cls_id, f"class_{cls_id}"))
            elif 0 <= cls_id < len(names_map):
                raw_label = str(names_map[cls_id])
            else:
                raw_label = f"class_{cls_id}"
            category = RAW_LABEL_TO_HSE_CATEGORY.get(
                raw_label.strip().lower(),
                raw_label.strip().title(),
            )
            x1 = max(0.0, min(float(width), float(coords[0])))
            y1 = max(0.0, min(float(height), float(coords[1])))
            x2 = max(x1, min(float(width), float(coords[2])))
            y2 = max(y1, min(float(height), float(coords[3])))
            if x2 <= x1 or y2 <= y1:
                continue
            out.append(
                RawYOLODetection(
                    detection_key=f"DET-{counter:02d}",
                    source_model_slot=slot_name,
                    class_id=cls_id,
                    raw_label=raw_label,
                    object_category=category,
                    confidence=round(float(conf_val), 4),
                    x1=round(x1, 2),
                    y1=round(y1, 2),
                    x2=round(x2, 2),
                    y2=round(y2, 2),
                    norm_x1=round(x1 / max(width, 1), 5),
                    norm_y1=round(y1 / max(height, 1), 5),
                    norm_x2=round(x2 / max(width, 1), 5),
                    norm_y2=round(y2 / max(height, 1), 5),
                )
            )
            counter += 1
    return out, names_list


def run_yolo_detection(
    image_bytes: bytes,
    *,
    conf_threshold: float | None = None,
    iou_threshold: float | None = None,
) -> YOLODetectionOutcome:
    """Execute backend YOLO object detection on an inspection photograph."""
    conf = float(
        conf_threshold
        if conf_threshold is not None
        else os.getenv("HSE_YOLO_CONF_THRESHOLD", "0.25")
    )
    conf = max(0.05, min(0.95, conf))
    iou = float(
        iou_threshold
        if iou_threshold is not None
        else os.getenv("HSE_YOLO_IOU_THRESHOLD", "0.45")
    )
    iou = max(0.10, min(0.95, iou))

    try:
        with Image.open(BytesIO(image_bytes)) as img:
            rgb_img = img.convert("RGB")
            width, height = rgb_img.size
    except Exception as exc:
        logger.warning("YOLO image decode failed: %s", type(exc).__name__)
        return YOLODetectionOutcome(
            status="FAILED",
            model_name="YOLO11n",
            model_version="unavailable",
            weights_identifier="unloaded",
            confidence_threshold=conf,
            iou_threshold=iou,
            image_width=0,
            image_height=0,
            inference_ms=0.0,
            supported_categories=[],
            unsupported_categories=list(TARGET_HSE_CATEGORIES),
            detections=[],
            error_message=f"Image could not be decoded for object detection ({type(exc).__name__}).",
        )

    primary_path = default_yolo_weights_path()
    ppe_path = optional_ppe_weights_path()

    try:
        import ultralytics

        Image.open = _ORIGINAL_PIL_OPEN

        ultralytics_ver = f"ultralytics-{getattr(ultralytics, '__version__', 'unknown')}"
        if not primary_path.is_file():
            raise FileNotFoundError(f"Primary YOLO weights not found: {primary_path.name}")

        t0 = time.perf_counter()
        primary_model = _load_yolo_model(primary_path)
        detections, class_names = _predict_with_model(
            model=primary_model,
            pil_image=rgb_img,
            slot_name="primary",
            conf_threshold=conf,
            iou_threshold=iou,
            width=width,
            height=height,
            start_index=1,
        )
        all_names = list(class_names)
        weights_id = primary_path.name
        model_label = "YOLO11n" if primary_path.stem.lower() == "yolo11n" else primary_path.stem

        if ppe_path is not None:
            ppe_model = _load_yolo_model(ppe_path)
            ppe_dets, ppe_names = _predict_with_model(
                model=ppe_model,
                pil_image=rgb_img,
                slot_name="ppe",
                conf_threshold=conf,
                iou_threshold=iou,
                width=width,
                height=height,
                start_index=len(detections) + 1,
            )
            detections.extend(ppe_dets)
            all_names.extend(ppe_names)
            weights_id = f"{primary_path.name}+{ppe_path.name}"
            model_label = f"{primary_path.stem.upper()}+{ppe_path.stem.upper()}"

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        supported, unsupported = inspect_supported_categories(all_names)

        return YOLODetectionOutcome(
            status="COMPLETED",
            model_name=model_label,
            model_version=ultralytics_ver,
            weights_identifier=weights_id,
            confidence_threshold=conf,
            iou_threshold=iou,
            image_width=width,
            image_height=height,
            inference_ms=elapsed_ms,
            supported_categories=supported,
            unsupported_categories=unsupported,
            detections=detections,
        )
    except Exception as exc:
        logger.exception("YOLO inference failed cleanly")
        return YOLODetectionOutcome(
            status="FAILED",
            model_name=primary_path.stem.upper() if primary_path else "YOLO11N",
            model_version="error",
            weights_identifier=primary_path.name if primary_path else "yolo11n.pt",
            confidence_threshold=conf,
            iou_threshold=iou,
            image_width=width,
            image_height=height,
            inference_ms=0.0,
            supported_categories=[],
            unsupported_categories=list(TARGET_HSE_CATEGORIES),
            detections=[],
            error_message=f"Object detection unavailable: {type(exc).__name__}.",
        )
