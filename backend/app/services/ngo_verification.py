"""Service layer for NGO & Community Fridge verification and live capacity."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from app.core.exceptions import AppError
from app.core.security import AuthenticatedActor
from app.models.core import AuditLog, Ngo, NgoCapacityWindow, NgoMembership
from app.models.enums import (
    MembershipStatus,
    OperationalStatus,
    PrimaryRole,
    TempMonitoringCapability,
    VerificationStatus,
)
from app.schemas.recipients import (
    AdminVerificationDecisionRequest,
    LiveCapacityUpdateRequest,
    NgoApplicationRequest,
    NgoCapacityResponse,
    NgoProfileDTO,
)
from fastapi import status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


def to_ngo_dto(
    ngo: Ngo, window: NgoCapacityWindow | None = None
) -> NgoProfileDTO:
    """Map an Ngo ORM instance to NgoProfileDTO, optionally with its active capacity window."""
    return NgoProfileDTO(
        id=ngo.id,
        legal_name=ngo.legal_name,
        display_name=ngo.display_name,
        recipient_type=ngo.recipient_type,
        operator_name=ngo.operator_name,
        accessibility_notes=ngo.accessibility_notes,
        temp_monitoring_capability=(
            ngo.temp_monitoring_capability or TempMonitoringCapability.MANUAL_PROBE
        ),
        operating_hours=ngo.operating_hours,
        maintenance_responsibility=ngo.maintenance_responsibility,
        verification_status=ngo.verification_status,
        operational_status=ngo.operational_status,
        food_categories_accepted=list(ngo.food_categories_accepted or []),
        collection_capability=ngo.collection_capability or "NGO_OWN_VEHICLE",
        storage_capability=dict(ngo.storage_capability or {}),
        current_demand=ngo.current_demand or 0,
        available_intake_capacity=ngo.available_intake_capacity or 0,
        last_availability_updated_at=ngo.last_availability_updated_at,
        registration_authority=ngo.registration_authority,
        registration_number=ngo.registration_number,
        max_service_radius_km=ngo.max_service_radius_km,
        capacity_window_id=window.id if window is not None else None,
        capacity_unit_code=window.unit_code if window is not None else None,
        capacity_total=window.total_capacity if window is not None else None,
        capacity_remaining=window.remaining_capacity if window is not None else None,
        capacity_minimum_quantity=window.minimum_quantity if window is not None else None,
        capacity_window_start=window.window_start if window is not None else None,
        capacity_window_end=window.window_end if window is not None else None,
    )


async def submit_ngo_application(
    db: AsyncSession,
    actor: AuthenticatedActor,
    payload: NgoApplicationRequest,
) -> NgoProfileDTO:
    """Create or update the caller's NGO or Community Fridge verification application."""
    target_status = (
        VerificationStatus.PENDING
        if payload.submit_for_review
        else VerificationStatus.APPLICATION_DRAFT
    )

    ngo: Ngo | None = None
    if actor.ngo_id is not None:
        ngo = await db.scalar(select(Ngo).where(Ngo.id == actor.ngo_id))

    if ngo is None:
        ngo = Ngo(
            legal_name=payload.legal_name,
            display_name=payload.display_name,
            legal_form=payload.legal_form,
            recipient_type=payload.recipient_type,
            operator_name=payload.operator_name,
            accessibility_notes=payload.accessibility_notes,
            temp_monitoring_capability=payload.temp_monitoring_capability,
            operating_hours=payload.operating_hours,
            maintenance_responsibility=payload.maintenance_responsibility,
            registration_authority=payload.registration_authority,
            registration_number=payload.registration_number,
            operating_area=payload.operating_area,
            food_categories_accepted=payload.food_categories_accepted,
            collection_capability=payload.collection_capability,
            storage_capability=payload.storage_capability,
            max_service_radius_km=payload.max_service_radius_km,
            verification_status=target_status,
            operational_status=OperationalStatus.ACTIVE,
        )
        db.add(ngo)
        await db.flush()
        db.add(
            NgoMembership(
                ngo_id=ngo.id,
                user_id=actor.user_id,
                member_role="COORDINATOR",
                membership_status=MembershipStatus.ACTIVE,
            )
        )
    else:
        ngo.legal_name = payload.legal_name
        ngo.display_name = payload.display_name
        ngo.legal_form = payload.legal_form
        ngo.recipient_type = payload.recipient_type
        ngo.operator_name = payload.operator_name
        ngo.accessibility_notes = payload.accessibility_notes
        ngo.temp_monitoring_capability = payload.temp_monitoring_capability
        ngo.operating_hours = payload.operating_hours
        ngo.maintenance_responsibility = payload.maintenance_responsibility
        ngo.registration_authority = payload.registration_authority
        ngo.registration_number = payload.registration_number
        ngo.operating_area = payload.operating_area
        ngo.food_categories_accepted = payload.food_categories_accepted
        ngo.collection_capability = payload.collection_capability
        ngo.storage_capability = payload.storage_capability
        ngo.max_service_radius_km = payload.max_service_radius_km
        ngo.verification_status = target_status

    db.add(
        AuditLog(
            actor_id=actor.user_id,
            actor_role=actor.primary_role.value,
            action="NGO_APPLICATION_SAVED",
            resource_type="NGO",
            resource_id=ngo.id,
            details={"verification_status": target_status.value},
        )
    )
    await db.commit()
    await db.refresh(ngo)
    return to_ngo_dto(ngo)


