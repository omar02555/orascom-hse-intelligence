"""Backend permission decorators and DRF permission classes."""

from __future__ import annotations

from functools import wraps

from django.contrib.auth.decorators import login_required
from django.http import HttpResponseForbidden, JsonResponse
from rest_framework.permissions import BasePermission


def _is_api_or_htmx_json(request) -> bool:
    accept = request.headers.get("Accept", "")
    return request.path.startswith("/api/") or "application/json" in accept


def manager_required(view_func):
    """Allow only active HSE_MANAGER accounts who have completed first-login password setup."""

    @login_required
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        user = request.user
        if not getattr(user, "is_account_usable", False):
            if _is_api_or_htmx_json(request):
                return JsonResponse({"detail": "Account is suspended or inactive."}, status=403)
            return HttpResponseForbidden("Account is suspended or inactive.")
        if not getattr(user, "is_hse_manager", False):
            if _is_api_or_htmx_json(request):
                return JsonResponse({"detail": "HSE Manager access required."}, status=403)
            return HttpResponseForbidden("HSE Manager access required.")
        return view_func(request, *args, **kwargs)

    return _wrapped


def engineer_or_manager_required(view_func):
    """Allow any active authenticated HSE_MANAGER or HSE_ENGINEER."""

    @login_required
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not getattr(request.user, "is_account_usable", False):
            return HttpResponseForbidden("Account is suspended or inactive.")
        return view_func(request, *args, **kwargs)

    return _wrapped


class IsActiveHSEManager(BasePermission):
    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and user.is_account_usable
            and not user.must_change_password
            and user.is_hse_manager
        )


class IsActiveAuthenticatedHSEUser(BasePermission):
    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and user.is_account_usable
            and not user.must_change_password
        )
