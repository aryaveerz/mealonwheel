import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ArrowRight, Ban, CheckCircle2, FileText, History, XCircle } from 'lucide-react';
import { toast } from 'sonner';
import { useQueryClient } from '@tanstack/react-query';
import { apiClient } from '@/api/client';
import { QUERY_KEYS, useDonation, useDonationAuditLogs } from '@/api/hooks';
import { AppShell } from '@/components/layout/AppShell';
import { StatusBadge } from '@/components/common/StatusBadge';
import { ThermalBadge } from '@/components/common/ThermalBadge';
import { CustodyTimeline } from '@/components/common/CustodyTimeline';
import { HandoverPinQrCard } from '@/components/common/HandoverPinQr';
import { AuditDrawer } from '@/components/common/AuditDrawer';
import { DemoDataBadge } from '@/components/common/DemoDataBadge';
import { ErrorBanner, SkeletonCardList } from '@/components/common/EmptyState';
import { COPY } from '@/content/copy';
import { formatDateTimeIST } from '@/lib/format';

export function DonorDonationDetailPage() {
  const { donationId = 'don-demo-0001' } = useParams();
  const qc = useQueryClient();
  const { data: donation, isLoading, isError, refetch } = useDonation(donationId);
  const { data: auditLogs = [] } = useDonationAuditLogs(donationId);
  const [drawerOpen, setDrawerOpen] = useState(false);

  const handleAmendment = async (allocationId: string, approve: boolean) => {
    try {
      await apiClient.confirmAmendment(allocationId, approve);
      await qc.invalidateQueries({ queryKey: QUERY_KEYS.donation(donationId) });
      await qc.invalidateQueries({ queryKey: QUERY_KEYS.donationAuditLogs(donationId) });
      toast.success(approve ? 'Partial amendment confirmed.' : 'Amendment declined; quantity released.');
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Unable to process amendment.');
    }
  };

  const handleCancelDonation = async () => {
    if (!donation) return;
    try {
      await apiClient.cancelDonation(donation.id, 'Cancelled by donor from detail screen');
      await qc.invalidateQueries({ queryKey: QUERY_KEYS.donation(donation.id) });
      await qc.invalidateQueries({ queryKey: QUERY_KEYS.donations });
      await qc.invalidateQueries({ queryKey: QUERY_KEYS.donationAuditLogs(donation.id) });
      toast.success('Donation cancelled and uncollected reservations released.');
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Cancellation blocked.');
    }
  };

  if (isLoading) {
    return (
      <AppShell role="DONOR">
        <SkeletonCardList rows={3} />
      </AppShell>
    );
  }

  if (isError || !donation) {
    return (
      <AppShell role="DONOR">
        <ErrorBanner message={COPY.empty.loadError} onRetry={() => refetch()} />
      </AppShell>
    );
  }

  const relevantIds = new Set<string>([donation.id, donation.reference]);
  for (const alloc of donation.allocations) {
    relevantIds.add(alloc.id);
    if (alloc.distribution_report) relevantIds.add(alloc.distribution_report.id);
  }
  const relevantLogs = auditLogs.filter((l) => relevantIds.has(l.entity_id));

  return (
    <AppShell role="DONOR">
      <div className="space-y-6">
        <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="font-data text-2xl font-bold text-text-primary">{donation.reference}</h1>
              <StatusBadge status={donation.status} />
              {donation.is_synthetic && <DemoDataBadge />}
            </div>
            <p className="mt-1 text-xs text-text-secondary">
              {donation.pickup_location.label} · Ready {formatDateTimeIST(donation.pickup_ready_at)}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {(['MATCHABLE', 'OFFER_SENT', 'ALLOCATED', 'PARTIALLY_ALLOCATED'].includes(donation.status) &&
              donation.items.some((i) => i.quantity_remaining > 0)) && (
              <Link
                to={`/donor/match/${donation.id}`}
                className="inline-flex min-h-[42px] items-center gap-1.5 rounded-md bg-primary px-4 text-xs font-semibold text-primary-foreground"
              >
                <span>Allocate remaining quantity</span>
                <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            )}
            <button
              type="button"
              onClick={() => setDrawerOpen(true)}
              className="inline-flex min-h-[42px] items-center gap-1.5 rounded-md border border-border-strong bg-surface px-3.5 text-xs font-semibold hover:bg-elevated"
            >
              <History className="h-4 w-4" />
              <span>Audit timeline</span>
            </button>
            {!['CANCELLED', 'CLOSED', 'REJECTED_SAFETY'].includes(donation.status) && (
              <button
                type="button"
                onClick={handleCancelDonation}
                className="inline-flex min-h-[42px] items-center gap-1.5 rounded-md border border-danger/30 bg-danger-soft px-3.5 text-xs font-semibold text-danger"
              >
                <Ban className="h-3.5 w-3.5" />
                <span>Cancel batch</span>
              </button>
            )}
          </div>
        </div>

        {/* Item Balances */}
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          {donation.items.map((item) => (
            <div key={item.id} className="rounded-lg border border-border-subtle bg-surface p-4">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="text-sm font-semibold text-text-primary">{item.food_name}</div>
                  <div className="font-data mt-0.5 text-xs text-text-secondary">
                    Offered: {item.quantity_offered} · Unallocated: {item.quantity_remaining}{' '}
                    {item.unit_code}
                  </div>
                </div>
                <ThermalBadge regime={item.thermal_regime} tempC={item.temp_at_submission_c} />
              </div>
              <div className="mt-2.5 flex items-center justify-between">
                <StatusBadge status={item.safety_status} />
                <span className="font-data text-[10px] text-text-muted">
                  Safe until {formatDateTimeIST(item.last_suitable_consumption_time)}
                </span>
              </div>
            </div>
          ))}
        </div>

        {/* Child Allocations */}
        <section className="space-y-4">
          <h2 className="text-lg font-semibold text-text-primary">
            Child Allocations ({donation.allocations.length})
          </h2>

          {donation.allocations.length === 0 ? (
            <div className="rounded-lg border border-dashed border-border-strong bg-surface p-6 text-center text-sm text-text-secondary">
              No allocations dispatched yet. Use <strong>Allocate remaining quantity</strong> to match verified recipients.
            </div>
          ) : (
            donation.allocations.map((alloc) => (
              <div key={alloc.id} className="space-y-4 rounded-xl border border-border-subtle bg-surface p-5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="text-base font-semibold text-text-primary">{alloc.ngo_name}</h3>
                    <span className="rounded bg-elevated px-2 py-0.5 text-[10px] font-semibold text-text-secondary">
                      {alloc.recipient_type}
                    </span>
                    <StatusBadge status={alloc.status} context="ALLOCATION" />
                  </div>
                  <span className="font-data text-xs text-text-muted">
                    T_total {alloc.time_feasibility.t_total_min} min · {alloc.approx_distance_km} km
                  </span>
                </div>

                {/* Per-item quantities */}
                <div className="flex flex-wrap gap-2">
                  {alloc.items.map((it) => (
                    <div
                      key={it.id}
                      className="font-data rounded-md border border-border-subtle bg-canvas px-3 py-1.5 text-xs"
                    >
                      <span className="font-semibold text-text-primary">{it.food_name}:</span>{' '}
                      Offered {it.quantity_offered}
                      {it.quantity_collected !== undefined ? ` · Collected ${it.quantity_collected}` : ''}
                      {it.quantity_received !== undefined ? ` · Received ${it.quantity_received}` : ''}
                      {it.quantity_distributed !== undefined
                        ? ` · Reported distributed ${it.quantity_distributed}`
                        : ''}{' '}
                      {it.unit_code}
                    </div>
                  ))}
                </div>

                {alloc.status === 'AMENDMENT_REQUESTED' && (
                  <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-warning/30 bg-warning-soft/40 p-3 text-xs">
                    <span>
                      NGO proposed a partial quantity amendment. Confirm to lock adjusted share and
                      release delta back to your available pool.
                    </span>
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => handleAmendment(alloc.id, true)}
                        className="inline-flex min-h-[38px] items-center gap-1 rounded bg-primary px-3 font-semibold text-primary-foreground"
                      >
                        <CheckCircle2 className="h-3.5 w-3.5" />
                        <span>Confirm Amendment</span>
                      </button>
                      <button
                        type="button"
                        onClick={() => handleAmendment(alloc.id, false)}
                        className="inline-flex min-h-[38px] items-center gap-1 rounded border border-danger/30 bg-surface px-3 font-semibold text-danger"
                      >
                        <XCircle className="h-3.5 w-3.5" />
                        <span>Decline</span>
                      </button>
                    </div>
                  </div>
                )}

                {['ACCEPTED', 'PICKUP_SCHEDULED', 'PICKUP_IN_PROGRESS'].includes(alloc.status) && (
                  <HandoverPinQrCard
                    allocationId={alloc.id}
                    pin={alloc.handover_pin}
                    collectorToken={alloc.collector_token}
                    ngoName={alloc.ngo_name}
                  />
                )}

                {alloc.rejection_reason && (
                  <div className="rounded bg-elevated p-3 text-xs text-text-secondary">
                    Rejection reason: {alloc.rejection_reason}
                  </div>
                )}

                {alloc.distribution_report && (
                  <div className="rounded-lg border border-success/30 bg-success-soft/30 p-3.5 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="inline-flex items-center gap-1.5 font-semibold text-success">
                        <FileText className="h-4 w-4" />
                        <span>
                          {alloc.distribution_report.recipient_type === 'COMMUNITY_FRIDGE'
                            ? 'Community Fridge Stock-In / Clearance Report'
                            : 'NGO-Submitted Distribution Report'}
                        </span>
                      </div>
                      <StatusBadge status={alloc.distribution_report.evidence_status} context="EVIDENCE" />
                    </div>
                    <p className="mt-1.5 text-text-primary">{alloc.distribution_report.description}</p>
                    <div className="mt-1.5 flex flex-wrap items-center gap-2 text-[11px] text-text-secondary">
                      <span>Area: {alloc.distribution_report.distribution_area}</span>
                      <span>·</span>
                      <span>{alloc.distribution_report.evidence_label}</span>
                    </div>
                  </div>
                )}

                <CustodyTimeline checkpoints={alloc.custody_checkpoints} />
              </div>
            ))
          )}
        </section>
      </div>

      <AuditDrawer
        open={drawerOpen}
        onClose={() => setDrawerOpen(false)}
        title={`Audit Trail · ${donation.reference}`}
        logs={relevantLogs}
      />
    </AppShell>
  );
}
