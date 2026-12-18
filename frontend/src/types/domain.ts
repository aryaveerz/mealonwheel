export type UserRole = 'DONOR' | 'NGO_MEMBER' | 'ADMIN';
export type DonorSubtype =
  | 'INDIVIDUAL'
  | 'BUSINESS'
  | 'CORPORATE_CAFETERIA'
  | 'HOTEL'
  | 'RESTAURANT'
  | 'WEDDING_BANQUET';

export type RecipientType = 'NGO_SHELTER' | 'COMMUNITY_FRIDGE';

export type UnitCode = 'SERVINGS' | 'KG' | 'TRAYS' | 'PACKS';

export type ThermalRegime = 'HOT_HOLDING' | 'CHILLED' | 'FROZEN' | 'AMBIENT';

export type FoodCategory = 'PREPARED_MEAL' | 'PRE_PACKED' | 'BAKERY_DRY' | 'PRODUCE';

export type ContaminationStatus = 'NO_KNOWN_CONTAMINATION' | 'SUSPECTED' | 'UNKNOWN';

export type TransportMode = 'NGO_OWN' | 'DONOR_DELIVERY' | 'THIRD_PARTY' | 'NONE';

export type ReadingSource = 'MANUAL_PROBE' | 'LOGGER' | 'UNAVAILABLE';

export type ExtractionStatus = 'PENDING' | 'PROCESSING' | 'COMPLETED' | 'FAILED';

export type CustodyStage = 'DONOR_PREP' | 'PICKUP' | 'TRANSPORT' | 'HANDOVER' | 'DISTRIBUTION';

export type NgoVerificationStatus =
  | 'APPLICATION_DRAFT'
  | 'PENDING'
  | 'UNDER_REVIEW'
  | 'MORE_INFORMATION_REQUIRED'
  | 'VERIFIED'
  | 'REJECTED'
  | 'SUSPENDED'
  | 'REVALIDATION_REQUIRED';

export type DonationStatus =
  | 'DRAFT'
  | 'SUBMITTED'
  | 'ELIGIBILITY_REVIEW'
  | 'PARTIALLY_EXPIRED'
  | 'MATCHABLE'
  | 'OFFER_SENT'
  | 'ALLOCATED'
  | 'PARTIALLY_ALLOCATED'
  | 'FULLY_ALLOCATED'
  | 'PARTIALLY_COLLECTED'
  | 'IN_TRANSIT'
  | 'DELIVERED_TO_NGO'
  | 'COMPLETED'
  | 'CLOSED'
  | 'EXPIRED'
  | 'CANCELLED'
  | 'REJECTED_SAFETY';

export type ItemSafetyStatus =
  | 'ELIGIBLE_FOR_MATCHING'
  | 'NEEDS_HUMAN_REVIEW'
  | 'INELIGIBLE'
  | 'EXPIRED';

export type AllocationStatus =
  | 'OFFERED'
  | 'AMENDMENT_REQUESTED'
  | 'AMENDMENT_PENDING'
  | 'ACCEPTED'
  | 'PICKUP_SCHEDULED'
  | 'PICKUP_IN_PROGRESS'
  | 'PARTIALLY_COLLECTED'
  | 'COLLECTED'
  | 'IN_TRANSIT'
  | 'RECEIVED'
  | 'DISTRIBUTION_REPORTED'
  | 'DISTRIBUTED_REPORTED'
  | 'CLOSED_REPORTED'
  | 'REJECTED'
  | 'EXPIRED'
  | 'PICKUP_FAILED'
  | 'DONOR_NO_SHOW'
  | 'COLLECTOR_NO_SHOW'
  | 'FOOD_REJECTED'
  | 'SPOILED_IN_TRANSIT'
  | 'QUARANTINED'
  | 'DISPUTED'
  | 'DISPOSED'
  | 'CANCELLED'
  | 'REVIEWED'
  | 'REALLOCATED';

export type EvidenceStatus =
  | 'SUBMITTED'
  | 'UNDER_REVIEW'
  | 'REVIEWED'
  | 'NEEDS_CLARIFICATION'
  | 'REJECTED';

export type DispositionCode =
  | 'DISTRIBUTED_TO_BENEFICIARIES'
  | 'DISPOSED_ON_SITE'
  | 'COMPOSTED'
  | 'RETURNED_TO_DONOR'
  | 'CARRIED_FORWARD_WITHIN_SHELF_LIFE';

