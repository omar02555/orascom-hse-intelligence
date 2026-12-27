from django.urls import path

from .views import (
    simops_add_activity_view,
    simops_attachment_view,
    simops_comment_view,
    simops_conflict_status_view,
    simops_create_action_view,
    simops_create_or_edit_view,
    simops_detail_view,
    simops_detect_conflicts_view,
    simops_export_excel_view,
    simops_export_pdf_view,
    simops_index_view,
    simops_reconcile_action_view,
    simops_transition_view,
)

app_name = "simops"

urlpatterns = [
    path("", simops_index_view, name="index"),
    path("create/", simops_create_or_edit_view, name="create"),
    path("reconcile-action/", simops_reconcile_action_view, name="reconcile_action"),
    path("export/excel/", simops_export_excel_view, name="export_excel"),
    path("export/pdf/", simops_export_pdf_view, name="export_pdf"),
    path("<uuid:pk>/", simops_detail_view, name="detail"),
    path("<uuid:pk>/edit/", simops_create_or_edit_view, name="edit"),
    path("<uuid:pk>/activity/", simops_add_activity_view, name="add_activity"),
    path("<uuid:pk>/actions/create/", simops_create_action_view, name="create_action"),
    path("<uuid:pk>/detect-conflicts/", simops_detect_conflicts_view, name="detect_conflicts"),
    path("<uuid:pk>/transition/", simops_transition_view, name="transition"),
    path("<uuid:pk>/conflicts/<uuid:conflict_id>/", simops_conflict_status_view, name="conflict_status"),
    path("<uuid:pk>/comment/", simops_comment_view, name="comment"),
    path("<uuid:pk>/attachment/", simops_attachment_view, name="attachment"),
]
