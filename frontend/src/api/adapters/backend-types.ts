/** Raw response and request DTO shapes from backend OpenAPI. Keep in sync via `npm run gen:types`. */

export interface BackendMe {
  user_id: string;
  display_name: string;
  email: string | null;
  primary_role: 'DONOR' | 'NGO_MEMBER' | 'ADMIN';
  account_status: 'ACTIVE' | 'SUSPENDED' | 'DEACTIVATED';
  is_demo: boolean;
  donor_profile: {
    id: string;
    donor_type: string;
    business_name: string | null;
    business_type: string | null;
  } | null;
  ngo: {
    id: string;
    display_name: string;
    recipient_type: 'NGO_SHELTER' | 'COMMUNITY_FRIDGE';
    verification_status: string;
    operational_status: string;
    membership_status: string;
  } | null;
}

export interface BackendLocation {
  id: string;
  label: string;
  address_line_1: string;
  locality: string;
  city: string;
  state: string | null;
  postal_code: string;
  latitude: number | null;
  longitude: number | null;
  is_primary?: boolean;
}

export interface BackendDonationItem {
  id: string;
  donation_id: string;
  name: string;
  food_category: string;
  dietary_type: string;
  allergen_tags: string[];
  is_pre_packed: boolean;
  fssai_license_no: string | null;
  batch_lot_no: string | null;
  unit_code: string;
  quantity_offered: number;
  remaining_quantity: number;
  thermal_regime: string;
  temp_at_submission_c: number | null;
  contamination_status: string;
  eligibility_status: string;
  prepared_at: string;
  last_suitable_consumption_time: string;
}

export interface BackendCustodyCheckpoint {
  id: string;
  allocation_id: string;
  stage: string;
  temperature_c: number | null;
  reading_source: string;
  packaging_condition: string | null;
  transport_mode: string | null;
  notes: string | null;
  recorded_by: string;
  recorded_at: string;
}

export interface BackendDistributionReport {
  id: string;
  allocation_id: string;
  ngo_id: string;
  distributed_quantity: number;
  unaccounted_quantity: number;
  disposition_code: string;
  distribution_location: string;
  distributed_at: string;
  review_status: string;
  notes: string | null;
  submitted_by: string;
  created_at: string;
}

export interface BackendAllocationGroupItem {
  allocation_id: string;
  donation_item_id: string;
  item_name: string | null;
  food_category: string | null;
  dietary_type: string | null;
  allergen_tags: string[];
  thermal_regime: string | null;
  unit_code: string;
  allocated_quantity: number;
  amended_quantity: number | null;
  received_quantity: number | null;
  status: string;
  custody_checkpoints: BackendCustodyCheckpoint[];
  distribution_report: BackendDistributionReport | null;
}

export interface BackendAllocationGroup {
  id: string;
  donation_id: string;
  donation_reference: string | null;
  ngo_id: string;
  ngo_name: string | null;
  ngo_recipient_type: string | null;
  status: string;
  handover_pin: string | null;
  collector_token: string | null;
  coarse_locality: string | null;
  coarse_city: string | null;
  approx_distance_km: number | null;
  t_dispatch_min: number;
  t_pickup_min: number;
  t_travel_min: number;
  t_handover_min: number;
  t_total_min: number;
  safety_buffer_min: number;
  time_feasible: boolean;
  response_deadline_at: string | null;
  accepted_at: string | null;
  pickup_owner_id: string | null;
  exact_address: string | null;
  postal_code: string | null;
  latitude: number | null;
  longitude: number | null;
  donor_contact_name: string | null;
  donor_contact_phone: string | null;
  created_at: string | null;
  items: BackendAllocationGroupItem[];
  distribution_reports: BackendDistributionReport[];
}

export interface BackendDonation {
  id: string;
  reference_code: string;
  donor_user_id: string;
  location_id: string;
  status: string;
  pickup_responsibility: string;
  donor_safety_confirmed: boolean;
  good_samaritan_ack: boolean;
  pickup_ready_from: string;
  pickup_deadline_at: string;
  notes: string | null;
  created_at: string;
  updated_at: string;
  items: BackendDonationItem[];
  pickup_location: BackendLocation | null;
  donor_display_name: string | null;
  allocation_groups: BackendAllocationGroup[];
}

export interface BackendMatchingCandidate {
  ngo_id: string;
  capacity_window_id: string | null;
  display_name: string;
  recipient_type: 'NGO_SHELTER' | 'COMMUNITY_FRIDGE';
  eligible: boolean;
  exclusion_reasons: string[];
  explanation_codes: string[];
  score: number;
  distance_km: number;
  approx_distance_km: number;
  eta_source: string;
  t_dispatch_min: number;
  t_pickup_min: number;
  t_travel_min: number;
  t_handover_min: number;
  t_total_min: number;
  safety_buffer_min: number;
  time_feasible: boolean;
  remaining_safe_window_min: number | null;
  unit_code: string | null;
  current_demand: number;
  available_intake_capacity: number;
  minimum_quantity: number;
  partial_acceptance_allowed: boolean;
  last_availability_updated_at: string;
  latitude: number | null;
  longitude: number | null;
  locality: string | null;
  city: string | null;
  storage_capability: Record<string, unknown>;
  food_categories_accepted: string[];
  operator_name: string | null;
  operating_hours: Record<string, unknown> | null;
  temp_monitoring_capability: string | null;
  accessibility_notes: string | null;
  maintenance_responsibility: string | null;
}

