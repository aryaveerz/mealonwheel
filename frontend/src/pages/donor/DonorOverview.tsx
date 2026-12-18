import { Link } from 'react-router-dom';
import { ArrowRight, ClipboardCheck, Clock, Info, PackagePlus, Truck } from 'lucide-react';
import { useDonations } from '@/api/hooks';
import { AppShell } from '@/components/layout/AppShell';
import { StatusBadge } from '@/components/common/StatusBadge';
import { ThermalBadge } from '@/components/common/ThermalBadge';
import { EmptyState, ErrorBanner, SkeletonCardList } from '@/components/common/EmptyState';
import { DemoDataBadge } from '@/components/common/DemoDataBadge';
import { COPY } from '@/content/copy';
import { formatDateTimeIST } from '@/lib/format';

export function DonorOverview() {
  const { data: donations = [], isLoading, isError, refetch } = useDonations();

  const activeCount = donations.filter((d) => !['CLOSED', 'CANCELLED', 'EXPIRED'].includes(d.status)).length;
  const allAllocations = donations.flatMap((d) => d.allocations);
  const awaitingResponse = allAllocations.filter((a) => a.status === 'OFFERED').length;
  const pickupScheduled = allAllocations.filter((a) =>
    ['ACCEPTED', 'PICKUP_SCHEDULED', 'PICKUP_IN_PROGRESS', 'IN_TRANSIT'].includes(a.status)
  ).length;
  const reportedServings = allAllocations
    .filter((a) => a.status === 'DISTRIBUTION_REPORTED' || a.status === 'CLOSED_REPORTED')
    .flatMap((a) => a.items)
    .filter((i) => i.unit_code === 'SERVINGS')
    .reduce((sum, i) => sum + (i.quantity_distributed ?? 0), 0);

  return (
    <AppShell role="DONOR">
      <div className="space-y-6">
        <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight text-text-primary">Donor Overview</h1>
            <p className="mt-1 text-sm text-text-secondary">
              Report eligible unserved surplus, allocate across verified recipients, and track custody milestones.
            </p>
          </div>
          <Link
            to="/donor/create"
            className="inline-flex min-h-[46px] items-center justify-center gap-2 rounded-md bg-primary px-5 py-2.5 text-sm font-semibold text-primary-foreground shadow-sm transition-opacity hover:opacity-90"
          >
            <PackagePlus className="h-4 w-4" aria-hidden="true" />
            <span>Report surplus food</span>
          </Link>
        </div>

        {/* KPI Cards */}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-lg border border-border-subtle bg-surface p-4">
            <div className="flex items-center justify-between text-xs font-medium text-text-muted">
              <span>Active donations</span>
              <ClipboardCheck className="h-4 w-4 text-primary" aria-hidden="true" />
            </div>
            <div className="font-data mt-2 text-2xl font-bold text-text-primary">{activeCount}</div>
            <div className="mt-1 text-xs text-text-secondary">Parent surplus batches</div>
          </div>

          <div className="rounded-lg border border-border-subtle bg-surface p-4">
            <div className="flex items-center justify-between text-xs font-medium text-text-muted">
              <span>Awaiting NGO response</span>
              <Clock className="h-4 w-4 text-warning" aria-hidden="true" />
            </div>
            <div className="font-data mt-2 text-2xl font-bold text-text-primary">{awaitingResponse}</div>
            <div className="mt-1 text-xs text-text-secondary">Open child offers</div>
          </div>

          <div className="rounded-lg border border-border-subtle bg-surface p-4">
            <div className="flex items-center justify-between text-xs font-medium text-text-muted">
              <span>Accepted / in transit</span>
              <Truck className="h-4 w-4 text-cold-chain" aria-hidden="true" />
            </div>
            <div className="font-data mt-2 text-2xl font-bold text-text-primary">{pickupScheduled}</div>
            <div className="mt-1 text-xs text-text-secondary">Handover PIN active</div>
          </div>

          <div className="rounded-lg border border-border-subtle bg-surface p-4">
            <div className="flex items-center justify-between text-xs font-medium text-text-muted">
              <span>Reported servings distributed</span>
              <span title="Counts NGO-submitted distribution reports in SERVINGS only.">
                <Info className="h-4 w-4 text-text-muted" aria-hidden="true" />
              </span>
            </div>
            <div className="font-data mt-2 text-2xl font-bold text-success">{reportedServings}</div>
            <div className="mt-1 text-xs text-text-secondary">NGO-reported (SERVINGS)</div>
          </div>
        </div>

        {/* Recent Activity */}
        <section className="space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-lg font-semibold text-text-primary">Recent Donations</h2>
            <Link to="/donor/donations" className="text-xs font-semibold text-primary hover:underline">
              View all history
            </Link>
          </div>

          {isLoading ? (
            <SkeletonCardList rows={3} />
          ) : isError ? (
            <ErrorBanner message={COPY.empty.loadError} onRetry={() => refetch()} />
          ) : donations.length === 0 ? (
            <EmptyState
              icon={PackagePlus}
              title="No donations yet"
              description={COPY.empty.donor}
              actionLabel="Report surplus food"
              onAction={() => (window.location.href = '/donor/create')}
            />
          ) : (
            <div className="space-y-3">
              {donations.map((don) => (
                <div
                  key={don.id}
                  className="flex flex-col justify-between gap-4 rounded-lg border border-border-subtle bg-surface p-4 sm:flex-row sm:items-center"
                >
                  <div className="space-y-1.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-data text-sm font-bold text-text-primary">
                        {don.reference}
                      </span>
                      <StatusBadge status={don.status} />
                      {don.is_synthetic && <DemoDataBadge />}
                    </div>
                    <div className="flex flex-wrap items-center gap-2 text-xs text-text-secondary">
                      {don.items.map((item) => (
                        <span key={item.id} className="inline-flex items-center gap-1.5">
                          <span>
                            {item.quantity_offered} {item.unit_code.toLowerCase()} {item.food_name}
                          </span>
                          <ThermalBadge regime={item.thermal_regime} tempC={item.temp_at_submission_c} />
                        </span>
                      ))}
                    </div>
                    <div className="font-data text-[11px] text-text-muted">
                      Updated {formatDateTimeIST(don.updated_at)} · {don.allocations.length} allocation(s)
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    {(['MATCHABLE', 'OFFER_SENT', 'ALLOCATED', 'PARTIALLY_ALLOCATED'].includes(don.status) &&
                      don.items.some((i) => i.quantity_remaining > 0)) && (
                      <Link
                        to={`/donor/match/${don.id}`}
                        className="inline-flex min-h-[40px] items-center gap-1.5 rounded-md bg-primary px-3.5 text-xs font-semibold text-primary-foreground hover:opacity-90"
                      >
                        <span>Match & split</span>
                        <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                      </Link>
                    )}
                    <Link
                      to={`/donor/donations/${don.id}`}
                      className="inline-flex min-h-[40px] items-center rounded-md border border-border-strong bg-canvas px-3.5 text-xs font-semibold text-text-primary hover:bg-elevated"
                    >
                      View timeline
                    </Link>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </AppShell>
  );
}
