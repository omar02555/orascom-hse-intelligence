from django.urls import path

from .views import (
    hazid_detail_view,
    hazid_export_excel_view,
    hazid_export_pdf_view,
    hazid_index_view,
    hazid_progress_view,
    hazid_regenerate_view,
    hazid_review_status_view,
)

app_name = "hazid"

urlpatterns = [
    path("", hazid_index_view, name="index"),
    path("<uuid:pk>/", hazid_detail_view, name="detail"),
    path("<uuid:pk>/progress/", hazid_progress_view, name="progress"),
    path("<uuid:pk>/regenerate/", hazid_regenerate_view, name="regenerate"),
    path("<uuid:pk>/status/", hazid_review_status_view, name="review_status"),
    path("<uuid:pk>/export/excel/", hazid_export_excel_view, name="export_excel"),
    path("<uuid:pk>/export/pdf/", hazid_export_pdf_view, name="export_pdf"),
]
