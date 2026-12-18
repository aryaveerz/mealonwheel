"""Storage integration interfaces and implementations (local signed adapter + Supabase)."""

from __future__ import annotations

import hashlib
import hmac
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import httpx
from app.core.config import Settings
from app.core.exceptions import AppError
from fastapi import status

ALLOWED_MIME_TYPES = frozenset(
    {
        "application/pdf",
        "image/jpeg",
        "image/png",
        "image/webp",
    }
)


@dataclass(slots=True)
class SignedUploadTarget:
    """Presigned upload instructions returned to the frontend client."""

    upload_url: str
    storage_path: str
    expires_in: int


class StorageProvider(Protocol):
    """Protocol for private-bucket signed upload and download URL generation."""

    async def create_signed_upload_url(
        self, bucket: str, object_path: str, content_type: str
    ) -> SignedUploadTarget:
        """Issue a short-lived signed upload URL for a validated private object path."""
        ...

    async def create_signed_download_url(self, bucket: str, object_path: str) -> str:
        """Issue a short-lived signed download URL after server-side RBAC checks."""
        ...


class LocalSignedStorageProvider:
    """Self-contained local filesystem storage with HMAC-signed upload/download URLs."""

    def __init__(self, settings: Settings) -> None:
        self._root = Path(settings.local_storage_dir).resolve()
        self._secret = settings.storage_signing_secret.encode("utf-8")
        self._ttl = settings.signed_url_ttl_seconds
        self._api_base = settings.api_base_url.rstrip("/")

    def sign(self, action: str, bucket: str, object_path: str, expires_at: int) -> str:
        """Generate an HMAC-SHA256 signature bound to action, bucket, path, and expiry."""
        msg = f"{action}:{bucket}:{object_path}:{expires_at}".encode()
        return hmac.new(self._secret, msg, hashlib.sha256).hexdigest()

    def verify(
        self, action: str, bucket: str, object_path: str, expires_at: int, signature: str
    ) -> None:
        """Validate signature and expiration, raising 403 on tamper or expiry."""
        if expires_at < int(time.time()):
            raise AppError(
                code="SIGNED_URL_EXPIRED",
                message="Signed storage URL has expired.",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        expected = self.sign(action, bucket, object_path, expires_at)
        if not hmac.compare_digest(expected, signature):
            raise AppError(
                code="INVALID_SIGNATURE",
                message="Invalid storage URL signature.",
                status_code=status.HTTP_403_FORBIDDEN,
            )

    def resolve_local_file(self, bucket: str, object_path: str) -> Path:
        """Safely resolve a local file path inside the bucket directory without path traversal."""
        cleaned = object_path.strip()
        if not cleaned or "\\" in object_path or "\x00" in object_path:
            raise AppError(
                code="INVALID_OBJECT_PATH",
                message="Invalid storage object path.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        bucket_dir = (self._root / bucket).resolve()
        target = (bucket_dir / cleaned).resolve()
        if not target.is_relative_to(bucket_dir) or target == bucket_dir:
            raise AppError(
                code="INVALID_OBJECT_PATH",
                message="Invalid storage object path.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        return target

    async def create_signed_upload_url(
        self, bucket: str, object_path: str, content_type: str
    ) -> SignedUploadTarget:
        expires_at = int(time.time()) + self._ttl
        sig = self.sign("upload", bucket, object_path, expires_at)
        url = (
            f"{self._api_base}/api/v1/uploads/local-put"
            f"?bucket={bucket}&path={object_path}&expires={expires_at}&sig={sig}"
        )
        return SignedUploadTarget(upload_url=url, storage_path=object_path, expires_in=self._ttl)

    async def create_signed_download_url(self, bucket: str, object_path: str) -> str:
        expires_at = int(time.time()) + self._ttl
        sig = self.sign("download", bucket, object_path, expires_at)
        return (
            f"{self._api_base}/api/v1/uploads/local-get"
            f"?bucket={bucket}&path={object_path}&expires={expires_at}&sig={sig}"
        )


class SupabaseStorageProvider:
    """Supabase Storage REST adapter using service_role for private buckets."""

    def __init__(self, settings: Settings) -> None:
        self._base = settings.supabase_url.rstrip("/")
        self._key = settings.supabase_service_role_key
        self._ttl = settings.signed_url_ttl_seconds

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._key}", "apikey": self._key}

    async def create_signed_upload_url(
        self, bucket: str, object_path: str, content_type: str
    ) -> SignedUploadTarget:
        url = f"{self._base}/storage/v1/object/upload/sign/{bucket}/{object_path}"
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.post(url, headers=self._headers(), json={"upsert": False})
        if resp.status_code >= 400:
            raise AppError(
                code="STORAGE_ERROR",
                message="Failed to generate signed upload URL.",
                status_code=status.HTTP_502_BAD_GATEWAY,
            )
        data = resp.json()
        signed_path = str(data.get("url", ""))
        full_url = (
            signed_path
            if signed_path.startswith("http")
            else f"{self._base}/storage/v1{signed_path}"
        )
        return SignedUploadTarget(
            upload_url=full_url, storage_path=object_path, expires_in=self._ttl
        )

    async def create_signed_download_url(self, bucket: str, object_path: str) -> str:
        url = f"{self._base}/storage/v1/object/sign/{bucket}/{object_path}"
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.post(url, headers=self._headers(), json={"expiresIn": self._ttl})
        if resp.status_code >= 400:
            raise AppError(
                code="STORAGE_ERROR",
                message="Failed to generate signed download URL.",
                status_code=status.HTTP_502_BAD_GATEWAY,
            )
        signed_path = str(resp.json().get("signedURL", ""))
        return (
            signed_path
            if signed_path.startswith("http")
            else f"{self._base}/storage/v1{signed_path}"
        )


def get_storage_provider(settings: Settings) -> StorageProvider:
    """Instantiate the configured storage provider."""
    if settings.storage_provider == "supabase":
        return SupabaseStorageProvider(settings)
    return LocalSignedStorageProvider(settings)