export type ExceptionSeverity = 'P0' | 'P1' | 'P2';

export interface PickupLocation {
  id: string;
  label: string;
  address_line: string;
  area_label: string;
  city: string;
  state: string;
  postal_code: string;
  lat: number;
  lng: number;
  site_access_notes?: string;
}

export interface UserProfile {
  id: string;
  email: string;
  display_name: string;
  role: UserRole;
  account_status: 'ACTIVE' | 'SUSPENDED';
  donor_type?: DonorSubtype;
  organization_name?: string;
  ngo_id?: string;
  recipient_type?: RecipientType;
  phone?: string;
}

export interface DonationItem {
  id: string;
  food_name: string;
  category: FoodCategory;
  dietary_tags: string[];
  allergens: string[];
  thermal_regime: ThermalRegime;
  quantity_offered: number;
  quantity_remaining: number;
  unit_code: UnitCode;
  estimated_servings?: number | null;
  prepared_at: string;
  last_suitable_consumption_time: string;
  served_to_customers: boolean;
  contamination_status: ContaminationStatus;
  storage_method: string;
  temp_at_submission_c: number | null;
  reading_source: ReadingSource;
  reheating_instructions?: string;
  batch_number?: string;
  fssai_license?: string;
  mfg_date?: string;
  expiry_or_best_before?: string;
  packaging_intact?: boolean;
  safety_status: ItemSafetyStatus;
  safety_reasons: string[];
}

export interface CustodyCheckpoint {
  id: string;
  stage: CustodyStage;
  recorded_at: string;
  actor_role: UserRole | 'COLLECTOR';
  actor_name: string;
  temperature_c: number | null;
  reading_source: ReadingSource;
  packaging_condition: 'INTACT' | 'MINOR_DAMAGE' | 'BREACHED';
  transport_mode?: string;
  notes?: string;
  excursion_alert: boolean;
  is_synthetic?: boolean;
}

export interface TimeFeasibilityBreakdown {
  t_dispatch_min: number;
  t_pickup_min: number;
  t_travel_min: number;
  t_handover_min: number;
  safety_buffer_min: number;
  t_total_min: number;
  remaining_safe_window_min: number;
  time_feasible: boolean;
}

export interface AllocationItem {
  id: string;
  donation_item_id: string;
  food_name: string;
  thermal_regime: ThermalRegime;
  unit_code: UnitCode;
  quantity_offered: number;
  quantity_proposed_amendment?: number;
  quantity_accepted?: number;
  quantity_collected?: number;
  quantity_received?: number;
  quantity_distributed?: number;
}

export interface DistributionReport {
  id: string;
  allocation_id: string;
  recipient_type: RecipientType;
  distributed_at: string;
  distribution_area: string;
  description: string;
  items: Array<{
    allocation_item_id: string;
    food_name: string;
    quantity_distributed: number;
    unit_code: UnitCode;
  }>;
  remaining_disposition_code?: DispositionCode;
  remaining_quantity?: number;
  fridge_stock_in_temp_c?: number | null;
  fridge_cleared_qty?: number;
  fridge_disposed_qty?: number;
  evidence_status: EvidenceStatus;
  evidence_label: string;
  review_notes?: string;
  submitted_by: string;
  is_synthetic?: boolean;
}

export interface Allocation {
  id: string;
  donation_id: string;
  donation_reference: string;
  ngo_id: string;
  ngo_name: string;
  recipient_type: RecipientType;
  donor_display_name: string;
  status: AllocationStatus;
  coarse_area: string;
  approx_distance_km: number;
  exact_address?: string;
  site_access_notes?: string;
  donor_contact_name?: string;
  donor_contact_phone?: string;
  handover_pin: string;
  collector_token: string;
  transport_mode: TransportMode;
  response_deadline_at: string;
  pickup_window_end: string;
  created_at: string;
  updated_at: string;
  items: AllocationItem[];
  time_feasibility: TimeFeasibilityBreakdown;
  custody_checkpoints: CustodyCheckpoint[];
  distribution_report?: DistributionReport;
  rejection_reason?: string;
  discrepancy_note?: string;
}

