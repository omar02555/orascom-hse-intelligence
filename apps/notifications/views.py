"""In-app notifications center, contextual email retry endpoint, and HMAC delivery webhook.

The standalone Email Delivery Log page and sidebar item have been retired;
email history is now displayed contextually inside Notifications (for HSE Managers),
Environmental NCR records, Corrective Actions (RACI), SIMOPS records, and
shared observation details. Underlying logging, retry, and webhook services
remain fully active and all historical records are preserved.
"""

from __future__ import annotations

import json

from django.conf import settings
from django.contrib import messages
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from apps.accounts.permissions import authenticated_usable_required, manager_required
from apps.audit.services import log_audit_event

from .models import EmailNotificationLog, Notification, NotificationEventType
from .services import schedule_email_log_dispatch, verify_email_webhook_signature


@authenticated_usable_required
def notification_list_view(request):
    filter_mode = request.GET.get("filter", "").strip().lower()
    event_filter = request.GET.get("event_type", "").strip().upper()
    qs = Notification.objects.filter(recipient=request.user).select_related("sender")
    if filter_mode == "unread":
        qs = qs.filter(is_read=False)
    if event_filter in dict(NotificationEventType.choices):
        qs = qs.filter(event_type=event_filter)

    unread_count = Notification.objects.filter(
        recipient=request.user, is_read=False
    ).count()

    contextual_email_logs = []
    if request.user.is_hse_manager:
        contextual_email_logs = list(
            EmailNotificationLog.objects.select_related("recipient_user").all()[:30]
        )

    return render(
        request,
        "notifications/index.html",
        {
            "notifications_list": qs[:100],
            "unread_count": unread_count,
            "filter_mode": filter_mode,
            "event_filter": event_filter,
            "event_types": NotificationEventType.choices,
            "contextual_email_logs": contextual_email_logs,
            "webhook_configured": bool((settings.EMAIL_WEBHOOK_SECRET or "").strip()),
        },
    )


@authenticated_usable_required
@require_POST
def notification_mark_read_view(request, pk):
    notif = get_object_or_404(Notification, pk=pk, recipient=request.user)
    notif.mark_read()
    if request.headers.get("Accept", "").startswith("application/json"):
        return JsonResponse({"status": "ok", "id": str(notif.id), "is_read": True})
    next_url = request.POST.get("next") or ""
    if next_url and url_has_allowed_host_and_scheme(
        next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return redirect(next_url)
    return redirect("notifications:list")


@authenticated_usable_required
@require_POST
def notification_mark_all_read_view(request):
    updated = Notification.objects.filter(
        recipient=request.user, is_read=False
    ).update(is_read=True, read_at=timezone.now())
    messages.success(request, f"Marked {updated} notification(s) as read.")
    return redirect("notifications:list")


@manager_required
@require_POST
def email_retry_view(request, pk):
    log = get_object_or_404(EmailNotificationLog, pk=pk)
    next_url = request.POST.get("next") or ""
    if not next_url or not url_has_allowed_host_and_scheme(
        next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        next_url = ""

    if log.status not in (
        EmailNotificationLog.Status.FAILED,
        EmailNotificationLog.Status.QUEUED,
    ):
        messages.warning(request, "Only failed or queued emails can be retried.")
        return redirect(next_url or "notifications:list")

    with transaction.atomic():
        log.status = EmailNotificationLog.Status.QUEUED
        log.save(update_fields=["status", "updated_at"])
        schedule_email_log_dispatch(log)
        log_audit_event(
            action="EMAIL_NOTIFICATION_RETRIED",
            actor=request.user,
            target_type="email_notification_log",
            target_id=str(log.id),
            request=request,
            metadata={"email_reference": log.email_reference},
        )
    messages.success(request, f"Retry dispatched for {log.email_reference}.")
    return redirect(next_url or "notifications:list")


@csrf_exempt
@require_POST
def email_delivery_webhook_view(request):
    """Receive HMAC-SHA256 verified delivery/bounce callbacks from an email provider."""
    if not (settings.EMAIL_WEBHOOK_SECRET or "").strip():
        return JsonResponse(
            {"detail": "Email delivery webhook is not configured."},
            status=503,
        )
    sig = request.headers.get("X-HSE-Webhook-Signature", "")
    if not verify_email_webhook_signature(request.body, sig):
        log_audit_event(
            action="EMAIL_WEBHOOK_SIGNATURE_REJECTED",
            target_type="email_webhook",
            request=request,
        )
        return JsonResponse({"detail": "Invalid webhook signature."}, status=403)

    try:
        payload = json.loads(request.body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return JsonResponse({"detail": "Invalid JSON payload."}, status=400)

    event = (payload.get("event") or "").strip().lower()
    email_ref = (payload.get("email_reference") or "").strip()
    provider_msg_id = (payload.get("provider_message_id") or "").strip()
    if not event or (not email_ref and not provider_msg_id):
        return JsonResponse(
            {"detail": "event and email_reference or provider_message_id are required."},
            status=400,
        )

    qs = EmailNotificationLog.objects.all()
    log = (
        qs.filter(email_reference=email_ref).first()
        if email_ref
        else qs.filter(provider_message_id=provider_msg_id).first()
    )
    if not log:
        return JsonResponse({"detail": "Email record not found."}, status=404)

    if event in ("delivered", "delivery_confirmed"):
        log.status = EmailNotificationLog.Status.DELIVERY_CONFIRMED
        log.delivered_at = timezone.now()
        if provider_msg_id:
            log.provider_message_id = provider_msg_id[:255]
        log.save(update_fields=["status", "delivered_at", "provider_message_id", "updated_at"])
        audit_action = "EMAIL_DELIVERY_CONFIRMED"
    elif event in ("bounced", "bounce", "hard_bounce"):
        log.status = EmailNotificationLog.Status.BOUNCED
        log.failure_reason = str(payload.get("reason") or "Provider reported bounce")[:1000]
        log.save(update_fields=["status", "failure_reason", "updated_at"])
        audit_action = "EMAIL_DELIVERY_BOUNCED"
    else:
        return JsonResponse({"detail": f"Unsupported event: {event}"}, status=400)

    log_audit_event(
        action=audit_action,
        target_type="email_notification_log",
        target_id=str(log.id),
        request=request,
        metadata={"email_reference": log.email_reference, "event": event},
    )
    return JsonResponse({"status": "ok", "email_reference": log.email_reference, "new_status": log.status})
