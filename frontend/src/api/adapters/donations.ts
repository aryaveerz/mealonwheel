import type {
  Allocation,
  AllocationItem,
  AiIntakeDraft,
  CustodyCheckpoint,
  DistributionReport,
  Donation,
  DonationItem,
  PickupLocation,
  RecipientCandidate,
} from '@/types/domain';
import type { CreateAllocationsPayload, CreateDonationPayload } from '@/types/api';
import type {
  BackendAiIntake,
  BackendAllocationGroup,
  BackendCollectorGroup,
  BackendCustodyCheckpoint,
  BackendDistributionReport,
  BackendDonation,
  BackendDonationItem,
  BackendMatchingCandidate,
} from './backend-types';
import {
  asAllocationStatus,
  asContaminationStatus,
  asCustodyStage,
  asDispositionCode,
  asDonationStatus,
  asEvidenceStatus,
  asFoodCategory,
  asReadingSource,
  asRecipientType,
  asThermalRegime,
  asTransportMode,
  asUnitCode,
} from './common';
import { toPickupLocation } from './auth';

function toDonationItem(raw: BackendDonationItem): DonationItem {
  return {
    id: raw.id,
    food_name: raw.name,
    category: asFoodCategory(raw.food_category),
    dietary_tags: [raw.dietary_type],
    allergens: raw.allergen_tags ?? [],
    thermal_regime: asThermalRegime(raw.thermal_regime),
    quantity_offered: raw.quantity_offered,
    quantity_remaining: raw.remaining_quantity,
    unit_code: asUnitCode(raw.unit_code),
    estimated_servings: raw.unit_code === 'SERVINGS' ? raw.quantity_offered : null,
    prepared_at: raw.prepared_at,
    last_suitable_consumption_time: raw.last_suitable_consumption_time,
    served_to_customers: false,
    contamination_status: asContaminationStatus(raw.contamination_status),
    storage_method: raw.thermal_regime,
    temp_at_submission_c: raw.temp_at_submission_c,
    reading_source: raw.temp_at_submission_c === null ? 'UNAVAILABLE' : 'MANUAL_PROBE',
    batch_number: raw.batch_lot_no ?? undefined,
    fssai_license: raw.fssai_license_no ?? undefined,
    packaging_intact: true,
    safety_status: raw.eligibility_status as DonationItem['safety_status'],
    safety_reasons: [],
  };
}

export function toCustodyCheckpoint(raw: BackendCustodyCheckpoint): CustodyCheckpoint {
  const packaging = raw.packaging_condition;
  return {
    id: raw.id,
    stage: asCustodyStage(raw.stage),
    recorded_at: raw.recorded_at,
    actor_role: 'NGO_MEMBER',
    actor_name: '',
    temperature_c: raw.temperature_c,
    reading_source: asReadingSource(raw.reading_source),
    packaging_condition:
      packaging === 'MINOR_DAMAGE' || packaging === 'BREACHED' ? packaging : 'INTACT',
    transport_mode: raw.transport_mode ?? undefined,
    notes: raw.notes ?? undefined,
    excursion_alert: false,
  };
}

export function toDistributionReport(
  raw: BackendDistributionReport,
  recipientType: Allocation['recipient_type'],
  groupItems: BackendAllocationGroup['items']
): DistributionReport {
  const reportItems = groupItems
    .filter((item) => item.distribution_report?.id === raw.id)
    .map((item) => ({
      allocation_item_id: item.allocation_id,
      food_name: item.item_name ?? '',
      quantity_distributed: raw.distributed_quantity,
      unit_code: asUnitCode(item.unit_code),
    }));
  return {
    id: raw.id,
    allocation_id: raw.allocation_id,
    recipient_type: recipientType,
    distributed_at: raw.distributed_at,
    distribution_area: raw.distribution_location,
    description: raw.notes ?? '',
    items: reportItems,
    remaining_disposition_code: asDispositionCode(raw.disposition_code),
    remaining_quantity: raw.unaccounted_quantity,
    evidence_status: asEvidenceStatus(raw.review_status),
    evidence_label: raw.review_status,
    submitted_by: raw.submitted_by,
  };
}

