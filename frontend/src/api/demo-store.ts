import { isThermalExcursion } from '@/lib/format';
import { isThermalCompatible, isUnitCompatible } from '@/lib/allocation-math';
import type {
  AiIntakeDraft,
  Allocation,
  AllocationStatus,
  AppNotification,
  AuditLogEntry,
  CustodyCheckpoint,
  DispositionCode,
  Donation,
  DonationItem,
  EvidenceStatus,
  NgoVerificationStatus,
  OperationalException,
  PickupLocation,
  RecipientCandidate,
  UserProfile,
} from '@/types/domain';
import type {
  AdminNgoDetail,
  CreateAllocationsPayload,
  CreateDonationPayload,
  CustodyCheckpointPayload,
  DistributionReportPayload,
  EmailOtpRequestResponse,
  EmailOtpVerifyPayload,
  EmailOtpVerifyResult,
  HandoverVerifyPayload,
  MatchExplainResult,
  NgoApplicationPayload,
  NgoDocReviewResult,
  OpsSummaryResult,
  ReceiptPayload,
  RegisterNgoDocumentPayload,
  MealOnWheelStateSnapshot,
  SignedDownloadResponse,
  SignedUploadRequest,
  SignedUploadResponse,
  UpdateCapacityPayload,
  NgoVerificationOverview,
  AdminOverview,
  AdminReportRow,
  AdminUserRow,
} from '@/types/api';

const STORAGE_KEY = 'mealonwheel_demo_state_v1';

function isoOffset(minutesFromNow: number): string {
  return new Date(Date.now() + minutesFromNow * 60000).toISOString();
}

export const DEMO_PERSONAS: UserProfile[] = [
  {
    id: 'user-donor-1',
    email: 'donor.demo@mealonwheel.test',
    display_name: 'Demo Convention Centre',
    role: 'DONOR',
    account_status: 'ACTIVE',
    donor_type: 'CORPORATE_CAFETERIA',
    organization_name: 'Demo Convention Centre · Jaipur',
    phone: '+91-98290-00101',
  },
  {
    id: 'user-ngo-sahyog',
    email: 'sahyog.demo@mealonwheel.test',
    display_name: 'Sahyog Shelter Coordinator',
    role: 'NGO_MEMBER',
    account_status: 'ACTIVE',
    ngo_id: 'ngo-sahyog',
    recipient_type: 'NGO_SHELTER',
    organization_name: 'Sahyog Shelter',
    phone: '+91-98290-00201',
  },
  {
    id: 'user-ngo-seva',
    email: 'seva.demo@mealonwheel.test',
    display_name: 'Seva Community Kitchen Lead',
    role: 'NGO_MEMBER',
    account_status: 'ACTIVE',
    ngo_id: 'ngo-seva',
    recipient_type: 'NGO_SHELTER',
    organization_name: 'Seva Community Kitchen',
    phone: '+91-98290-00202',
  },
  {
    id: 'user-ngo-karuna',
    email: 'karuna.demo@mealonwheel.test',
    display_name: 'Karuna Relief Kitchen Lead',
    role: 'NGO_MEMBER',
    account_status: 'ACTIVE',
    ngo_id: 'ngo-karuna',
    recipient_type: 'NGO_SHELTER',
    organization_name: 'Karuna Relief Kitchen',
    phone: '+91-98290-00203',
  },
  {
    id: 'user-fridge-1',
    email: 'fridge.demo@mealonwheel.test',
    display_name: 'Jaipur Civic Fridge Operator',
    role: 'NGO_MEMBER',
    account_status: 'ACTIVE',
    ngo_id: 'ngo-fridge-central',
    recipient_type: 'COMMUNITY_FRIDGE',
    organization_name: 'Jaipur Central Community Fridge',
    phone: '+91-98290-00204',
  },
  {
    id: 'user-admin-1',
    email: 'admin.demo@mealonwheel.test',
    display_name: 'MealOnWheel Operations Admin',
    role: 'ADMIN',
    account_status: 'ACTIVE',
    organization_name: 'MealOnWheel Ops Desk',
    phone: '+91-98290-00999',
  },
];

