"""Tests for Neon DATABASE_URL parsing, Vercel Private Blob storage, prod settings, and secret hygiene."""

from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
import sys
from types import ModuleType

import pytest
from django.core.files.base import ContentFile
from django.core.management import call_command

from apps.accounts.models import CustomUser
from config.settings import prod as prod_settings
from config.settings.base import build_database_config_from_env
from config.storage import PrivateMediaStorage


def test_build_database_config_from_neon_url():
    cfg = build_database_config_from_env(
        "postgresql://neondb_owner:secret123@ep-cool-pooler.us-east-2.aws.neon.tech/neondb?sslmode=require"
    )
    assert cfg["ENGINE"] == "django.db.backends.postgresql"
    assert cfg["NAME"] == "neondb"
    assert cfg["USER"] == "neondb_owner"
    assert cfg["PASSWORD"] == "secret123"
    assert cfg["HOST"] == "ep-cool-pooler.us-east-2.aws.neon.tech"
    assert cfg["OPTIONS"]["sslmode"] == "require"


def test_prod_settings_allow_vercel_and_cloudflare_workers():
    assert ".vercel.app" in prod_settings.ALLOWED_HOSTS
    assert ".workers.dev" in prod_settings.ALLOWED_HOSTS
    assert "https://*.vercel.app" in prod_settings.CSRF_TRUSTED_ORIGINS
    assert "https://*.workers.dev" in prod_settings.CSRF_TRUSTED_ORIGINS
    assert prod_settings.SECURE_PROXY_SSL_HEADER == ("HTTP_X_FORWARDED_PROTO", "https")
    assert prod_settings.USE_X_FORWARDED_HOST is True


def test_private_media_storage_vercel_blob_roundtrip_never_exposes_public_url(monkeypatch):
    store: dict[str, bytes] = {}

    @dataclass
    class FakePut:
        pathname: str

    @dataclass
    class FakeGet:
        body: bytes

    @dataclass
    class FakeHead:
        size: int

    class FakeNotFound(Exception):
        pass

    fake_sync = ModuleType("vercel.blob.sync")

    def fake_put_blob(pathname, data, *, access, **_kw):
        assert access == "private"
        store[pathname] = bytes(data)
        return FakePut(pathname=pathname)

    def fake_get_blob(pathname, *, access):
        assert access == "private"
        if pathname not in store:
            raise FakeNotFound(pathname)
        return FakeGet(body=store[pathname])

    def fake_head_blob(pathname):
        if pathname not in store:
            raise FakeNotFound(pathname)
        return FakeHead(size=len(store[pathname]))

    def fake_delete_blob(pathname):
        store.pop(pathname, None)

    fake_sync.put_blob = fake_put_blob
    fake_sync.get_blob = fake_get_blob
    fake_sync.head_blob = fake_head_blob
    fake_sync.delete_blob = fake_delete_blob

    fake_blob = ModuleType("vercel.blob")
    fake_blob.BlobNotFoundError = FakeNotFound
    fake_blob.sync = fake_sync

    fake_vercel = ModuleType("vercel")
    fake_vercel.blob = fake_blob

    monkeypatch.setenv("BLOB_READ_WRITE_TOKEN", "vercel_blob_rw_test_token")
    monkeypatch.setitem(sys.modules, "vercel", fake_vercel)
    monkeypatch.setitem(sys.modules, "vercel.blob", fake_blob)
    monkeypatch.setitem(sys.modules, "vercel.blob.sync", fake_sync)

    storage = PrivateMediaStorage()
    saved_name = storage._save("activities/abc/test.jpg", ContentFile(b"private-bytes-123"))
    assert saved_name == "activities/abc/test.jpg"
    assert storage.exists(saved_name) is True
    assert storage.size(saved_name) == len(b"private-bytes-123")
    with storage._open(saved_name, "rb") as fh:
        assert fh.read() == b"private-bytes-123"

    with pytest.raises(PermissionError):
        storage.url(saved_name)

    storage.delete(saved_name)
    assert storage.exists(saved_name) is False


@pytest.mark.django_db
def test_ensure_prod_bootstrap_is_idempotent(monkeypatch, strong_password):
    monkeypatch.setenv("HSE_BOOTSTRAP_MANAGER_EMAIL", "mgr.cloud@orascom.local")
    monkeypatch.setenv("HSE_BOOTSTRAP_MANAGER_PASSWORD", strong_password)
    monkeypatch.setenv("HSE_BOOTSTRAP_MANAGER_NAME", "Cloud HSE Manager")
    monkeypatch.setenv("HSE_BOOTSTRAP_ENGINEER_EMAIL", "eng.cloud@orascom.local")
    monkeypatch.setenv("HSE_BOOTSTRAP_ENGINEER_PASSWORD", strong_password)
    monkeypatch.setenv("HSE_BOOTSTRAP_ENGINEER_NAME", "Cloud HSE Engineer")
    monkeypatch.setenv("HSE_BOOTSTRAP_TEAM_PASSWORD", strong_password)

    call_command("ensure_prod_bootstrap")
    call_command("ensure_prod_bootstrap")  # idempotent second call

    assert CustomUser.objects.filter(email="mgr.cloud@orascom.local", role=CustomUser.Role.HSE_MANAGER).count() == 1
    assert CustomUser.objects.filter(email="eng.cloud@orascom.local").exists() is False
    assert CustomUser.objects.exclude(role=CustomUser.Role.HSE_MANAGER).count() == 0


def test_no_hardcoded_credentials_or_api_keys_in_repo():
    root = Path(__file__).resolve().parents[1]
    forbidden_tokens = ("AQ." + "Ab8", "K33" + "@p_x4HLfcZTf")
    checked = 0
    for directory in ("apps", "config", "cloudflare", "scripts", "templates", "static"):
        base = root / directory
        if not base.exists():
            continue
        for file_path in base.rglob("*"):
            if not file_path.is_file() or "__pycache__" in file_path.parts:
                continue
            if file_path.suffix not in {".py", ".js", ".toml", ".sh", ".html", ".css", ".txt", ".md"}:
                continue
            checked += 1
            content = file_path.read_text(encoding="utf-8", errors="ignore")
            for tok in forbidden_tokens:
                assert tok not in content, f"Hardcoded secret found in {file_path}"
    assert checked > 10