export interface BackendMatchingResponse {
  donation_id: string;
  candidates: BackendMatchingCandidate[];
  suggested_splits: Record<string, unknown[]>;
}

export interface BackendAdminNgoDetail {
  ngo: BackendNgoProfile;
  documents: Array<{
    id: string;
    document_type: string;
    extraction_status: string;
    extracted_summary: Record<string, unknown> | null;
    uploaded_at: string;
  }>;
  verification_scorecard: Record<string, unknown> | null;
}

export interface BackendAdminOverview {
  total_donations: number;
  total_allocations: number;
  open_exceptions: number;
  p0_open_exceptions: number;
  pending_verifications: number;
  funnels_by_unit: Array<{
    unit_code: string;
    offered: number;
    allocated: number;
    received: number;
    distributed_reported: number;
  }>;
}

export interface BackendAdminReport {
  id: string;
  allocation_id: string;
  ngo_id: string;
  distributed_quantity: number;
  unaccounted_quantity: number;
  disposition_code: string;
  distribution_location: string;
  distributed_at: string;
  review_status: string;
  notes: string | null;
  created_at: string;
}

export interface BackendAdminUser {
  id: string;
  display_name: string;
  email: string | null;
  phone: string | null;
  primary_role: string;
  account_status: string;
  ngo_id: string | null;
  created_at: string;
}

export interface BackendNgoProfile {
  id: string;
  legal_name: string;
  display_name: string;
  recipient_type: 'NGO_SHELTER' | 'COMMUNITY_FRIDGE';
  operator_name: string | null;
  accessibility_notes: string | null;
  temp_monitoring_capability: string | null;
  operating_hours: Record<string, unknown> | null;
  maintenance_responsibility: string | null;
  verification_status: string;
  operational_status: string;
  food_categories_accepted: string[];
  collection_capability: string;
  storage_capability: Record<string, unknown>;
  current_demand: number;
  available_intake_capacity: number;
  last_availability_updated_at: string;
  registration_authority: string | null;
  registration_number: string | null;
  max_service_radius_km: number | null;
  capacity_window_id: string | null;
  capacity_unit_code: string | null;
  capacity_total: number | null;
  capacity_remaining: number | null;
  capacity_minimum_quantity: number | null;
  capacity_window_start: string | null;
  capacity_window_end: string | null;
}


export interface BackendException {
  id: string;
  reference_code: string;
  severity: string;
  category: string;
  status: string;
  resource_type: string;
  resource_id: string;
  summary: string;
  resolution_notes: string | null;
  created_at: string;
}

export interface BackendNotification {
  id: string;
  event_type: string;
  title: string;
  body: string;
  resource_type: string | null;
  resource_id: string | null;
  is_read: boolean;
  created_at: string;
}

export interface BackendAuditLog {
  id: string;
  actor_id: string | null;
  actor_role: string;
  action: string;
  resource_type: string;
  resource_id: string;
  reason_code: string | null;
  details: Record<string, unknown>;
  created_at: string;
}

export interface BackendAiIntake {
  items: Array<{
    food_name: string;
    category: string;
    dietary_type: string;
    quantity_offered: number | null;
    unit_code: string | null;
    thermal_regime: string | null;
    temp_at_submission_c: number | null;
    contamination_status: string;
    served_to_customers: boolean | null;
    evidence_span: string;
  }>;
  preparation_time: string | null;
  last_consumption_time: string | null;
  pickup_ready_at: string | null;
  missing_fields: string[];
  review_required: boolean;
  fallback_used: boolean;
  source_mode: string;
}

export interface BackendAiMatchExplanation {
  summary: string;
  key_factors: string[];
  exclusion_notes: string[];
  fallback_used: boolean;
}

export interface BackendAiOpsSummary {
  headline: string;
  priority_actions: string[];
  human_review_required: boolean;
  fallback_used: boolean;
}

export interface BackendSignedUpload {
  file_id: string;
  upload_url: string;
  storage_path: string;
  expires_in: number;
}

export interface BackendCapacityResponse {
  ngo_id: string;
  unit_code: string;
  current_demand: number;
  total_capacity: number;
  remaining_capacity: number;
  minimum_quantity: number;
  partial_acceptance_allowed: boolean;
  window_start: string;
  window_end: string;
  last_availability_updated_at: string;
}

export interface BackendCollectorGroup {
  group_id: string;
  donation_id: string;
  donation_reference: string;
  ngo_name: string;
  status: string;
  pickup_address: string | null;
  locality: string | null;
  city: string | null;
  postal_code: string | null;
  latitude: number | null;
  longitude: number | null;
  donor_display_name: string | null;
  donor_contact_phone: string | null;
  pickup_ready_from: string | null;
  pickup_deadline_at: string | null;
  items: Array<{
    allocation_id: string;
    item_name: string;
    food_category: string;
    dietary_type: string;
    thermal_regime: string;
    unit_code: string;
    allocated_quantity: number;
    status: string;
  }>;
}
