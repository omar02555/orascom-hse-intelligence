"""Real execution-stage progress tracking for site photograph safety analysis."""

from __future__ import annotations

from typing import Any

from django.core.cache import cache

PROGRESS_CACHE_TTL_SECONDS = 900


def _cache_key(activity_id: str) -> str:
    return f"hse:analysis_progress:{activity_id}"


def set_analysis_progress(
    activity_id: str,
    *,
    percent: int | None,
    stage_label: str,
    stage_label_ar: str,
    state: str = "RUNNING",
    indeterminate_stage: bool = False,
    error: str = "",
) -> dict[str, Any]:
    """Persist real backend execution stage & percentage in Django cache."""
    payload: dict[str, Any] = {
        "activity_id": str(activity_id),
        "state": state,
        "percent": max(0, min(100, int(percent))) if percent is not None else None,
        "indeterminate_stage": bool(indeterminate_stage),
        "stage_label": stage_label,
        "stage_label_ar": stage_label_ar,
        "error": error,
    }
    cache.set(_cache_key(str(activity_id)), payload, timeout=PROGRESS_CACHE_TTL_SECONDS)
    return payload


def get_analysis_progress(activity_id: str) -> dict[str, Any] | None:
    return cache.get(_cache_key(str(activity_id)))