async def update_live_capacity(
    db: AsyncSession,
    actor: AuthenticatedActor,
    payload: LiveCapacityUpdateRequest,
) -> NgoCapacityResponse:
    """Update live recipient availability and upsert the active NgoCapacityWindow."""
    if actor.ngo_id is None:
        raise AppError(
            code="NGO_NOT_LINKED",
            message="User is not linked to an NGO or Community Fridge profile.",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    ngo = await db.scalar(select(Ngo).where(Ngo.id == actor.ngo_id))
    if ngo is None:
        raise AppError(
            code="NGO_NOT_FOUND",
            message="Recipient organisation not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    now = datetime.now(UTC)
    ngo.current_demand = payload.current_demand
    ngo.available_intake_capacity = payload.available_intake_capacity
    ngo.last_availability_updated_at = now
    if payload.food_categories_accepted is not None:
        ngo.food_categories_accepted = payload.food_categories_accepted
    if payload.collection_availability is not None:
        ngo.collection_availability = payload.collection_availability
    if payload.collection_capability is not None:
        ngo.collection_capability = payload.collection_capability
    if payload.storage_capability is not None:
        ngo.storage_capability = payload.storage_capability

    window = await db.scalar(
        select(NgoCapacityWindow).where(
            NgoCapacityWindow.ngo_id == ngo.id,
            NgoCapacityWindow.unit_code == payload.unit_code,
            NgoCapacityWindow.is_active.is_(True),
        )
    )
    if window is None:
        window = NgoCapacityWindow(
            ngo_id=ngo.id,
            unit_code=payload.unit_code,
            total_capacity=payload.available_intake_capacity,
            remaining_capacity=payload.available_intake_capacity,
            minimum_quantity=payload.minimum_quantity,
            current_demand=payload.current_demand,
            partial_acceptance_allowed=payload.partial_acceptance_allowed,
            window_start=payload.window_start,
            window_end=payload.window_end,
            last_availability_updated_at=now,
            is_active=True,
        )
        db.add(window)
    else:
        window.total_capacity = payload.available_intake_capacity
        window.remaining_capacity = payload.available_intake_capacity
        window.minimum_quantity = payload.minimum_quantity
        window.current_demand = payload.current_demand
        window.partial_acceptance_allowed = payload.partial_acceptance_allowed
        window.window_start = payload.window_start
        window.window_end = payload.window_end
        window.last_availability_updated_at = now

    await db.commit()
    await db.refresh(window)
    return NgoCapacityResponse(
        ngo_id=ngo.id,
        unit_code=window.unit_code,
        current_demand=window.current_demand,
        total_capacity=window.total_capacity,
        remaining_capacity=window.remaining_capacity,
        minimum_quantity=window.minimum_quantity,
        partial_acceptance_allowed=window.partial_acceptance_allowed,
        window_start=window.window_start,
        window_end=window.window_end,
        last_availability_updated_at=window.last_availability_updated_at,
    )


async def apply_admin_verification_decision(
    db: AsyncSession,
    actor: AuthenticatedActor,
    ngo_id: uuid.UUID,
    payload: AdminVerificationDecisionRequest,
) -> NgoProfileDTO:
    """Apply an Admin verification decision with mandatory reason code and audit log."""
    if actor.primary_role != PrimaryRole.ADMIN:
        raise AppError(
            code="FORBIDDEN",
            message="Admin role is required.",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    ngo = await db.scalar(select(Ngo).where(Ngo.id == ngo_id))
    if ngo is None:
        raise AppError(
            code="NGO_NOT_FOUND",
            message="Recipient organisation not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    prev = ngo.verification_status
    ngo.verification_status = payload.decision
    if payload.decision == VerificationStatus.VERIFIED:
        ngo.verified_at = datetime.now(UTC)
        ngo.verified_by = actor.user_id

    db.add(
        AuditLog(
            actor_id=actor.user_id,
            actor_role=actor.primary_role.value,
            action="NGO_VERIFICATION_DECISION",
            resource_type="NGO",
            resource_id=ngo.id,
            reason_code=payload.reason_code,
            details={
                "previous_status": prev.value,
                "new_status": payload.decision.value,
                "notes": payload.notes,
            },
        )
    )
    await db.commit()
    await db.refresh(ngo)
    return to_ngo_dto(ngo)
