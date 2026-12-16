"""Audit logging helpers with sensitive-key scrubbing."""

from __future__ import annotations

from typing import Any

from .models import AuditLog

REDACTED_SUBSTRINGS = ("password", "token", "secret", "api_key", "credential")


def sanitize_metadata(raw: dict[str, Any] | None) -> dict[str, Any]:
    if not raw:
        return {}
    cleaned: dict[str, Any] = {}
    for key, value in raw.items():
        lowered = str(key).lower()
        if any(tok in lowered for tok in REDACTED_SUBSTRINGS):
            cleaned[key] = "[REDACTED]"
        elif isinstance(value, dict):
            cleaned[key] = sanitize_metadata(value)
        else:
            cleaned[key] = value
    return cleaned


def extract_client_ip(request) -> str | None:
    if request is None:
        return None
    xff = request.META.get("HTTP_X_FORWARDED_FOR")
    if xff:
        return xff.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


def log_audit_event(
    *,
    action: str,
    actor=None,
    actor_email: str = "",
    actor_role: str = "",
    target_type: str = "",
    target_id: str = "",
    request=None,
    metadata: dict[str, Any] | None = None,
) -> AuditLog:
    resolved_email = actor_email or (getattr(actor, "email", "") if actor else "")
    resolved_role = actor_role or (getattr(actor, "role", "") if actor else "")
    actor_obj = actor if getattr(actor, "is_authenticated", False) else None
    return AuditLog.objects.create(
        actor=actor_obj,
        actor_email=resolved_email,
        actor_role=resolved_role,
        action=action,
        target_type=target_type,
        target_id=str(target_id) if target_id else "",
        ip_address=extract_client_ip(request),
        metadata=sanitize_metadata(metadata),
    )
