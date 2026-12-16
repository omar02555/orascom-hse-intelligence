from django.urls import path

from .views import (
    activate_matrix_view,
    export_risk_excel_view,
    export_risk_pdf_view,
    risk_detail_view,
    risk_index_view,
    risk_progress_view,
    risk_regenerate_view,
    risk_review_status_view,
)

app_name = "risk_assessment"

urlpatterns = [
    path("", risk_index_view, name="index"),
    path("matrix/activate/", activate_matrix_view, name="activate_matrix"),
    path("<uuid:pk>/", risk_detail_view, name="detail"),
    path("<uuid:pk>/progress/", risk_progress_view, name="progress"),
    path("<uuid:pk>/regenerate/", risk_regenerate_view, name="regenerate"),
    path("<uuid:pk>/status/", risk_review_status_view, name="review_status"),
    path("<uuid:pk>/export/excel/", export_risk_excel_view, name="export_excel"),
    path("<uuid:pk>/export/pdf/", export_risk_pdf_view, name="export_pdf"),
]
