from django.urls import path

from .views import (
    station_pid_hub_view,
    station_sector_pdf_view,
    station_sheet_image_view,
)

app_name = "station_diagrams"

urlpatterns = [
    path("", station_pid_hub_view, name="hub"),
    path("sheet/<slug:slug>/image/", station_sheet_image_view, name="sheet_image"),
    path("package/<str:wing>/pdf/", station_sector_pdf_view, name="sector_pdf"),
]
