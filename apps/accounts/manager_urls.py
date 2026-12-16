from django.urls import path

from .views import (
    engineer_create_view,
    engineer_detail_view,
    engineer_list_view,
    engineer_reactivate_view,
    engineer_reset_password_view,
    engineer_suspend_view,
    manager_dashboard_view,
)

app_name = "manager"

urlpatterns = [
    path("dashboard/", manager_dashboard_view, name="dashboard"),
    path("engineers/", engineer_list_view, name="engineer_list"),
    path("engineers/create/", engineer_create_view, name="engineer_create"),
    path("engineers/<uuid:pk>/", engineer_detail_view, name="engineer_detail"),
    path("engineers/<uuid:pk>/suspend/", engineer_suspend_view, name="engineer_suspend"),
    path("engineers/<uuid:pk>/reactivate/", engineer_reactivate_view, name="engineer_reactivate"),
    path("engineers/<uuid:pk>/reset-password/", engineer_reset_password_view, name="engineer_reset_password"),
]