export function createInitialSnapshot(): MealOnWheelStateSnapshot {
  const profiles: Record<string, UserProfile> = {};
  for (const p of DEMO_PERSONAS) {
    profiles[p.id] = p;
  }

  const locations: PickupLocation[] = [
    {
      id: 'loc-convention',
      label: 'Demo Convention Centre — Banquet Gate 2',
      address_line: 'Plot 14, Tonk Road Service Lane, Sitapura Industrial Area',
      area_label: 'Sitapura / Tonk Road, Jaipur',
      city: 'Jaipur',
      state: 'Rajasthan',
      postal_code: '302022',
      lat: 26.7842,
      lng: 75.8261,
      site_access_notes: 'Enter via Banquet Gate 2 loading bay. Freight lift B directly to ground dispatch.',
    },
    {
      id: 'loc-techpark',
      label: 'Apex Tech Cafeteria — Tower B',
      address_line: 'Malviya Nagar Institutional Area, Tower B Pantry',
      area_label: 'Malviya Nagar, Jaipur',
      city: 'Jaipur',
      state: 'Rajasthan',
      postal_code: '302017',
      lat: 26.8549,
      lng: 75.8243,
      site_access_notes: 'Security gate pass issued for registered collector vehicle.',
    },
  ];

  const recipients: RecipientCandidate[] = [
    {
      id: 'ngo-sahyog',
      display_name: 'Sahyog Shelter',
      legal_name: 'Sahyog Jan Kalyan Trust',
      recipient_type: 'NGO_SHELTER',
      verification_status: 'VERIFIED',
      area_label: 'Pratap Nagar, Jaipur',
      city: 'Jaipur',
      lat: 26.8012,
      lng: 75.8391,
      approx_distance_km: 2.4,
      distance_method: 'HAVERSINE_STRAIGHT_LINE',
      food_categories_accepted: ['PREPARED_MEAL', 'PRE_PACKED', 'BAKERY_DRY'],
      dietary_restrictions_accepted: ['VEGETARIAN', 'VEGAN', 'JAIN'],
      allergen_exclusions: [],
      current_demand: 100,
      available_intake_capacity: 120,
      minimum_quantity: 40,
      unit_code: 'SERVINGS',
      partial_acceptance: true,
      collection_availability: '18:00 - 23:30 IST',
      collection_capability: {
        transport_mode: 'NGO_OWN',
        can_provide_insulated_containers: true,
      },
      storage_capability: {
        cold_storage: true,
        hot_holding: true,
        frozen_storage: false,
        reheating_available: true,
      },
      last_availability_updated_at: isoOffset(-15),
      is_availability_stale: false,
      eligible: true,
      exclusion_reasons: [],
      explanation_codes: ['VERIFIED_ACTIVE', 'THERMAL_HOT_AND_CHILLED', 'T_TOTAL_FEASIBLE'],
      time_feasibility: {
        t_dispatch_min: 10,
        t_pickup_min: 12,
        t_travel_min: 14,
        t_handover_min: 8,
        safety_buffer_min: 10,
        t_total_min: 54,
        remaining_safe_window_min: 180,
        time_feasible: true,
      },
      score: 94,
      documents: [
        {
          id: 'doc-sahyog-1',
          doc_type: 'TRUST_REGISTRATION',
          filename: 'sahyog_trust_deed_demo.pdf',
          uploaded_at: isoOffset(-4320),
          ai_extracted_org_name: 'Sahyog Jan Kalyan Trust',
          ai_extracted_reg_id: 'DEMO-RJ-2019-412',
          ai_mismatch_flags: [],
        },
      ],
      weekly_schedule: [
        { day: 'Mon-Fri', shift: 'Evening Banquet Recovery (19:00-23:00)', capacity: 120, enabled: true },
        { day: 'Sat-Sun', shift: 'All-Day Meal Dispatch (11:00-23:30)', capacity: 160, enabled: true },
      ],
    },
    {
      id: 'ngo-udaan',
      display_name: 'Udaan Foundation',
      legal_name: 'Udaan Community Relief Society',
      recipient_type: 'NGO_SHELTER',
      verification_status: 'VERIFIED',
      area_label: 'Durgapura, Jaipur',
      city: 'Jaipur',
      lat: 26.8492,
      lng: 75.7924,
      approx_distance_km: 3.8,
      distance_method: 'HAVERSINE_STRAIGHT_LINE',
      food_categories_accepted: ['PREPARED_MEAL', 'PRE_PACKED'],
      dietary_restrictions_accepted: ['VEGETARIAN', 'HALAL', 'VEGAN'],
      allergen_exclusions: ['PEANUTS'],
      current_demand: 100,
      available_intake_capacity: 100,
      minimum_quantity: 80,
      unit_code: 'SERVINGS',
      partial_acceptance: true,
      collection_availability: '19:00 - 23:00 IST',
      collection_capability: {
        transport_mode: 'NGO_OWN',
        can_provide_insulated_containers: true,
      },
      storage_capability: {
        cold_storage: true,
        hot_holding: true,
        frozen_storage: true,
        reheating_available: true,
      },
      last_availability_updated_at: isoOffset(-190),
      is_availability_stale: true,
      eligible: true,
      exclusion_reasons: [],
      explanation_codes: ['VERIFIED_ACTIVE', 'THERMAL_HOT_AND_CHILLED', 'T_TOTAL_FEASIBLE'],
      time_feasibility: {
        t_dispatch_min: 10,
        t_pickup_min: 12,
        t_travel_min: 18,
        t_handover_min: 8,
        safety_buffer_min: 10,
        t_total_min: 58,
        remaining_safe_window_min: 180,
        time_feasible: true,
      },
      score: 90,
      documents: [],
      weekly_schedule: [
        { day: 'Daily', shift: 'Night Shelter Dinner (19:00-23:00)', capacity: 100, enabled: true },
      ],
    },
    {
      id: 'ngo-seva',
      display_name: 'Seva Community Kitchen',
      legal_name: 'Seva Annakshetra Charitable Trust',
      recipient_type: 'NGO_SHELTER',
      verification_status: 'VERIFIED',
      area_label: 'Mansarovar Sector 4, Jaipur',
      city: 'Jaipur',
      lat: 26.8576,
      lng: 75.7641,
      approx_distance_km: 4.5,
      distance_method: 'HAVERSINE_STRAIGHT_LINE',
      food_categories_accepted: ['PREPARED_MEAL', 'PRE_PACKED'],
      dietary_restrictions_accepted: ['VEGETARIAN', 'JAIN'],
      allergen_exclusions: [],
      current_demand: 70,
      available_intake_capacity: 70,
      minimum_quantity: 50,
      unit_code: 'SERVINGS',
      partial_acceptance: true,
      collection_availability: '18:30 - 23:00 IST',
      collection_capability: {
        transport_mode: 'NGO_OWN',
        can_provide_insulated_containers: true,
      },
      storage_capability: {
        cold_storage: true,
        hot_holding: true,
        frozen_storage: false,
        reheating_available: true,
      },
      last_availability_updated_at: isoOffset(-20),
      is_availability_stale: false,
      eligible: true,
      exclusion_reasons: [],
      explanation_codes: ['VERIFIED_ACTIVE', 'THERMAL_HOT_AND_CHILLED', 'T_TOTAL_FEASIBLE'],
      time_feasibility: {
        t_dispatch_min: 12,
        t_pickup_min: 10,
        t_travel_min: 22,
        t_handover_min: 8,
        safety_buffer_min: 10,
        t_total_min: 62,
        remaining_safe_window_min: 180,
        time_feasible: true,
      },
      score: 85,
      documents: [],
      weekly_schedule: [
        { day: 'Daily', shift: 'Evening Community Meal (18:30-23:00)', capacity: 70, enabled: true },
      ],
    },
    {
      id: 'ngo-karuna',
      display_name: 'Karuna Relief Kitchen',
      legal_name: 'Karuna Food Recovery Foundation',
      recipient_type: 'NGO_SHELTER',
      verification_status: 'VERIFIED',
      area_label: 'Malviya Nagar, Jaipur',
      city: 'Jaipur',
      lat: 26.8511,
      lng: 75.8142,
      approx_distance_km: 5.1,
      distance_method: 'HAVERSINE_STRAIGHT_LINE',
      food_categories_accepted: ['PREPARED_MEAL', 'PRE_PACKED', 'BAKERY_DRY'],
      dietary_restrictions_accepted: ['VEGETARIAN', 'VEGAN', 'HALAL'],
      allergen_exclusions: [],
      current_demand: 100,
      available_intake_capacity: 100,
      minimum_quantity: 40,
      unit_code: 'SERVINGS',
      partial_acceptance: true,
      collection_availability: '17:00 - 23:45 IST',
      collection_capability: {
        transport_mode: 'NGO_OWN',
        can_provide_insulated_containers: true,
      },
      storage_capability: {
        cold_storage: true,
        hot_holding: true,
        frozen_storage: true,
        reheating_available: true,
      },
      last_availability_updated_at: isoOffset(-10),
      is_availability_stale: false,
      eligible: true,
      exclusion_reasons: [],
      explanation_codes: ['VERIFIED_ACTIVE', 'BACKUP_RAPID_DISPATCH', 'T_TOTAL_FEASIBLE'],
      time_feasibility: {
        t_dispatch_min: 8,
        t_pickup_min: 10,
        t_travel_min: 20,
        t_handover_min: 7,
        safety_buffer_min: 10,
        t_total_min: 55,
        remaining_safe_window_min: 180,
        time_feasible: true,
      },
      score: 88,
      documents: [],
      weekly_schedule: [
        { day: 'Daily', shift: 'Rapid Backup Dispatch (17:00-23:45)', capacity: 100, enabled: true },
      ],
    },
    {
      id: 'ngo-fridge-central',
      display_name: 'Jaipur Central Community Fridge',
      legal_name: 'Jaipur Civic Food Collective',
      recipient_type: 'COMMUNITY_FRIDGE',
      verification_status: 'VERIFIED',
      area_label: 'JLN Marg Civic Plaza, Jaipur',
      city: 'Jaipur',
      lat: 26.8664,
      lng: 75.8104,
      approx_distance_km: 1.9,
      distance_method: 'HAVERSINE_STRAIGHT_LINE',
      food_categories_accepted: ['PRE_PACKED', 'PREPARED_MEAL', 'PRODUCE'],
      dietary_restrictions_accepted: ['VEGETARIAN', 'VEGAN'],
      allergen_exclusions: [],
      current_demand: 50,
      available_intake_capacity: 60,
      minimum_quantity: 10,
      unit_code: 'SERVINGS',
      partial_acceptance: true,
      collection_availability: '06:00 - 23:00 IST',
      collection_capability: {
        transport_mode: 'DONOR_DELIVERY',
        can_provide_insulated_containers: true,
      },
      storage_capability: {
        cold_storage: true,
        hot_holding: false,
        frozen_storage: false,
        reheating_available: false,
      },
      last_availability_updated_at: isoOffset(-12),
      is_availability_stale: false,
      operator_name: 'Jaipur Civic Food Collective',
      accessibility_notes: 'Ground-level step-free bay, well-lit 24h CCTV plaza entrance.',
      temp_monitoring_capability: 'DIGITAL_PROBE',
      operating_hours: '06:00 - 23:00 IST',
      maintenance_responsibility: 'Rohan Sharma (Sanitation & Temp Probe Lead · 2x daily check)',
      eligible: true,
      exclusion_reasons: ['Excludes HOT_HOLDING items (chilled/ambient fridge storage only)'],
      explanation_codes: ['COMMUNITY_FRIDGE_CHILLED_ONLY', 'DIGITAL_PROBE_UNDER_7C', 'T_TOTAL_FEASIBLE'],
      time_feasibility: {
        t_dispatch_min: 8,
        t_pickup_min: 8,
        t_travel_min: 11,
        t_handover_min: 6,
        safety_buffer_min: 10,
        t_total_min: 43,
        remaining_safe_window_min: 150,
        time_feasible: true,
      },
      score: 92,
      documents: [],
      weekly_schedule: [
        { day: 'Daily', shift: 'Fridge Stock-In Hours (06:00-23:00)', capacity: 60, enabled: true },
      ],
    },
    {
      id: 'ngo-asha',
      display_name: 'Asha Night Shelter',
      legal_name: 'Asha Urban Shelter Home',
      recipient_type: 'NGO_SHELTER',
      verification_status: 'VERIFIED',
      area_label: 'Sanganer Gate, Jaipur',
      city: 'Jaipur',
      lat: 26.8211,
      lng: 75.7988,
      approx_distance_km: 3.1,
      distance_method: 'HAVERSINE_STRAIGHT_LINE',
      food_categories_accepted: ['BAKERY_DRY'],
      dietary_restrictions_accepted: ['VEGETARIAN'],
      allergen_exclusions: [],
      current_demand: 80,
      available_intake_capacity: 80,
      minimum_quantity: 70,
      unit_code: 'SERVINGS',
      partial_acceptance: false,
      collection_availability: '19:00 - 22:00 IST',
      collection_capability: {
        transport_mode: 'NONE',
        can_provide_insulated_containers: false,
      },
      storage_capability: {
        cold_storage: false,
        hot_holding: false,
        frozen_storage: false,
        reheating_available: false,
      },
      last_availability_updated_at: isoOffset(-25),
      is_availability_stale: false,
      eligible: false,
      exclusion_reasons: [
        'No hot_holding or cold_storage capability (AMBIENT only)',
        'Minimum accepted quantity is 70 servings (blocks 50-serving splits)',
      ],
      explanation_codes: ['FILTERED_THERMAL_INCOMPATIBLE', 'FILTERED_MIN_QTY_70'],
      time_feasibility: {
        t_dispatch_min: 15,
        t_pickup_min: 15,
        t_travel_min: 20,
        t_handover_min: 10,
        safety_buffer_min: 10,
        t_total_min: 70,
        remaining_safe_window_min: 180,
        time_feasible: true,
      },
      score: 0,
      documents: [],
      weekly_schedule: [],
    },
    {
      id: 'ngo-navjeevan',
      display_name: 'Navjeevan Trust',
      legal_name: 'Navjeevan Social Welfare Trust',
      recipient_type: 'NGO_SHELTER',
      verification_status: 'PENDING',
      area_label: 'Bapu Nagar, Jaipur',
      city: 'Jaipur',
      lat: 26.8791,
      lng: 75.8031,
      approx_distance_km: 4.9,
      distance_method: 'HAVERSINE_STRAIGHT_LINE',
      food_categories_accepted: ['PREPARED_MEAL', 'PRE_PACKED'],
      dietary_restrictions_accepted: ['VEGETARIAN'],
      allergen_exclusions: [],
      current_demand: 90,
      available_intake_capacity: 90,
      minimum_quantity: 30,
      unit_code: 'SERVINGS',
      partial_acceptance: true,
      collection_availability: '18:00 - 22:00 IST',
      collection_capability: {
        transport_mode: 'NGO_OWN',
        can_provide_insulated_containers: true,
      },
      storage_capability: {
        cold_storage: true,
        hot_holding: true,
        frozen_storage: false,
        reheating_available: true,
      },
      last_availability_updated_at: isoOffset(-30),
      is_availability_stale: false,
      eligible: false,
      exclusion_reasons: ['Verification status is PENDING — blocked until Admin approves'],
      explanation_codes: ['FILTERED_UNVERIFIED_PENDING'],
      time_feasibility: {
        t_dispatch_min: 10,
        t_pickup_min: 10,
        t_travel_min: 20,
        t_handover_min: 8,
        safety_buffer_min: 10,
        t_total_min: 58,
        remaining_safe_window_min: 180,
        time_feasible: true,
      },
      score: 0,
      extraction_status: 'COMPLETED',
      documents: [
        {
          id: 'doc-navjeevan-1',
          doc_type: 'TRUST_REGISTRATION',
          filename: 'navjeevan_reg_certificate_demo.pdf',
          uploaded_at: isoOffset(-180),
          ai_extracted_org_name: 'Navjeevan Welfare Society',
          ai_extracted_reg_id: 'RJ-2024-DEMO-881',
          ai_mismatch_flags: [
            'Legal name differs between application ("Navjeevan Social Welfare Trust") and extracted document ("Navjeevan Welfare Society").',
          ],
        },
        {
          id: 'doc-navjeevan-2',
          doc_type: 'FSSAI_FOOD_SAFETY',
          filename: 'navjeevan_kitchen_hygiene_checklist.pdf',
          uploaded_at: isoOffset(-175),
          ai_extracted_org_name: 'Navjeevan Welfare Society',
          ai_extracted_reg_id: 'FSSAI-DEMO-222190',
          ai_mismatch_flags: [],
        },
      ],
      weekly_schedule: [],
    },
    {
      id: 'ngo-jaipur-outer',
      display_name: 'Jaipur Outer Shelter',
      legal_name: 'Jaipur Outer Relief Trust',
      recipient_type: 'NGO_SHELTER',
      verification_status: 'VERIFIED',
      area_label: 'Chomu Outer Ring, Jaipur',
      city: 'Jaipur',
      lat: 27.0238,
      lng: 75.7217,
      approx_distance_km: 24.8,
      distance_method: 'HAVERSINE_STRAIGHT_LINE',
      food_categories_accepted: ['PREPARED_MEAL', 'PRE_PACKED'],
      dietary_restrictions_accepted: ['VEGETARIAN'],
      allergen_exclusions: [],
      current_demand: 100,
      available_intake_capacity: 100,
      minimum_quantity: 30,
      unit_code: 'SERVINGS',
      partial_acceptance: true,
      collection_availability: '18:00 - 22:00 IST',
      collection_capability: {
        transport_mode: 'NGO_OWN',
        can_provide_insulated_containers: true,
      },
      storage_capability: {
        cold_storage: true,
        hot_holding: true,
        frozen_storage: false,
        reheating_available: true,
      },
      last_availability_updated_at: isoOffset(-8),
      is_availability_stale: false,
      eligible: false,
      exclusion_reasons: [
        'Filtered: estimated 240 min exceeds 180 min remaining safe window.',
      ],
      explanation_codes: ['FILTERED_T_TOTAL_EXCEEDED'],
      time_feasibility: {
        t_dispatch_min: 20,
        t_pickup_min: 15,
        t_travel_min: 185,
        t_handover_min: 10,
        safety_buffer_min: 10,
        t_total_min: 240,
        remaining_safe_window_min: 180,
        time_feasible: false,
      },
      score: 0,
      documents: [],
      weekly_schedule: [],
    },
  ];

  const demoDonationItems: DonationItem[] = [
    {
      id: 'item-veg-rice',
      food_name: 'Vegetable rice',
      category: 'PREPARED_MEAL',
      dietary_tags: ['VEGETARIAN'],
      allergens: [],
      thermal_regime: 'HOT_HOLDING',
      quantity_offered: 150,
      quantity_remaining: 150,
      unit_code: 'SERVINGS',
      prepared_at: isoOffset(-60),
      last_suitable_consumption_time: isoOffset(180),
      served_to_customers: false,
      contamination_status: 'NO_KNOWN_CONTAMINATION',
      storage_method: 'Insulated cambro hot-holding container',
      temp_at_submission_c: 68.0,
      reading_source: 'MANUAL_PROBE',
      reheating_instructions: 'Hold above 60.0°C until served; single reheat to 70.0°C if cooled.',
      safety_status: 'ELIGIBLE_FOR_MATCHING',
      safety_reasons: ['Unserved unused portion', 'Hot-holding >= 60.0°C verified at submission'],
    },
    {
      id: 'item-dal',
      food_name: 'Dal',
      category: 'PREPARED_MEAL',
      dietary_tags: ['VEGETARIAN', 'VEGAN'],
      allergens: [],
      thermal_regime: 'HOT_HOLDING',
      quantity_offered: 100,
      quantity_remaining: 100,
      unit_code: 'SERVINGS',
      prepared_at: isoOffset(-60),
      last_suitable_consumption_time: isoOffset(180),
      served_to_customers: false,
      contamination_status: 'NO_KNOWN_CONTAMINATION',
      storage_method: 'Sealed stainless steel hot-holding vessel',
      temp_at_submission_c: 68.0,
      reading_source: 'MANUAL_PROBE',
      safety_status: 'ELIGIBLE_FOR_MATCHING',
      safety_reasons: ['Unserved unused portion', 'Hot-holding >= 60.0°C verified at submission'],
    },
    {
      id: 'item-chilled-dessert',
      food_name: 'Chilled Dessert / Packaged Trays',
      category: 'PRE_PACKED',
      dietary_tags: ['VEGETARIAN'],
      allergens: ['DAIRY'],
      thermal_regime: 'CHILLED',
      quantity_offered: 50,
      quantity_remaining: 50,
      unit_code: 'SERVINGS',
      prepared_at: isoOffset(-60),
      last_suitable_consumption_time: isoOffset(150),
      served_to_customers: false,
      contamination_status: 'NO_KNOWN_CONTAMINATION',
      storage_method: 'Walk-in commercial chiller (<= 5°C)',
      temp_at_submission_c: 4.2,
      reading_source: 'LOGGER',
      batch_number: 'DCC-2026-1217-B3',
      fssai_license: '12224027000999',
      mfg_date: '2026-12-17',
      expiry_or_best_before: '2026-12-17T23:30:00Z',
      packaging_intact: true,
      safety_status: 'ELIGIBLE_FOR_MATCHING',
      safety_reasons: ['Sealed pre-packed batch', 'Chilled <= 5.0°C verified'],
    },
  ];

  const donations: Donation[] = [
    {
      id: 'don-demo-0001',
      reference: 'RF-DEMO-0001',
      donor_user_id: 'user-donor-1',
      donor_display_name: 'Demo Convention Centre',
      donor_type: 'CORPORATE_CAFETERIA',
      pickup_location: locations[0],
      pickup_ready_at: isoOffset(10),
      pickup_deadline_at: isoOffset(110),
      collection_preference: 'NO_PREFERENCE',
      containers_provided_by: 'DONOR',
      status: 'MATCHABLE',
      version: 1,
      created_at: isoOffset(-12),
      updated_at: isoOffset(-10),
      items: demoDonationItems,
      allocations: [],
      is_synthetic: true,
    },
  ];

  const exceptions: OperationalException[] = [
    {
      id: 'exc-demo-001',
      reference: 'EXC-DEMO-001',
      severity: 'P0',
      exception_type: 'FOOD_REJECTED',
      summary:
        'Pre-seeded synthetic cold-chain alert: chilled tray reading reached 9.4°C during transit delay on prior demo batch RF-DEMO-0000.',
      donation_reference: 'RF-DEMO-0000',
      recipient_name: 'Jaipur Central Community Fridge',
      owner: 'Ops Queue Unassigned',
      status: 'OPEN',
      deadline_at: isoOffset(40),
      created_at: isoOffset(-22),
    },
    {
      id: 'exc-demo-002',
      reference: 'EXC-DEMO-002',
      severity: 'P1',
      exception_type: 'PICKUP_FAILED',
      summary: 'Synthetic collector delay reported on external volunteer dispatch (>25 min past pickup window).',
      donation_reference: 'RF-DEMO-0000',
      recipient_name: 'Seva Community Kitchen',
      owner: 'Ops Lead (Shift B)',
      status: 'OPEN',
      deadline_at: isoOffset(75),
      created_at: isoOffset(-45),
    },
  ];

  const auditLogs: AuditLogEntry[] = [
    {
      id: 'aud-1',
      timestamp: isoOffset(-12),
      actor_id: 'user-donor-1',
      actor_role: 'DONOR',
      actor_name: 'Demo Convention Centre',
      action: 'DONATION_SUBMITTED',
      entity_type: 'DONATION',
      entity_id: 'RF-DEMO-0001',
      summary: 'Submitted 250 HOT_HOLDING servings + 50 CHILLED servings with FSSAI intake declaration.',
    },
    {
      id: 'aud-2',
      timestamp: isoOffset(-22),
      actor_id: 'system',
      actor_role: 'SYSTEM',
      actor_name: 'Cold-Chain Rule Guard',
      action: 'EXCEPTION_CREATED',
      entity_type: 'EXCEPTION',
      entity_id: 'EXC-DEMO-001',
      reason: 'CHILLED_EXCURSION_9.4C',
      summary: 'Quarantined synthetic demo batch after 9.4°C reading exceeded < 7.0°C FSSAI fridge limit.',
    },
  ];

  const notifications: AppNotification[] = [
    {
      id: 'notif-1',
      target_role: 'DONOR',
      title: 'Donation RF-DEMO-0001 ready to match',
      body: '3 items passed safety eligibility checks. Select verified recipients and split quantities.',
      created_at: isoOffset(-12),
      read: false,
      link: '/donor/match/don-demo-0001',
      is_simulated: true,
    },
    {
      id: 'notif-2',
      target_role: 'ADMIN',
      title: 'P0 Exception EXC-DEMO-001 open',
      body: 'Pre-seeded cold-chain excursion requires operator review and verified disposal confirmation.',
      created_at: isoOffset(-22),
      read: false,
      link: '/admin/exceptions',
      is_simulated: true,
    },
  ];

  return {
    activePersonaId: 'user-donor-1',
    profiles,
    locations,
    donations,
    recipients,
    exceptions,
    auditLogs,
    notifications,
  };
}

