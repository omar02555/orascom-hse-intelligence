"""Private file storage abstraction for ORASCOM HSE evidence and avatars.

- Development: Local private directory (`PRIVATE_MEDIA_ROOT`, mode 0700, files 0600).
- Production (Vercel): Vercel Private Blob store (`access="private"`) via `BLOB_READ_WRITE_TOKEN`
  or `BLOB_STORE_ID` + `VERCEL_OIDC_TOKEN` (never exposes public URLs).
"""

from __future__ import annotations

from dataclasses import dataclass
import mimetypes
import os
from pathlib import Path

from django.conf import settings
from django.core.files.base import ContentFile, File
from django.core.files.storage import FileSystemStorage, Storage
from django.utils.deconstruct import deconstructible


def _vercel_blob_configured() -> bool:
    return bool(
        os.getenv("BLOB_READ_WRITE_TOKEN", "").strip()
        or os.getenv("BLOB_STORE_ID", "").strip()
    )


@deconstructible
class PrivateMediaStorage(Storage):
    """Stores sensitive evidence privately in Vercel Blob (prod) or local FS (dev)."""

    def __init__(self, location=None, base_url=None):
        self._explicit_location = location
        self._local: FileSystemStorage | None = None

    def _get_local(self) -> FileSystemStorage:
        if self._local is None:
            root = Path(self._explicit_location or settings.PRIVATE_MEDIA_ROOT)
            root.mkdir(parents=True, exist_ok=True, mode=0o700)
            self._local = FileSystemStorage(location=str(root), base_url=None)
        return self._local

    def _save(self, name: str, content: File) -> str:
        clean_name = name.lstrip("/")
        if _vercel_blob_configured():
            from vercel.blob import sync as vbs

            if hasattr(content, "seek"):
                content.seek(0)
            data = content.read()
            if isinstance(data, str):
                data = data.encode("utf-8")
            content_type, _ = mimetypes.guess_type(clean_name)
            res = vbs.put_blob(
                clean_name,
                data,
                access="private",
                content_type=content_type or "application/octet-stream",
                add_random_suffix=False,
                allow_overwrite=True,
            )
            return res.pathname.lstrip("/")

        local = self._get_local()
        saved_name = local._save(clean_name, content)
        full_path = Path(local.path(saved_name))
        try:
            full_path.chmod(0o600)
        except OSError:
            pass
        return saved_name

    def _open(self, name: str, mode: str = "rb") -> File:
        clean_name = name.lstrip("/")
        if _vercel_blob_configured():
            from vercel.blob import sync as vbs

            res = vbs.get_blob(clean_name, access="private")
            return ContentFile(res.body, name=clean_name)
        return self._get_local()._open(clean_name, mode=mode)

    def exists(self, name: str) -> bool:
        clean_name = name.lstrip("/")
        if _vercel_blob_configured():
            from vercel.blob import BlobNotFoundError, sync as vbs

            try:
                vbs.head_blob(clean_name)
                return True
            except BlobNotFoundError:
                return False
        return self._get_local().exists(clean_name)

    def delete(self, name: str) -> None:
        clean_name = name.lstrip("/")
        if _vercel_blob_configured():
            from vercel.blob import BlobNotFoundError, sync as vbs

            try:
                vbs.delete_blob(clean_name)
            except BlobNotFoundError:
                pass
            return
        self._get_local().delete(clean_name)

    def size(self, name: str) -> int:
        clean_name = name.lstrip("/")
        if _vercel_blob_configured():
            from vercel.blob import sync as vbs

            return int(vbs.head_blob(clean_name).size)
        return self._get_local().size(clean_name)

    def path(self, name: str) -> str:
        if _vercel_blob_configured():
            raise NotImplementedError("Remote private Vercel Blob files do not have a local path.")
        return self._get_local().path(name.lstrip("/"))

    def url(self, name: str) -> str:
        raise PermissionError(
            "Direct public URLs are forbidden for private HSE evidence. "
            "Serve via authenticated permission-checked Django views."
        )


@dataclass(frozen=True)
class PrivateS3StorageConfig:
    """Production configuration contract for private S3-compatible / Vercel Blob storage."""

    bucket_name: str
    endpoint_url: str
    region_name: str
    default_acl: str = "private"
    querystring_auth: bool = True
    presigned_ttl_seconds: int = 120

    @classmethod
    def from_env(cls) -> PrivateS3StorageConfig:
        return cls(
            bucket_name=os.getenv("S3_BUCKET_NAME", ""),
            endpoint_url=os.getenv("S3_ENDPOINT_URL", ""),
            region_name=os.getenv("S3_REGION_NAME", ""),
        )


private_media_storage = PrivateMediaStorage()
