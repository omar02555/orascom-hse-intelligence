from django.urls import path

from .views import (
    hazop_detail_view,
    hazop_export_excel_view,
    hazop_export_pdf_view,
    hazop_index_view,
    hazop_progress_view,
    hazop_regenerate_view,
    hazop_review_status_view,
)

app_name = "hazop"

urlpatterns = [
    path("", hazop_index_view, name="index"),
    path("<uuid:pk>/", hazop_detail_view, name="detail"),
    path("<uuid:pk>/progress/", hazop_progress_view, name="progress"),
    path("<uuid:pk>/regenerate/", hazop_regenerate_view, name="regenerate"),
    path("<uuid:pk>/status/", hazop_review_status_view, name="review_status"),
    path("<uuid:pk>/export/excel/", hazop_export_excel_view, name="export_excel"),
    path("<uuid:pk>/export/pdf/", hazop_export_pdf_view, name="export_pdf"),
]
