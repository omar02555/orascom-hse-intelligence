from django.urls import path

from .views import (
    activate_matrix_view,
    export_risk_excel_view,
    risk_detail_view,
    risk_index_view,
)

app_name = "risk_assessment"

urlpatterns = [
    path("", risk_index_view, name="index"),
    path("matrix/activate/", activate_matrix_view, name="activate_matrix"),
    path("<uuid:pk>/", risk_detail_view, name="detail"),
    path("<uuid:pk>/export/excel/", export_risk_excel_view, name="export_excel"),
]
