from django.urls import path

from .views import (
    approve_revision_view,
    library_view,
    local_rag_search_view,
    revision_detail_view,
    withdraw_revision_view,
)

app_name = "company_procedures"

urlpatterns = [
    path("", library_view, name="library"),
    path("search/", local_rag_search_view, name="search"),
    path("revision/<uuid:rev_id>/", revision_detail_view, name="revision_detail"),
    path("revision/<uuid:rev_id>/approve/", approve_revision_view, name="approve_revision"),
    path("revision/<uuid:rev_id>/withdraw/", withdraw_revision_view, name="withdraw_revision"),
]
