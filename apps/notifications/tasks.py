"""Celery background tasks for outbound email notification delivery."""

from __future__ import annotations

import logging

from celery import shared_task

from .models import EmailNotificationLog
from .services import send_email_log_sync

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def send_email_notification_task(self, email_log_id: str) -> str:
    """Send a queued EmailNotificationLog record with controlled retries."""
    try:
        log = send_email_log_sync(email_log_id)
        return log.status
    except EmailNotificationLog.DoesNotExist:
        logger.warning("EmailNotificationLog %s not found.", email_log_id)
        return "MISSING"
    except Exception as exc:
        logger.warning(
            "Email delivery attempt failed for %s: %s", email_log_id, exc
        )
        try:
            log = EmailNotificationLog.objects.filter(pk=email_log_id).first()
            if log and log.retry_count < log.max_retries and not self.request.called_directly:
                raise self.retry(exc=exc)
        except self.MaxRetriesExceededError:
            pass
        return "FAILED"