export interface Donation {
  id: string;
  reference: string;
  donor_user_id: string;
  donor_display_name: string;
  donor_type: DonorSubtype;
  pickup_location: PickupLocation;
  pickup_ready_at: string;
  pickup_deadline_at: string;
  collection_preference: TransportMode | 'NO_PREFERENCE';
  containers_provided_by: 'DONOR' | 'COLLECTOR_REQUIRED';
  status: DonationStatus;
  version: number;
  created_at: string;
  updated_at: string;
  items: DonationItem[];
  allocations: Allocation[];
  is_synthetic?: boolean;
}

export interface RecipientCandidate {
  id: string;
  display_name: string;
  legal_name: string;
  recipient_type: RecipientType;
  verification_status: NgoVerificationStatus;
  area_label: string;
  city: string;
  lat: number;
  lng: number;
  approx_distance_km: number;
  distance_method: 'HAVERSINE_STRAIGHT_LINE';
  food_categories_accepted: FoodCategory[];
  dietary_restrictions_accepted: string[];
  allergen_exclusions: string[];
  current_demand: number;
  available_intake_capacity: number;
  minimum_quantity: number;
  unit_code: UnitCode;
  partial_acceptance: boolean;
  collection_availability: string;
  collection_capability: {
    transport_mode: TransportMode;
    can_provide_insulated_containers: boolean;
  };
  storage_capability: {
    cold_storage: boolean;
    hot_holding: boolean;
    frozen_storage: boolean;
    reheating_available: boolean;
  };
  last_availability_updated_at: string;
  is_availability_stale: boolean;
  extraction_status?: ExtractionStatus;
  extraction_started_at?: string;
  // Community Fridge governance fields
  operator_name?: string;
  accessibility_notes?: string;
  temp_monitoring_capability?: 'MANUAL_PROBE' | 'DIGITAL_PROBE' | 'LOGGER' | 'NONE';
  operating_hours?: string;
  maintenance_responsibility?: string;
  // Deterministic matching output
  eligible: boolean;
  exclusion_reasons: string[];
  explanation_codes: string[];
  time_feasibility: TimeFeasibilityBreakdown;
  score: number;
  capacity_window_id?: string;
  documents: Array<{
    id: string;
    file_id?: string;
    doc_type: string;
    filename: string;
    uploaded_at: string;
    ai_extracted_org_name?: string;
    ai_extracted_reg_id?: string;
    ai_mismatch_flags: string[];
  }>;
  weekly_schedule: Array<{
    day: string;
    shift: string;
    capacity: number;
    enabled: boolean;
  }>;
}

export interface OperationalException {
  id: string;
  reference: string;
  severity: ExceptionSeverity;
  exception_type: string;
  summary: string;
  donation_reference: string;
  resource_type?: string;
  resource_id?: string;
  allocation_id?: string;
  recipient_name?: string;
  owner: string;
  status: 'OPEN' | 'IN_PROGRESS' | 'RESOLVED';
  deadline_at?: string;
  created_at: string;
  resolution_notes?: string;
}

export interface AuditLogEntry {
  id: string;
  timestamp: string;
  actor_id: string;
  actor_role: UserRole | 'COLLECTOR' | 'SYSTEM';
  actor_name: string;
  action: string;
  entity_type: 'DONATION' | 'ALLOCATION' | 'NGO' | 'REPORT' | 'EXCEPTION' | 'CONFIG';
  entity_id: string;
  reason?: string;
  summary: string;
}

export interface AppNotification {
  id: string;
  target_role: UserRole;
  target_ngo_id?: string;
  title: string;
  body: string;
  created_at: string;
  read: boolean;
  link?: string;
  is_simulated?: boolean;
}

export interface AiIntakeDraft {
  items: Array<{
    food_name: string;
    category: FoodCategory;
    dietary_tags: string[];
    allergens: string[];
    quantity_offered: number | null;
    unit_code: UnitCode;
    thermal_regime: ThermalRegime | null;
    temp_at_submission_c: number | null;
    contamination_status: ContaminationStatus;
    served_to_customers: boolean | null;
    evidence_span: string;
  }>;
  prepared_at: string | null;
  last_suitable_consumption_time: string | null;
  pickup_ready_at: string | null;
  missing_fields: string[];
  review_required: boolean;
  source_note: string;
}
