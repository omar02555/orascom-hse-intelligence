from django.urls import path

from .views import (
    hazop_detail_view,
    hazop_export_excel_view,
    hazop_export_pdf_view,
    hazop_index_view,
)

app_name = "hazop"

urlpatterns = [
    path("", hazop_index_view, name="index"),
    path("<uuid:pk>/", hazop_detail_view, name="detail"),
    path("<uuid:pk>/export/excel/", hazop_export_excel_view, name="export_excel"),
    path("<uuid:pk>/export/pdf/", hazop_export_pdf_view, name="export_pdf"),
]
