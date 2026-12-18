"""Unit tests for Phase 2: Signed-URL storage security, Community Fridge validation, and Geo."""

from __future__ import annotations

import time
from pathlib import Path

import pytest
from app.core.config import Settings
from app.core.exceptions import AppError
from app.integrations.geo import RouteMatrixService, haversine_km, haversine_route_estimate
from app.integrations.storage import LocalSignedStorageProvider
from app.models.enums import RecipientType
from app.schemas.recipients import NgoApplicationRequest
from pydantic import ValidationError


def test_local_signed_storage_verify_and_traversal_guard(tmp_path: Path) -> None:
    """Signed storage enforces HMAC integrity, TTL expiration, and prevents path traversal."""
    settings = Settings(
        app_env="test",
        local_storage_dir=str(tmp_path),
        storage_signing_secret="phase2-unit-test-secret",
    )
    provider = LocalSignedStorageProvider(settings)
    future = int(time.time()) + 120
    sig = provider.sign("upload", "ngo-verification", "user1/doc.pdf", future)
    provider.verify("upload", "ngo-verification", "user1/doc.pdf", future, sig)

    with pytest.raises(AppError, match="expired"):
        provider.verify("upload", "ngo-verification", "user1/doc.pdf", int(time.time()) - 5, sig)

    with pytest.raises(AppError, match="signature"):
        provider.verify("upload", "ngo-verification", "user1/doc.pdf", future, "bad-sig")

    with pytest.raises(AppError, match="path"):
        provider.resolve_local_file("ngo-verification", "../../secrets.txt")


def test_community_fridge_application_requires_operator_hours_maintenance() -> None:
    """Submitting a COMMUNITY_FRIDGE without operator, hours, or maintenance fails validation."""
    with pytest.raises(ValidationError, match="Community Fridge requires"):
        NgoApplicationRequest(
            legal_name="Jaipur Central Fridge",
            display_name="Jaipur Central Community Fridge",
            recipient_type=RecipientType.COMMUNITY_FRIDGE,
            submit_for_review=True,
        )

    valid = NgoApplicationRequest(
        legal_name="Jaipur Central Fridge",
        display_name="Jaipur Central Community Fridge",
        recipient_type=RecipientType.COMMUNITY_FRIDGE,
        operator_name="Civic Food Trust",
        operating_hours={"open": "06:00", "close": "23:00"},
        maintenance_responsibility="Daily 2x sanitization by Civic Food Trust",
        submit_for_review=True,
    )
    assert valid.recipient_type == RecipientType.COMMUNITY_FRIDGE


@pytest.mark.asyncio
async def test_route_matrix_service_vehicle_modes_and_caching() -> None:
    """TWO_WHEELER is faster than DRIVE on identical distance, and grid cache serves repeats."""
    origin = (26.9124, 75.7873)
    dest = (26.9500, 75.8200)
    dist = haversine_km(origin[0], origin[1], dest[0], dest[1])
    assert dist > 4.0

    drive = haversine_route_estimate(origin, dest, "DRIVE")
    moto = haversine_route_estimate(origin, dest, "TWO_WHEELER")
    assert moto.duration_min <= drive.duration_min
    assert drive.eta_source == "HAVERSINE_FALLBACK"

    svc = RouteMatrixService(Settings(app_env="test", routing_provider="haversine"))
    batch1 = await svc.estimate_batch(origin, [dest], "DRIVE")
    batch2 = await svc.estimate_batch(origin, [dest], "DRIVE")
    assert len(batch1) == 1
    assert batch1[0].duration_min == batch2[0].duration_min
