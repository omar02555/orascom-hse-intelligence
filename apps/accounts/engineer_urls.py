from django.urls import path

from .views import engineer_dashboard_view

app_name = "engineer"

urlpatterns = [
    path("dashboard/", engineer_dashboard_view, name="dashboard"),
]
