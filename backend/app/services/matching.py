"""Deterministic matching, hard time-feasibility filtering, and bounded split solver."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from app.integrations.geo import RouteEstimate, RouteMatrixService
from app.models.core import DonationItem, Location, Ngo, NgoCapacityWindow
from app.models.enums import (
    OperationalStatus,
    RecipientType,
    ThermalRegime,
    UnitCode,
    VerificationStatus,
)
from app.schemas.donations import MatchingCandidateDTO, SuggestedSplitDTO
from app.services.eligibility import safety_buffer_for_regime

_DEFAULT_DISPATCH_MIN = 10
_DEFAULT_PICKUP_MIN = 15
_DEFAULT_HANDOVER_MIN = 10


@dataclass(slots=True)
class CandidateRecord:
    """In-memory pairing of an NGO, its active location, and a capacity window."""

    ngo: Ngo
    location: Location | None
    window: NgoCapacityWindow


@dataclass(slots=True)
class SplitCandidateInput:
    """Minimal deterministic input for the bounded subset split solver."""

    ngo_id: uuid.UUID
    capacity_window_id: uuid.UUID
    display_name: str
    unit_code: UnitCode
    remaining_capacity: int
    minimum_quantity: int
    partial_acceptance_allowed: bool
    score: float


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _vehicle_mode_for_ngo(ngo: Ngo) -> str:
    cap = (ngo.collection_capability or "").upper()
    if "TWO_WHEELER" in cap or "BIKE" in cap or "SCOOTER" in cap:
        return "TWO_WHEELER"
    return "DRIVE"


def _is_thermal_compatible(ngo: Ngo, regime: ThermalRegime) -> tuple[bool, str | None]:
    storage: dict[str, Any] = dict(ngo.storage_capability or {})
    if regime == ThermalRegime.HOT_HOLDING:
        if ngo.recipient_type == RecipientType.COMMUNITY_FRIDGE:
            return False, "COMMUNITY_FRIDGE_NO_HOT_HOLDING"
        if not bool(storage.get("hot_holding", False)):
            return False, "NO_HOT_HOLDING_STORAGE"
    elif regime == ThermalRegime.CHILLED:
        if not bool(storage.get("cold_storage", False)):
            return False, "NO_COLD_STORAGE"
    elif regime == ThermalRegime.FROZEN:
        if not bool(storage.get("frozen_storage", False)):
            return False, "NO_FROZEN_STORAGE"
    return True, None


def _is_category_and_allergen_compatible(ngo: Ngo, item: DonationItem) -> tuple[bool, str | None]:
    accepted = [str(c).strip().upper() for c in (ngo.food_categories_accepted or [])]
    item_cat = item.food_category.strip().upper()
    if accepted and "ALL" not in accepted and item_cat not in accepted:
        return False, "FOOD_CATEGORY_NOT_ACCEPTED"

    caps: dict[str, Any] = dict(ngo.capabilities or {})
    exclusions = {str(a).strip().upper() for a in caps.get("allergen_exclusions", [])}
    item_allergens = {str(a).strip().upper() for a in (item.allergen_tags or [])}
    if exclusions and (exclusions & item_allergens):
        return False, "ALLERGEN_EXCLUDED"

    return True, None


def _compute_score(
    *,
    distance_km: float,
    max_radius_km: float,
    remaining_capacity: int,
    item_remaining_qty: int,
    remaining_safe_min: float,
    t_total_min: int,
    regime: ThermalRegime,
    ngo: Ngo,
    now: datetime,
) -> float:
    """Compute explainable weighted score in [0.0, 1.0] for an eligible candidate."""
    radius = max(max_radius_km, 1.0)
    proximity = max(0.0, 1.0 - min(distance_km, radius) / radius)

    fit_ratio = min(remaining_capacity, item_remaining_qty) / max(item_remaining_qty, 1)
    capacity_fit = max(0.0, min(1.0, fit_ratio))

    slack_min = max(0.0, remaining_safe_min - float(t_total_min))
    urgency_decay = max(0.0, min(1.0, slack_min / 240.0))

    storage: dict[str, Any] = dict(ngo.storage_capability or {})
    if regime == ThermalRegime.HOT_HOLDING:
        thermal_margin = 1.0 if storage.get("hot_holding") else 0.0
    elif regime == ThermalRegime.CHILLED:
        thermal_margin = 1.0 if storage.get("cold_storage") else 0.0
    elif regime == ThermalRegime.FROZEN:
        thermal_margin = 1.0 if storage.get("frozen_storage") else 0.0
    else:
        thermal_margin = 0.8

    reliability_prior = float((ngo.capabilities or {}).get("reliability_prior", 0.75))
    reliability_prior = max(0.0, min(1.0, reliability_prior))

    hours_since_update = max(
        0.0, (now - _ensure_utc(ngo.last_availability_updated_at)).total_seconds() / 3600.0
    )
    fairness_boost = min(1.0, hours_since_update / 24.0)

    score = (
        0.30 * proximity
        + 0.25 * capacity_fit
        + 0.15 * urgency_decay
        + 0.15 * thermal_margin
        + 0.10 * reliability_prior
        + 0.05 * fairness_boost
    )
    return round(score, 4)


async def evaluate_candidates_for_item(
    *,
    item: DonationItem,
    donor_location: Location,
    records: list[CandidateRecord],
    route_service: RouteMatrixService,
    freshness_sla_minutes: int = 120,
    now: datetime | None = None,
) -> list[MatchingCandidateDTO]:
    """Run deterministic hard filters, route ETA batching, and weighted scoring."""
    current_time = _ensure_utc(now) if now is not None else datetime.now(UTC)
    safety_buffer = safety_buffer_for_regime(item.thermal_regime)
    expiry_time = _ensure_utc(item.last_suitable_consumption_time)
    remaining_safe_min = (expiry_time - current_time).total_seconds() / 60.0

    origin = (
        donor_location.latitude if donor_location.latitude is not None else 0.0,
        donor_location.longitude if donor_location.longitude is not None else 0.0,
    )

    estimates: list[RouteEstimate] = [
        RouteEstimate(distance_km=0.0, duration_min=15, eta_source="HAVERSINE_FALLBACK")
        for _ in records
    ]

    mode_groups: dict[str, list[tuple[int, tuple[float, float]]]] = {}
    for idx, rec in enumerate(records):
        if (
            rec.location is not None
            and rec.location.latitude is not None
            and rec.location.longitude is not None
            and donor_location.latitude is not None
            and donor_location.longitude is not None
        ):
            mode = _vehicle_mode_for_ngo(rec.ngo)
            mode_groups.setdefault(mode, []).append(
                (idx, (rec.location.latitude, rec.location.longitude))
            )

    for mode, indexed_dests in mode_groups.items():
        dest_coords = [coord for _, coord in indexed_dests]
        batch_results = await route_service.estimate_batch(origin, dest_coords, vehicle_mode=mode)
        for (idx, _), est in zip(indexed_dests, batch_results, strict=True):
            estimates[idx] = est

    candidates: list[MatchingCandidateDTO] = []
    for rec, est in zip(records, estimates, strict=True):
        ngo = rec.ngo
        win = rec.window
        exclusions: list[str] = []

        if ngo.verification_status != VerificationStatus.VERIFIED:
            exclusions.append("NGO_NOT_VERIFIED")
        if ngo.operational_status != OperationalStatus.ACTIVE:
            exclusions.append("NGO_NOT_ACTIVE")

        updated_at = _ensure_utc(win.last_availability_updated_at)
        if (current_time - updated_at) > timedelta(minutes=freshness_sla_minutes):
            exclusions.append("AVAILABILITY_STALE")
        if not win.is_active:
            exclusions.append("CAPACITY_WINDOW_INACTIVE")

        if win.unit_code != item.unit_code:
            exclusions.append("UNIT_CODE_MISMATCH")

        thermal_ok, thermal_reason = _is_thermal_compatible(ngo, item.thermal_regime)
        if not thermal_ok and thermal_reason:
            exclusions.append(thermal_reason)

        cat_ok, cat_reason = _is_category_and_allergen_compatible(ngo, item)
        if not cat_ok and cat_reason:
            exclusions.append(cat_reason)

        if win.remaining_capacity < win.minimum_quantity or win.remaining_capacity <= 0:
            exclusions.append("INSUFFICIENT_CAPACITY")
        if item.remaining_quantity < win.minimum_quantity:
            exclusions.append("BELOW_MINIMUM_QUANTITY")
        if not win.partial_acceptance_allowed and win.remaining_capacity < item.remaining_quantity:
            exclusions.append("PARTIAL_ACCEPTANCE_NOT_ALLOWED")

        if est.distance_km > ngo.max_service_radius_km:
            exclusions.append("OUTSIDE_SERVICE_RADIUS")

        t_dispatch = _DEFAULT_DISPATCH_MIN
        t_pickup = _DEFAULT_PICKUP_MIN
        t_travel = est.duration_min
        t_handover = _DEFAULT_HANDOVER_MIN
        t_total = t_dispatch + t_pickup + t_travel + t_handover
        time_feasible = (
            current_time + timedelta(minutes=t_total + safety_buffer)
        ) <= expiry_time
        if not time_feasible:
            exclusions.append("TIME_INFEASIBLE")

        eligible = len(exclusions) == 0
        score = (
            _compute_score(
                distance_km=est.distance_km,
                max_radius_km=ngo.max_service_radius_km,
                remaining_capacity=win.remaining_capacity,
                item_remaining_qty=item.remaining_quantity,
                remaining_safe_min=remaining_safe_min,
                t_total_min=t_total,
                regime=item.thermal_regime,
                ngo=ngo,
                now=current_time,
            )
            if eligible
            else 0.0
        )

        explanation_codes = (
            [
                "VERIFIED_ACTIVE",
                "FRESH_AVAILABILITY",
                "EXACT_UNIT_MATCH",
                "THERMAL_COMPATIBLE",
                "TIME_FEASIBLE",
            ]
            if eligible
            else list(exclusions)
        )

        is_fridge = ngo.recipient_type == RecipientType.COMMUNITY_FRIDGE
        candidates.append(
            MatchingCandidateDTO(
                ngo_id=ngo.id,
                capacity_window_id=win.id,
                display_name=ngo.display_name,
                recipient_type=ngo.recipient_type,
                eligible=eligible,
                exclusion_reasons=exclusions,
                explanation_codes=explanation_codes,
                score=score,
                distance_km=est.distance_km,
                approx_distance_km=est.distance_km,
                eta_source=est.eta_source,
                t_dispatch_min=t_dispatch,
                t_pickup_min=t_pickup,
                t_travel_min=t_travel,
                t_handover_min=t_handover,
                t_total_min=t_total,
                safety_buffer_min=safety_buffer,
                time_feasible=time_feasible,
                remaining_safe_window_min=round(remaining_safe_min, 1),
                unit_code=win.unit_code,
                current_demand=win.current_demand,
                available_intake_capacity=win.remaining_capacity,
                minimum_quantity=win.minimum_quantity,
                partial_acceptance_allowed=win.partial_acceptance_allowed,
                last_availability_updated_at=updated_at,
                latitude=rec.location.latitude if rec.location is not None else None,
                longitude=rec.location.longitude if rec.location is not None else None,
                locality=rec.location.locality if rec.location is not None else None,
                city=rec.location.city if rec.location is not None else None,
                storage_capability=dict(ngo.storage_capability or {}),
                food_categories_accepted=list(ngo.food_categories_accepted or []),
                operator_name=ngo.operator_name if is_fridge else None,
                operating_hours=ngo.operating_hours if is_fridge else None,
                temp_monitoring_capability=(
                    ngo.temp_monitoring_capability if is_fridge else None
                ),
                accessibility_notes=ngo.accessibility_notes if is_fridge else None,
                maintenance_responsibility=(
                    ngo.maintenance_responsibility if is_fridge else None
                ),
            )
        )

    candidates.sort(key=lambda c: (not c.eligible, -c.score, c.distance_km))
    return candidates


def suggest_item_splits(
    *,
    donation_item_id: uuid.UUID,
    item_remaining_qty: int,
    candidates: list[SplitCandidateInput],
    max_candidates: int = 20,
) -> list[SuggestedSplitDTO]:
    """Bounded subset split solver (< 5 ms) maximizing allocated quantity without stranding.

    Selects a subset of the top `max_candidates` eligible recipients such that each
    chosen recipient receives between `minimum_quantity` and `remaining_capacity`,
    and total allocated quantity is maximized up to `item_remaining_qty`.
    """
    if item_remaining_qty <= 0 or not candidates:
        return []

    feasible: list[tuple[SplitCandidateInput, int, int]] = []
    for cand in sorted(candidates, key=lambda c: -c.score)[:max_candidates]:
        if cand.remaining_capacity < cand.minimum_quantity or cand.remaining_capacity <= 0:
            continue
        if not cand.partial_acceptance_allowed:
            if (
                cand.remaining_capacity >= item_remaining_qty
                and item_remaining_qty >= cand.minimum_quantity
            ):
                feasible.append((cand, item_remaining_qty, item_remaining_qty))
            continue
        if item_remaining_qty >= cand.minimum_quantity:
            cap_i = min(cand.remaining_capacity, item_remaining_qty)
            feasible.append((cand, cand.minimum_quantity, cap_i))

    if not feasible:
        return []

    n = len(feasible)
    suffix_max = [0] * (n + 1)
    for i in range(n - 1, -1, -1):
        suffix_max[i] = suffix_max[i + 1] + feasible[i][2]

    best_total = 0
    best_score_sum = -1.0
    best_count = n + 1
    best_subset: list[int] = []
    visits = 0
    max_visits = 5000

    def dfs(
        idx: int,
        cur_min: int,
        cur_max: int,
        cur_score: float,
        chosen: list[int],
    ) -> None:
        nonlocal best_total, best_score_sum, best_count, best_subset, visits
        visits += 1
        if visits > max_visits:
            return

        if chosen:
            achievable = min(item_remaining_qty, cur_max)
            if (
                achievable > best_total
                or (
                    achievable == best_total
                    and (
                        cur_score > best_score_sum
                        or (cur_score == best_score_sum and len(chosen) < best_count)
                    )
                )
            ):
                best_total = achievable
                best_score_sum = cur_score
                best_count = len(chosen)
                best_subset = list(chosen)

        if idx >= n or cur_min >= item_remaining_qty:
            return
        if best_total == item_remaining_qty and cur_max + suffix_max[idx] < item_remaining_qty:
            return
        if min(item_remaining_qty, cur_max + suffix_max[idx]) < best_total:
            return

        cand, min_i, max_i = feasible[idx]
        if cur_min + min_i <= item_remaining_qty:
            chosen.append(idx)
            dfs(idx + 1, cur_min + min_i, cur_max + max_i, cur_score + cand.score, chosen)
            chosen.pop()

        dfs(idx + 1, cur_min, cur_max, cur_score, chosen)

    dfs(0, 0, 0, 0.0, [])

    if not best_subset or best_total <= 0:
        return []

    allocations = {idx: feasible[idx][1] for idx in best_subset}
    remaining = best_total - sum(allocations.values())
    for idx in best_subset:
        if remaining <= 0:
            break
        max_i = feasible[idx][2]
        room = max_i - allocations[idx]
        if room > 0:
            add = min(remaining, room)
            allocations[idx] += add
            remaining -= add

    return [
        SuggestedSplitDTO(
            donation_item_id=donation_item_id,
            ngo_id=feasible[idx][0].ngo_id,
            capacity_window_id=feasible[idx][0].capacity_window_id,
            display_name=feasible[idx][0].display_name,
            unit_code=feasible[idx][0].unit_code,
            suggested_quantity=allocations[idx],
            score=feasible[idx][0].score,
        )
        for idx in best_subset
        if allocations[idx] > 0
    ]
