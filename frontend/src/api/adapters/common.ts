import type {
  AllocationStatus,
  ContaminationStatus,
  CustodyStage,
  DispositionCode,
  DonationStatus,
  EvidenceStatus,
  FoodCategory,
  NgoVerificationStatus,
  ReadingSource,
  RecipientType,
  ThermalRegime,
  TransportMode,
  UnitCode,
  UserRole,
} from '@/types/domain';
import type { AuthRole } from '@/lib/auth';

const DONATION_STATUSES: DonationStatus[] = [
  'DRAFT',
  'SUBMITTED',
  'ELIGIBILITY_REVIEW',
  'MATCHABLE',
  'OFFER_SENT',
  'ALLOCATED',
  'PARTIALLY_COLLECTED',
  'IN_TRANSIT',
  'DELIVERED_TO_NGO',
  'COMPLETED',
  'CANCELLED',
  'EXPIRED',
  'REJECTED_SAFETY',
];

const ALLOCATION_STATUSES: AllocationStatus[] = [
  'OFFERED',
  'ACCEPTED',
  'AMENDMENT_REQUESTED',
  'AMENDMENT_PENDING',
  'REJECTED',
  'EXPIRED',
  'COLLECTED',
  'IN_TRANSIT',
  'RECEIVED',
  'DISTRIBUTED_REPORTED',
  'SPOILED_IN_TRANSIT',
  'QUARANTINED',
  'DISPOSED',
  'DISPUTED',
  'DONOR_NO_SHOW',
  'COLLECTOR_NO_SHOW',
  'PICKUP_FAILED',
  'CANCELLED',
  'CLOSED_REPORTED',
  'REVIEWED',
  'REALLOCATED',
];

const UNITS: UnitCode[] = ['SERVINGS', 'KG', 'TRAYS', 'PACKS'];
const REGIMES: ThermalRegime[] = ['HOT_HOLDING', 'CHILLED', 'FROZEN', 'AMBIENT'];
const CONTAMINATION: ContaminationStatus[] = [
  'NO_KNOWN_CONTAMINATION',
  'SUSPECTED',
  'UNKNOWN',
];
const CATEGORIES: FoodCategory[] = ['PREPARED_MEAL', 'PRE_PACKED', 'BAKERY_DRY', 'PRODUCE'];
const READING_SOURCES: ReadingSource[] = ['MANUAL_PROBE', 'LOGGER', 'UNAVAILABLE'];
const CUSTODY_STAGES: CustodyStage[] = [
  'DONOR_PREP',
  'PICKUP',
  'TRANSPORT',
  'HANDOVER',
  'DISTRIBUTION',
];
const EVIDENCE_STATUSES: EvidenceStatus[] = [
  'SUBMITTED',
  'UNDER_REVIEW',
  'REVIEWED',
  'NEEDS_CLARIFICATION',
  'REJECTED',
];
const VERIFICATION_STATUSES: NgoVerificationStatus[] = [
  'APPLICATION_DRAFT',
  'PENDING',
  'UNDER_REVIEW',
  'MORE_INFORMATION_REQUIRED',
  'VERIFIED',
  'REJECTED',
  'SUSPENDED',
  'REVALIDATION_REQUIRED',
];

export function asUnitCode(value: string | null | undefined): UnitCode {
  return UNITS.includes(value as UnitCode) ? (value as UnitCode) : 'SERVINGS';
}

export function asThermalRegime(value: string | null | undefined): ThermalRegime {
  return REGIMES.includes(value as ThermalRegime) ? (value as ThermalRegime) : 'AMBIENT';
}

export function asContaminationStatus(value: string | null | undefined): ContaminationStatus {
  return CONTAMINATION.includes(value as ContaminationStatus)
    ? (value as ContaminationStatus)
    : 'UNKNOWN';
}

export function asFoodCategory(value: string | null | undefined): FoodCategory {
  return CATEGORIES.includes(value as FoodCategory) ? (value as FoodCategory) : 'PREPARED_MEAL';
}

export function asReadingSource(value: string | null | undefined): ReadingSource {
  return READING_SOURCES.includes(value as ReadingSource)
    ? (value as ReadingSource)
    : 'UNAVAILABLE';
}

export function asCustodyStage(value: string): CustodyStage {
  return CUSTODY_STAGES.includes(value as CustodyStage) ? (value as CustodyStage) : 'DONOR_PREP';
}

export function asEvidenceStatus(value: string | null | undefined): EvidenceStatus {
  return EVIDENCE_STATUSES.includes(value as EvidenceStatus)
    ? (value as EvidenceStatus)
    : 'SUBMITTED';
}

export function asVerificationStatus(value: string | null | undefined): NgoVerificationStatus {
  return VERIFICATION_STATUSES.includes(value as NgoVerificationStatus)
    ? (value as NgoVerificationStatus)
    : 'APPLICATION_DRAFT';
}

export function asDonationStatus(value: string): DonationStatus {
  return DONATION_STATUSES.includes(value as DonationStatus)
    ? (value as DonationStatus)
    : 'SUBMITTED';
}

export function asAllocationStatus(value: string): AllocationStatus {
  return ALLOCATION_STATUSES.includes(value as AllocationStatus)
    ? (value as AllocationStatus)
    : 'OFFERED';
}

export function asRecipientType(value: string | null | undefined): RecipientType {
  return value === 'COMMUNITY_FRIDGE' ? 'COMMUNITY_FRIDGE' : 'NGO_SHELTER';
}

export function asRole(value: string): UserRole {
  if (value === 'ADMIN') return 'ADMIN';
  if (value === 'NGO_MEMBER' || value === 'NGO') return 'NGO_MEMBER';
  return 'DONOR';
}

export function asAuthRole(value: string): AuthRole {
  if (value === 'ADMIN') return 'ADMIN';
  if (value === 'NGO_MEMBER' || value === 'NGO') return 'NGO';
  return 'DONOR';
}

export function asTransportMode(value: string | null | undefined): TransportMode {
  if (value === 'DONOR_DELIVERY' || value === 'THIRD_PARTY' || value === 'NONE') return value;
  return 'NGO_OWN';
}

export function asDispositionCode(value: string | null | undefined): DispositionCode {
  if (
    value === 'DISTRIBUTED_TO_BENEFICIARIES' ||
    value === 'COMPOSTED' ||
    value === 'RETURNED_TO_DONOR' ||
    value === 'CARRIED_FORWARD_WITHIN_SHELF_LIFE'
  ) {
    return value;
  }
  return 'DISPOSED_ON_SITE';
}

export function traceOf(item: { quantity?: number | null; remaining?: number | null }): {
  offered: number;
  remaining: number;
} {
  const offered = typeof item.quantity === 'number' ? item.quantity : 0;
  const remaining = typeof item.remaining === 'number' ? item.remaining : offered;
  return { offered, remaining };
}
