from django.urls import path

from .views import (
    near_miss_docx_view,
    near_miss_index_view,
    near_miss_pdf_view,
    near_miss_print_view,
)

app_name = "near_miss"

urlpatterns = [
    path("", near_miss_index_view, name="index"),
    path("<uuid:pk>/print/", near_miss_print_view, name="print_form"),
    path("<uuid:pk>/docx/", near_miss_docx_view, name="export_docx"),
    path("<uuid:pk>/pdf/", near_miss_pdf_view, name="export_pdf"),
]
