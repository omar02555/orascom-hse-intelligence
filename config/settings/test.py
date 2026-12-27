"""Test settings for ORASCOM HSE Intelligence Platform."""

import os

from .base import *  # noqa: F403

DEBUG = False
PASSWORD_HASHERS = ["django.contrib.auth.hashers.PBKDF2PasswordHasher"]
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True
HSE_AI_MODE = "mock"
GEMINI_EXTERNAL_PROCESSING_AUTHORIZED = False
GEMINI_STANDARDS_EXTERNAL_AUTHORIZED = False
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
DEFAULT_FROM_EMAIL = "hse-test@orascom-hse.local"
APP_BASE_URL = "http://testserver"
EMAIL_WEBHOOK_SECRET = ""
os.environ["HSE_AI_MODE"] = "mock"
os.environ["GEMINI_EXTERNAL_PROCESSING_AUTHORIZED"] = "false"
os.environ["GEMINI_STANDARDS_EXTERNAL_AUTHORIZED"] = "false"

if os.getenv("POSTGRES_TEST_HOST"):
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": os.environ.get("POSTGRES_TEST_DB", "orascom_hse_test"),
            "USER": os.environ.get("POSTGRES_TEST_USER", "orascom_hse"),
            "PASSWORD": os.environ.get("POSTGRES_TEST_PASSWORD", "orascom_hse_dev_password"),
            "HOST": os.environ["POSTGRES_TEST_HOST"],
            "PORT": os.environ.get("POSTGRES_TEST_PORT", "5432"),
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "test_db.sqlite3",  # noqa: F405
        }
    }