export function toAllocation(raw: BackendAllocationGroup): Allocation {
  const recipientType = asRecipientType(raw.ngo_recipient_type);
  const deadlineMs = raw.response_deadline_at
    ? new Date(raw.response_deadline_at).getTime() - Date.now()
    : 0;
  const items: AllocationItem[] = raw.items.map((item) => {
    const report = item.distribution_report;
    return {
      id: item.allocation_id,
      donation_item_id: item.donation_item_id,
      food_name: item.item_name ?? '',
      thermal_regime: asThermalRegime(item.thermal_regime),
      unit_code: asUnitCode(item.unit_code),
      quantity_offered: item.allocated_quantity,
      quantity_proposed_amendment: item.amended_quantity ?? undefined,
      quantity_accepted:
        item.status === 'OFFERED' || item.status === 'AMENDMENT_REQUESTED'
          ? undefined
          : item.allocated_quantity,
      quantity_collected: item.received_quantity ?? undefined,
      quantity_received: item.received_quantity ?? undefined,
      quantity_distributed: report?.distributed_quantity,
    };
  });
  const checkpoints = raw.items
    .flatMap((item) => item.custody_checkpoints)
    .sort((a, b) => a.recorded_at.localeCompare(b.recorded_at))
    .map(toCustodyCheckpoint);
  const firstReport = raw.distribution_reports[0];
  return {
    id: raw.id,
    donation_id: raw.donation_id,
    donation_reference: raw.donation_reference ?? '',
    ngo_id: raw.ngo_id,
    ngo_name: raw.ngo_name ?? '',
    recipient_type: recipientType,
    donor_display_name: raw.donor_contact_name ?? '',
    status: asAllocationStatus(raw.status),
    coarse_area: raw.coarse_locality ?? raw.coarse_city ?? '',
    approx_distance_km: raw.approx_distance_km ?? 0,
    exact_address: raw.exact_address ?? undefined,
    donor_contact_name: raw.donor_contact_name ?? undefined,
    donor_contact_phone: raw.donor_contact_phone ?? undefined,
    handover_pin: raw.handover_pin ?? '',
    collector_token: raw.collector_token ?? '',
    transport_mode: 'NGO_OWN',
    response_deadline_at: raw.response_deadline_at ?? '',
    pickup_window_end: raw.response_deadline_at ?? '',
    created_at: raw.created_at ?? '',
    updated_at: raw.created_at ?? '',
    items,
    time_feasibility: {
      t_dispatch_min: raw.t_dispatch_min,
      t_pickup_min: raw.t_pickup_min,
      t_travel_min: raw.t_travel_min,
      t_handover_min: raw.t_handover_min,
      safety_buffer_min: raw.safety_buffer_min,
      t_total_min: raw.t_total_min,
      remaining_safe_window_min: Math.max(0, Math.round(deadlineMs / 60000)),
      time_feasible: raw.time_feasible,
    },
    custody_checkpoints: checkpoints,
    distribution_report: firstReport
      ? toDistributionReport(firstReport, recipientType, raw.items)
      : undefined,
  };
}

export function toCollectorAllocation(raw: BackendCollectorGroup): Allocation {
  const items: AllocationItem[] = raw.items.map((item) => ({
    id: item.allocation_id,
    donation_item_id: item.allocation_id,
    food_name: item.item_name,
    thermal_regime: asThermalRegime(item.thermal_regime),
    unit_code: asUnitCode(item.unit_code),
    quantity_offered: item.allocated_quantity,
  }));
  const pickup: PickupLocation | undefined = raw.pickup_address
    ? {
        id: raw.group_id,
        label: raw.ngo_name,
        address_line: raw.pickup_address,
        area_label: raw.locality ?? '',
        city: raw.city ?? '',
        state: '',
        postal_code: raw.postal_code ?? '',
        lat: raw.latitude ?? 0,
        lng: raw.longitude ?? 0,
      }
    : undefined;
  return {
    id: raw.group_id,
    donation_id: raw.donation_id,
    donation_reference: raw.donation_reference,
    ngo_id: '',
    ngo_name: raw.ngo_name,
    recipient_type: 'NGO_SHELTER',
    donor_display_name: raw.donor_display_name ?? '',
    status: asAllocationStatus(raw.status),
    coarse_area: raw.locality ?? raw.city ?? '',
    approx_distance_km: 0,
    exact_address: pickup?.address_line,
    donor_contact_name: raw.donor_display_name ?? undefined,
    donor_contact_phone: raw.donor_contact_phone ?? undefined,
    handover_pin: '',
    collector_token: '',
    transport_mode: 'NGO_OWN',
    response_deadline_at: raw.pickup_deadline_at ?? '',
    pickup_window_end: raw.pickup_deadline_at ?? '',
    created_at: raw.pickup_ready_from ?? '',
    updated_at: raw.pickup_ready_from ?? '',
    items,
    time_feasibility: {
      t_dispatch_min: 0,
      t_pickup_min: 0,
      t_travel_min: 0,
      t_handover_min: 0,
      safety_buffer_min: 0,
      t_total_min: 0,
      remaining_safe_window_min: 0,
      time_feasible: true,
    },
    custody_checkpoints: [],
  };
}

