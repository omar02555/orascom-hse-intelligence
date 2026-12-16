from django.urls import path

from .views import (
    EmailLoginView,
    FirstLoginPasswordChangeView,
    PublicSignupDisabledView,
    logout_view,
)

app_name = "accounts"

urlpatterns = [
    path("login/", EmailLoginView.as_view(), name="login"),
    path("logout/", logout_view, name="logout"),
    path(
        "first-login-password/",
        FirstLoginPasswordChangeView.as_view(),
        name="first_login_password",
    ),
    path("signup/", PublicSignupDisabledView.as_view(), name="signup_disabled"),
    path("register/", PublicSignupDisabledView.as_view(), name="register_disabled"),
]
