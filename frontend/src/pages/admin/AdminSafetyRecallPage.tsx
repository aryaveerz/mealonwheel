import { useState } from 'react';
import { ShieldAlert, Trash2 } from 'lucide-react';
import { toast } from 'sonner';
import { useQueryClient } from '@tanstack/react-query';
import { apiClient } from '@/api/client';
import { useDonations } from '@/api/hooks';
import { AppShell } from '@/components/layout/AppShell';
import { StatusBadge } from '@/components/common/StatusBadge';
import type { DispositionCode } from '@/types/domain';

export function AdminSafetyRecallPage() {
  const { data: donations = [] } = useDonations();
  const qc = useQueryClient();
  const [reason, setReason] = useState('');
  const [busyId, setBusyId] = useState<string | null>(null);

  const reviewQueue = donations.filter((d) => d.status === 'ELIGIBILITY_REVIEW');
  const spoiledAllocs = donations
    .flatMap((d) => d.allocations)
    .filter((a) =>
      ['SPOILED_IN_TRANSIT', 'QUARANTINED', 'FOOD_REJECTED', 'DISPUTED'].includes(a.status)
    );

  const handleSafetyDecision = async (donationId: string, approve: boolean) => {
    const note =
      reason.trim() || (approve ? 'Verified handling details with donor' : 'Blocked on safety grounds');
    setBusyId(donationId);
    try {
      await apiClient.approveSafetyReview(donationId, approve, note);
      await qc.invalidateQueries();
      setReason('');
      toast.success(approve ? 'Approved to MATCHABLE.' : 'Blocked as REJECTED_SAFETY.');
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Unable to record safety review.');
    } finally {
      setBusyId(null);
    }
  };

  const handleRecallFreeze = async (donationId: string) => {
    if (reason.trim().length < 3) {
      toast.error('Provide a mandatory recall reason before freezing active allocations.');
      return;
    }
    setBusyId(donationId);
    try {
      await apiClient.triggerRecallFreeze(donationId, reason.trim());
      await qc.invalidateQueries();
      setReason('');
      toast.warning('Recall quarantine freeze applied across all active child allocations.');
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Unable to trigger recall freeze.');
    } finally {
      setBusyId(null);
    }
  };

  const handleVerifyDisposal = async (allocationId: string, code: DispositionCode) => {
    setBusyId(allocationId);
    try {
      await apiClient.verifySpoiledDisposal(
        allocationId,
        code,
        'Admin verified safe disposal witness record'
      );
      await qc.invalidateQueries();
      toast.success('Marked DISPOSED.');
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Unable to verify disposal.');
    } finally {
      setBusyId(null);
    }
  };

  return (
    <AppShell role="ADMIN">
      <div className="space-y-6">
        <div>
          <h1 className="text-2xl font-semibold text-text-primary">
            Food-Safety Review, Recall Freeze & Verified Disposal
          </h1>
          <p className="mt-1 text-sm text-text-secondary">
            Manage flagged ELIGIBILITY_REVIEW donations, trigger post-dispatch recalls, and close
            quarantined food with DISPOSED records.
          </p>
        </div>

        <div className="space-y-3 rounded-xl border border-border-subtle bg-surface p-5">
          <label className="block text-xs font-semibold">
            Mandatory Admin Reason (applies to safety/recall actions below)
          </label>
          <input
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            placeholder="e.g., Donor confirmed probe failure or reported post-dispatch contamination..."
            className="h-10 w-full rounded-md border border-border-strong bg-canvas px-3 text-xs"
          />
        </div>

        {/* Eligibility Review Queue */}
        <section className="space-y-3">
          <h2 className="text-base font-semibold text-text-primary">
            Human Safety Review Queue ({reviewQueue.length})
          </h2>
          {reviewQueue.length === 0 ? (
            <div className="rounded-lg border border-dashed border-border-strong bg-surface p-5 text-xs text-text-muted">
              No donations currently pending ELIGIBILITY_REVIEW.
            </div>
          ) : (
            reviewQueue.map((don) => (
              <div
                key={don.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-warning/30 bg-surface p-4 text-xs"
              >
                <div>
                  <span className="font-data font-bold">{don.reference}</span> · {don.donor_display_name}
                  <div className="mt-1 text-text-secondary">
                    {don.items.map((i) => `${i.food_name}: ${i.safety_reasons.join('; ')}`).join(' | ')}
                  </div>
                </div>
                <div className="flex gap-2">
                  <button
                    type="button"
                    disabled={busyId === don.id}
                    onClick={() => handleSafetyDecision(don.id, true)}
                    className="min-h-[38px] rounded bg-primary px-3 font-semibold text-primary-foreground disabled:opacity-60"
                  >
                    Approve MATCHABLE
                  </button>
                  <button
                    type="button"
                    disabled={busyId === don.id}
                    onClick={() => handleSafetyDecision(don.id, false)}
                    className="min-h-[38px] rounded bg-danger px-3 font-semibold text-white disabled:opacity-60"
                  >
                    Block REJECTED_SAFETY
                  </button>
                </div>
              </div>
            ))
          )}
        </section>

        {/* Spoiled / Quarantine Disposal Queue */}
        <section className="space-y-3">
          <h2 className="text-base font-semibold text-text-primary">
            Quarantined / Spoiled Offers Awaiting Verified Disposal ({spoiledAllocs.length})
          </h2>
          {spoiledAllocs.length === 0 ? (
            <div className="rounded-lg border border-dashed border-border-strong bg-surface p-5 text-xs text-text-muted">
              No spoiled or quarantined allocations awaiting disposal.
            </div>
          ) : (
            spoiledAllocs.map((alloc) => (
              <div
                key={alloc.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-danger/30 bg-surface p-4 text-xs"
              >
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-data font-bold">{alloc.donation_reference}</span>
                    <StatusBadge status={alloc.status} context="ALLOCATION" />
                  </div>
                  <div className="mt-1 text-text-secondary">
                    {alloc.ngo_name} · {alloc.discrepancy_note || 'Cold-chain breach flagged'}
                  </div>
                </div>
                <button
                  type="button"
                  disabled={busyId === alloc.id}
                  onClick={() => handleVerifyDisposal(alloc.id, 'DISPOSED_ON_SITE')}
                  className="inline-flex min-h-[38px] items-center gap-1.5 rounded bg-danger px-3 font-semibold text-white disabled:opacity-60"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                  <span>Verify DISPOSED_ON_SITE</span>
                </button>
              </div>
            ))
          )}
        </section>

        {/* Active Donations Recall Trigger */}
        <section className="space-y-3">
          <h2 className="text-base font-semibold text-text-primary">
            Post-Dispatch Recall / Quarantine Control
          </h2>
          {donations
            .filter((d) => !['CANCELLED', 'REJECTED_SAFETY', 'CLOSED'].includes(d.status))
            .map((don) => (
              <div
                key={don.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border-subtle bg-surface p-4 text-xs"
              >
                <div className="flex items-center gap-2">
                  <span className="font-data font-bold">{don.reference}</span>
                  <StatusBadge status={don.status} />
                  <span className="text-text-secondary">{don.allocations.length} allocation(s)</span>
                </div>
                <button
                  type="button"
                  disabled={busyId === don.id}
                  onClick={() => handleRecallFreeze(don.id)}
                  className="inline-flex min-h-[38px] items-center gap-1.5 rounded border border-danger/40 bg-danger-soft px-3 font-semibold text-danger disabled:opacity-60"
                >
                  <ShieldAlert className="h-3.5 w-3.5" />
                  <span>Trigger Recall Freeze</span>
                </button>
              </div>
            ))}
        </section>
      </div>
    </AppShell>
  );
}
