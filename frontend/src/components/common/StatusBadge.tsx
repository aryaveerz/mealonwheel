import {
  AlertTriangle,
  Ban,
  CheckCircle2,
  Clock,
  Eye,
  PackageCheck,
  ShieldAlert,
  ShieldCheck,
  Truck,
  XCircle,
} from 'lucide-react';
import { cn } from '@/lib/format';
import type {
  AllocationStatus,
  DonationStatus,
  EvidenceStatus,
  ItemSafetyStatus,
  NgoVerificationStatus,
} from '@/types/domain';

type AnyStatus =
  | NgoVerificationStatus
  | DonationStatus
  | ItemSafetyStatus
  | AllocationStatus
  | EvidenceStatus;

type Tone = 'neutral' | 'info' | 'success' | 'warning' | 'danger';

const STATUS_META: Record<string, { label: string; tone: Tone; icon: typeof Clock }> = {
  // NGO Verification (8)
  APPLICATION_DRAFT: { label: 'Application draft', tone: 'neutral', icon: Clock },
  PENDING: { label: 'Application pending', tone: 'neutral', icon: Clock },
  UNDER_REVIEW: { label: 'Under review', tone: 'info', icon: Eye },
  MORE_INFORMATION_REQUIRED: { label: 'More info requested', tone: 'warning', icon: AlertTriangle },
  VERIFIED: { label: 'Verified NGO', tone: 'success', icon: ShieldCheck },
  REJECTED: { label: 'Declined', tone: 'danger', icon: XCircle },
  SUSPENDED: { label: 'Temporarily suspended', tone: 'danger', icon: Ban },
  REVALIDATION_REQUIRED: { label: 'Revalidation due', tone: 'warning', icon: AlertTriangle },

  // Donation & Item Safety (10 + 4)
  DRAFT: { label: 'Draft', tone: 'neutral', icon: Clock },
  SUBMITTED: { label: 'Submitted', tone: 'info', icon: Clock },
  ELIGIBILITY_REVIEW: { label: 'Eligibility check', tone: 'warning', icon: ShieldAlert },
  PARTIALLY_EXPIRED: { label: 'Partially expired', tone: 'warning', icon: Clock },
  MATCHABLE: { label: 'Ready to match', tone: 'info', icon: CheckCircle2 },
  OFFER_SENT: { label: 'Offer sent', tone: 'info', icon: Clock },
  ALLOCATED: { label: 'Allocated', tone: 'info', icon: PackageCheck },
  PARTIALLY_ALLOCATED: { label: 'Partially allocated', tone: 'warning', icon: PackageCheck },
  FULLY_ALLOCATED: { label: 'Fully allocated', tone: 'success', icon: PackageCheck },
  PARTIALLY_COLLECTED: { label: 'Partially collected', tone: 'warning', icon: PackageCheck },
  IN_TRANSIT: { label: 'In transit', tone: 'info', icon: Truck },
  DELIVERED_TO_NGO: { label: 'Delivered to NGO', tone: 'success', icon: CheckCircle2 },
  COMPLETED: { label: 'Completed', tone: 'success', icon: CheckCircle2 },
  CLOSED: { label: 'Closed', tone: 'neutral', icon: CheckCircle2 },
  EXPIRED: { label: 'Expired', tone: 'danger', icon: Clock },
  CANCELLED: { label: 'Cancelled', tone: 'neutral', icon: Ban },
  REJECTED_SAFETY: { label: 'Safety blocked', tone: 'danger', icon: ShieldAlert },
  ELIGIBLE_FOR_MATCHING: { label: 'Eligible', tone: 'success', icon: CheckCircle2 },
  NEEDS_HUMAN_REVIEW: { label: 'Needs safety review', tone: 'warning', icon: ShieldAlert },
  INELIGIBLE: { label: 'Ineligible', tone: 'danger', icon: Ban },

  // Allocation & Chain of Custody (all backend states)
  OFFERED: { label: 'Awaiting NGO response', tone: 'warning', icon: Clock },
  AMENDMENT_REQUESTED: { label: 'Amendment requested', tone: 'warning', icon: AlertTriangle },
  AMENDMENT_PENDING: { label: 'Amendment pending', tone: 'warning', icon: AlertTriangle },
  ACCEPTED: { label: 'Accepted by NGO', tone: 'info', icon: CheckCircle2 },
  PICKUP_SCHEDULED: { label: 'Pickup scheduled', tone: 'info', icon: Clock },
  PICKUP_IN_PROGRESS: { label: 'Pickup in progress', tone: 'info', icon: Truck },
  COLLECTED: { label: 'Collection recorded', tone: 'success', icon: PackageCheck },
  RECEIVED: { label: 'Receipt confirmed by NGO', tone: 'success', icon: CheckCircle2 },
  DISTRIBUTION_REPORTED: { label: 'Distribution reported by NGO', tone: 'success', icon: CheckCircle2 },
  DISTRIBUTED_REPORTED: { label: 'Distribution reported by NGO', tone: 'success', icon: CheckCircle2 },
  CLOSED_REPORTED: { label: 'Report reviewed by Admin', tone: 'success', icon: ShieldCheck },
  PICKUP_FAILED: { label: 'Pickup not completed', tone: 'danger', icon: AlertTriangle },
  DONOR_NO_SHOW: { label: 'Donor no-show', tone: 'danger', icon: AlertTriangle },
  COLLECTOR_NO_SHOW: { label: 'Collector no-show', tone: 'danger', icon: AlertTriangle },
  FOOD_REJECTED: { label: 'Rejected at handover', tone: 'danger', icon: XCircle },
  SPOILED_IN_TRANSIT: { label: 'Spoiled in transit', tone: 'danger', icon: ShieldAlert },
  QUARANTINED: { label: 'Quarantined', tone: 'danger', icon: ShieldAlert },
  DISPUTED: { label: 'Handover disputed', tone: 'danger', icon: AlertTriangle },
  DISPOSED: { label: 'Verified disposed', tone: 'neutral', icon: Ban },
  REALLOCATED: { label: 'Reallocated', tone: 'neutral', icon: PackageCheck },

  // Evidence Review
  REVIEWED: { label: 'Report reviewed by Admin', tone: 'success', icon: ShieldCheck },
  NEEDS_CLARIFICATION: { label: 'Clarification needed', tone: 'warning', icon: AlertTriangle },
};

