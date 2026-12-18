import type {
  AuditLogEntry,
  OperationalException,
  RecipientCandidate,
  UserRole,
} from '@/types/domain';
import type {
  AdminNgoDetail,
  AdminOverview,
  AdminReportRow,
  AdminUserRow,
  MatchExplainResult,
  OpsSummaryResult,
  VerificationScorecard,
} from '@/types/api';
import type {
  BackendAdminNgoDetail,
  BackendAdminOverview,
  BackendAdminReport,
  BackendAdminUser,
  BackendAiMatchExplanation,
  BackendAiOpsSummary,
  BackendAuditLog,
  BackendException,
  BackendNgoProfile,
} from './backend-types';
import {
  asAuthRole,
  asCustodyStage,
  asEvidenceStatus,
  asFoodCategory,
  asRecipientType,
  asUnitCode,
  asVerificationStatus,
} from './common';

export function toRecipientFromNgo(raw: BackendNgoProfile): RecipientCandidate {
  const storage = raw.storage_capability ?? {};
  return {
    id: raw.id,
    display_name: raw.display_name,
    legal_name: raw.legal_name,
    recipient_type: asRecipientType(raw.recipient_type),
    verification_status: asVerificationStatus(raw.verification_status),
    area_label: '',
    city: '',
    lat: 0,
    lng: 0,
    approx_distance_km: 0,
    distance_method: 'HAVERSINE_STRAIGHT_LINE',
    food_categories_accepted: (raw.food_categories_accepted ?? []).map(asFoodCategory),
    dietary_restrictions_accepted: [],
    allergen_exclusions: [],
    current_demand: raw.current_demand,
    available_intake_capacity: raw.capacity_remaining ?? raw.available_intake_capacity,
    minimum_quantity: raw.capacity_minimum_quantity ?? 1,
    unit_code: asUnitCode(raw.capacity_unit_code),
    partial_acceptance: true,
    collection_availability: '',
    collection_capability: {
      transport_mode:
        raw.collection_capability === 'TWO_WHEELER' ? 'NGO_OWN' : 'NGO_OWN',
      can_provide_insulated_containers: false,
    },
    storage_capability: {
      cold_storage: Boolean(storage.cold_storage),
      hot_holding: Boolean(storage.hot_holding),
      frozen_storage: Boolean(storage.frozen_storage),
      reheating_available: Boolean(storage.reheating_available),
    },
    last_availability_updated_at: raw.last_availability_updated_at,
    is_availability_stale: false,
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
    eligible: raw.verification_status === 'VERIFIED',
    exclusion_reasons: [],
    explanation_codes: [],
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
    score: 0,
    documents: [],
    weekly_schedule: [],
  };
}

export function toAdminNgoDetail(raw: BackendAdminNgoDetail): AdminNgoDetail {
  const base = toRecipientFromNgo(raw.ngo);
  const inFlight = raw.documents.find(
    (d) => d.extraction_status === 'PENDING' || d.extraction_status === 'PROCESSING'
  );
  const flagged = raw.documents.find((d) => d.extraction_status === 'FLAGGED');
  const failed = raw.documents.find((d) => d.extraction_status === 'FAILED');
  const status =
    inFlight?.extraction_status ??
    flagged?.extraction_status ??
    failed?.extraction_status ??
    (raw.documents.length > 0 ? 'COMPLETED' : 'PENDING');
  return {
    ...base,
    extraction_status: status as AdminNgoDetail['extraction_status'],
    scorecard: toScorecard(raw.verification_scorecard),
    documents: raw.documents.map((d) => ({
      id: d.id,
      file_id: d.id,
      doc_type: d.document_type,
      filename: d.document_type,
      uploaded_at: d.uploaded_at,
      ai_extracted_org_name:
        typeof d.extracted_summary?.extracted_org_name === 'string'
          ? d.extracted_summary.extracted_org_name
          : undefined,
      ai_extracted_reg_id:
        typeof d.extracted_summary?.extracted_registration_number === 'string'
          ? d.extracted_summary.extracted_registration_number
          : undefined,
      ai_mismatch_flags: Array.isArray(d.extracted_summary?.mismatch_flags)
        ? (d.extracted_summary.mismatch_flags as string[])
        : [],
    })),
  };
}

