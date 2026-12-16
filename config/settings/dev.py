"""Development settings for ORASCOM HSE Intelligence Platform.

Uses PostgreSQL + Redis when reachable on configured host/port; automatically
falls back to local SQLite + eager Celery execution when Postgres/Redis daemons
are not running locally so the platform runs immediately out-of-the-box.
"""

import os
import socket

from .base import *  # noqa: F403, F401


def _tcp_reachable(host: str, port: int, timeout: float = 0.25) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


DEBUG = True
SECURE_COOKIES = False
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False

_use_sqlite_forced = os.getenv("USE_LOCAL_SQLITE_DEV", "").strip().lower() == "true"
_pg_host = os.environ.get("POSTGRES_HOST", "127.0.0.1")
_pg_port = int(os.environ.get("POSTGRES_PORT", "5432"))

if _use_sqlite_forced or not _tcp_reachable(_pg_host, _pg_port):
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "local_dev.sqlite3",  # noqa: F405
        }
    }

_redis_host = os.environ.get("REDIS_HOST", "127.0.0.1")
_redis_port = int(os.environ.get("REDIS_PORT", "6379"))
if _use_sqlite_forced or not _tcp_reachable(_redis_host, _redis_port):
    CELERY_TASK_ALWAYS_EAGER = True
    CELERY_TASK_EAGER_PROPAGATES = True
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        }
    }

# Cloudflare Tunnel & Workers support (preserve local dev access alongside public HTTPS)
for _cf_host in (".trycloudflare.com", ".workers.dev"):
    if _cf_host not in ALLOWED_HOSTS:  # noqa: F405
        ALLOWED_HOSTS.append(_cf_host)  # noqa: F405

_extra_csrf_origins = [
    origin.strip()
    for origin in os.getenv("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",")
    if origin.strip()
]
CSRF_TRUSTED_ORIGINS = list(
    dict.fromkeys(
        [
            "https://*.trycloudflare.com",
            "https://*.workers.dev",
            "https://orascom-hse-intelligence.register-1.workers.dev",
            "http://127.0.0.1:8000",
            "http://localhost:8000",
            *_extra_csrf_origins,
        ]
    )
)
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
USE_X_FORWARDED_HOST = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
