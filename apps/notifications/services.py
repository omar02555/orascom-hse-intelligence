"""Notification creation, email queueing, SMTP delivery, and HMAC webhook verification."""

from __future__ import annotations

import hashlib
import hmac
import logging
import uuid
from typing import Iterable

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.db import IntegrityError, transaction
from django.template.loader import render_to_string
from django.utils import timezone

from apps.audit.services import log_audit_event

from .models import EmailNotificationLog, Notification, NotificationEventType

logger = logging.getLogger(__name__)


def _build_absolute_url(link_url: str) -> str:
    if not link_url:
        return settings.APP_BASE_URL
    if link_url.startswith("http://") or link_url.startswith("https://"):
        return link_url
    base = settings.APP_BASE_URL.rstrip("/")
    path = link_url if link_url.startswith("/") else f"/{link_url}"
    return f"{base}{path}"


def notify_user(
    *,
    recipient,
    title: str,
    message: str,
    event_type: str = NotificationEventType.GENERAL,
    link_url: str = "",
    sender=None,
    related_module: str = "",
    related_record_id: str = "",
    dedupe_key: str = "",
    send_email: bool = True,
    email_subject: str | None = None,
    action_reference: str = "",
    cc_emails: list[str] | None = None,
    attachment_path: str = "",
    attachment_filename: str = "",
) -> Notification:
    """Create an in-app Notification and optionally queue an outbound email."""
    if dedupe_key:
        existing = Notification.objects.filter(
            recipient=recipient, dedupe_key=dedupe_key
        ).first()
        if existing:
            return existing

    notification = Notification.objects.create(
        recipient=recipient,
        sender=sender,
        event_type=event_type,
        related_module=related_module,
        related_record_id=str(related_record_id or ""),
        title=title[:200],
        message=message,
        link_url=link_url[:300],
        dedupe_key=dedupe_key[:180],
    )

    if send_email and getattr(recipient, "email", ""):
        idem_key = (
            f"notif:{dedupe_key}:{recipient.pk}"
            if dedupe_key
            else f"notif:{notification.pk}"
        )
        enqueue_email_notification(
            recipient_email=recipient.email,
            recipient_user=recipient,
            subject=email_subject or f"[ORASCOM HSE] {title}",
            title=title,
            message=message,
            link_url=link_url,
            notification_type=event_type,
            related_module=related_module,
            related_record_id=str(related_record_id or ""),
            related_action_reference=action_reference,
            idempotency_key=idem_key,
            cc_emails=cc_emails or [],
            actor=sender,
            attachment_path=attachment_path,
            attachment_filename=attachment_filename,
        )
    return notification


def notify_users(
    *,
    recipients: Iterable,
    title: str,
    message: str,
    event_type: str = NotificationEventType.GENERAL,
    link_url: str = "",
    sender=None,
    related_module: str = "",
    related_record_id: str = "",
    dedupe_key_prefix: str = "",
    send_email: bool = True,
    action_reference: str = "",
) -> list[Notification]:
    seen = set()
    created: list[Notification] = []
    for user in recipients:
        if not user or user.pk in seen:
            continue
        seen.add(user.pk)
        dk = f"{dedupe_key_prefix}:{user.pk}" if dedupe_key_prefix else ""
        created.append(
            notify_user(
                recipient=user,
                title=title,
                message=message,
                event_type=event_type,
                link_url=link_url,
                sender=sender,
                related_module=related_module,
                related_record_id=str(related_record_id or ""),
                dedupe_key=dk,
                send_email=send_email,
                action_reference=action_reference,
            )
        )
    return created


def schedule_email_log_dispatch(log: EmailNotificationLog) -> None:
    """Schedule Celery email delivery only after the surrounding DB transaction commits."""
    log_id = str(log.id)
    email_ref = log.email_reference

    def _dispatch() -> None:
        from .tasks import send_email_notification_task

        try:
            send_email_notification_task.delay(log_id)
        except Exception as exc:
            logger.exception("Failed to enqueue email task for %s: %s", email_ref, exc)
            EmailNotificationLog.objects.filter(pk=log_id).update(
                status=EmailNotificationLog.Status.FAILED,
                failure_reason=f"Queue dispatch error: {exc}"[:1000],
                updated_at=timezone.now(),
            )

    transaction.on_commit(_dispatch)


def enqueue_email_notification(
    *,
    recipient_email: str,
    subject: str,
    title: str,
    message: str,
    recipient_user=None,
    link_url: str = "",
    notification_type: str = NotificationEventType.GENERAL,
    related_module: str = "",
    related_record_id: str = "",
    related_action_reference: str = "",
    idempotency_key: str | None = None,
    cc_emails: list[str] | None = None,
    actor=None,
    attachment_path: str = "",
    attachment_filename: str = "",
    dispatch_async: bool = True,
) -> EmailNotificationLog:
    """Create an idempotent EmailNotificationLog entry and dispatch sending."""
    normalized_email = (recipient_email or "").strip().lower()
    if not normalized_email:
        raise ValueError("Recipient email is required.")

    idem = (idempotency_key or f"email:{uuid.uuid4()}").strip()[:200]
    existing = EmailNotificationLog.objects.filter(idempotency_key=idem).first()
    if existing:
        return existing

    absolute_url = _build_absolute_url(link_url)
    context = {
        "title": title,
        "message": message,
        "action_url": absolute_url,
        "related_module": related_module,
        "related_action_reference": related_action_reference,
        "notification_type": notification_type,
        "sender_name": settings.EMAIL_SENDER_NAME,
    }
    body_text = render_to_string("emails/hse_notification.txt", context)
    body_html = render_to_string("emails/hse_notification.html", context)

    try:
        log = EmailNotificationLog.objects.create(
            idempotency_key=idem,
            notification_type=notification_type,
            related_module=related_module,
            related_record_id=str(related_record_id or ""),
            related_action_reference=related_action_reference[:64],
            recipient_user=recipient_user,
            recipient_email=normalized_email,
            cc_emails=[e.strip().lower() for e in (cc_emails or []) if e and e.strip()],
            subject=subject[:240],
            body_text=body_text,
            body_html=body_html,
            attachment_path=(attachment_path or "")[:400],
            attachment_filename=(attachment_filename or "")[:255],
            status=EmailNotificationLog.Status.QUEUED,
            provider_name=settings.EMAIL_BACKEND.rsplit(".", 1)[-1],
        )
    except IntegrityError:
        return EmailNotificationLog.objects.get(idempotency_key=idem)

    if dispatch_async:
        schedule_email_log_dispatch(log)

    return log


