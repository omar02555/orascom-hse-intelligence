from django.urls import path

from .views import (
    chemical_add_compatibility_view,
    chemical_add_risk_assessment_view,
    chemical_attachment_view,
    chemical_comment_view,
    chemical_create_or_edit_view,
    chemical_detail_view,
    chemical_download_sds_view,
    chemical_export_excel_view,
    chemical_export_pdf_view,
    chemical_index_view,
    chemical_transition_view,
    chemical_upload_sds_view,
)

app_name = "chemical_safety"

urlpatterns = [
    path("", chemical_index_view, name="index"),
    path("create/", chemical_create_or_edit_view, name="create"),
    path("export/excel/", chemical_export_excel_view, name="export_excel"),
    path("export/pdf/", chemical_export_pdf_view, name="export_pdf"),
    path("sds/<uuid:sds_id>/download/", chemical_download_sds_view, name="download_sds"),
    path("<uuid:pk>/", chemical_detail_view, name="detail"),
    path("<uuid:pk>/edit/", chemical_create_or_edit_view, name="edit"),
    path("<uuid:pk>/sds/", chemical_upload_sds_view, name="upload_sds"),
    path("<uuid:pk>/risk-assessment/", chemical_add_risk_assessment_view, name="add_risk_assessment"),
    path("<uuid:pk>/compatibility/", chemical_add_compatibility_view, name="add_compatibility"),
    path("<uuid:pk>/transition/", chemical_transition_view, name="transition"),
    path("<uuid:pk>/comment/", chemical_comment_view, name="comment"),
    path("<uuid:pk>/attachment/", chemical_attachment_view, name="attachment"),
]
