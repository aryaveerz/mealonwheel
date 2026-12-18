"""Locations management and Admin shelter/fridge discovery endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.security import AuthenticatedActor, get_current_actor, require_roles
from app.integrations.geo import discover_nearby_shelters
from app.models.core import Location
from app.models.enums import PrimaryRole
from app.schemas.recipients import DiscoveredPlaceDTO, LocationCreateRequest, LocationDTO

router = APIRouter(prefix="/api/v1", tags=["locations"])


@router.get("/locations", response_model=list[LocationDTO])
async def list_my_locations(
    actor: AuthenticatedActor = Depends(get_current_actor),
    db: AsyncSession = Depends(get_db),
) -> list[LocationDTO]:
    """List saved locations owned by the current user or NGO."""
    owner_id = (
        actor.ngo_id
        if actor.primary_role == PrimaryRole.NGO_MEMBER and actor.ngo_id
        else actor.user_id
    )
    rows = (
        await db.scalars(select(Location).where(Location.owner_id == owner_id))
    ).all()
    return [
        LocationDTO(
            id=loc.id,
            label=loc.label,
            address_line_1=loc.address_line_1,
            locality=loc.locality,
            city=loc.city,
            state=loc.state,
            postal_code=loc.postal_code,
            latitude=loc.latitude,
            longitude=loc.longitude,
            is_primary=loc.is_primary,
        )
        for loc in rows
    ]


@router.post("/locations", response_model=LocationDTO, status_code=status.HTTP_201_CREATED)
async def create_location(
    payload: LocationCreateRequest,
    actor: AuthenticatedActor = Depends(get_current_actor),
    db: AsyncSession = Depends(get_db),
) -> LocationDTO:
    """Create a saved pickup or drop-off location for the current donor or recipient."""
    owner_type = "NGO" if actor.primary_role == PrimaryRole.NGO_MEMBER and actor.ngo_id else "DONOR"
    owner_id = actor.ngo_id if owner_type == "NGO" and actor.ngo_id else actor.user_id
    loc = Location(
        owner_type=owner_type,
        owner_id=owner_id,
        label=payload.label,
        address_line_1=payload.address_line_1,
        locality=payload.locality,
        city=payload.city,
        state=payload.state,
        postal_code=payload.postal_code,
        latitude=payload.latitude,
        longitude=payload.longitude,
        is_primary=payload.is_primary,
    )
    db.add(loc)
    await db.commit()
    await db.refresh(loc)
    return LocationDTO(
        id=loc.id,
        label=loc.label,
        address_line_1=loc.address_line_1,
        locality=loc.locality,
        city=loc.city,
        state=loc.state,
        postal_code=loc.postal_code,
        latitude=loc.latitude,
        longitude=loc.longitude,
        is_primary=loc.is_primary,
    )


@router.get("/locations/discover-shelters", response_model=list[DiscoveredPlaceDTO])
async def discover_shelters(
    lat: float = Query(..., ge=-90.0, le=90.0),
    lng: float = Query(..., ge=-180.0, le=180.0),
    radius_meters: float = Query(default=5000.0, ge=500.0, le=50000.0),
    _actor: AuthenticatedActor = Depends(require_roles(PrimaryRole.ADMIN)),
    settings: Settings = Depends(get_settings),
) -> list[DiscoveredPlaceDTO]:
    """Admin-only lead discovery via Google Places API (New). Leads require human verification."""
    places = await discover_nearby_shelters(lat, lng, radius_meters, settings)
    return [
        DiscoveredPlaceDTO(
            name=p.name,
            address=p.address,
            latitude=p.latitude,
            longitude=p.longitude,
            types=p.types,
            source=p.source,
        )
        for p in places
    ]