function toScorecard(raw: Record<string, unknown> | null): VerificationScorecard | undefined {
  if (!raw || typeof raw.score !== 'number') return undefined;
  const band = raw.benchmark_band;
  return {
    recipient_type: asRecipientType(String(raw.recipient_type ?? 'NGO_SHELTER')),
    score: raw.score,
    max_score: typeof raw.max_score === 'number' ? raw.max_score : 100,
    benchmark_band:
      band === 'MEETS_BENCHMARK' || band === 'PARTIAL' || band === 'INSUFFICIENT'
        ? band
        : 'INSUFFICIENT',
    benchmark_verified_score:
      typeof raw.benchmark_verified_score === 'number' ? raw.benchmark_verified_score : 85,
    benchmark_partial_score:
      typeof raw.benchmark_partial_score === 'number' ? raw.benchmark_partial_score : 60,
    missing_required_documents: Array.isArray(raw.missing_required_documents)
      ? raw.missing_required_documents.filter((v): v is string => typeof v === 'string')
      : [],
    hard_fail_reasons: Array.isArray(raw.hard_fail_reasons)
      ? raw.hard_fail_reasons.filter((v): v is string => typeof v === 'string')
      : [],
    checklist: Array.isArray(raw.checklist)
      ? (raw.checklist as VerificationScorecard['checklist'])
      : [],
    advisory_only: Boolean(raw.advisory_only),
    human_decision_required: Boolean(raw.human_decision_required),
  };
}

export function toAdminOverview(raw: BackendAdminOverview): AdminOverview {
  return {
    total_donations: raw.total_donations,
    total_allocations: raw.total_allocations,
    open_exceptions: raw.open_exceptions,
    p0_open_exceptions: raw.p0_open_exceptions,
    pending_verifications: raw.pending_verifications,
    funnels_by_unit: raw.funnels_by_unit.map((row) => ({ ...row })),
  };
}

export function toAdminReportRow(raw: BackendAdminReport): AdminReportRow {
  return {
    id: raw.id,
    allocation_id: raw.allocation_id,
    ngo_id: raw.ngo_id,
    distributed_quantity: raw.distributed_quantity,
    unaccounted_quantity: raw.unaccounted_quantity,
    disposition_code: raw.disposition_code,
    distribution_location: raw.distribution_location,
    distributed_at: raw.distributed_at,
    review_status: asEvidenceStatus(raw.review_status),
    notes: raw.notes ?? undefined,
    created_at: raw.created_at,
  };
}

export function toAdminUserRow(raw: BackendAdminUser): AdminUserRow {
  const role = raw.primary_role === 'NGO_MEMBER' ? 'NGO_MEMBER' : raw.primary_role === 'ADMIN' ? 'ADMIN' : 'DONOR';
  return {
    id: raw.id,
    display_name: raw.display_name,
    email: raw.email ?? '',
    phone: raw.phone ?? undefined,
    primary_role: role,
    account_status: raw.account_status,
    ngo_id: raw.ngo_id ?? undefined,
    created_at: raw.created_at,
  };
}

export function toAdminException(raw: BackendException): OperationalException {
  return {
    id: raw.id,
    reference: raw.reference_code,
    severity: (raw.severity === 'P0' || raw.severity === 'P1' ? raw.severity : 'P2'),
    exception_type: raw.category,
    summary: raw.summary,
    donation_reference: raw.resource_type === 'DONATION' ? raw.resource_id : '',
    resource_type: raw.resource_type,
    resource_id: raw.resource_id,
    allocation_id: raw.resource_type === 'ALLOCATION' ? raw.resource_id : undefined,
    owner: 'Operations Admin',
    status:
      raw.status === 'RESOLVED'
        ? 'RESOLVED'
        : raw.status === 'IN_PROGRESS'
          ? 'IN_PROGRESS'
          : 'OPEN',
    created_at: raw.created_at,
    resolution_notes: raw.resolution_notes ?? undefined,
  };
}

export function toAuditLogEntry(raw: BackendAuditLog): AuditLogEntry {
  const entityTypeMap: Record<string, AuditLogEntry['entity_type']> = {
    DONATION: 'DONATION',
    ALLOCATION: 'ALLOCATION',
    ALLOCATION_GROUP: 'ALLOCATION',
    NGO: 'NGO',
    DISTRIBUTION_REPORT: 'REPORT',
    OPERATIONAL_EXCEPTION: 'EXCEPTION',
  };
  return {
    id: raw.id,
    timestamp: raw.created_at,
    actor_id: raw.actor_id ?? 'system',
    actor_role: (raw.actor_role === 'SYSTEM' ? 'SYSTEM' : raw.actor_role) as AuditLogEntry['actor_role'],
    actor_name: raw.actor_id ?? 'System',
    action: raw.action,
    entity_type: entityTypeMap[raw.resource_type] ?? 'CONFIG',
    entity_id: raw.resource_id,
    reason: raw.reason_code ?? undefined,
    summary: `${raw.action} on ${raw.resource_type}`,
  };
}

