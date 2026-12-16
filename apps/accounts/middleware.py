"""Middleware enforcing suspended-account denial and mandatory first-login password change."""

from __future__ import annotations

from django.contrib.auth import logout
from django.http import JsonResponse
from django.shortcuts import redirect
from django.urls import reverse


class AccountEnforcementMiddleware:
    """Blocks suspended users immediately and forces first-login password rotation."""

    EXEMPT_PATHS = {
        "/accounts/login/",
        "/accounts/logout/",
        "/accounts/first-login-password/",
        "/health/",
    }

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            if not user.is_account_usable:
                logout(request)
                if request.path.startswith("/api/") or request.headers.get("HX-Request") == "true":
                    return JsonResponse(
                        {"detail": "Your account has been suspended. Contact the HSE Manager."},
                        status=403,
                    )
                return redirect(f"{reverse('accounts:login')}?suspended=1")

            if user.must_change_password and request.path not in self.EXEMPT_PATHS and not request.path.startswith("/static/"):
                if request.path.startswith("/api/"):
                    return JsonResponse(
                        {"detail": "Password change required on first login."},
                        status=403,
                    )
                return redirect(reverse("accounts:first_login_password"))

        return self.get_response(request)
