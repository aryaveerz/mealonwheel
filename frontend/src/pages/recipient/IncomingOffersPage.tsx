import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { CheckCircle2, Clock, Lock, MapPin, XCircle } from 'lucide-react';
import { toast } from 'sonner';
import { useQueryClient } from '@tanstack/react-query';
import { apiClient } from '@/api/client';
import { useMe, useMyAllocations } from '@/api/hooks';
import { AppShell } from '@/components/layout/AppShell';
import { StatusBadge } from '@/components/common/StatusBadge';
import { ThermalBadge } from '@/components/common/ThermalBadge';
import { EmptyState, ErrorBanner, SkeletonCardList } from '@/components/common/EmptyState';
import { COPY } from '@/content/copy';
import { formatTimeIST } from '@/lib/format';
import type { Allocation } from '@/types/domain';

export function IncomingOffersPage() {
  const { data: me } = useMe();
  const { data: allocations = [], isLoading, isError, refetch } = useMyAllocations(me?.ngo_id);
  const qc = useQueryClient();
  const navigate = useNavigate();

  const [rejectingId, setRejectingId] = useState<string | null>(null);
  const [rejectReason, setRejectReason] = useState('LOGISTICS_UNAVAILABLE');
  const [amendingAlloc, setAmendingAlloc] = useState<Allocation | null>(null);
  const [amendQtys, setAmendQtys] = useState<Record<string, number>>({});

  const openOffers = allocations.filter(
    (a) => a.status === 'OFFERED' || a.status === 'AMENDMENT_REQUESTED'
  );

  const handleAccept = async (allocationId: string) => {
    try {
      await apiClient.acceptAllocation(allocationId);
      await qc.invalidateQueries();
      toast.success('Offer accepted. Exact pickup address and contact details are now unlocked.');
      navigate('/recipient/active');
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Unable to accept offer.');
    }
  };

  const handleReject = async (allocationId: string) => {
    try {
      await apiClient.rejectAllocation(allocationId, rejectReason);
      await qc.invalidateQueries();
      setRejectingId(null);
      toast.success('Offer declined. Reserved quantity released back to donor pool.');
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Unable to decline offer.');
    }
  };

  const handleSubmitAmendment = async () => {
    if (!amendingAlloc) return;
    try {
      await apiClient.proposeAmendment(
        amendingAlloc.id,
        amendingAlloc.items.map((it) => ({
          allocation_item_id: it.id,
          quantity: amendQtys[it.id] ?? it.quantity_offered,
        }))
      );
      await qc.invalidateQueries();
      setAmendingAlloc(null);
      toast.success('Partial quantity amendment proposed. Awaiting donor confirmation.');
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Amendment invalid.');
    }
  };

  return (
    <AppShell role="NGO_MEMBER">
      <div className="space-y-6">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-text-primary">Incoming Offers</h1>
          <p className="mt-1 text-sm text-text-secondary">
            Review food items, thermal state, and time window before accepting. Exact pickup address unlocks only after acceptance.
          </p>
        </div>

        {isLoading ? (
          <SkeletonCardList rows={3} />
        ) : isError ? (
          <ErrorBanner message={COPY.empty.loadError} onRetry={() => refetch()} />
        ) : openOffers.length === 0 ? (
          <EmptyState
            icon={Clock}
            title="No open offers"
            description={COPY.empty.ngoOffers}
          />
        ) : (
          <div className="space-y-4">
            {openOffers.map((alloc) => (
              <div key={alloc.id} className="space-y-4 rounded-xl border border-border-subtle bg-surface p-5">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-data text-sm font-bold text-text-primary">
                        {alloc.donation_reference}
                      </span>
                      <StatusBadge status={alloc.status} context="ALLOCATION" />
                    </div>
                    <div className="mt-1 text-xs text-text-secondary">
                      Donor: <span className="font-semibold text-text-primary">{alloc.donor_display_name}</span> ·{' '}
                      <span className="inline-flex items-center gap-1">
                        <MapPin className="h-3 w-3" />
                        Coarse locality: {alloc.coarse_area} (about {alloc.approx_distance_km} km)
                      </span>
                    </div>
                  </div>

                  <div className="text-right font-data text-xs">
                    <div className="font-semibold text-warning">
                      Respond by {formatTimeIST(alloc.response_deadline_at)}
                    </div>
                    <div className="text-[11px] text-text-muted">
                      T_total {alloc.time_feasibility.t_total_min} min
                    </div>
                  </div>
                </div>

                {/* Privacy Gate Notice */}
                <div className="flex items-center gap-2 rounded-md border border-border-subtle bg-elevated/60 px-3 py-2 text-xs text-text-secondary">
                  <Lock className="h-3.5 w-3.5 text-text-muted" />
                  <span>
                    Stage-gated privacy: Exact street address and site phone number are withheld until you click Accept.
                  </span>
                </div>

                <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                  {alloc.items.map((item) => (
                    <div
                      key={item.id}
                      className="flex items-center justify-between rounded-md border border-border-subtle bg-canvas p-3 text-xs"
                    >
                      <div>
                        <div className="font-semibold text-text-primary">{item.food_name}</div>
                        <div className="font-data text-text-secondary">
                          Offered: {item.quantity_offered} {item.unit_code}
                        </div>
                      </div>
                      <ThermalBadge regime={item.thermal_regime} />
                    </div>
                  ))}
                </div>

                {alloc.status === 'OFFERED' && (
                  <div className="flex flex-wrap items-center gap-2 pt-1">
                    <button
                      type="button"
                      onClick={() => handleAccept(alloc.id)}
                      className="inline-flex min-h-[44px] items-center gap-1.5 rounded-md bg-primary px-4 text-xs font-semibold text-primary-foreground hover:opacity-90"
                    >
                      <CheckCircle2 className="h-4 w-4" />
                      <span>Accept full allocation</span>
                    </button>

                    <button
                      type="button"
                      onClick={() => {
                        setAmendingAlloc(alloc);
                        const init: Record<string, number> = {};
                        alloc.items.forEach((it) => {
                          init[it.id] = Math.max(10, Math.floor(it.quantity_offered * 0.8));
                        });
                        setAmendQtys(init);
                      }}
                      className="inline-flex min-h-[44px] items-center rounded-md border border-border-strong bg-canvas px-4 text-xs font-semibold text-text-primary hover:bg-elevated"
                    >
                      Propose partial quantity
                    </button>

                    <button
                      type="button"
                      onClick={() => setRejectingId(alloc.id)}
                      className="inline-flex min-h-[44px] items-center gap-1.5 rounded-md border border-danger/30 bg-danger-soft px-4 text-xs font-semibold text-danger"
                    >
                      <XCircle className="h-4 w-4" />
                      <span>Decline offer</span>
                    </button>
                  </div>
                )}

                {rejectingId === alloc.id && (
                  <div className="flex flex-wrap items-center gap-2 rounded-lg border border-danger/30 bg-danger-soft/40 p-3 text-xs">
                    <select
                      aria-label="Select decline reason"
                      value={rejectReason}
                      onChange={(e) => setRejectReason(e.target.value)}
                      className="h-10 rounded-md border border-border-strong bg-surface px-3 text-xs"
                    >
                      <option value="LOGISTICS_UNAVAILABLE">No pickup capacity / driver unavailable</option>
                      <option value="CAPACITY_FULL">Intake capacity reached</option>
                      <option value="THERMAL_MISMATCH">Thermal storage temporarily unavailable</option>
                      <option value="WINDOW_TOO_TIGHT">Pickup window closes too soon</option>
                    </select>
                    <button
                      type="button"
                      onClick={() => handleReject(alloc.id)}
                      className="min-h-[40px] rounded-md bg-danger px-4 font-semibold text-white"
                    >
                      Confirm decline
                    </button>
                    <button
                      type="button"
                      onClick={() => setRejectingId(null)}
                      className="min-h-[40px] px-3 font-semibold text-text-secondary"
                    >
                      Cancel
                    </button>
                  </div>
                )}

                {amendingAlloc?.id === alloc.id && (
                  <div className="space-y-3 rounded-lg border border-warning/30 bg-warning-soft/30 p-3 text-xs">
                    <div className="font-semibold text-text-primary">Propose Partial Quantity (AMENDMENT_REQUESTED)</div>
                    {alloc.items.map((it) => (
                      <div key={it.id} className="flex items-center justify-between gap-2">
                        <span>
                          {it.food_name} (offered {it.quantity_offered})
                        </span>
                        <input
                          type="number"
                          min={0}
                          max={it.quantity_offered}
                          value={amendQtys[it.id] ?? it.quantity_offered}
                          onChange={(e) =>
                            setAmendQtys((prev) => ({ ...prev, [it.id]: Number(e.target.value) }))
                          }
                          className="font-data h-9 w-24 rounded border border-border-strong bg-surface px-2 text-center"
                        />
                      </div>
                    ))}
                    <div className="flex gap-2">
                      <button
                        type="button"
                        onClick={handleSubmitAmendment}
                        className="min-h-[38px] rounded bg-primary px-3 font-semibold text-primary-foreground"
                      >
                        Send amendment proposal
                      </button>
                      <button
                        type="button"
                        onClick={() => setAmendingAlloc(null)}
                        className="min-h-[38px] px-3 font-semibold text-text-secondary"
                      >
                        Cancel
                      </button>
                    </div>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </AppShell>
  );
}
