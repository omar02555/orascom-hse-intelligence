from django.urls import path

from .views import standards_index_view

app_name = "standards"

urlpatterns = [
    path("", standards_index_view, name="index"),
]
