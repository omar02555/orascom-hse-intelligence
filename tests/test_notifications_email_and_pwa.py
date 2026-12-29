"""Tests for notifications, honest email tracking, HMAC webhook, bilingual RTL, and PWA endpoints."""

from __future__ import annotations

import hashlib
import hmac
import json

import pytest
from django.core import mail
from django.test import override_settings
from django.urls import reverse

from apps.accounts.models import CustomUser
from apps.notifications.models import EmailNotificationLog, Notification, NotificationEventType
from apps.notifications.services import enqueue_email_notification, notify_user

pytestmark = pytest.mark.django_db


def test_email_tracking_idempotency_and_honest_sent_status(client, django_capture_on_commit_callbacks):
    mgr = CustomUser.objects.create_manager("mgr-ntf@test.local", "Ntf Manager", "StrongPass!12345")
    eng = CustomUser.objects.create_user(
        "eng-ntf@test.local", "Ntf Eng", "StrongPass!12345", must_change_password=False
    )
    mail.outbox.clear()

    with django_capture_on_commit_callbacks(execute=True):
        notify_user(
            recipient=eng,
            sender=mgr,
            title="Action Due Soon",
            message="Please review CAPA item.",
            event_type=NotificationEventType.ACTION_DUE_REMINDER,
            link_url="/workflows/actions/",
            dedupe_key="idem-test-1",
        )
        # Duplicate dedupe_key does not resend
        notify_user(
            recipient=eng,
            sender=mgr,
            title="Action Due Soon",
            message="Please review CAPA item.",
            event_type=NotificationEventType.ACTION_DUE_REMINDER,
            link_url="/workflows/actions/",
            dedupe_key="idem-test-1",
        )
    assert Notification.objects.filter(recipient=eng).count() == 1
    assert len(mail.outbox) == 1

    log = EmailNotificationLog.objects.get(recipient_email=eng.email)
    # SMTP/locmem acceptance is recorded honestly as SENT, NOT DELIVERY_CONFIRMED
    assert log.status == EmailNotificationLog.Status.SENT
    assert log.delivered_at is None
    # No open-tracking pixel embedded
    assert "tracking" not in log.body_html.lower() and "1x1" not in log.body_html.lower()

    # Engineer marks notification read; does not see manager contextual email history
    client.force_login(eng)
    eng_notifs = client.get(reverse("notifications:list"))
    assert eng_notifs.status_code == 200
    assert b"EMAIL &amp; NOTIFICATION HISTORY" not in eng_notifs.content
    notif = Notification.objects.get(recipient=eng)
    client.post(reverse("notifications:mark_read", args=[notif.id]))
    notif.refresh_from_db()
    assert notif.is_read is True

    # Standalone /notifications/email-log/ page is removed
    assert client.get("/notifications/email-log/").status_code == 404

    # Manager sees contextual EMAIL & NOTIFICATION HISTORY inside /notifications/, no standalone sidebar entry
    client.force_login(mgr)
    resp = client.get(reverse("notifications:list"))
    assert resp.status_code == 200
    assert b"EMAIL &amp; NOTIFICATION HISTORY" in resp.content or b"EMAIL & NOTIFICATION HISTORY" in resp.content
    assert eng.email.encode() in resp.content
    assert b"Email Delivery Log" not in resp.content


