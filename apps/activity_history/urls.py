from django.urls import path

from .views import (
    add_activity_revision_view,
    engineer_history_view,
    manager_all_history_view,
)

app_name = "activity_history"

urlpatterns = [
    path("mine/", engineer_history_view, name="engineer_mine"),
    path("all/", manager_all_history_view, name="manager_all"),
    path("revise/<uuid:pk>/", add_activity_revision_view, name="revise"),
]
