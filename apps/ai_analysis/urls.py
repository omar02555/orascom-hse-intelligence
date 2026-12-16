from django.urls import path
from . import views

app_name = "ai_analysis"

urlpatterns = [
    path("", views.workspace_view, name="workspace"),
]
