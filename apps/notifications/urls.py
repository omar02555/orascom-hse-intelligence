from django.urls import path

from .views import (
    email_delivery_webhook_view,
    email_retry_view,
    notification_list_view,
    notification_mark_all_read_view,
    notification_mark_read_view,
)

app_name = "notifications"

urlpatterns = [
    path("", notification_list_view, name="list"),
    path("mark-all-read/", notification_mark_all_read_view, name="mark_all_read"),
    path("<uuid:pk>/mark-read/", notification_mark_read_view, name="mark_read"),
    path("emails/<uuid:pk>/retry/", email_retry_view, name="email_retry"),
    path("webhooks/email-delivery/", email_delivery_webhook_view, name="email_webhook"),
]