def send_email_log_sync(email_log_id: str) -> EmailNotificationLog:
    """Execute actual email send and update status honestly (SMTP accepted == SENT)."""
    log = EmailNotificationLog.objects.get(pk=email_log_id)
    if log.status in (
        EmailNotificationLog.Status.SENT,
        EmailNotificationLog.Status.DELIVERY_CONFIRMED,
    ):
        return log

    log.status = EmailNotificationLog.Status.SENDING
    log.save(update_fields=["status", "updated_at"])

    from_addr = (
        f"{settings.EMAIL_SENDER_NAME} <{settings.DEFAULT_FROM_EMAIL}>"
        if settings.EMAIL_SENDER_NAME
        else settings.DEFAULT_FROM_EMAIL
    )
    msg_id = f"<{log.email_reference}.{uuid.uuid4().hex[:8]}@orascom-hse.local>"
    email = EmailMultiAlternatives(
        subject=log.subject,
        body=log.body_text,
        from_email=from_addr,
        to=[log.recipient_email],
        cc=log.cc_emails or None,
        headers={
            "Message-ID": msg_id,
            "X-Orascom-Email-Ref": log.email_reference,
        },
    )
    if log.body_html:
        email.attach_alternative(log.body_html, "text/html")

    if log.attachment_path and getattr(settings, "NCR_EMAIL_ATTACH_PDF", True):
        try:
            from config.storage import private_media_storage

            if private_media_storage.exists(log.attachment_path):
                with private_media_storage.open(log.attachment_path, "rb") as fh:
                    email.attach(
                        log.attachment_filename or "report.pdf",
                        fh.read(),
                        "application/pdf",
                    )
        except Exception as exc:
            logger.warning(
                "Could not attach private file %s to email %s: %s",
                log.attachment_path,
                log.email_reference,
                exc,
            )

    try:
        sent_count = email.send(fail_silently=False)
        if sent_count >= 1:
            log.status = EmailNotificationLog.Status.SENT
            log.sent_at = timezone.now()
            log.provider_message_id = msg_id
            log.failure_reason = ""
            log.save(
                update_fields=[
                    "status",
                    "sent_at",
                    "provider_message_id",
                    "failure_reason",
                    "updated_at",
                ]
            )
            log_audit_event(
                action="EMAIL_NOTIFICATION_SENT",
                target_type="email_notification_log",
                target_id=str(log.id),
                metadata={
                    "email_reference": log.email_reference,
                    "notification_type": log.notification_type,
                    "related_module": log.related_module,
                    "provider": log.provider_name,
                },
            )
            return log
        raise RuntimeError("Email backend returned 0 sent messages.")
    except Exception as exc:
        log.status = EmailNotificationLog.Status.FAILED
        log.retry_count += 1
        log.failure_reason = str(exc)[:1000]
        log.save(update_fields=["status", "retry_count", "failure_reason", "updated_at"])
        log_audit_event(
            action="EMAIL_NOTIFICATION_FAILED",
            target_type="email_notification_log",
            target_id=str(log.id),
            metadata={
                "email_reference": log.email_reference,
                "notification_type": log.notification_type,
                "retry_count": log.retry_count,
            },
        )
        raise


def verify_email_webhook_signature(raw_body: bytes, signature_header: str) -> bool:
    """Verify HMAC-SHA256 webhook signature using EMAIL_WEBHOOK_SECRET."""
    secret = (settings.EMAIL_WEBHOOK_SECRET or "").strip()
    if not secret or not signature_header:
        return False
    expected = hmac.new(
        secret.encode("utf-8"), raw_body, hashlib.sha256
    ).hexdigest()
    provided = signature_header.strip()
    if provided.lower().startswith("sha256="):
        provided = provided[7:]
    return hmac.compare_digest(expected, provided)


def get_contextual_email_history(
    *,
    module: str = "",
    record_id: str = "",
    action_refs: list[str] | None = None,
    action_record_ids: list[str] | None = None,
    limit: int = 30,
) -> list[EmailNotificationLog]:
    """Return EmailNotificationLog records scoped to a specific module record and its linked actions."""
    from django.db.models import Q

    qs = EmailNotificationLog.objects.select_related("recipient_user").all()
    if not module and not record_id and not action_refs and not action_record_ids:
        return list(qs[:limit])

    cond = Q()
    if module and record_id:
        cond |= Q(related_module=module, related_record_id=str(record_id))
    elif module:
        cond |= Q(related_module=module)
    if action_refs:
        cond |= Q(related_action_reference__in=[r for r in action_refs if r])
    if action_record_ids:
        cond |= Q(related_record_id__in=[str(i) for i in action_record_ids if i])
    if not cond:
        return []
    return list(qs.filter(cond).distinct()[:limit])