class DemoStore {
  private load(): MealOnWheelStateSnapshot {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (!raw) {
        const initial = createInitialSnapshot();
        this.save(initial);
        return initial;
      }
      return JSON.parse(raw) as MealOnWheelStateSnapshot;
    } catch {
      const initial = createInitialSnapshot();
      this.save(initial);
      return initial;
    }
  }

  private save(snapshot: MealOnWheelStateSnapshot): void {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(snapshot));
  }

  requestEmailOtp(email: string): EmailOtpRequestResponse {
    void email;
    return { status: 'sent', expires_in_seconds: 600, resend_after_seconds: 60 };
  }

  verifyEmailOtp(payload: EmailOtpVerifyPayload): EmailOtpVerifyResult {
    const profile = this.getActivePersona();
    return {
      access_token: 'demo-access-token',
      refresh_token: 'demo-refresh-token',
      token_type: 'bearer',
      expires_in: 3600,
      user_id: profile.id,
      email: payload.email,
      profile_exists: true,
    };
  }

  bootstrapProfile(): UserProfile {
    return this.getActivePersona();
  }

  getActivePersona(): UserProfile {
    const state = this.load();
    return state.profiles[state.activePersonaId] ?? DEMO_PERSONAS[0];
  }

  switchPersona(personaId: string): UserProfile {
    const state = this.load();
    if (state.profiles[personaId]) {
      state.activePersonaId = personaId;
      this.save(state);
    }
    return state.profiles[state.activePersonaId];
  }

  reset(): void {
    const initial = createInitialSnapshot();
    this.save(initial);
  }

  getLocations(): PickupLocation[] {
    return this.load().locations;
  }

  createLocation(loc: Omit<PickupLocation, 'id'>): PickupLocation {
    const state = this.load();
    const created: PickupLocation = { ...loc, id: `loc-${Date.now()}` };
    state.locations.push(created);
    this.save(state);
    return created;
  }

  extractAiIntake(note: string): AiIntakeDraft {
    if (this.isAiSimulatedUnavailable()) {
      throw new Error('AI assistance is temporarily unavailable. Continue with the manual form.');
    }
    const lower = note.toLowerCase();
    const items: AiIntakeDraft['items'] = [];

    const riceMatch = note.match(/(\d+)\s*(?:servings|plates|portions)?\s*(?:of\s*)?(vegetable\s*rice|rice|pulao|biryani)/i);
    const dalMatch = note.match(/(\d+)\s*(?:servings|plates|portions)?\s*(?:of\s*)?(dal|lentils|sambar)/i);
    const dessertMatch = note.match(/(\d+)\s*(?:servings|trays|packs)?\s*(?:of\s*)?(chilled\s*dessert|dessert|sweet|pastry)/i);

    const hasHot = /hot|68|65|warm|cambro/i.test(lower);
    const hasChilled = /chilled|cold|fridge|4\.2|4°c/i.test(lower);
    const tempHotMatch = note.match(/(6\d(?:\.\d)?|7\d(?:\.\d)?)\s*°?c/i);
    const tempColdMatch = note.match(/([0-5](?:\.\d)?)\s*°?c/i);

    if (riceMatch) {
      items.push({
        food_name: riceMatch[2].trim().replace(/\b\w/g, (c) => c.toUpperCase()),
        category: 'PREPARED_MEAL',
        dietary_tags: ['VEGETARIAN'],
        allergens: [],
        quantity_offered: Number(riceMatch[1]),
        unit_code: 'SERVINGS',
        thermal_regime: hasHot ? 'HOT_HOLDING' : null,
        temp_at_submission_c: tempHotMatch ? Number(tempHotMatch[1]) : null,
        contamination_status: 'UNKNOWN',
        served_to_customers: null,
        evidence_span: riceMatch[0],
      });
    }

    if (dalMatch) {
      items.push({
        food_name: dalMatch[2].trim().replace(/\b\w/g, (c) => c.toUpperCase()),
        category: 'PREPARED_MEAL',
        dietary_tags: ['VEGETARIAN'],
        allergens: [],
        quantity_offered: Number(dalMatch[1]),
        unit_code: 'SERVINGS',
        thermal_regime: hasHot ? 'HOT_HOLDING' : null,
        temp_at_submission_c: tempHotMatch ? Number(tempHotMatch[1]) : null,
        contamination_status: 'UNKNOWN',
        served_to_customers: null,
        evidence_span: dalMatch[0],
      });
    }

    if (dessertMatch) {
      const isPrePacked = /pre-?packed|batch|lot/i.test(lower);
      items.push({
        food_name: dessertMatch[2].trim().replace(/\b\w/g, (c) => c.toUpperCase()),
        category: isPrePacked ? 'PRE_PACKED' : 'PREPARED_MEAL',
        dietary_tags: ['VEGETARIAN'],
        allergens: ['DAIRY'],
        quantity_offered: Number(dessertMatch[1]),
        unit_code: 'SERVINGS',
        thermal_regime: hasChilled ? 'CHILLED' : null,
        temp_at_submission_c: tempColdMatch ? Number(tempColdMatch[1]) : null,
        contamination_status: 'UNKNOWN',
        served_to_customers: null,
        evidence_span: dessertMatch[0],
      });
    }

    if (items.length === 0) {
      const genericNum = note.match(/(\d+)/);
      items.push({
        food_name: note.slice(0, 40).trim() || 'Prepared Surplus Meal',
        category: 'PREPARED_MEAL',
        dietary_tags: ['VEGETARIAN'],
        allergens: [],
        quantity_offered: genericNum ? Number(genericNum[1]) : null,
        unit_code: 'SERVINGS',
        thermal_regime: hasHot ? 'HOT_HOLDING' : hasChilled ? 'CHILLED' : null,
        temp_at_submission_c: null,
        contamination_status: 'UNKNOWN',
        served_to_customers: null,
        evidence_span: note.slice(0, 80),
      });
    }

    // Strict guardrail: never invent prepared_at, last_suitable_consumption_time, or false-clear safety flags
    return {
      items,
      prepared_at: null,
      last_suitable_consumption_time: null,
      pickup_ready_at: null,
      missing_fields: [
        'prepared_at',
        'last_suitable_consumption_time',
        'served_to_customers (must confirm unchecked safety box)',
        'contamination_status (must verify manually)',
      ],
      review_required: true,
      source_note: note,
    };
  }

  getDonations(): Donation[] {
    return this.load().donations;
  }

  getDonation(id: string): Donation {
    const d = this.load().donations.find((item) => item.id === id);
    if (!d) throw new Error('Donation not found.');
    return d;
  }

  createDonation(payload: CreateDonationPayload): Donation {
    const state = this.load();
    const actor = state.profiles[state.activePersonaId] ?? DEMO_PERSONAS[0];
    const loc = state.locations.find((l) => l.id === payload.pickup_location_id) ?? state.locations[0];

    const builtItems: DonationItem[] = payload.items.map((item, idx) => {
      const reasons: string[] = [];
      let safety: DonationItem['safety_status'] = 'ELIGIBLE_FOR_MATCHING';

      if (item.served_to_customers) {
        safety = 'INELIGIBLE';
        reasons.push('Food marked as served to customers — blocked by FSSAI surplus rules.');
      } else if (item.contamination_status === 'SUSPECTED') {
        safety = 'INELIGIBLE';
        reasons.push('Suspected contamination — ineligible for recovery.');
      } else if (item.contamination_status === 'UNKNOWN') {
        safety = 'NEEDS_HUMAN_REVIEW';
        reasons.push('Contamination status UNKNOWN — routed to Admin human safety review.');
      }

      if (
        safety === 'ELIGIBLE_FOR_MATCHING' &&
        item.temp_at_submission_c !== null &&
        isThermalExcursion(item.thermal_regime, item.temp_at_submission_c)
      ) {
        safety = 'NEEDS_HUMAN_REVIEW';
        reasons.push(
          `Submitted temperature (${item.temp_at_submission_c}°C) lies outside ${item.thermal_regime} target.`
        );
      }

      if (reasons.length === 0) {
        reasons.push('Passed unserved, uncontaminated, and thermal-window intake rules.');
      }

      return {
        ...item,
        id: `item-${Date.now()}-${idx}`,
        quantity_remaining: item.quantity_offered,
        safety_status: safety,
        safety_reasons: reasons,
      };
    });

    let donationStatus: Donation['status'] = 'MATCHABLE';
    if (builtItems.every((i) => i.safety_status === 'INELIGIBLE')) {
      donationStatus = 'REJECTED_SAFETY';
    } else if (builtItems.some((i) => i.safety_status === 'NEEDS_HUMAN_REVIEW')) {
      donationStatus = 'ELIGIBILITY_REVIEW';
    }

    const refNum = 1000 + state.donations.length + 1;
    const donation: Donation = {
      id: `don-${Date.now()}`,
      reference: `RF-2026-${refNum}`,
      donor_user_id: actor.id,
      donor_display_name: actor.organization_name || actor.display_name,
      donor_type: actor.donor_type || 'BUSINESS',
      pickup_location: loc,
      pickup_ready_at: payload.pickup_ready_at,
      pickup_deadline_at: payload.pickup_deadline_at,
      collection_preference: payload.collection_preference,
      containers_provided_by: payload.containers_provided_by,
      status: donationStatus,
      version: 1,
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
      items: builtItems,
      allocations: [],
      is_synthetic: true,
    };

    state.donations.unshift(donation);
    state.auditLogs.unshift({
      id: `aud-${Date.now()}`,
      timestamp: new Date().toISOString(),
      actor_id: actor.id,
      actor_role: actor.role,
      actor_name: actor.display_name,
      action: 'DONATION_SUBMITTED',
      entity_type: 'DONATION',
      entity_id: donation.reference,
      summary: `Created ${donation.reference} with ${builtItems.length} item(s). Status: ${donationStatus}.`,
    });
    this.save(state);
    return donation;
  }

  cancelDonation(id: string, reason: string): Donation {
    const state = this.load();
    const donation = state.donations.find((d) => d.id === id);
    if (!donation) throw new Error('Donation not found.');

    const hasPhysicalCustody = donation.allocations.some((a) =>
      ['COLLECTED', 'PARTIALLY_COLLECTED', 'IN_TRANSIT', 'RECEIVED', 'DISTRIBUTION_REPORTED'].includes(a.status)
    );
    if (hasPhysicalCustody) {
      throw new Error('Cannot cancel a donation once physical collection has started.');
    }

    for (const alloc of donation.allocations) {
      if (alloc.status === 'OFFERED' || alloc.status === 'ACCEPTED' || alloc.status === 'AMENDMENT_REQUESTED') {
        this.releaseAllocationCapacity(state, donation, alloc, 'CANCELLED');
      }
    }
    donation.status = 'CANCELLED';
    donation.updated_at = new Date().toISOString();
    donation.version += 1;

    const actor = state.profiles[state.activePersonaId] ?? DEMO_PERSONAS[0];
    state.auditLogs.unshift({
      id: `aud-${Date.now()}`,
      timestamp: new Date().toISOString(),
      actor_id: actor.id,
      actor_role: actor.role,
      actor_name: actor.display_name,
      action: 'DONATION_CANCELLED',
      entity_type: 'DONATION',
      entity_id: donation.reference,
      reason,
      summary: `Cancelled donation ${donation.reference}.`,
    });

    this.save(state);
    return donation;
  }

  getMatchingCandidates(donationId: string): RecipientCandidate[] {
    const state = this.load();
    const donation = state.donations.find((d) => d.id === donationId);
    if (!donation) throw new Error('Donation not found.');

    const activeItems = donation.items.filter((i) => i.quantity_remaining > 0);

    return state.recipients.map((r) => {
      const exclusions: string[] = [];
      const updatedAtMs = new Date(r.last_availability_updated_at).getTime();
      const ageMinutes = Number.isNaN(updatedAtMs) ? 0 : (Date.now() - updatedAtMs) / 60000;
      const stale = r.is_availability_stale || ageMinutes > 120;

      if (r.verification_status !== 'VERIFIED') {
        exclusions.push(`Verification status is ${r.verification_status} — blocked until Admin approves.`);
      }
      if (stale) {
        exclusions.push('Availability needs confirmation before recommendation.');
      }
      if (!r.time_feasibility.time_feasible) {
        exclusions.push(
          `Filtered: estimated ${r.time_feasibility.t_total_min} min exceeds ${r.time_feasibility.remaining_safe_window_min} min remaining safe window.`
        );
      }

      const anyCompatible = activeItems.some(
        (item) => isThermalCompatible(item.thermal_regime, r) && isUnitCompatible(item, r.unit_code)
      );

      if (activeItems.length > 0 && !anyCompatible) {
        exclusions.push('Lacks compatible thermal storage or matching unit for remaining items.');
      }

      if (
        r.recipient_type === 'COMMUNITY_FRIDGE' &&
        activeItems.some((i) => i.thermal_regime === 'HOT_HOLDING')
      ) {
        exclusions.push('Excludes HOT_HOLDING items (Community Fridge accepts CHILLED/AMBIENT only).');
      }
      if (r.id === 'ngo-asha') {
        exclusions.push('Minimum accepted quantity is 70 servings and lacks hot_holding/cold_storage.');
      }

      const hardBlocked =
        r.verification_status !== 'VERIFIED' ||
        stale ||
        !r.time_feasibility.time_feasible ||
        !anyCompatible;

      return {
        ...r,
        is_availability_stale: stale,
        eligible: !hardBlocked,
        exclusion_reasons: exclusions,
      };
    });
  }

  explainMatches(donationId: string): MatchExplainResult {
    const candidates = this.getMatchingCandidates(donationId);
    const aiUnavailable = this.isAiSimulatedUnavailable();
    return {
      summary: aiUnavailable
        ? 'AI summary is temporarily unavailable. Deterministic matching rules still apply: verification status, thermal compatibility, unit alignment, and T_total against the safe window.'
        : 'Deterministic filters evaluated verification status, thermal storage compatibility (HOT_HOLDING vs CHILLED), canonical unit alignment, and T_total = T_dispatch + T_pickup + T_travel + T_handover against each item’s safe consumption window.',
      candidate_notes: candidates.map((c) => ({
        ngo_id: c.id,
        ngo_name: c.display_name,
        status: c.eligible ? 'RECOMMENDED' : 'EXCLUDED',
        reason: c.eligible
          ? `Verified ${c.recipient_type}. Capacity ${c.available_intake_capacity} ${c.unit_code.toLowerCase()}, min ${c.minimum_quantity}, T_total ${c.time_feasibility.t_total_min} min <= ${c.time_feasibility.remaining_safe_window_min} min safe window.`
          : c.exclusion_reasons.join(' '),
      })),
      is_fallback: aiUnavailable,
    };
  }

  createAllocations(donationId: string, payload: CreateAllocationsPayload): Donation {
    const state = this.load();
    const donation = state.donations.find((d) => d.id === donationId);
    if (!donation) throw new Error('Donation not found.');
    if (donation.status === 'ELIGIBILITY_REVIEW' || donation.status === 'REJECTED_SAFETY') {
      throw new Error('Donation is not in MATCHABLE state.');
    }

    const actor = state.profiles[state.activePersonaId] ?? DEMO_PERSONAS[0];

    // Validate atomically before mutating
    const itemRequestedTotals: Record<string, number> = {};
    for (const allocReq of payload.allocations) {
      const recipient = state.recipients.find((r) => r.id === allocReq.ngo_id);
      if (!recipient || recipient.verification_status !== 'VERIFIED') {
        throw new Error(`Recipient ${allocReq.ngo_id} is not VERIFIED.`);
      }
      if (recipient.is_availability_stale) {
        throw new Error(`${recipient.display_name} capacity needs confirmation before offers can be sent.`);
      }
      if (!recipient.time_feasibility.time_feasible) {
        throw new Error(
          `${recipient.display_name} exceeds the remaining safe window (T_total ${recipient.time_feasibility.t_total_min} min > ${recipient.time_feasibility.remaining_safe_window_min} min).`
        );
      }
      for (const it of allocReq.items) {
        const dItem = donation.items.find((d) => d.id === it.donation_item_id);
        if (
          dItem &&
          recipient.recipient_type === 'COMMUNITY_FRIDGE' &&
          dItem.thermal_regime === 'HOT_HOLDING'
        ) {
          throw new Error('Community fridges cannot accept HOT_HOLDING items.');
        }
      }
      const totalForNgo = allocReq.items.reduce((s, it) => s + it.quantity_offered, 0);
      if (totalForNgo < recipient.minimum_quantity) {
        throw new Error(`${recipient.display_name} minimum is ${recipient.minimum_quantity}.`);
      }
      if (totalForNgo > recipient.available_intake_capacity) {
        throw new Error(`${recipient.display_name} capacity exceeded.`);
      }
      for (const it of allocReq.items) {
        itemRequestedTotals[it.donation_item_id] =
          (itemRequestedTotals[it.donation_item_id] ?? 0) + it.quantity_offered;
      }
    }

    for (const item of donation.items) {
      const reqQty = itemRequestedTotals[item.id] ?? 0;
      if (reqQty > item.quantity_remaining) {
        throw new Error(`Requested ${reqQty} exceeds remaining ${item.quantity_remaining} for ${item.food_name}.`);
      }
    }

    // Apply mutations
    for (const allocReq of payload.allocations) {
      const recipient = state.recipients.find((r) => r.id === allocReq.ngo_id)!;
      const totalForNgo = allocReq.items.reduce((s, it) => s + it.quantity_offered, 0);
      recipient.available_intake_capacity -= totalForNgo;

      const allocItems = allocReq.items.map((it) => {
        const dItem = donation.items.find((d) => d.id === it.donation_item_id)!;
        dItem.quantity_remaining -= it.quantity_offered;
        return {
          id: `ai-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
          donation_item_id: dItem.id,
          food_name: dItem.food_name,
          thermal_regime: dItem.thermal_regime,
          unit_code: dItem.unit_code,
          quantity_offered: it.quantity_offered,
        };
      });

      const firstDItem = donation.items.find((d) => d.id === allocItems[0].donation_item_id)!;
      const prepCheckpoint: CustodyCheckpoint = {
        id: `cp-${Date.now()}-prep`,
        stage: 'DONOR_PREP',
        recorded_at: firstDItem.prepared_at,
        actor_role: 'DONOR',
        actor_name: donation.donor_display_name,
        temperature_c: firstDItem.temp_at_submission_c,
        reading_source: firstDItem.reading_source,
        packaging_condition: 'INTACT',
        notes: `${firstDItem.storage_method}`,
        excursion_alert: isThermalExcursion(firstDItem.thermal_regime, firstDItem.temp_at_submission_c),
        is_synthetic: true,
      };

      const pin = String(Math.floor(100000 + Math.random() * 900000));
      const newAlloc: Allocation = {
        id: `alloc-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
        donation_id: donation.id,
        donation_reference: donation.reference,
        ngo_id: recipient.id,
        ngo_name: recipient.display_name,
        recipient_type: recipient.recipient_type,
        donor_display_name: donation.donor_display_name,
        status: 'OFFERED',
        coarse_area: donation.pickup_location.area_label,
        approx_distance_km: recipient.approx_distance_km,
        handover_pin: pin,
        collector_token: `col-${Math.random().toString(36).slice(2, 10)}`,
        transport_mode: recipient.collection_capability.transport_mode,
        response_deadline_at: isoOffset(45),
        pickup_window_end: donation.pickup_deadline_at,
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
        items: allocItems,
        time_feasibility: recipient.time_feasibility,
        custody_checkpoints: [prepCheckpoint],
      };

      donation.allocations.push(newAlloc);
      state.notifications.unshift({
        id: `notif-${Date.now()}-${Math.random().toString(36).slice(2, 5)}`,
        target_role: 'NGO_MEMBER',
        target_ngo_id: recipient.id,
        title: `New offer from ${donation.donor_display_name}`,
        body: `${totalForNgo} ${allocItems[0].unit_code.toLowerCase()} offered for ${recipient.display_name}.`,
        created_at: new Date().toISOString(),
        read: false,
        link: '/recipient/offers',
        is_simulated: true,
      });
    }

    this.recomputeDonationAggregateStatus(donation);
    state.auditLogs.unshift({
      id: `aud-${Date.now()}`,
      timestamp: new Date().toISOString(),
      actor_id: actor.id,
      actor_role: actor.role,
      actor_name: actor.display_name,
      action: 'ALLOCATIONS_OFFERED',
      entity_type: 'DONATION',
      entity_id: donation.reference,
      summary: `Dispatched ${payload.allocations.length} allocation offer(s) for ${donation.reference}.`,
    });

    this.save(state);
    return donation;
  }

  getMyAllocations(ngoId?: string): Allocation[] {
    const state = this.load();
    const actor = state.profiles[state.activePersonaId];
    const targetNgoId = ngoId || actor?.ngo_id;
    const all = state.donations.flatMap((d) => d.allocations);
    const filtered = targetNgoId && actor?.role === 'NGO_MEMBER' ? all.filter((a) => a.ngo_id === targetNgoId) : all;
    return filtered.map((a) => this.applyStageGatedDto(a, actor?.role ?? 'NGO_MEMBER'));
  }

  getAllocationByCollectorToken(token: string): Allocation {
    const state = this.load();
    const found = state.donations.flatMap((d) => d.allocations).find((a) => a.collector_token === token);
    if (!found) throw new Error('Invalid or expired collector handover link.');
    const parent = state.donations.find((d) => d.id === found.donation_id)!;
    return {
      ...found,
      exact_address: parent.pickup_location.address_line,
      site_access_notes: parent.pickup_location.site_access_notes,
      donor_contact_name: parent.donor_display_name,
      donor_contact_phone: '+91-98290-00101',
    };
  }

  acceptAllocation(allocationId: string): Allocation {
    const state = this.load();
    const { donation, allocation } = this.findAllocation(state, allocationId);
    if (allocation.status !== 'OFFERED') {
      throw new Error(`Allocation is in ${allocation.status} state.`);
    }

    allocation.status = 'ACCEPTED';
    allocation.exact_address = donation.pickup_location.address_line;
    allocation.site_access_notes = donation.pickup_location.site_access_notes;
    allocation.donor_contact_name = donation.donor_display_name;
    allocation.donor_contact_phone = '+91-98290-00101';
    for (const item of allocation.items) {
      item.quantity_accepted = item.quantity_offered;
    }
    allocation.updated_at = new Date().toISOString();

    this.recomputeDonationAggregateStatus(donation);
    const actor = state.profiles[state.activePersonaId] ?? DEMO_PERSONAS[1];
    state.auditLogs.unshift({
      id: `aud-${Date.now()}`,
      timestamp: new Date().toISOString(),
      actor_id: actor.id,
      actor_role: actor.role,
      actor_name: actor.display_name,
      action: 'ALLOCATION_ACCEPTED',
      entity_type: 'ALLOCATION',
      entity_id: allocation.id,
      summary: `${allocation.ngo_name} accepted allocation for ${donation.reference}. Exact contact unlocked.`,
    });
    state.notifications.unshift({
      id: `notif-${Date.now()}`,
      target_role: 'DONOR',
      title: `${allocation.ngo_name} accepted offer`,
      body: `Handover PIN ${allocation.handover_pin} is active for ${donation.reference}.`,
      created_at: new Date().toISOString(),
      read: false,
      link: `/donor/donations/${donation.id}`,
      is_simulated: true,
    });

    this.save(state);
    return allocation;
  }

  proposeAmendment(
    allocationId: string,
    items: Array<{ allocation_item_id: string; quantity: number }>
  ): Allocation {
    const state = this.load();
    const { donation, allocation } = this.findAllocation(state, allocationId);
    if (allocation.status !== 'OFFERED') throw new Error('Only OFFERED allocations can be amended.');

    const recipient = state.recipients.find((r) => r.id === allocation.ngo_id)!;
    const totalProposed = items.reduce((s, i) => s + i.quantity, 0);
    if (totalProposed < recipient.minimum_quantity) {
      throw new Error(`Proposed partial quantity (${totalProposed}) is below NGO minimum (${recipient.minimum_quantity}).`);
    }

    for (const upd of items) {
      const target = allocation.items.find((i) => i.id === upd.allocation_item_id);
      if (target) {
        if (upd.quantity > target.quantity_offered) {
          throw new Error('Partial amendment cannot exceed offered quantity.');
        }
        target.quantity_proposed_amendment = upd.quantity;
      }
    }

    allocation.status = 'AMENDMENT_REQUESTED';
    allocation.updated_at = new Date().toISOString();

    state.auditLogs.unshift({
      id: `aud-${Date.now()}`,
      timestamp: new Date().toISOString(),
      actor_id: recipient.id,
      actor_role: 'NGO_MEMBER',
      actor_name: recipient.display_name,
      action: 'AMENDMENT_REQUESTED',
      entity_type: 'ALLOCATION',
      entity_id: allocation.id,
      summary: `${recipient.display_name} proposed partial quantity (${totalProposed}) for ${donation.reference}.`,
    });

    this.save(state);
    return allocation;
  }

  confirmAmendment(allocationId: string, approve: boolean): Allocation {
    const state = this.load();
    const { donation, allocation } = this.findAllocation(state, allocationId);
    if (allocation.status !== 'AMENDMENT_REQUESTED') {
      throw new Error('Allocation is not awaiting amendment confirmation.');
    }

    const recipient = state.recipients.find((r) => r.id === allocation.ngo_id)!;

    if (!approve) {
      this.releaseAllocationCapacity(state, donation, allocation, 'CANCELLED');
      this.recomputeDonationAggregateStatus(donation);
      this.save(state);
      return allocation;
    }

    for (const item of allocation.items) {
      const amended = item.quantity_proposed_amendment ?? item.quantity_offered;
      const delta = item.quantity_offered - amended;
      if (delta > 0) {
        const dItem = donation.items.find((d) => d.id === item.donation_item_id);
        if (dItem) dItem.quantity_remaining += delta;
        recipient.available_intake_capacity += delta;
      }
      item.quantity_offered = amended;
      item.quantity_accepted = amended;
    }

    allocation.status = 'ACCEPTED';
    allocation.exact_address = donation.pickup_location.address_line;
    allocation.site_access_notes = donation.pickup_location.site_access_notes;
    allocation.donor_contact_name = donation.donor_display_name;
    allocation.donor_contact_phone = '+91-98290-00101';
    allocation.updated_at = new Date().toISOString();

    this.recomputeDonationAggregateStatus(donation);
    this.save(state);
    return allocation;
  }

  rejectAllocation(allocationId: string, reason: string): Allocation {
    const state = this.load();
    const { donation, allocation } = this.findAllocation(state, allocationId);
    if (allocation.status !== 'OFFERED') {
      throw new Error('Only open offers can be declined.');
    }

    allocation.rejection_reason = reason;
    this.releaseAllocationCapacity(state, donation, allocation, 'REJECTED');
    this.recomputeDonationAggregateStatus(donation);

    const actor = state.profiles[state.activePersonaId] ?? DEMO_PERSONAS[2];
    state.auditLogs.unshift({
      id: `aud-${Date.now()}`,
      timestamp: new Date().toISOString(),
      actor_id: actor.id,
      actor_role: actor.role,
      actor_name: actor.display_name,
      action: 'ALLOCATION_REJECTED',
      entity_type: 'ALLOCATION',
      entity_id: allocation.id,
      reason,
      summary: `${allocation.ngo_name} declined offer for ${donation.reference}; reserved capacity released.`,
    });
    state.notifications.unshift({
      id: `notif-${Date.now()}`,
      target_role: 'DONOR',
      title: `${allocation.ngo_name} declined offer`,
      body: `Quantity returned to available pool for ${donation.reference}. You can reallocate to another verified NGO.`,
      created_at: new Date().toISOString(),
      read: false,
      link: `/donor/match/${donation.id}`,
      is_simulated: true,
    });

    this.save(state);
    return allocation;
  }

  verifyHandover(allocationId: string, payload: HandoverVerifyPayload): Allocation {
    const state = this.load();
    const { donation, allocation } = this.findAllocation(state, allocationId);
    if (!['ACCEPTED', 'PICKUP_SCHEDULED', 'PICKUP_IN_PROGRESS'].includes(allocation.status)) {
      throw new Error('Allocation must be ACCEPTED before verifying handover.');
    }
    if (payload.pin !== allocation.handover_pin) {
      throw new Error('Invalid 6-digit handover PIN. Check the donor screen and retry.');
    }

    let isPartial = false;
    for (const c of payload.collected_quantities) {
      const target = allocation.items.find((i) => i.id === c.allocation_item_id);
      if (target) {
        target.quantity_collected = c.quantity_collected;
        if (c.quantity_collected < (target.quantity_accepted ?? target.quantity_offered)) {
          isPartial = true;
        }
      }
    }

    const firstRegime = allocation.items[0]?.thermal_regime ?? 'HOT_HOLDING';
    const excursion = isThermalExcursion(firstRegime, payload.temperature_c);

    allocation.custody_checkpoints.push({
      id: `cp-${Date.now()}-pickup`,
      stage: 'PICKUP',
      recorded_at: new Date().toISOString(),
      actor_role: 'COLLECTOR',
      actor_name: `${allocation.ngo_name} Collector`,
      temperature_c: payload.temperature_c,
      reading_source: payload.reading_source,
      packaging_condition: payload.packaging_condition,
      notes: payload.notes || '6-digit handover PIN verified at donor bay.',
      excursion_alert: excursion,
      is_synthetic: true,
    });

    allocation.status = excursion ? 'FOOD_REJECTED' : isPartial ? 'PARTIALLY_COLLECTED' : 'COLLECTED';
    if (!excursion) {
      // Automatically transition into active IN_TRANSIT tracking if collected safely
      allocation.status = 'IN_TRANSIT';
    } else {
      state.exceptions.unshift({
        id: `exc-${Date.now()}`,
        reference: `EXC-${Math.floor(100 + Math.random() * 900)}`,
        severity: 'P0',
        exception_type: 'FOOD_REJECTED',
        summary: `Pickup temperature excursion (${payload.temperature_c}°C) recorded for ${allocation.ngo_name}.`,
        donation_reference: donation.reference,
        allocation_id: allocation.id,
        recipient_name: allocation.ngo_name,
        owner: 'Admin Safety Desk',
        status: 'OPEN',
        created_at: new Date().toISOString(),
      });
    }

    allocation.updated_at = new Date().toISOString();
    this.recomputeDonationAggregateStatus(donation);
    this.save(state);
    return allocation;
  }

  addCustodyCheckpoint(allocationId: string, payload: CustodyCheckpointPayload): Allocation {
    const state = this.load();
    const { donation, allocation } = this.findAllocation(state, allocationId);
    const firstRegime = allocation.items[0]?.thermal_regime ?? 'HOT_HOLDING';
    const excursion =
      Boolean(payload.spoilage_detected) || isThermalExcursion(firstRegime, payload.temperature_c);

    allocation.custody_checkpoints.push({
      id: `cp-${Date.now()}-${payload.stage}`,
      stage: payload.stage,
      recorded_at: new Date().toISOString(),
      actor_role: 'NGO_MEMBER',
      actor_name: allocation.ngo_name,
      temperature_c: payload.temperature_c,
      reading_source: payload.reading_source,
      packaging_condition: payload.packaging_condition,
      transport_mode: payload.transport_mode,
      notes: payload.notes,
      excursion_alert: excursion,
      is_synthetic: true,
    });

    if (excursion || payload.spoilage_detected) {
      allocation.status = 'SPOILED_IN_TRANSIT';
      state.exceptions.unshift({
        id: `exc-${Date.now()}`,
        reference: `EXC-${Math.floor(100 + Math.random() * 900)}`,
        severity: 'P0',
        exception_type: 'SPOILED_IN_TRANSIT',
        summary: `Mid-transit cold-chain breach flagged by ${allocation.ngo_name}. Do not distribute; disposal verification required.`,
        donation_reference: donation.reference,
        allocation_id: allocation.id,
        recipient_name: allocation.ngo_name,
        owner: 'Admin Safety Desk',
        status: 'OPEN',
        created_at: new Date().toISOString(),
      });
    }

    allocation.updated_at = new Date().toISOString();
    this.recomputeDonationAggregateStatus(donation);
    this.save(state);
    return allocation;
  }

  recordReceipt(allocationId: string, payload: ReceiptPayload): Allocation {
    const state = this.load();
    const { donation, allocation } = this.findAllocation(state, allocationId);
    if (!['COLLECTED', 'PARTIALLY_COLLECTED', 'IN_TRANSIT'].includes(allocation.status)) {
      throw new Error('Food must be collected / in transit before confirming receipt.');
    }

    let discrepancy = false;
    for (const r of payload.received_quantities) {
      const target = allocation.items.find((i) => i.id === r.allocation_item_id);
      if (target) {
        target.quantity_received = r.quantity_received;
        if (r.quantity_received !== (target.quantity_collected ?? target.quantity_offered)) {
          discrepancy = true;
        }
      }
    }

    const firstRegime = allocation.items[0]?.thermal_regime ?? 'HOT_HOLDING';
    const excursion = isThermalExcursion(firstRegime, payload.temperature_c);

    allocation.custody_checkpoints.push({
      id: `cp-${Date.now()}-handover`,
      stage: 'HANDOVER',
      recorded_at: new Date().toISOString(),
      actor_role: 'NGO_MEMBER',
      actor_name: allocation.ngo_name,
      temperature_c: payload.temperature_c,
      reading_source: payload.reading_source,
      packaging_condition: payload.condition_ok ? 'INTACT' : 'BREACHED',
      notes: payload.discrepancy_note || payload.rejected_reason || 'Handover inspected at recipient dock.',
      excursion_alert: excursion || !payload.condition_ok,
      is_synthetic: true,
    });

    if (!payload.condition_ok || excursion) {
      allocation.status = 'FOOD_REJECTED';
      allocation.discrepancy_note = payload.rejected_reason || 'Rejected due to temperature or condition failure.';
    } else if (discrepancy) {
      allocation.status = 'DISPUTED';
      allocation.discrepancy_note = payload.discrepancy_note || 'Received quantity differs from collected quantity.';
      state.exceptions.unshift({
        id: `exc-${Date.now()}`,
        reference: `EXC-${Math.floor(100 + Math.random() * 900)}`,
        severity: 'P1',
        exception_type: 'DISPUTED',
        summary: `Receipt quantity discrepancy recorded by ${allocation.ngo_name} on ${donation.reference}.`,
        donation_reference: donation.reference,
        allocation_id: allocation.id,
        recipient_name: allocation.ngo_name,
        owner: 'Admin Ops Desk',
        status: 'OPEN',
        created_at: new Date().toISOString(),
      });
    } else {
      allocation.status = 'RECEIVED';
    }

    allocation.updated_at = new Date().toISOString();
    this.recomputeDonationAggregateStatus(donation);
    this.save(state);
    return allocation;
  }

  submitDistributionReport(allocationId: string, payload: DistributionReportPayload): Allocation {
    const state = this.load();
    const { donation, allocation } = this.findAllocation(state, allocationId);
    if (allocation.status !== 'RECEIVED' && allocation.status !== 'DISPUTED') {
      throw new Error('Receipt must be recorded before submitting distribution report.');
    }

    for (const repItem of payload.items) {
      const target = allocation.items.find((i) => i.id === repItem.allocation_item_id);
      if (!target) continue;
      const receivedMax = target.quantity_received ?? target.quantity_collected ?? 0;
      if (repItem.quantity_distributed > receivedMax) {
        throw new Error(
          `Reported distributed (${repItem.quantity_distributed}) cannot exceed received quantity (${receivedMax}) for ${target.food_name}.`
        );
      }
      target.quantity_distributed = repItem.quantity_distributed;
    }

    allocation.custody_checkpoints.push({
      id: `cp-${Date.now()}-dist`,
      stage: 'DISTRIBUTION',
      recorded_at: payload.distributed_at,
      actor_role: 'NGO_MEMBER',
      actor_name: allocation.ngo_name,
      temperature_c: payload.fridge_stock_in_temp_c ?? null,
      reading_source:
        payload.fridge_stock_in_temp_c !== null && payload.fridge_stock_in_temp_c !== undefined
          ? allocation.recipient_type === 'COMMUNITY_FRIDGE'
            ? 'LOGGER'
            : 'MANUAL_PROBE'
          : 'UNAVAILABLE',
      packaging_condition: 'INTACT',
      notes: payload.description,
      excursion_alert:
        allocation.recipient_type === 'COMMUNITY_FRIDGE' &&
        payload.fridge_stock_in_temp_c !== null &&
        payload.fridge_stock_in_temp_c !== undefined &&
        payload.fridge_stock_in_temp_c >= 7,
      is_synthetic: true,
    });

    allocation.distribution_report = {
      id: `rep-${Date.now()}`,
      allocation_id: allocation.id,
      recipient_type: allocation.recipient_type,
      distributed_at: payload.distributed_at,
      distribution_area: payload.distribution_area,
      description: payload.description,
      items: payload.items.map((it) => {
        const match = allocation.items.find((ai) => ai.id === it.allocation_item_id)!;
        return {
          allocation_item_id: it.allocation_item_id,
          food_name: match.food_name,
          quantity_distributed: it.quantity_distributed,
          unit_code: match.unit_code,
        };
      }),
      remaining_disposition_code: payload.remaining_disposition_code,
      remaining_quantity: payload.remaining_quantity,
      fridge_stock_in_temp_c: payload.fridge_stock_in_temp_c,
      fridge_cleared_qty: payload.fridge_cleared_qty,
      fridge_disposed_qty: payload.fridge_disposed_qty,
      evidence_status: 'SUBMITTED',
      evidence_label:
        payload.evidence_file_ids && payload.evidence_file_ids.length > 0
          ? `SYNTHETIC EVIDENCE · ${payload.evidence_file_ids.length} signed-URL file(s)`
          : 'SYNTHETIC EVIDENCE · Signed-URL Demo Attachment',
      submitted_by: allocation.ngo_name,
      is_synthetic: true,
    };

    allocation.status = 'DISTRIBUTION_REPORTED';
    allocation.updated_at = new Date().toISOString();
    this.recomputeDonationAggregateStatus(donation);

    state.auditLogs.unshift({
      id: `aud-${Date.now()}`,
      timestamp: new Date().toISOString(),
      actor_id: allocation.ngo_id,
      actor_role: 'NGO_MEMBER',
      actor_name: allocation.ngo_name,
      action: 'DISTRIBUTION_REPORTED',
      entity_type: 'REPORT',
      entity_id: allocation.distribution_report.id,
      summary: `${allocation.ngo_name} submitted Stage 5 distribution report for ${donation.reference}.`,
    });

    this.save(state);
    return allocation;
  }

  updateRecipientCapacity(ngoId: string, payload: UpdateCapacityPayload): RecipientCandidate {
    const state = this.load();
    const rec = state.recipients.find((r) => r.id === ngoId);
    if (!rec) throw new Error('Recipient not found.');

    rec.current_demand = payload.current_demand;
    rec.available_intake_capacity = payload.available_intake_capacity;
    rec.minimum_quantity = payload.minimum_quantity;
    rec.partial_acceptance = payload.partial_acceptance;
    rec.collection_availability = payload.collection_availability;
    rec.collection_capability = {
      transport_mode: payload.transport_mode,
      can_provide_insulated_containers: payload.can_provide_insulated_containers,
    };
    rec.storage_capability = {
      cold_storage: payload.cold_storage,
      hot_holding: payload.hot_holding,
      frozen_storage: payload.frozen_storage,
      reheating_available: payload.reheating_available,
    };
    rec.food_categories_accepted = payload.food_categories_accepted;
    rec.last_availability_updated_at = new Date().toISOString();
    rec.is_availability_stale = false;

    this.save(state);
    return rec;
  }

  submitNgoApplication(payload: NgoApplicationPayload): RecipientCandidate {
    const state = this.load();
    const newNgo: RecipientCandidate = {
      id: `ngo-${Date.now()}`,
      display_name: payload.display_name,
      legal_name: payload.legal_name,
      recipient_type: payload.recipient_type,
      verification_status: 'PENDING',
      area_label: payload.area_label,
      city: payload.city,
      lat: 26.86,
      lng: 75.8,
      approx_distance_km: 3.4,
      distance_method: 'HAVERSINE_STRAIGHT_LINE',
      food_categories_accepted: ['PREPARED_MEAL', 'PRE_PACKED'],
      dietary_restrictions_accepted: ['VEGETARIAN'],
      allergen_exclusions: [],
      current_demand: 50,
      available_intake_capacity: 50,
      minimum_quantity: 20,
      unit_code: 'SERVINGS',
      partial_acceptance: true,
      collection_availability: payload.operating_hours || '08:00 - 22:00 IST',
      collection_capability: {
        transport_mode: 'NGO_OWN',
        can_provide_insulated_containers: true,
      },
      storage_capability: {
        cold_storage: true,
        hot_holding: payload.recipient_type === 'NGO_SHELTER',
        frozen_storage: false,
        reheating_available: payload.recipient_type === 'NGO_SHELTER',
      },
      last_availability_updated_at: new Date().toISOString(),
      is_availability_stale: false,
      operator_name: payload.operator_name,
      accessibility_notes: payload.accessibility_notes,
      temp_monitoring_capability: payload.temp_monitoring_capability,
      operating_hours: payload.operating_hours,
      maintenance_responsibility: payload.maintenance_responsibility,
      eligible: false,
      exclusion_reasons: ['Application PENDING Admin review'],
      explanation_codes: [],
      time_feasibility: {
        t_dispatch_min: 10,
        t_pickup_min: 10,
        t_travel_min: 15,
        t_handover_min: 8,
        safety_buffer_min: 10,
        t_total_min: 53,
        remaining_safe_window_min: 180,
        time_feasible: true,
      },
      score: 0,
      documents: [],
      weekly_schedule: [],
    };
    state.recipients.push(newNgo);
    this.save(state);
    return newNgo;
  }

  getAdminRecipients(): RecipientCandidate[] {
    return this.load().recipients;
  }

  getAdminOverview(): AdminOverview {
    const state = this.load();
    const allocations = state.donations.flatMap((d) => d.allocations);
    const items = state.donations.flatMap((d) => d.items);
    const byUnit = new Map<string, AdminOverview['funnels_by_unit'][number]>();
    const ensure = (unit: string) => {
      let row = byUnit.get(unit);
      if (!row) {
        row = { unit_code: unit, offered: 0, allocated: 0, received: 0, distributed_reported: 0 };
        byUnit.set(unit, row);
      }
      return row;
    };
    for (const item of items) ensure(item.unit_code).offered += item.quantity_offered;
    for (const alloc of allocations) {
      for (const item of alloc.items) {
        const row = ensure(item.unit_code);
        row.allocated += item.quantity_accepted ?? item.quantity_offered;
        row.received += item.quantity_received ?? 0;
        row.distributed_reported += item.quantity_distributed ?? 0;
      }
    }
    return {
      total_donations: state.donations.length,
      total_allocations: allocations.length,
      open_exceptions: state.exceptions.filter((e) => e.status !== 'RESOLVED').length,
      p0_open_exceptions: state.exceptions.filter((e) => e.status !== 'RESOLVED' && e.severity === 'P0').length,
      pending_verifications: state.recipients.filter((r) => r.verification_status === 'PENDING').length,
      funnels_by_unit: [...byUnit.values()],
    };
  }

  getAdminReports(): AdminReportRow[] {
    const rows: AdminReportRow[] = [];
    for (const donation of this.load().donations) {
      for (const alloc of donation.allocations) {
        const report = alloc.distribution_report;
        if (!report) continue;
        rows.push({
          id: report.id,
          allocation_id: alloc.id,
          ngo_id: alloc.ngo_id,
          distributed_quantity: report.items.reduce((s, i) => s + i.quantity_distributed, 0),
          unaccounted_quantity: report.remaining_quantity ?? 0,
          disposition_code: report.remaining_disposition_code ?? 'DISTRIBUTED_TO_BENEFICIARIES',
          distribution_location: report.distribution_area,
          distributed_at: report.distributed_at,
          review_status: report.evidence_status,
          notes: report.description,
          created_at: report.distributed_at,
        });
      }
    }
    return rows;
  }

  getAdminUsers(): AdminUserRow[] {
    const state = this.load();
    const profiles: UserProfile[] = Object.values(state.profiles ?? {});
    const source = profiles.length > 0 ? profiles : DEMO_PERSONAS;
    return source.map((p) => ({
      id: p.id,
      display_name: p.display_name,
      email: p.email,
      phone: p.phone,
      primary_role: p.role,
      account_status: p.account_status,
      ngo_id: p.ngo_id,
      created_at: new Date().toISOString(),
    }));
  }

  decideNgoVerification(
    ngoId: string,
    decision: NgoVerificationStatus,
    reasonCode: string,
    notes: string
  ): RecipientCandidate {
    const state = this.load();
    const rec = state.recipients.find((r) => r.id === ngoId);
    if (!rec) throw new Error('Recipient not found.');
    rec.verification_status = decision;

    const actor = state.profiles[state.activePersonaId] ?? DEMO_PERSONAS[5];
    state.auditLogs.unshift({
      id: `aud-${Date.now()}`,
      timestamp: new Date().toISOString(),
      actor_id: actor.id,
      actor_role: 'ADMIN',
      actor_name: actor.display_name,
      action: `NGO_DECISION_${decision}`,
      entity_type: 'NGO',
      entity_id: rec.display_name,
      reason: `${reasonCode}: ${notes}`,
      summary: `Admin set ${rec.display_name} verification status to ${decision}.`,
    });
    this.save(state);
    return rec;
  }

  getAdminExceptions(): OperationalException[] {
    return this.load().exceptions;
  }

  resolveException(exceptionId: string, notes: string): OperationalException {
    const state = this.load();
    const exc = state.exceptions.find((e) => e.id === exceptionId);
    if (!exc) throw new Error('Exception not found.');
    exc.status = 'RESOLVED';
    exc.resolution_notes = notes;

    const actor = state.profiles[state.activePersonaId] ?? DEMO_PERSONAS[5];
    state.auditLogs.unshift({
      id: `aud-${Date.now()}`,
      timestamp: new Date().toISOString(),
      actor_id: actor.id,
      actor_role: 'ADMIN',
      actor_name: actor.display_name,
      action: 'EXCEPTION_RESOLVED',
      entity_type: 'EXCEPTION',
      entity_id: exc.reference,
      reason: notes,
      summary: `Resolved ${exc.severity} exception ${exc.reference} (${exc.exception_type}).`,
    });
    this.save(state);
    return exc;
  }

  triggerRecallFreeze(donationId: string, reason: string): Donation {
    const state = this.load();
    const donation = state.donations.find((d) => d.id === donationId);
    if (!donation) throw new Error('Donation not found.');

    donation.status = 'REJECTED_SAFETY';
    for (const alloc of donation.allocations) {
      if (!['REJECTED', 'EXPIRED', 'DISPOSED', 'CANCELLED'].includes(alloc.status)) {
        alloc.status = 'DISPUTED';
        alloc.discrepancy_note = `RECALL QUARANTINE FREEZE: ${reason}`;
      }
    }
    state.exceptions.unshift({
      id: `exc-${Date.now()}`,
      reference: `EXC-RECALL-${Math.floor(10 + Math.random() * 89)}`,
      severity: 'P0',
      exception_type: 'RECALL_QUARANTINE',
      summary: `Recall freeze triggered on ${donation.reference}: ${reason}`,
      donation_reference: donation.reference,
      owner: 'Admin Safety Lead',
      status: 'OPEN',
      created_at: new Date().toISOString(),
    });
    state.auditLogs.unshift({
      id: `aud-${Date.now()}`,
      timestamp: new Date().toISOString(),
      actor_id: 'user-admin-1',
      actor_role: 'ADMIN',
      actor_name: 'MealOnWheel Operations Admin',
      action: 'RECALL_QUARANTINE_FREEZE',
      entity_type: 'DONATION',
      entity_id: donation.reference,
      reason,
      summary: `Quarantined all active child allocations of ${donation.reference}.`,
    });
    this.save(state);
    return donation;
  }

  verifySpoiledDisposal(allocationId: string, disposition: DispositionCode, notes: string): Allocation {
    const state = this.load();
    const { donation, allocation } = this.findAllocation(state, allocationId);
    allocation.status = 'DISPOSED';
    allocation.discrepancy_note = `Verified disposal (${disposition}): ${notes}`;
    this.recomputeDonationAggregateStatus(donation);

    state.auditLogs.unshift({
      id: `aud-${Date.now()}`,
      timestamp: new Date().toISOString(),
      actor_id: 'user-admin-1',
      actor_role: 'ADMIN',
      actor_name: 'MealOnWheel Operations Admin',
      action: 'DISPOSAL_VERIFIED',
      entity_type: 'ALLOCATION',
      entity_id: allocation.id,
      reason: `${disposition}: ${notes}`,
      summary: `Verified safe disposal for ${allocation.ngo_name} allocation (${disposition}).`,
    });
    this.save(state);
    return allocation;
  }

  reviewEvidence(allocationId: string, status: EvidenceStatus, notes: string): Allocation {
    const state = this.load();
    const { allocation } = this.findAllocation(state, allocationId);
    if (!allocation.distribution_report) {
      throw new Error('No distribution report submitted for this allocation.');
    }
    allocation.distribution_report.evidence_status = status;
    allocation.distribution_report.review_notes = notes;
    if (status === 'REVIEWED') {
      allocation.status = 'CLOSED_REPORTED';
    }

    state.auditLogs.unshift({
      id: `aud-${Date.now()}`,
      timestamp: new Date().toISOString(),
      actor_id: 'user-admin-1',
      actor_role: 'ADMIN',
      actor_name: 'MealOnWheel Operations Admin',
      action: `EVIDENCE_${status}`,
      entity_type: 'REPORT',
      entity_id: allocation.distribution_report.id,
      reason: notes,
      summary: `Admin marked distribution evidence as ${status}.`,
    });
    this.save(state);
    return allocation;
  }

  approveSafetyReview(donationId: string, approve: boolean, reason: string): Donation {
    const state = this.load();
    const donation = state.donations.find((d) => d.id === donationId);
    if (!donation) throw new Error('Donation not found.');

    for (const item of donation.items) {
      if (item.safety_status === 'NEEDS_HUMAN_REVIEW') {
        item.safety_status = approve ? 'ELIGIBLE_FOR_MATCHING' : 'INELIGIBLE';
        item.safety_reasons.push(`Admin decision: ${reason}`);
      }
    }
    donation.status = approve ? 'MATCHABLE' : 'REJECTED_SAFETY';
    donation.updated_at = new Date().toISOString();

    state.auditLogs.unshift({
      id: `aud-${Date.now()}`,
      timestamp: new Date().toISOString(),
      actor_id: 'user-admin-1',
      actor_role: 'ADMIN',
      actor_name: 'MealOnWheel Operations Admin',
      action: approve ? 'SAFETY_REVIEW_APPROVED' : 'SAFETY_REVIEW_REJECTED',
      entity_type: 'DONATION',
      entity_id: donation.reference,
      reason,
      summary: `Admin ${approve ? 'approved' : 'blocked'} ${donation.reference} during safety eligibility review.`,
    });
    this.save(state);
    return donation;
  }

  getOpsSummary(): OpsSummaryResult {
    const state = this.load();
    const openExceptions = state.exceptions.filter((e) => e.status === 'OPEN');
    const pendingNgos = state.recipients.filter((r) => r.verification_status === 'PENDING');
    if (this.isAiSimulatedUnavailable()) {
      return {
        headline: 'AI digest unavailable. Review open exceptions and pending verifications manually.',
        critical_items: openExceptions.map((e) => `[${e.severity}] ${e.reference}: ${e.summary}`),
        recommended_checks: [
          'Open the exception queue and resolve P0 items first.',
          'Review pending NGO applications against uploaded documents.',
        ],
        is_fallback: true,
      };
    }
    return {
      headline: `${openExceptions.length} open operational exception(s) and ${pendingNgos.length} pending recipient verification(s).`,
      critical_items: openExceptions.map((e) => `[${e.severity}] ${e.reference}: ${e.summary}`),
      recommended_checks: [
        'Inspect P0 cold-chain alerts and verify disposal logs before closing.',
        'Cross-check AI name mismatch on Navjeevan Trust application before decision.',
      ],
      is_fallback: false,
    };
  }

  getAuditLogs(): AuditLogEntry[] {
    return this.load().auditLogs;
  }

  getMyNgo(): RecipientCandidate {
    const state = this.load();
    const actor = state.profiles[state.activePersonaId] ?? DEMO_PERSONAS[0];
    const ngoId = actor.ngo_id ?? 'ngo-sahyog';
    return state.recipients.find((r) => r.id === ngoId) ?? state.recipients[0];
  }

  getMyVerification(): NgoVerificationOverview {
    const rec = this.getMyNgo();
    const isFridge = rec.recipient_type === 'COMMUNITY_FRIDGE';
    const codes: Array<{ code: string; label: string; required: boolean }> = isFridge
      ? [
          { code: 'REGISTRATION_CERTIFICATE', label: 'Registration certificate or authority letter', required: true },
          { code: 'FSSAI_LICENSE', label: 'FSSAI licence', required: true },
          { code: 'ADDRESS_PROOF', label: 'Fridge location proof', required: true },
          { code: 'REFRIGERATOR_CAPACITY_PROOF', label: 'Refrigerator capacity proof', required: true },
          { code: 'TEMPERATURE_MONITORING_PROOF', label: 'Temperature monitoring proof', required: true },
          { code: 'VOLUNTEER_SAFEGUARDING_DECLARATION', label: 'Volunteer safeguarding declaration', required: true },
          { code: 'FOOD_HANDLER_TRAINING', label: 'Food handler training certificate', required: false },
        ]
      : [
          { code: 'REGISTRATION_CERTIFICATE', label: 'Registration certificate', required: true },
          { code: 'PAN_CARD', label: 'Organisation PAN card', required: true },
          { code: 'FSSAI_LICENSE', label: 'FSSAI licence', required: true },
          { code: 'ADDRESS_PROOF', label: 'Premises address proof', required: true },
          { code: 'AUTHORISED_SIGNATORY_ID', label: 'Authorised signatory identity', required: true },
          { code: 'FOOD_SAFETY_DECLARATION', label: 'Food safety declaration', required: true },
          { code: 'BANK_ACCOUNT_PROOF', label: 'Bank account proof', required: false },
          { code: 'NGO_DARPAN', label: 'NGO Darpan registration', required: false },
        ];
    const docs = rec.documents ?? [];
    const checklist = codes.map((req) => {
      const doc = docs.find((d) => d.doc_type === req.code);
      return {
        document_type: req.code,
        label: req.label,
        required: req.required,
        uploaded: Boolean(doc),
        extraction_status: doc ? 'PENDING' : null,
        expired: false,
        expiry_date: null,
        injection_detected: false,
        document_id: doc?.id ?? null,
        issues: !doc && req.required ? ['Required document not uploaded.'] : [],
      };
    });
    const requirements = codes.map((req) => ({
      ...req,
      description: 'Demo checklist item.',
      validity_required: req.code === 'FSSAI_LICENSE',
      accepted_mime_types: ['application/pdf', 'image/jpeg', 'image/png', 'image/webp'],
      max_size_mb: 10,
    }));
    const required = checklist.filter((c) => c.required);
    const present = required.filter((c) => c.uploaded).length;
    const score = required.length ? Math.round((present / required.length) * 85) : 0;
    return {
      ngo_id: rec.id,
      verification_status: rec.verification_status,
      requirements: {
        recipient_type: rec.recipient_type,
        max_upload_mb: 10,
        allowed_mime_types: ['application/pdf', 'image/jpeg', 'image/png', 'image/webp'],
        documents: requirements,
      },
      scorecard: {
        recipient_type: rec.recipient_type,
        score,
        max_score: 100,
        benchmark_band: score >= 85 ? 'MEETS_BENCHMARK' : score >= 60 ? 'PARTIAL' : 'INSUFFICIENT',
        benchmark_verified_score: 85,
        benchmark_partial_score: 60,
        missing_required_documents: required.filter((c) => !c.uploaded).map((c) => c.document_type),
        hard_fail_reasons: required
          .filter((c) => !c.uploaded)
          .map((c) => `Missing required document: ${c.document_type}`),
        checklist,
        advisory_only: true,
        human_decision_required: true,
      },
      uploaded_documents: docs.map((d) => ({
        id: d.id,
        document_type: d.doc_type,
        mime_type: 'application/pdf',
        size_bytes: 1024,
        extraction_status: 'PENDING',
        uploaded_at: d.uploaded_at,
      })),
    };
  }

  verifyCollectorHandover(token: string, payload: HandoverVerifyPayload): Allocation {
    const state = this.load();
    for (const donation of state.donations) {
      const alloc = donation.allocations.find((a) => a.collector_token === token);
      if (alloc) {
        return this.verifyHandover(alloc.id, payload);
      }
    }
    throw new Error('Invalid or expired collector token.');
  }

  getDonationAuditLogs(donationId: string): AuditLogEntry[] {
    const donation = this.getDonation(donationId);
    const ids = new Set<string>([donationId, donation.reference]);
    for (const alloc of donation.allocations) {
      ids.add(alloc.id);
      if (alloc.distribution_report) ids.add(alloc.distribution_report.id);
    }
    return this.load().auditLogs.filter((log) => ids.has(log.entity_id));
  }

  getNotifications(): AppNotification[] {
    const state = this.load();
    const actor = state.profiles[state.activePersonaId];
    if (!actor) return state.notifications;
    return state.notifications.filter((n) => n.target_role === actor.role);
  }

  markNotificationRead(id: string): void {
    const state = this.load();
    const n = state.notifications.find((item) => item.id === id);
    if (n) n.read = true;
    this.save(state);
  }

  private isAiSimulatedUnavailable(): boolean {
    try {
      return localStorage.getItem('rf-demo-ai-unavailable') === 'true';
    } catch {
      return false;
    }
  }

  runNgoDocReview(ngoId: string): NgoDocReviewResult {
    const state = this.load();
    const rec = state.recipients.find((r) => r.id === ngoId);
    if (!rec) throw new Error('Recipient not found.');
    if (this.isAiSimulatedUnavailable()) {
      rec.extraction_status = 'FAILED';
      this.save(state);
      return { ngo_id: ngoId, extraction_status: 'FAILED' };
    }
    rec.extraction_status = 'PROCESSING';
    rec.extraction_started_at = new Date().toISOString();
    this.save(state);
    return { ngo_id: ngoId, extraction_status: 'PROCESSING' };
  }

  getAdminNgo(ngoId: string): AdminNgoDetail {
    const state = this.load();
    const rec = state.recipients.find((r) => r.id === ngoId);
    if (!rec) throw new Error('Recipient not found.');
    if (rec.extraction_status === 'PROCESSING' && rec.extraction_started_at) {
      const elapsed = Date.now() - new Date(rec.extraction_started_at).getTime();
      if (elapsed >= 1500) {
        rec.extraction_status = 'COMPLETED';
        this.save(state);
      }
    }
    return { ...rec, extraction_status: rec.extraction_status ?? 'PENDING' };
  }

  requestSignedUpload(payload: SignedUploadRequest): SignedUploadResponse {
    return {
      file_id: `file-demo-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
      upload_url: `demo://${payload.bucket}/${encodeURIComponent(payload.filename)}`,
      expires_in_seconds: 300,
    };
  }

  getFileDownloadUrl(fileId: string): SignedDownloadResponse {
    const state = this.load();
    let filename = 'document';
    for (const rec of state.recipients) {
      const doc = rec.documents.find((d) => d.id === fileId || d.file_id === fileId);
      if (doc) {
        filename = doc.filename;
        break;
      }
    }
    const body = `MealOnWheel demo document preview\nFile: ${filename}\nFile ID: ${fileId}\nThis preview is generated locally in demo mode.\n`;
    const url =
      typeof URL !== 'undefined' && typeof URL.createObjectURL === 'function'
        ? URL.createObjectURL(new Blob([body], { type: 'text/plain' }))
        : `data:text/plain;charset=utf-8,${encodeURIComponent(body)}`;
    return { file_id: fileId, download_url: url, expires_in_seconds: 300 };
  }

  registerNgoDocument(ngoId: string, payload: RegisterNgoDocumentPayload): RecipientCandidate {
    const state = this.load();
    const rec = state.recipients.find((r) => r.id === ngoId);
    if (!rec) throw new Error('Recipient not found.');
    rec.documents.push({
      id: `doc-${Date.now()}`,
      file_id: payload.file_id,
      doc_type: payload.doc_type,
      filename: payload.filename,
      uploaded_at: new Date().toISOString(),
      ai_mismatch_flags: [],
    });
    this.save(state);
    return rec;
  }

  private findAllocation(
    state: MealOnWheelStateSnapshot,
    allocationId: string
  ): { donation: Donation; allocation: Allocation } {
    for (const donation of state.donations) {
      const alloc = donation.allocations.find((a) => a.id === allocationId);
      if (alloc) return { donation, allocation: alloc };
    }
    throw new Error('Allocation not found.');
  }

  private releaseAllocationCapacity(
    state: MealOnWheelStateSnapshot,
    donation: Donation,
    alloc: Allocation,
    nextStatus: AllocationStatus
  ): void {
    const recipient = state.recipients.find((r) => r.id === alloc.ngo_id);
    for (const item of alloc.items) {
      const dItem = donation.items.find((d) => d.id === item.donation_item_id);
      if (dItem) {
        dItem.quantity_remaining += item.quantity_offered;
      }
      if (recipient) {
        recipient.available_intake_capacity += item.quantity_offered;
      }
    }
    alloc.status = nextStatus;
    alloc.updated_at = new Date().toISOString();
  }

  private recomputeDonationAggregateStatus(donation: Donation): void {
    const remainingSum = donation.items.reduce((s, i) => s + i.quantity_remaining, 0);
    const totalOffered = donation.items.reduce((s, i) => s + i.quantity_offered, 0);
    const activeAllocs = donation.allocations.filter(
      (a) => !['REJECTED', 'EXPIRED', 'CANCELLED'].includes(a.status)
    );

    if (activeAllocs.length === 0) {
      donation.status = 'MATCHABLE';
    } else if (
      activeAllocs.every((a) =>
        ['DISTRIBUTION_REPORTED', 'CLOSED_REPORTED', 'DISPOSED'].includes(a.status)
      ) &&
      remainingSum === 0
    ) {
      donation.status = 'CLOSED';
    } else if (remainingSum === 0) {
      donation.status = 'FULLY_ALLOCATED';
    } else if (remainingSum < totalOffered) {
      donation.status = 'PARTIALLY_ALLOCATED';
    } else {
      donation.status = 'MATCHABLE';
    }
    donation.updated_at = new Date().toISOString();
    donation.version += 1;
  }

  private applyStageGatedDto(alloc: Allocation, viewerRole: UserProfile['role']): Allocation {
    if (viewerRole !== 'NGO_MEMBER') return alloc;
    const isUnlocked = !['OFFERED', 'REJECTED', 'EXPIRED', 'CANCELLED'].includes(alloc.status);
    if (isUnlocked) return alloc;
    // Privacy gate: strip exact street address and contact phone until ACCEPTED
    const safeRest: Allocation = { ...alloc };
    delete safeRest.exact_address;
    delete safeRest.site_access_notes;
    delete safeRest.donor_contact_phone;
    return safeRest;
  }
}

export const demoStore = new DemoStore();