const TONE_CLASSES: Record<Tone, string> = {
  neutral: 'bg-elevated text-text-secondary border-border-subtle',
  info: 'bg-cold-chain-soft text-cold-chain border-cold-chain/25',
  success: 'bg-success-soft text-success border-success/25',
  warning: 'bg-warning-soft text-warning border-warning/30',
  danger: 'bg-danger-soft text-danger border-danger/30',
};

export function StatusBadge({
  status,
  context,
  className,
}: {
  status: AnyStatus;
  context?: 'NGO' | 'ALLOCATION' | 'EVIDENCE';
  className?: string;
}) {
  let meta = STATUS_META[status] ?? {
    label: status.replace(/_/g, ' '),
    tone: 'neutral' as Tone,
    icon: Clock,
  };

  if (status === 'REJECTED' && context === 'ALLOCATION') {
    meta = { label: 'Declined by NGO', tone: 'neutral', icon: XCircle };
  } else if (status === 'REJECTED' && context === 'NGO') {
    meta = { label: 'Application declined', tone: 'danger', icon: XCircle };
  } else if (status === 'EXPIRED' && context === 'ALLOCATION') {
    meta = { label: 'Offer expired', tone: 'danger', icon: Clock };
  }

  const Icon = meta.icon;

  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-semibold leading-tight whitespace-nowrap',
        TONE_CLASSES[meta.tone],
        className
      )}
    >
      <Icon className="h-3 w-3 shrink-0" aria-hidden="true" />
      <span>{meta.label}</span>
    </span>
  );
}
