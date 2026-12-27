from django.urls import path

from .views import (
    action_add_participant_view,
    action_attachment_upload_view,
    action_comment_view,
    action_create_view,
    action_detail_view,
    action_list_view,
    action_status_update_view,
    action_verify_close_view,
    distribute_action_plan_view,
    download_attachment_proxy_view,
    observation_attachment_view,
    observation_comment_view,
    share_observation_view,
    shared_observations_view,
)

app_name = "workflows"

urlpatterns = [
    path("actions/", action_list_view, name="action_list"),
    path("actions/create/", action_create_view, name="action_create"),
    path("actions/<uuid:pk>/", action_detail_view, name="action_detail"),
    path("actions/<uuid:pk>/status/", action_status_update_view, name="action_status"),
    path("actions/<uuid:pk>/verify-close/", action_verify_close_view, name="action_verify_close"),
    path("actions/<uuid:pk>/comment/", action_comment_view, name="action_comment"),
    path("actions/<uuid:pk>/attachment/", action_attachment_upload_view, name="action_attachment"),
    path("actions/<uuid:pk>/participant/", action_add_participant_view, name="action_participant"),
    path("action-plans/distribute/", distribute_action_plan_view, name="distribute_plan"),
    path("shared-observations/", shared_observations_view, name="shared_observations"),
    path("observations/<uuid:activity_id>/share/", share_observation_view, name="share_observation"),
    path("observations/<uuid:activity_id>/comment/", observation_comment_view, name="observation_comment"),
    path("observations/<uuid:activity_id>/attachment/", observation_attachment_view, name="observation_attachment"),
    path("attachments/<uuid:attachment_id>/download/", download_attachment_proxy_view, name="download_attachment"),
]
