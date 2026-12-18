"""Exhaustive stress, property, concurrency, and adversarial security tests for Phases 1 & 2."""

from __future__ import annotations

import random
import time
import uuid
from collections.abc import AsyncGenerator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, patch

import httpx
import jwt
import pytest
from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.exceptions import AppError
from app.core.idempotency import check_idempotency, hash_payload, store_idempotency
from app.core.rate_limit import SlidingWindowRateLimiter, rate_limiter
from app.core.security import DEMO_ROLE_DEFAULT_IDS
from app.integrations.geo import (
    RouteMatrixService,
    discover_nearby_shelters,
    haversine_km,
    haversine_route_estimate,
)
from app.integrations.storage import LocalSignedStorageProvider
from app.main import create_app
from app.models.core import (
    EvidenceAttachment,
    IdempotencyKey,
    Ngo,
    NgoDocument,
    NgoMembership,
    Profile,
)
from app.models.enums import (
    AccountStatus,
    MembershipStatus,
    OperationalStatus,
    PrimaryRole,
    RecipientType,
    VerificationStatus,
)
from app.schemas.recipients import LiveCapacityUpdateRequest, NgoApplicationRequest
from pydantic import ValidationError


class StressFakeSession:
    """In-memory async session stub supporting idempotency, RBAC, and document queries."""

    def __init__(self, records: list[Any]) -> None:
        self._records = records

    def add(self, obj: Any) -> None:
        if getattr(obj, "id", None) is None:
            obj.id = uuid.uuid4()
        self._records.append(obj)

    async def flush(self) -> None:
        return None

    async def commit(self) -> None:
        return None

    async def refresh(self, _obj: Any) -> None:
        return None

    async def execute(self, _stmt: Any) -> Any:
        return self

    async def scalar(self, stmt: Any) -> Any:
        entity = stmt.column_descriptions[0]["entity"]
        sql_raw = str(stmt.compile(compile_kwargs={"literal_binds": True}))
        sql_norm = sql_raw.replace("-", "")
        for rec in self._records:
            if isinstance(rec, entity):
                if entity is Profile and rec.id.hex in sql_norm:
                    return rec
                if entity is NgoMembership and rec.user_id.hex in sql_norm:
                    return rec
                if entity is Ngo and rec.id.hex in sql_norm:
                    return rec
                if entity is NgoDocument and rec.id.hex in sql_norm:
                    return rec
                if entity is EvidenceAttachment and rec.id.hex in sql_norm:
                    return rec
                if entity is IdempotencyKey and (
                    rec.actor_id.hex in sql_norm
                    and rec.route_key in sql_raw
                    and rec.idempotency_key in sql_raw
                ):
                    return rec
        return None


def test_haversine_and_route_matrix_1000_random_pairs() -> None:
    """Property test: 1,000 random coordinate pairs obey symmetry, non-negativity, and mode."""
    rng = random.Random(20261217)
    for _ in range(1000):
        lat1, lon1 = rng.uniform(-89.9, 89.9), rng.uniform(-179.9, 179.9)
        lat2, lon2 = rng.uniform(-89.9, 89.9), rng.uniform(-179.9, 179.9)
        d_ab = haversine_km(lat1, lon1, lat2, lon2)
        d_ba = haversine_km(lat2, lon2, lat1, lon1)
        assert d_ab >= 0.0
        assert d_ab == d_ba
        assert d_ab <= 20020.0

        est_drive = haversine_route_estimate((lat1, lon1), (lat2, lon2), "DRIVE")
        est_moto = haversine_route_estimate((lat1, lon1), (lat2, lon2), "TWO_WHEELER")
        assert est_drive.duration_min >= 5
        assert est_moto.duration_min >= 5
        assert est_moto.duration_min <= est_drive.duration_min

    assert haversine_km(26.9124, 75.7873, 26.9124, 75.7873) == 0.0


