from django.urls import path

from .views import (
    ptw_attachment_view,
    ptw_comment_view,
    ptw_create_or_edit_view,
    ptw_detail_view,
    ptw_export_excel_view,
    ptw_export_pdf_view,
    ptw_index_view,
    ptw_transition_view,
    ptw_types_view,
)

app_name = "ptw"

urlpatterns = [
    path("", ptw_index_view, name="index"),
    path("create/", ptw_create_or_edit_view, name="create"),
    path("types/", ptw_types_view, name="types"),
    path("export/excel/", ptw_export_excel_view, name="export_excel"),
    path("export/pdf/", ptw_export_pdf_view, name="export_pdf"),
    path("<uuid:pk>/", ptw_detail_view, name="detail"),
    path("<uuid:pk>/edit/", ptw_create_or_edit_view, name="edit"),
    path("<uuid:pk>/transition/", ptw_transition_view, name="transition"),
    path("<uuid:pk>/comment/", ptw_comment_view, name="comment"),
    path("<uuid:pk>/attachment/", ptw_attachment_view, name="attachment"),
]