def test_email_delivery_webhook_hmac_verification(client, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        log = enqueue_email_notification(
            recipient_email="wh@test.local",
            subject="Webhook Test",
            title="Webhook Test",
            message="Body",
            idempotency_key="wh-idem-1",
        )
    payload = json.dumps({"event": "delivered", "email_reference": log.email_reference}).encode()

    # Unconfigured secret returns 503
    with override_settings(EMAIL_WEBHOOK_SECRET=""):
        assert client.post(
            reverse("notifications:email_webhook"), data=payload, content_type="application/json"
        ).status_code == 503

    # Invalid signature returns 403
    with override_settings(EMAIL_WEBHOOK_SECRET="top-secret-key"):
        assert client.post(
            reverse("notifications:email_webhook"),
            data=payload,
            content_type="application/json",
            HTTP_X_HSE_WEBHOOK_SIGNATURE="sha256=bad",
        ).status_code == 403

        # Valid HMAC updates status to DELIVERY_CONFIRMED
        sig = hmac.new(b"top-secret-key", payload, hashlib.sha256).hexdigest()
        res = client.post(
            reverse("notifications:email_webhook"),
            data=payload,
            content_type="application/json",
            HTTP_X_HSE_WEBHOOK_SIGNATURE=f"sha256={sig}",
        )
        assert res.status_code == 200
        log.refresh_from_db()
        assert log.status == EmailNotificationLog.Status.DELIVERY_CONFIRMED
        assert log.delivered_at is not None


def test_pwa_endpoints_csp_and_arabic_rtl_sidebar(client):
    mgr = CustomUser.objects.create_manager("mgr-pwa@test.local", "PWA Manager", "StrongPass!12345")
    client.force_login(mgr)

    manifest = client.get(reverse("pwa_manifest"))
    assert manifest.status_code == 200
    assert "application/manifest+json" in manifest["Content-Type"]
    data = json.loads(manifest.content.decode())
    assert data["name"] == "ORASCOM HSE Intelligence"
    assert len(data["icons"]) == 2

    sw = client.get(reverse("pwa_sw"))
    assert sw.status_code == 200
    assert sw["Service-Worker-Allowed"] == "/"
    assert "manifest-src 'self'" in sw["Content-Security-Policy"]
    assert "worker-src 'self'" in sw["Content-Security-Policy"]

    # Switch to Arabic RTL and verify sidebar renders independent modules
    client.post(reverse("set_language"), {"lang": "ar", "next": "/manager/dashboard/"})
    dash = client.get(reverse("manager:dashboard"))
    assert dash.status_code == 200
    body = dash.content.decode()
    assert 'dir="rtl"' in body
    assert "SIMOPS" in body
    assert "PTW" in body
    assert "السلامة الكيميائية" in body


@pytest.mark.django_db(transaction=True)
def test_email_dispatch_waits_for_commit_and_skips_rollback(monkeypatch):
    from django.db import transaction

    from apps.notifications import tasks as notif_tasks

    dispatched: list[str] = []
    monkeypatch.setattr(notif_tasks.send_email_notification_task, "delay", lambda lid: dispatched.append(lid))
    mail.outbox.clear()

    # 1. Inside an open transaction, task MUST NOT dispatch before commit.
    with transaction.atomic():
        log_ok = enqueue_email_notification(
            recipient_email="commit-ok@test.local",
            subject="Commit Check",
            title="Commit Check",
            message="Wait until commit",
            idempotency_key="commit-ok-1",
        )
        assert log_ok.status == EmailNotificationLog.Status.QUEUED
        assert dispatched == []

    # After commit succeeds, task is dispatched exactly once.
    assert dispatched == [str(log_ok.id)]

    # 2. Rolled-back transaction MUST NOT dispatch any email task.
    dispatched.clear()
    with pytest.raises(RuntimeError, match="Simulated rollback"):
        with transaction.atomic():
            enqueue_email_notification(
                recipient_email="rollback@test.local",
                subject="Rollback Check",
                title="Rollback Check",
                message="Should never send",
                idempotency_key="rollback-1",
            )
            raise RuntimeError("Simulated rollback")

    assert dispatched == []
    assert EmailNotificationLog.objects.filter(idempotency_key="rollback-1").exists() is False
    assert mail.outbox == []

    # 3. Duplicate idempotency key does not create duplicate logs or dispatches.
    dispatched.clear()
    with transaction.atomic():
        first = enqueue_email_notification(
            recipient_email="dup@test.local",
            subject="Dup Check",
            title="Dup Check",
            message="Body",
            idempotency_key="dup-commit-1",
        )
        second = enqueue_email_notification(
            recipient_email="dup@test.local",
            subject="Dup Check",
            title="Dup Check",
            message="Body",
            idempotency_key="dup-commit-1",
        )
    assert first.id == second.id
    assert dispatched == [str(first.id)]


@pytest.mark.django_db(transaction=True)
def test_email_dispatch_failure_records_honest_failed_status(monkeypatch):
    from apps.notifications import tasks as notif_tasks

    def _boom(_log_id):
        raise RuntimeError("Broker down")

    monkeypatch.setattr(notif_tasks.send_email_notification_task, "delay", _boom)

    log = enqueue_email_notification(
        recipient_email="fail@test.local",
        subject="Failure Check",
        title="Failure Check",
        message="Body",
        idempotency_key="dispatch-fail-1",
    )
    log.refresh_from_db()
    assert log.status == EmailNotificationLog.Status.FAILED
    assert "Broker down" in log.failure_reason

