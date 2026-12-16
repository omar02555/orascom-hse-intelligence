from django.urls import path

from .views import (
    engineer_performance_charts_data_view,
    engineer_performance_detail_view,
    manager_performance_index_view,
    override_insight_view,
    performance_overview_charts_data_view,
)

app_name = "performance"

urlpatterns = [
    path("", manager_performance_index_view, name="manager_index"),
    path("overview-charts-data/", performance_overview_charts_data_view, name="overview_charts_data"),
    path("engineer/<uuid:engineer_id>/", engineer_performance_detail_view, name="engineer_detail"),
    path(
        "engineer/<uuid:engineer_id>/charts-data/",
        engineer_performance_charts_data_view,
        name="engineer_charts_data",
    ),
    path("insight/<uuid:insight_id>/override/", override_insight_view, name="override_insight"),
]