export function toNotification(
  raw: {
    id: string;
    title: string;
    body: string;
    resource_type: string | null;
    resource_id: string | null;
    is_read: boolean;
    created_at: string;
  },
  activeRole: UserRole
) {
  const link =
    raw.resource_type === 'DONATION' && raw.resource_id
      ? activeRole === 'DONOR'
        ? `/donor/donations/${raw.resource_id}`
        : undefined
      : undefined;
  return {
    id: raw.id,
    target_role: activeRole,
    title: raw.title,
    body: raw.body,
    created_at: raw.created_at,
    read: raw.is_read,
    link,
    is_simulated: false,
  };
}

export function toOpsSummary(raw: BackendAiOpsSummary): OpsSummaryResult {
  return {
    headline: raw.headline,
    critical_items: raw.priority_actions,
    recommended_checks: raw.priority_actions,
    is_fallback: raw.fallback_used,
  };
}

export function toMatchExplain(raw: BackendAiMatchExplanation): MatchExplainResult {
  return {
    summary: raw.summary,
    candidate_notes: [
      ...raw.key_factors.map((reason) => ({
        ngo_id: '',
        ngo_name: 'Match factor',
        status: 'RECOMMENDED' as const,
        reason,
      })),
      ...raw.exclusion_notes.map((reason) => ({
        ngo_id: '',
        ngo_name: 'Excluded',
        status: 'EXCLUDED' as const,
        reason,
      })),
    ],
    is_fallback: raw.fallback_used,
  };
}

export function toNgoApplicationRequest(payload: {
  recipient_type: 'NGO_SHELTER' | 'COMMUNITY_FRIDGE';
  legal_name: string;
  display_name: string;
  city: string;
  area_label: string;
  operator_name?: string;
  accessibility_notes?: string;
  temp_monitoring_capability?: 'MANUAL_PROBE' | 'DIGITAL_PROBE' | 'LOGGER' | 'NONE';
  operating_hours?: string;
  maintenance_responsibility?: string;
}) {
  const capability =
    payload.temp_monitoring_capability === 'DIGITAL_PROBE'
      ? 'MANUAL_PROBE'
      : (payload.temp_monitoring_capability ?? 'MANUAL_PROBE');
  return {
    legal_name: payload.legal_name,
    display_name: payload.display_name,
    recipient_type: payload.recipient_type,
    operator_name: payload.operator_name ?? null,
    accessibility_notes: [
      payload.accessibility_notes,
      payload.area_label ? `Area: ${payload.area_label}` : '',
      payload.city ? `City: ${payload.city}` : '',
    ]
      .filter(Boolean)
      .join(' | ') || null,
    temp_monitoring_capability: capability,
    operating_hours: payload.operating_hours ? { schedule: payload.operating_hours } : null,
    maintenance_responsibility: payload.maintenance_responsibility ?? null,
    submit_for_review: true,
  };
}

export function toCapacityUpdateRequest(payload: {
  current_demand: number;
  available_intake_capacity: number;
  minimum_quantity: number;
  partial_acceptance: boolean;
  collection_availability: string;
  transport_mode: string;
  can_provide_insulated_containers: boolean;
  cold_storage: boolean;
  hot_holding: boolean;
  frozen_storage: boolean;
  reheating_available: boolean;
  food_categories_accepted: string[];
}) {
  const now = new Date();
  const start = new Date(now.getTime() - 5 * 60 * 1000);
  const end = new Date(now.getTime() + 6 * 60 * 60 * 1000);
  return {
    unit_code: 'SERVINGS',
    current_demand: payload.current_demand,
    available_intake_capacity: payload.available_intake_capacity,
    minimum_quantity: payload.minimum_quantity,
    partial_acceptance_allowed: payload.partial_acceptance,
    collection_availability: { note: payload.collection_availability },
    collection_capability: payload.transport_mode,
    food_categories_accepted: payload.food_categories_accepted,
    storage_capability: {
      cold_storage: payload.cold_storage,
      hot_holding: payload.hot_holding,
      frozen_storage: payload.frozen_storage,
      reheating_available: payload.reheating_available,
      insulated_containers: payload.can_provide_insulated_containers,
    },
    window_start: start.toISOString(),
    window_end: end.toISOString(),
  };
}

// Re-exported so page-level code imports one helper for stage labels.
export function toCustodyStageLabel(value: string): string {
  return asCustodyStage(value).replace('_', ' ');
}

export function toAuthRoleFromSession(role: string): ReturnType<typeof asAuthRole> {
  return asAuthRole(role);
}
