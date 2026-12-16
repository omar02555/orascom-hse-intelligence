from django.urls import path

from .views import my_profile_view, private_avatar_view

app_name = "profiles"

urlpatterns = [
    path("me/", my_profile_view, name="my_profile"),
    path("<uuid:user_id>/avatar/", private_avatar_view, name="private_avatar"),
]
