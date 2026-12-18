"""Deterministic FSSAI/IFSA food-safety eligibility and cold-chain policy engine."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Protocol

from app.models.enums import (
    ContaminationStatus,
    CustodyStage,
    DonationStatus,
    EligibilityStatus,
    ReadingSource,
    ThermalRegime,
)

_SAFETY_BUFFERS_MIN: dict[ThermalRegime, int] = {
    ThermalRegime.HOT_HOLDING: 25,
    ThermalRegime.CHILLED: 15,
    ThermalRegime.FROZEN: 15,
    ThermalRegime.AMBIENT: 10,
}

_PERISHABLE_AMBIENT_CATEGORIES: frozenset[str] = frozenset(
    {
        "PREPARED_MEAL",
        "COOKED_FOOD",
        "COOKED",
        "DAIRY",
        "MEAT",
        "SEAFOOD",
    }
)


class _HasEligibilityStatus(Protocol):
    eligibility_status: EligibilityStatus


@dataclass(frozen=True, slots=True)
class EligibilityResult:
    """Outcome of deterministic FSSAI/IFSA eligibility evaluation for a donation item."""

    status: EligibilityStatus
    reason_codes: list[str]


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def safety_buffer_for_regime(regime: ThermalRegime) -> int:
    """Return the mandatory logistics safety buffer in minutes for a thermal regime."""
    return _SAFETY_BUFFERS_MIN[regime]


def evaluate_item_eligibility(
    *,
    thermal_regime: ThermalRegime,
    temp_at_submission_c: float | None,
    contamination_status: ContaminationStatus,
    prepared_at: datetime,
    last_suitable_consumption_time: datetime,
    is_pre_packed: bool = False,
    fssai_license_no: str | None = None,
    batch_lot_no: str | None = None,
    food_category: str = "PREPARED_MEAL",
    now: datetime | None = None,
) -> EligibilityResult:
    """Evaluate a single donation item against deterministic FSSAI/IFSA safety rules.

    Never uses AI to override shelf-life deadlines or certify food safe.
    """
    current_time = _ensure_utc(now) if now is not None else datetime.now(UTC)
    prep_time = _ensure_utc(prepared_at)
    expiry_time = _ensure_utc(last_suitable_consumption_time)

    if current_time >= expiry_time:
        return EligibilityResult(
            status=EligibilityStatus.EXPIRED,
            reason_codes=["PAST_CONSUMPTION_DEADLINE"],
        )

    if expiry_time <= prep_time:
        return EligibilityResult(
            status=EligibilityStatus.INELIGIBLE,
            reason_codes=["INVALID_TIME_WINDOW"],
        )

    if contamination_status == ContaminationStatus.SUSPECTED:
        return EligibilityResult(
            status=EligibilityStatus.INELIGIBLE,
            reason_codes=["CONTAMINATION_SUSPECTED"],
        )

    if is_pre_packed and (
        not (fssai_license_no and fssai_license_no.strip())
        or not (batch_lot_no and batch_lot_no.strip())
    ):
        return EligibilityResult(
            status=EligibilityStatus.INELIGIBLE,
            reason_codes=["MISSING_PREPACKED_FSSAI_METADATA"],
        )

    if thermal_regime == ThermalRegime.HOT_HOLDING:
        if current_time >= prep_time + timedelta(hours=4):
            return EligibilityResult(
                status=EligibilityStatus.EXPIRED,
                reason_codes=["HOT_HOLDING_4H_WINDOW_EXCEEDED"],
            )
        if temp_at_submission_c is None:
            return EligibilityResult(
                status=EligibilityStatus.NEEDS_HUMAN_REVIEW,
                reason_codes=["MISSING_SUBMISSION_TEMP"],
            )
        if 5.0 <= temp_at_submission_c <= 60.0:
            return EligibilityResult(
                status=EligibilityStatus.INELIGIBLE,
                reason_codes=["TEMPERATURE_DANGER_ZONE"],
            )
        if temp_at_submission_c < 65.0:
            return EligibilityResult(
                status=EligibilityStatus.INELIGIBLE,
                reason_codes=["HOT_HOLDING_TEMP_BELOW_65C"],
            )

    elif thermal_regime == ThermalRegime.CHILLED:
        if temp_at_submission_c is None:
            return EligibilityResult(
                status=EligibilityStatus.NEEDS_HUMAN_REVIEW,
                reason_codes=["MISSING_SUBMISSION_TEMP"],
            )
        if 5.0 <= temp_at_submission_c <= 60.0:
            return EligibilityResult(
                status=EligibilityStatus.INELIGIBLE,
                reason_codes=["TEMPERATURE_DANGER_ZONE"],
            )
        if temp_at_submission_c > 5.0:
            return EligibilityResult(
                status=EligibilityStatus.INELIGIBLE,
                reason_codes=["CHILLED_TEMP_ABOVE_5C"],
            )

    elif thermal_regime == ThermalRegime.FROZEN:
        if temp_at_submission_c is None:
            return EligibilityResult(
                status=EligibilityStatus.NEEDS_HUMAN_REVIEW,
                reason_codes=["MISSING_SUBMISSION_TEMP"],
            )
        if temp_at_submission_c > -18.0:
            return EligibilityResult(
                status=EligibilityStatus.INELIGIBLE,
                reason_codes=["FROZEN_TEMP_ABOVE_MINUS_18C"],
            )

    elif thermal_regime == ThermalRegime.AMBIENT:
        if (
            not is_pre_packed
            and food_category.strip().upper() in _PERISHABLE_AMBIENT_CATEGORIES
        ):
            return EligibilityResult(
                status=EligibilityStatus.NEEDS_HUMAN_REVIEW,
                reason_codes=["AMBIENT_PERISHABLE_REVIEW_REQUIRED"],
            )

    if contamination_status == ContaminationStatus.UNKNOWN:
        return EligibilityResult(
            status=EligibilityStatus.NEEDS_HUMAN_REVIEW,
            reason_codes=["CONTAMINATION_UNKNOWN"],
        )

    return EligibilityResult(
        status=EligibilityStatus.ELIGIBLE_FOR_MATCHING,
        reason_codes=["ELIGIBLE"],
    )


def derive_donation_status(
    items: Sequence[_HasEligibilityStatus | EligibilityStatus],
) -> DonationStatus:
    """Derive parent DonationStatus from item-level EligibilityStatus values."""
    if not items:
        return DonationStatus.REJECTED_SAFETY

    statuses = [
        item if isinstance(item, EligibilityStatus) else item.eligibility_status
        for item in items
    ]

    if all(s == EligibilityStatus.EXPIRED for s in statuses):
        return DonationStatus.EXPIRED
    if any(s == EligibilityStatus.ELIGIBLE_FOR_MATCHING for s in statuses):
        return DonationStatus.MATCHABLE
    if any(s == EligibilityStatus.NEEDS_HUMAN_REVIEW for s in statuses):
        return DonationStatus.ELIGIBILITY_REVIEW
    if any(s == EligibilityStatus.INELIGIBLE for s in statuses):
        return DonationStatus.REJECTED_SAFETY
    return DonationStatus.EXPIRED


def check_checkpoint_temperature(
    *,
    regime: ThermalRegime,
    stage: CustodyStage,
    temperature_c: float | None,
    reading_source: ReadingSource,
) -> tuple[bool, str | None]:
    """Validate a custody checkpoint reading against FSSAI thermal thresholds.

    Returns (is_compliant, breach_code). UNAVAILABLE readings are permitted for
    manual fallback logging without fabricating values, returning (True, None).
    """
    if reading_source == ReadingSource.UNAVAILABLE or temperature_c is None:
        return True, None

    if regime == ThermalRegime.HOT_HOLDING:
        if 5.0 <= temperature_c <= 60.0:
            return False, "TEMPERATURE_DANGER_ZONE"
        early_stages = {CustodyStage.DONOR_PREP, CustodyStage.PICKUP, CustodyStage.TRANSPORT}
        min_temp = 65.0 if stage in early_stages else 60.0
        if temperature_c < min_temp:
            return False, f"HOT_HOLDING_BELOW_{int(min_temp)}C"

    elif regime == ThermalRegime.CHILLED:
        if 5.0 <= temperature_c <= 60.0:
            return False, "TEMPERATURE_DANGER_ZONE"
        max_temp = 7.0 if stage in {CustodyStage.HANDOVER, CustodyStage.DISTRIBUTION} else 5.0
        if temperature_c > max_temp:
            return False, f"CHILLED_ABOVE_{int(max_temp)}C"

    elif regime == ThermalRegime.FROZEN and temperature_c > -18.0:
        return False, "FROZEN_ABOVE_MINUS_18C"

    return True, None