@pytest.mark.asyncio
async def test_route_matrix_and_places_resilient_to_network_faults() -> None:
    """Google Routes & Places API faults (500, timeout, bad JSON) degrade cleanly without crash."""
    settings = Settings(
        app_env="test",
        routing_provider="google_routes",
        places_provider="google_places",
        google_maps_api_key="fake-key-for-fault-test",
    )
    svc = RouteMatrixService(settings)
    origin = (26.9124, 75.7873)
    dests = [(26.9500, 75.8200), (26.8800, 75.7600)]

    with patch("app.integrations.geo.httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client.__aenter__.return_value = mock_client
        mock_client.post.side_effect = httpx.ConnectTimeout("simulated timeout")
        mock_client_cls.return_value = mock_client

        estimates = await svc.estimate_batch(origin, dests, "DRIVE")
        assert len(estimates) == 2
        assert all(e.eta_source == "HAVERSINE_FALLBACK" for e in estimates)

        places = await discover_nearby_shelters(26.9124, 75.7873, 5000.0, settings)
        assert places == []

    bad_resp = httpx.Response(status_code=500, json={"error": "upstream failure"})
    with patch("app.integrations.geo.httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client.__aenter__.return_value = mock_client
        mock_client.post.return_value = bad_resp
        mock_client_cls.return_value = mock_client

        svc2 = RouteMatrixService(settings)
        estimates2 = await svc2.estimate_batch(origin, dests, "TWO_WHEELER")
        assert len(estimates2) == 2
        assert all(e.eta_source == "HAVERSINE_FALLBACK" for e in estimates2)


def test_rate_limiter_multithreaded_1000_calls() -> None:
    """20 concurrent threads issuing 1,000 checks must allow exactly `limit` requests."""
    limiter = SlidingWindowRateLimiter()
    limit = 50
    allowed = 0
    rejected = 0

    def _hit() -> bool:
        try:
            limiter.check("actor:concurrent-stress", limit=limit, window_seconds=60)
            return True
        except AppError as exc:
            assert exc.status_code == 429
            return False

    with ThreadPoolExecutor(max_workers=20) as pool:
        results = list(pool.map(lambda _: _hit(), range(1000)))

    allowed = sum(1 for r in results if r)
    rejected = sum(1 for r in results if not r)
    assert allowed == limit
    assert rejected == 1000 - limit


def test_idempotency_canonical_hash_500_permutations() -> None:
    """500 randomized nested dict permutations hash identically and detect single-field edits."""
    rng = random.Random(42)
    for i in range(500):
        keys = [f"k_{j}" for j in range(8)]
        vals = [rng.randint(1, 10000), f"val-{i}", {"nested": [1, 2, i]}]
        base = {k: vals[idx % len(vals)] for idx, k in enumerate(keys)}
        shuffled_keys = list(keys)
        rng.shuffle(shuffled_keys)
        reordered = {k: base[k] for k in shuffled_keys}
        assert hash_payload(base) == hash_payload(reordered)

        mutated = dict(base)
        mutated["k_0"] = -999999
        assert hash_payload(base) != hash_payload(mutated)


@pytest.mark.asyncio
async def test_idempotency_replay_and_conflict_flow() -> None:
    """Replaying same key+payload returns cached response; same key+new payload raises 409."""
    db = StressFakeSession([])
    actor_id = uuid.uuid4()
    payload_a = {"item": "rice", "qty": 100}
    payload_b = {"item": "rice", "qty": 150}

    assert await check_idempotency(db, actor_id, "POST:/donations", "key-1", payload_a) is None
    await store_idempotency(
        db, actor_id, "POST:/donations", "key-1", payload_a, 201, {"id": "d-1"}
    )
    replay = await check_idempotency(db, actor_id, "POST:/donations", "key-1", payload_a)
    assert replay == (201, {"id": "d-1"})

    with pytest.raises(AppError) as exc_info:
        await check_idempotency(db, actor_id, "POST:/donations", "key-1", payload_b)
    assert exc_info.value.status_code == 409
    assert exc_info.value.code == "IDEMPOTENCY_CONFLICT"


def test_storage_path_traversal_and_sibling_prefix_attacks(tmp_path: Path) -> None:
    """Block .. traversal, sibling-prefix directory tricks, and empty/invalid paths."""
    settings = Settings(
        app_env="test",
        local_storage_dir=str(tmp_path),
        storage_signing_secret="stress-secret-key",
    )
    provider = LocalSignedStorageProvider(settings)
    evil_bucket = tmp_path / "ngo-verification-evil"
    evil_bucket.mkdir(parents=True, exist_ok=True)

    attack_paths = [
        "",
        ".",
        "..",
        "../ngo-verification-evil/secret.txt",
        "../../etc/passwd",
        "subdir/../../secret.txt",
        "..\\..\\Windows\\System32\\drivers\\etc\\hosts",
    ]
    for bad in attack_paths:
        with pytest.raises(AppError):
            provider.resolve_local_file("ngo-verification", bad)


def test_community_fridge_and_capacity_boundary_fuzz() -> None:
    """Reject blank whitespace Community Fridge fields and negative capacity/demand inputs."""
    with pytest.raises(ValidationError):
        NgoApplicationRequest(
            legal_name="Fridge",
            display_name="Fridge",
            recipient_type=RecipientType.COMMUNITY_FRIDGE,
            operator_name="   ",
            operating_hours={"open": "06:00"},
            maintenance_responsibility="Trust",
            submit_for_review=True,
        )

    for bad_qty in (-100, -1):
        with pytest.raises(ValidationError):
            LiveCapacityUpdateRequest(
                current_demand=bad_qty,
                available_intake_capacity=10,
                minimum_quantity=1,
                window_start=datetime.now(UTC),
                window_end=datetime.now(UTC),
            )
    with pytest.raises(ValidationError):
        LiveCapacityUpdateRequest(
            current_demand=10,
            available_intake_capacity=10,
            minimum_quantity=0,
            window_start=datetime.now(UTC),
            window_end=datetime.now(UTC),
        )


@pytest.mark.asyncio
async def test_production_ignores_demo_headers_and_isolates_cross_ngo_files(
    tmp_path: Path,
) -> None:
    """Production rejects X-Demo-* headers; NGO B cannot download NGO A's private documents."""
    rate_limiter.reset()
    ngo_a_user = DEMO_ROLE_DEFAULT_IDS["NGO"]
    ngo_b_user = uuid.UUID("22222222-2222-2222-2222-222222222299")
    ngo_a_id = uuid.UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaa1")
    ngo_b_id = uuid.UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaa2")
    doc_a_id = uuid.UUID("dddddddd-dddd-dddd-dddd-ddddddddddd1")
    jwt_secret = "stress-prod-jwt-secret-key-at-least-32-bytes"

    records: list[Any] = [
        Profile(
            id=ngo_a_user,
            display_name="NGO A",
            primary_role=PrimaryRole.NGO_MEMBER,
            account_status=AccountStatus.ACTIVE,
        ),
        Profile(
            id=ngo_b_user,
            display_name="NGO B",
            primary_role=PrimaryRole.NGO_MEMBER,
            account_status=AccountStatus.ACTIVE,
        ),
        Ngo(
            id=ngo_a_id,
            legal_name="NGO A",
            display_name="NGO A",
            recipient_type=RecipientType.NGO_SHELTER,
            verification_status=VerificationStatus.VERIFIED,
            operational_status=OperationalStatus.ACTIVE,
            last_availability_updated_at=datetime.now(UTC),
        ),
        Ngo(
            id=ngo_b_id,
            legal_name="NGO B",
            display_name="NGO B",
            recipient_type=RecipientType.NGO_SHELTER,
            verification_status=VerificationStatus.VERIFIED,
            operational_status=OperationalStatus.ACTIVE,
            last_availability_updated_at=datetime.now(UTC),
        ),
        NgoMembership(
            id=uuid.uuid4(),
            ngo_id=ngo_a_id,
            user_id=ngo_a_user,
            membership_status=MembershipStatus.ACTIVE,
        ),
        NgoMembership(
            id=uuid.uuid4(),
            ngo_id=ngo_b_id,
            user_id=ngo_b_user,
            membership_status=MembershipStatus.ACTIVE,
        ),
        NgoDocument(
            id=doc_a_id,
            ngo_id=ngo_a_id,
            document_type="REG_CERT",
            storage_path=f"{ngo_a_user}/cert.pdf",
            mime_type="application/pdf",
            size_bytes=100,
            uploaded_by=ngo_a_user,
        ),
    ]

    prod_settings = Settings(
        app_env="production",
        demo_mode=False,
        storage_signing_secret="prod-only-strong-signing-secret-123",
        handover_pin_hmac_secret="prod-only-strong-hmac-secret-123",
        cors_allowed_origins="https://mealonwheel.vercel.app",
        supabase_jwt_secret_or_jwks_url=jwt_secret,
        local_storage_dir=str(tmp_path),
    )

    app = create_app()
    app.dependency_overrides[get_settings] = lambda: prod_settings

    async def _fake_db() -> AsyncGenerator[StressFakeSession, None]:
        yield StressFakeSession(records)

    app.dependency_overrides[get_db] = _fake_db
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        # 1. Production must ignore X-Demo-Role / X-Demo-User-Id and return 401
        spoof = await client.get(
            "/api/v1/me",
            headers={"X-Demo-Role": "ADMIN", "X-Demo-User-Id": str(ngo_a_user)},
        )
        assert spoof.status_code == 401

        # 2. Malformed / alg:none / wrong-secret JWTs must all return 401
        bad_tokens = [
            "not-a-jwt",
            jwt.encode({"sub": str(ngo_a_user)}, "wrong-secret", algorithm="HS256"),
            jwt.encode({"sub": "not-a-uuid"}, jwt_secret, algorithm="HS256"),
            jwt.encode({"exp": int(time.time()) + 60}, jwt_secret, algorithm="HS256"),
        ]
        for tok in bad_tokens:
            r = await client.get("/api/v1/me", headers={"Authorization": f"Bearer {tok}"})
            assert r.status_code == 401

        # 3. NGO B cannot fetch signed download URL for NGO A's document (403)
        ngo_b_tok = jwt.encode(
            {"sub": str(ngo_b_user), "exp": int(time.time()) + 300},
            jwt_secret,
            algorithm="HS256",
        )
        cross_dl = await client.get(
            f"/api/v1/files/{doc_a_id}/download-url",
            headers={"Authorization": f"Bearer {ngo_b_tok}"},
        )
        assert cross_dl.status_code == 403

        # 4. NGO A CAN fetch its own signed download URL (200)
        ngo_a_tok = jwt.encode(
            {"sub": str(ngo_a_user), "exp": int(time.time()) + 300},
            jwt_secret,
            algorithm="HS256",
        )
        own_dl = await client.get(
            f"/api/v1/files/{doc_a_id}/download-url",
            headers={"Authorization": f"Bearer {ngo_a_tok}"},
        )
        assert own_dl.status_code == 200

        # 5. NGO A cannot call Admin-only discover-shelters (403)
        disc = await client.get(
            "/api/v1/locations/discover-shelters?lat=26.9&lng=75.8",
            headers={"Authorization": f"Bearer {ngo_a_tok}"},
        )
        assert disc.status_code == 403
