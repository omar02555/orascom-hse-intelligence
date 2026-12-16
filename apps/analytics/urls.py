from django.urls import path

from .views import analytics_index_view, charts_data_json_view

app_name = "analytics"

urlpatterns = [
    path("", analytics_index_view, name="index"),
    path("charts-data/", charts_data_json_view, name="charts_data"),
]
