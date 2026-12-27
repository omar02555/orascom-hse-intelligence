"""Base Django settings for ORASCOM HSE Intelligence Platform."""

from __future__ import annotations

import os
from pathlib import Path
import urllib.parse

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parents[2]
load_dotenv(BASE_DIR / ".env")

SECRET_KEY = os.getenv(
    "DJANGO_SECRET_KEY",
    "dev-only-insecure-key-replace-in-env-before-production-deployment",
)

DEBUG = os.getenv("DJANGO_DEBUG", "false").strip().lower() == "true"

ALLOWED_HOSTS = [
    h.strip()
    for h in os.getenv("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost").split(",")
    if h.strip()
]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    # ORASCOM HSE modular apps
    "apps.audit.apps.AuditConfig",
    "apps.accounts.apps.AccountsConfig",
    "apps.profiles.apps.ProfilesConfig",
    "apps.notifications.apps.NotificationsConfig",
    "apps.standards.apps.StandardsConfig",
    "apps.company_procedures.apps.CompanyProceduresConfig",
    "apps.observations.apps.ObservationsConfig",
    "apps.near_miss.apps.NearMissConfig",
    "apps.ai_analysis.apps.AiAnalysisConfig",
    "apps.activity_history.apps.ActivityHistoryConfig",
    "apps.performance.apps.PerformanceConfig",
    "apps.analytics.apps.AnalyticsConfig",
    "apps.risk_assessment.apps.RiskAssessmentConfig",
    "apps.hazid.apps.HazidConfig",
    "apps.hazop.apps.HazopConfig",
    "apps.station_diagrams.apps.StationDiagramsConfig",
    "apps.workflows.apps.WorkflowsConfig",
    "apps.simops.apps.SimopsConfig",
    "apps.chemical_safety.apps.ChemicalSafetyConfig",
    "apps.ptw.apps.PtwConfig",
    "apps.environmental_audit.apps.EnvironmentalAuditConfig",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "apps.accounts.middleware.AccountEnforcementMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "apps.audit.middleware.SecurityHeadersMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "apps.accounts.context_processors.role_navigation_context",
            ],
        },
    }
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

def build_database_config_from_env(database_url: str | None = None) -> dict:
    """Configure PostgreSQL from DATABASE_URL / POSTGRES_URL (e.g. Neon) or POSTGRES_* vars."""
    raw_url = (
        database_url
        if database_url is not None
        else (os.getenv("DATABASE_URL") or os.getenv("POSTGRES_URL") or "")
    ).strip()
    if raw_url:
        parsed = urllib.parse.urlparse(raw_url)
        query = urllib.parse.parse_qs(parsed.query)
        sslmode = (query.get("sslmode") or [None])[0]
        options = {}
        if sslmode:
            options["sslmode"] = sslmode
        elif parsed.hostname and parsed.hostname not in {"127.0.0.1", "localhost", "postgres", "db"}:
            options["sslmode"] = "require"
        cfg = {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": urllib.parse.unquote(parsed.path.lstrip("/") or "postgres"),
            "USER": urllib.parse.unquote(parsed.username or ""),
            "PASSWORD": urllib.parse.unquote(parsed.password or ""),
            "HOST": parsed.hostname or "127.0.0.1",
            "PORT": str(parsed.port or 5432),
            "CONN_MAX_AGE": 60,
        }
        if options:
            cfg["OPTIONS"] = options
        return cfg

    return {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ.get("POSTGRES_DB", "orascom_hse"),
        "USER": os.environ.get("POSTGRES_USER", "orascom_hse"),
        "PASSWORD": os.environ.get("POSTGRES_PASSWORD", "orascom_hse_dev_password"),
        "HOST": os.environ.get("POSTGRES_HOST", "127.0.0.1"),
        "PORT": os.environ.get("POSTGRES_PORT", "5432"),
        "CONN_MAX_AGE": 60,
    }


DATABASES = {
    "default": build_database_config_from_env(),
}

AUTH_USER_MODEL = "accounts.CustomUser"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 12},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

STORAGES = {
    "default": {
        "BACKEND": "config.storage.PrivateMediaStorage",
    },
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedStaticFilesStorage",
    },
}

# Private media storage (never exposed as public URLs)
_raw_private_media_root = Path(
    os.getenv("PRIVATE_MEDIA_ROOT", str(BASE_DIR / "private_media"))
)
PRIVATE_MEDIA_ROOT = (
    _raw_private_media_root
    if _raw_private_media_root.is_absolute()
    else (BASE_DIR / _raw_private_media_root)
).resolve()
SOURCE_DOCUMENTS_ROOT = BASE_DIR / "source_documents"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGIN_URL = "/accounts/login/"
LOGIN_REDIRECT_URL = "/"
LOGOUT_REDIRECT_URL = "/accounts/login/"

SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Strict"
SESSION_COOKIE_AGE = 8 * 3600
SESSION_EXPIRE_AT_BROWSER_CLOSE = False
CSRF_COOKIE_HTTPONLY = False  # Needed only if HTMX reads header, or use hx-headers CSRF token
CSRF_COOKIE_SAMESITE = "Strict"

# Celery & Redis
CELERY_BROKER_URL = os.getenv("CELERY_BROKER_URL", "redis://127.0.0.1:6379/0")
CELERY_RESULT_BACKEND = os.getenv("CELERY_RESULT_BACKEND", "redis://127.0.0.1:6379/1")
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_TIMEZONE = "UTC"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
    ],
}

# Gemini AI Controls (Server-side only)
GEMINI_MODEL_ID = "gemini-4-hydrogen"
GEMINI_THINKING_LEVEL = "high"
GEMINI_STORE_INTERACTIONS = False
GEMINI_EXTERNAL_PROCESSING_AUTHORIZED = (
    os.getenv("GEMINI_EXTERNAL_PROCESSING_AUTHORIZED", "false").strip().lower() == "true"
)
GEMINI_STANDARDS_EXTERNAL_AUTHORIZED = (
    os.getenv("GEMINI_STANDARDS_EXTERNAL_AUTHORIZED", "false").strip().lower() == "true"
)
HSE_AI_MODE = os.getenv("HSE_AI_MODE", "mock").strip().lower()

# Email & Notification Delivery (never expose credentials in templates or logs)
EMAIL_BACKEND = os.getenv(
    "EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend"
)
EMAIL_HOST = os.getenv("EMAIL_HOST", "")
EMAIL_PORT = int(os.getenv("EMAIL_PORT", "587"))
EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = os.getenv("EMAIL_USE_TLS", "true").strip().lower() == "true"
EMAIL_USE_SSL = os.getenv("EMAIL_USE_SSL", "false").strip().lower() == "true"
EMAIL_TIMEOUT = int(os.getenv("EMAIL_TIMEOUT", "15"))
DEFAULT_FROM_EMAIL = os.getenv("DEFAULT_FROM_EMAIL", "hse-notifications@orascom-hse.local")
EMAIL_SENDER_NAME = os.getenv("EMAIL_SENDER_NAME", "ORASCOM HSE Intelligence")
APP_BASE_URL = os.getenv("APP_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
EMAIL_WEBHOOK_SECRET = os.getenv("EMAIL_WEBHOOK_SECRET", "")
NCR_EMAIL_ATTACH_PDF = os.getenv("NCR_EMAIL_ATTACH_PDF", "true").strip().lower() == "true"
