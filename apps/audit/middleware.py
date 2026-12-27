"""Security headers middleware merged and adapted from HSE_DEMO-main."""

from __future__ import annotations


class SecurityHeadersMiddleware:
    """Attach strict CSP, nosniff, referrer-policy, and no-store cache headers."""

    CSP_POLICY = (
        "default-src 'self'; "
        "img-src 'self' blob: data:; "
        "style-src 'self' 'unsafe-inline'; "
        "script-src 'self'; "
        "connect-src 'self'; "
        "manifest-src 'self'; "
        "worker-src 'self'; "
        "frame-ancestors 'none'; "
        "base-uri 'self'; "
        "form-action 'self'"
    )

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response["X-Content-Type-Options"] = "nosniff"
        response["Referrer-Policy"] = "same-origin"
        response["X-Frame-Options"] = "DENY"
        response["Content-Security-Policy"] = self.CSP_POLICY
        if not request.path.startswith("/static/"):
            response["Cache-Control"] = "no-store, private"
        return response
