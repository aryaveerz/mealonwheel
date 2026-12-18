"""Geospatial routing, Google Routes computeRouteMatrix, and Places API (New) integrations."""

from __future__ import annotations

import math
import time
from dataclasses import dataclass
from typing import Literal

import httpx
from app.core.config import Settings

EtaSource = Literal["GOOGLE_ROUTES", "OSRM", "HAVERSINE_FALLBACK"]


@dataclass(slots=True)
class RouteEstimate:
    """Estimated travel distance and duration between two coordinates."""

    distance_km: float
    duration_min: int
    eta_source: EtaSource


@dataclass(slots=True)
class DiscoveredPlace:
    """Informational shelter or community-center lead from Google Places API (New)."""

    name: str
    address: str
    latitude: float | None
    longitude: float | None
    types: list[str]
    source: str = "GOOGLE_PLACES_NEW"


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle distance in kilometers between two WGS84 coordinates."""
    r = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return round(2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a)), 2)


def haversine_route_estimate(
    origin: tuple[float, float],
    dest: tuple[float, float],
    vehicle_mode: str = "DRIVE",
) -> RouteEstimate:
    """Deterministic fallback travel estimate from straight-line distance and urban speed."""
    dist_km = haversine_km(origin[0], origin[1], dest[0], dest[1])
    speed_kmh = 28.0 if vehicle_mode == "TWO_WHEELER" else 22.0
    road_factor = 1.25
    minutes = max(5, math.ceil((dist_km * road_factor / speed_kmh) * 60))
    return RouteEstimate(distance_km=dist_km, duration_min=minutes, eta_source="HAVERSINE_FALLBACK")


class RouteMatrixService:
    """Batched route matrix estimator with 10-minute grid TTL cache and Haversine fallback."""

    def __init__(self, settings: Settings, cache_ttl_sec: int = 600) -> None:
        self._settings = settings
        self._ttl = cache_ttl_sec
        self._cache: dict[tuple[float, float, float, float, str], tuple[float, RouteEstimate]] = {}

    def _grid_key(
        self, origin: tuple[float, float], dest: tuple[float, float], mode: str
    ) -> tuple[float, float, float, float, str]:
        return (
            round(origin[0], 3),
            round(origin[1], 3),
            round(dest[0], 3),
            round(dest[1], 3),
            mode,
        )

    async def estimate_batch(
        self,
        origin: tuple[float, float],
        destinations: list[tuple[float, float]],
        vehicle_mode: str = "DRIVE",
    ) -> list[RouteEstimate]:
        """Compute traffic-aware ETAs for a batch of destinations, falling back cleanly."""
        if not destinations:
            return []

        now = time.monotonic()
        results: list[RouteEstimate | None] = [None] * len(destinations)
        missing_indices: list[int] = []

        for idx, dest in enumerate(destinations):
            key = self._grid_key(origin, dest, vehicle_mode)
            cached = self._cache.get(key)
            if cached and cached[0] > now:
                results[idx] = cached[1]
            else:
                missing_indices.append(idx)

        if (
            missing_indices
            and self._settings.routing_provider == "google_routes"
            and self._settings.google_maps_api_key
        ):
            fetched = await self._call_google_routes(
                origin, [destinations[i] for i in missing_indices], vehicle_mode
            )
            if fetched is not None:
                for pos, idx in enumerate(missing_indices):
                    est = fetched[pos]
                    results[idx] = est
                    self._cache[self._grid_key(origin, destinations[idx], vehicle_mode)] = (
                        now + self._ttl,
                        est,
                    )

        for idx in missing_indices:
            if results[idx] is None:
                est = haversine_route_estimate(origin, destinations[idx], vehicle_mode)
                results[idx] = est
                self._cache[self._grid_key(origin, destinations[idx], vehicle_mode)] = (
                    now + self._ttl,
                    est,
                )

        return [r for r in results if r is not None]

    async def _call_google_routes(
        self,
        origin: tuple[float, float],
        destinations: list[tuple[float, float]],
        vehicle_mode: str,
    ) -> list[RouteEstimate] | None:
        url = "https://routes.googleapis.com/distanceMatrix/v2:computeRouteMatrix"
        travel_mode = "TWO_WHEELER" if vehicle_mode == "TWO_WHEELER" else "DRIVE"
        headers = {
            "Content-Type": "application/json",
            "X-Goog-Api-Key": self._settings.google_maps_api_key,
            "X-Goog-FieldMask": "originIndex,destinationIndex,duration,distanceMeters,condition",
        }
        payload = {
            "origins": [
                {
                    "waypoint": {
                        "location": {"latLng": {"latitude": origin[0], "longitude": origin[1]}}
                    }
                }
            ],
            "destinations": [
                {"waypoint": {"location": {"latLng": {"latitude": d[0], "longitude": d[1]}}}}
                for d in destinations
            ],
            "travelMode": travel_mode,
            "routingPreference": "TRAFFIC_AWARE",
        }
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.post(url, json=payload, headers=headers)
            if resp.status_code != 200:
                return None
            elements = resp.json()
            if not isinstance(elements, list):
                return None
            mapped: dict[int, RouteEstimate] = {}
            for el in elements:
                d_idx = int(el.get("destinationIndex", -1))
                if d_idx < 0 or el.get("condition") != "ROUTE_EXISTS":
                    continue
                dur_str = str(el.get("duration", "0s")).rstrip("s")
                dur_min = max(1, math.ceil(float(dur_str) / 60.0))
                dist_km = round(float(el.get("distanceMeters", 0)) / 1000.0, 2)
                mapped[d_idx] = RouteEstimate(
                    distance_km=dist_km, duration_min=dur_min, eta_source="GOOGLE_ROUTES"
                )
            return [
                mapped.get(i, haversine_route_estimate(origin, destinations[i], vehicle_mode))
                for i in range(len(destinations))
            ]
        except Exception:
            return None


async def discover_nearby_shelters(
    lat: float, lng: float, radius_meters: float, settings: Settings
) -> list[DiscoveredPlace]:
    """Query Google Places API (New) for nearby shelters/food banks (informational leads only)."""
    if settings.places_provider != "google_places" or not settings.google_maps_api_key:
        return []
    url = "https://places.googleapis.com/v1/places:searchNearby"
    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": settings.google_maps_api_key,
        "X-Goog-FieldMask": (
            "places.displayName,places.formattedAddress,places.types,places.location"
        ),
    }
    payload = {
        "includedTypes": ["social_service_organization", "shelter", "food_bank"],
        "maxResultCount": 10,
        "locationRestriction": {
            "circle": {
                "center": {"latitude": lat, "longitude": lng},
                "radius": min(max(radius_meters, 500.0), 50000.0),
            }
        },
    }
    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            resp = await client.post(url, json=payload, headers=headers)
        if resp.status_code != 200:
            return []
        places: list[DiscoveredPlace] = []
        for p in resp.json().get("places", []):
            loc = p.get("location", {})
            places.append(
                DiscoveredPlace(
                    name=str(p.get("displayName", {}).get("text", "Unknown")),
                    address=str(p.get("formattedAddress", "")),
                    latitude=loc.get("latitude"),
                    longitude=loc.get("longitude"),
                    types=list(p.get("types", [])),
                )
            )
        return places
    except Exception:
        return []