export function toDonation(raw: BackendDonation): Donation {
  const pickupLocation: PickupLocation = raw.pickup_location
    ? toPickupLocation(raw.pickup_location)
    : {
        id: raw.location_id,
        label: 'Pickup site',
        address_line: '',
        area_label: '',
        city: '',
        state: '',
        postal_code: '',
        lat: 0,
        lng: 0,
      };
  return {
    id: raw.id,
    reference: raw.reference_code,
    donor_user_id: raw.donor_user_id,
    donor_display_name: raw.donor_display_name ?? '',
    donor_type: 'CORPORATE_CAFETERIA',
    pickup_location: pickupLocation,
    pickup_ready_at: raw.pickup_ready_from,
    pickup_deadline_at: raw.pickup_deadline_at,
    collection_preference:
      raw.pickup_responsibility === 'NO_PREFERENCE'
        ? 'NO_PREFERENCE'
        : asTransportMode(raw.pickup_responsibility),
    containers_provided_by: 'COLLECTOR_REQUIRED',
    status: asDonationStatus(raw.status),
    version: 1,
    created_at: raw.created_at,
    updated_at: raw.updated_at,
    items: raw.items.map(toDonationItem),
    allocations: raw.allocation_groups.map(toAllocation),
  };
}

export function toRecipientCandidate(raw: BackendMatchingCandidate): RecipientCandidate {
  const storage = raw.storage_capability ?? {};
  return {
    id: raw.ngo_id,
    display_name: raw.display_name,
    legal_name: raw.display_name,
    recipient_type: raw.recipient_type,
    verification_status: 'VERIFIED',
    area_label: raw.locality ?? '',
    city: raw.city ?? '',
    lat: raw.latitude ?? 0,
    lng: raw.longitude ?? 0,
    approx_distance_km: raw.approx_distance_km || raw.distance_km,
    distance_method: 'HAVERSINE_STRAIGHT_LINE',
    food_categories_accepted: (raw.food_categories_accepted ?? []).map(asFoodCategory),
    dietary_restrictions_accepted: [],
    allergen_exclusions: [],
    current_demand: raw.current_demand,
    available_intake_capacity: raw.available_intake_capacity,
    minimum_quantity: raw.minimum_quantity,
    unit_code: asUnitCode(raw.unit_code),
    partial_acceptance: raw.partial_acceptance_allowed,
    collection_availability: '',
    collection_capability: {
      transport_mode: 'NGO_OWN',
      can_provide_insulated_containers: false,
    },
    storage_capability: {
      cold_storage: Boolean(storage.cold_storage),
      hot_holding: Boolean(storage.hot_holding),
      frozen_storage: Boolean(storage.frozen_storage),
      reheating_available: Boolean(storage.reheating_available),
    },
    last_availability_updated_at: raw.last_availability_updated_at,
    is_availability_stale: raw.exclusion_reasons.includes('AVAILABILITY_STALE'),
    operator_name: raw.operator_name ?? undefined,
    accessibility_notes: raw.accessibility_notes ?? undefined,
    temp_monitoring_capability:
      raw.temp_monitoring_capability === 'LOGGER'
        ? 'LOGGER'
        : raw.temp_monitoring_capability === 'NONE'
          ? 'NONE'
          : 'MANUAL_PROBE',
    operating_hours: raw.operating_hours ? JSON.stringify(raw.operating_hours) : undefined,
    maintenance_responsibility: raw.maintenance_responsibility ?? undefined,
    eligible: raw.eligible,
    exclusion_reasons: raw.exclusion_reasons,
    explanation_codes: raw.explanation_codes,
    time_feasibility: {
      t_dispatch_min: raw.t_dispatch_min,
      t_pickup_min: raw.t_pickup_min,
      t_travel_min: raw.t_travel_min,
      t_handover_min: raw.t_handover_min,
      safety_buffer_min: raw.safety_buffer_min,
      t_total_min: raw.t_total_min,
      remaining_safe_window_min: raw.remaining_safe_window_min ?? 0,
      time_feasible: raw.time_feasible,
    },
    score: raw.score,
    capacity_window_id: raw.capacity_window_id ?? undefined,
    documents: [],
    weekly_schedule: [],
  };
}

