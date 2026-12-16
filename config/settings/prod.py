"""Production settings for ORASCOM HSE Intelligence Platform (Vercel + Neon + Cloudflare)."""

from __future__ import annotations

import os

from .base import *  # noqa: F403, F401

DEBUG = False

# Allow Vercel deployment hosts, Cloudflare Workers proxy hosts, plus explicit DJANGO_ALLOWED_HOSTS
_default_prod_hosts = [".vercel.app", ".workers.dev", "127.0.0.1", "localhost"]
for _host in _default_prod_hosts:
    if _host not in ALLOWED_HOSTS:  # noqa: F405
        ALLOWED_HOSTS.append(_host)  # noqa: F405

_extra_csrf_origins = [
    origin.strip()
    for origin in os.getenv("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",")
    if origin.strip()
]
CSRF_TRUSTED_ORIGINS = list(
    dict.fromkeys(
        [
            "https://*.vercel.app",
            "https://*.workers.dev",
            *_extra_csrf_origins,
        ]
    )
)

# Trust TLS termination at Cloudflare / Vercel edge proxies
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
USE_X_FORWARDED_HOST = True
SECURE_SSL_REDIRECT = os.getenv("DJANGO_SECURE_SSL_REDIRECT", "true").strip().lower() == "true"
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_BROWSER_XSS_FILTER = True
SECURE_CONTENT_TYPE_NOSNIFF = True

# Run AI & detection synchronously in-process when no external Redis/Celery worker URL is provisioned
if not (os.getenv("REDIS_URL") or os.getenv("UPSTASH_REDIS_REST_URL")):
    CELERY_TASK_ALWAYS_EAGER = True
    CELERY_TASK_EAGER_PROPAGATES = True
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        }
    }
