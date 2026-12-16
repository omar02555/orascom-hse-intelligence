from django.urls import path

from .views import (
    activity_detail_view,
    activity_status_partial_view,
    add_manual_observation_view,
    ai_annotated_image_proxy_view,
    analysis_progress_json_view,
    annotated_image_proxy_view,
    before_after_view,
    detection_data_json_view,
    manager_review_view,
    official_observation_report_docx_view,
    official_observation_report_pdf_view,
    official_observation_report_view,
    private_media_proxy_view,
    quick_photo_scan_view,
    record_corrective_action_view,
    retry_ai_analysis_view,
    verify_detection_view,
    workspace_view,
)

app_name = "observations"

urlpatterns = [
    path("", workspace_view, name="workspace"),
    path("quick-scan/", quick_photo_scan_view, name="quick_scan"),
    path("before-after/", before_after_view, name="before_after"),
    path("media/<uuid:media_id>/", private_media_proxy_view, name="private_media"),
    path("<uuid:pk>/", activity_detail_view, name="detail"),
    path("<uuid:pk>/analysis-progress/", analysis_progress_json_view, name="analysis_progress"),
    path("<uuid:pk>/annotated-image/", annotated_image_proxy_view, name="annotated_image"),
    path("<uuid:pk>/ai-annotated-image/", ai_annotated_image_proxy_view, name="ai_annotated_image"),
    path("<uuid:pk>/detection-data/", detection_data_json_view, name="detection_data"),
    path("<uuid:pk>/verify-detection/", verify_detection_view, name="verify_detection"),
    path("<uuid:pk>/manual-observation/", add_manual_observation_view, name="manual_observation"),
    path("<uuid:pk>/official-report/", official_observation_report_view, name="official_report"),
    path("<uuid:pk>/official-report/pdf/", official_observation_report_pdf_view, name="official_report_pdf"),
    path("<uuid:pk>/official-report/docx/", official_observation_report_docx_view, name="official_report_docx"),
    path("<uuid:pk>/status/", activity_status_partial_view, name="status_partial"),
    path("<uuid:pk>/record-action/", record_corrective_action_view, name="record_action"),
    path("<uuid:pk>/retry-analysis/", retry_ai_analysis_view, name="retry_analysis"),
    path("<uuid:pk>/manager-review/", manager_review_view, name="manager_review"),
]