export function toAiIntakeDraft(raw: BackendAiIntake): AiIntakeDraft {
  return {
    items: raw.items.map((item) => ({
      food_name: item.food_name,
      category: asFoodCategory(item.category),
      dietary_tags: [item.dietary_type],
      allergens: [],
      quantity_offered: item.quantity_offered,
      unit_code: asUnitCode(item.unit_code),
      thermal_regime: item.thermal_regime ? asThermalRegime(item.thermal_regime) : null,
      temp_at_submission_c: item.temp_at_submission_c,
      contamination_status: asContaminationStatus(item.contamination_status),
      served_to_customers: item.served_to_customers,
      evidence_span: item.evidence_span,
    })),
    prepared_at: raw.preparation_time,
    last_suitable_consumption_time: raw.last_consumption_time,
    pickup_ready_at: raw.pickup_ready_at,
    missing_fields: raw.missing_fields,
    review_required: raw.review_required,
    source_note: raw.fallback_used ? 'Deterministic fallback' : raw.source_mode,
  };
}

export function toCreateDonationRequest(payload: CreateDonationPayload) {
  return {
    location_id: payload.pickup_location_id,
    pickup_responsibility:
      payload.collection_preference === 'NO_PREFERENCE'
        ? 'NGO_OWN'
        : payload.collection_preference,
    donor_safety_confirmed: payload.donor_confirmation,
    good_samaritan_ack: payload.donor_confirmation,
    pickup_ready_from: payload.pickup_ready_at,
    pickup_deadline_at: payload.pickup_deadline_at,
    items: payload.items.map((item) => ({
      name: item.food_name,
      food_category: item.category,
      dietary_type: item.dietary_tags[0] ?? 'VEG',
      allergen_tags: item.allergens,
      is_pre_packed: item.category === 'PRE_PACKED',
      fssai_license_no: item.fssai_license || null,
      batch_lot_no: item.batch_number || null,
      unit_code: item.unit_code,
      quantity_offered: item.quantity_offered,
      thermal_regime: item.thermal_regime,
      temp_at_submission_c: item.temp_at_submission_c,
      contamination_status: item.contamination_status,
      prepared_at: item.prepared_at,
      last_suitable_consumption_time: item.last_suitable_consumption_time,
    })),
  };
}

export function toBackendAllocationSplits(payload: CreateAllocationsPayload) {
  const splits: Array<{
    donation_item_id: string;
    ngo_id: string;
    unit_code: string;
    allocated_quantity: number;
    capacity_window_id?: string;
  }> = [];
  for (const allocation of payload.allocations) {
    for (const item of allocation.items) {
      splits.push({
        donation_item_id: item.donation_item_id,
        ngo_id: allocation.ngo_id,
        unit_code: item.unit_code,
        allocated_quantity: item.quantity_offered,
        capacity_window_id: item.capacity_window_id ?? allocation.capacity_window_id,
      });
    }
  }
  return { splits, donor_confirmed: payload.donor_confirmed };
}

export function toDispositionForReport(value: string | undefined): string {
  if (!value || value === 'DISTRIBUTED_TO_BENEFICIARIES') return 'DISTRIBUTED_TO_BENEFICIARIES';
  if (value === 'CARRIED_FORWARD_WITHIN_SHELF_LIFE') return 'DISTRIBUTED_TO_BENEFICIARIES';
  const code = asDispositionCode(value);
  return code === 'DISPOSED_ON_SITE' ? 'DISPOSED' : code;
}
