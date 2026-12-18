"""Signed-URL upload and private-bucket download endpoints."""

from __future__ import annotations

import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, Query, Request, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.exceptions import AppError
from app.core.security import AuthenticatedActor, get_current_actor
from app.integrations.storage import (
    ALLOWED_MIME_TYPES,
    LocalSignedStorageProvider,
    get_storage_provider,
)
from app.models.core import EvidenceAttachment, NgoDocument
from app.models.enums import PrimaryRole
from app.schemas.recipients import SignedDownloadResponse, SignedUploadRequest, SignedUploadResponse

router = APIRouter(prefix="/api/v1", tags=["storage"])


@router.post("/uploads/signed-url", response_model=SignedUploadResponse)
async def create_signed_upload_url(
    payload: SignedUploadRequest,
    actor: AuthenticatedActor = Depends(get_current_actor),
    settings: Settings = Depends(get_settings),
) -> SignedUploadResponse:
    """Issue a short-lived signed upload URL after enforcing MIME and size restrictions."""
    if payload.content_type not in ALLOWED_MIME_TYPES:
        raise AppError(
            code="UNSUPPORTED_MEDIA_TYPE",
            message="Only PDF, JPEG, PNG, and WEBP uploads are permitted.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    max_bytes = settings.max_upload_mb * 1024 * 1024
    if payload.size_bytes > max_bytes:
        raise AppError(
            code="FILE_TOO_LARGE",
            message=f"File exceeds {settings.max_upload_mb} MB limit.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    ext = Path(payload.filename).suffix.lower() or ".bin"
    file_id = uuid.uuid4()
    object_path = f"{actor.user_id}/{file_id}{ext}"
    provider = get_storage_provider(settings)
    target = await provider.create_signed_upload_url(
        payload.bucket, object_path, payload.content_type
    )
    return SignedUploadResponse(
        file_id=file_id,
        upload_url=target.upload_url,
        storage_path=target.storage_path,
        expires_in=target.expires_in,
    )


@router.get("/files/{file_id}/download-url", response_model=SignedDownloadResponse)
async def get_signed_download_url(
    file_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(get_current_actor),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> SignedDownloadResponse:
    """Issue a short-lived download URL after verifying RBAC and object ownership."""
    bucket: str | None = None
    object_path: str | None = None

    doc = await db.scalar(select(NgoDocument).where(NgoDocument.id == file_id))
    if doc is not None:
        if actor.primary_role != PrimaryRole.ADMIN and actor.ngo_id != doc.ngo_id:
            raise AppError(
                code="FORBIDDEN",
                message="You cannot access this verification document.",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        bucket = settings.storage_bucket_ngo_docs
        object_path = doc.storage_path
    else:
        ev = await db.scalar(select(EvidenceAttachment).where(EvidenceAttachment.id == file_id))
        if ev is not None:
            if actor.primary_role != PrimaryRole.ADMIN and actor.user_id != ev.uploaded_by:
                raise AppError(
                    code="FORBIDDEN",
                    message="You cannot access this evidence attachment.",
                    status_code=status.HTTP_403_FORBIDDEN,
                )
            bucket = ev.storage_bucket
            object_path = ev.storage_path

    if bucket is None or object_path is None:
        raise AppError(
            code="FILE_NOT_FOUND",
            message="Requested file was not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    provider = get_storage_provider(settings)
    url = await provider.create_signed_download_url(bucket, object_path)
    return SignedDownloadResponse(download_url=url, expires_in=settings.signed_url_ttl_seconds)


@router.put("/uploads/local-put")
async def local_signed_put(
    request: Request,
    bucket: str = Query(...),
    path: str = Query(...),
    expires: int = Query(...),
    sig: str = Query(...),
    settings: Settings = Depends(get_settings),
) -> dict[str, str]:
    """Accept signed PUT uploads in local storage mode."""
    provider = get_storage_provider(settings)
    if not isinstance(provider, LocalSignedStorageProvider):
        raise AppError(
            code="NOT_LOCAL_STORAGE",
            message="Local upload endpoint is disabled.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    provider.verify("upload", bucket, path, expires, sig)
    target = provider.resolve_local_file(bucket, path)
    body = await request.body()
    max_bytes = settings.max_upload_mb * 1024 * 1024
    if len(body) == 0 or len(body) > max_bytes:
        raise AppError(
            code="FILE_TOO_LARGE",
            message=f"Uploaded payload must be between 1 byte and {settings.max_upload_mb} MB.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(body)
    return {"status": "stored", "storage_path": path}


@router.get("/uploads/local-get")
async def local_signed_get(
    bucket: str = Query(...),
    path: str = Query(...),
    expires: int = Query(...),
    sig: str = Query(...),
    settings: Settings = Depends(get_settings),
) -> FileResponse:
    """Serve signed GET downloads in local storage mode."""
    provider = get_storage_provider(settings)
    if not isinstance(provider, LocalSignedStorageProvider):
        raise AppError(
            code="NOT_LOCAL_STORAGE",
            message="Local download endpoint is disabled.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    provider.verify("download", bucket, path, expires, sig)
    target = provider.resolve_local_file(bucket, path)
    if not target.exists():
        raise AppError(
            code="FILE_NOT_FOUND",
            message="Stored file does not exist.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return FileResponse(target)
