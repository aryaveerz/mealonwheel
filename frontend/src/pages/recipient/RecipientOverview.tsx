import { Link } from 'react-router-dom';
import { ArrowRight, Bell, CheckCircle2, FileCheck2, Gauge, Refrigerator, ShieldCheck, Truck } from 'lucide-react';
import { useMe, useMyAllocations, useMyNgo } from '@/api/hooks';
import { AppShell } from '@/components/layout/AppShell';
import { StatusBadge } from '@/components/common/StatusBadge';
import { ErrorBanner, SkeletonCardList } from '@/components/common/EmptyState';
import { COPY } from '@/content/copy';
import { formatTimeIST } from '@/lib/format';

export function RecipientOverview() {
  const { data: me } = useMe();
  const { data: allocations = [], isLoading, isError, refetch } = useMyAllocations(me?.ngo_id);
  const { data: myOrg } = useMyNgo();
  const newOffers = allocations.filter((a) => a.status === 'OFFERED');
  const activePickups = allocations.filter((a) =>
    ['ACCEPTED', 'PICKUP_SCHEDULED', 'PICKUP_IN_PROGRESS', 'IN_TRANSIT', 'COLLECTED'].includes(a.status)
  );
  const pendingReports = allocations.filter((a) => a.status === 'RECEIVED');
  const completedReports = allocations.filter(
    (a) => a.status === 'DISTRIBUTION_REPORTED' || a.status === 'CLOSED_REPORTED'
  );

  return (
    <AppShell role="NGO_MEMBER">
      <div className="space-y-6">
        <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="text-2xl font-semibold tracking-tight text-text-primary">
                {myOrg?.display_name || me?.organization_name || 'Recipient Overview'}
              </h1>
              <span className="inline-flex items-center gap-1 rounded-full bg-primary-soft px-2.5 py-0.5 text-xs font-semibold text-primary">
                {myOrg?.recipient_type === 'COMMUNITY_FRIDGE' ? (
                  <Refrigerator className="h-3.5 w-3.5" />
                ) : (
                  <ShieldCheck className="h-3.5 w-3.5" />
                )}
                <span>{myOrg?.recipient_type || me?.recipient_type || 'NGO_SHELTER'}</span>
              </span>
              {myOrg && <StatusBadge status={myOrg.verification_status} context="NGO" />}
            </div>
            <p className="mt-1 text-sm text-text-secondary">
              Manage live intake capacity, respond to matched offers, verify pickup PINs, and log 5-stage custody.
            </p>
          </div>

          <Link
            to="/recipient/capacity"
            className="inline-flex min-h-[44px] items-center gap-2 rounded-md border border-border-strong bg-surface px-4 text-xs font-semibold text-text-primary hover:bg-elevated"
          >
            <Gauge className="h-4 w-4 text-primary" />
            <span>Update live capacity</span>
          </Link>
        </div>

        {/* Metrics */}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Link to="/recipient/offers" className="rounded-lg border border-border-subtle bg-surface p-4 hover:border-primary/40">
            <div className="flex items-center justify-between text-xs font-medium text-text-muted">
              <span>New offers awaiting response</span>
              <Bell className="h-4 w-4 text-warning" />
            </div>
            <div className="font-data mt-2 text-2xl font-bold text-text-primary">{newOffers.length}</div>
          </Link>

          <Link to="/recipient/active" className="rounded-lg border border-border-subtle bg-surface p-4 hover:border-primary/40">
            <div className="flex items-center justify-between text-xs font-medium text-text-muted">
              <span>Active pickups & transit</span>
              <Truck className="h-4 w-4 text-cold-chain" />
            </div>
            <div className="font-data mt-2 text-2xl font-bold text-text-primary">{activePickups.length}</div>
          </Link>

          <Link to="/recipient/reports" className="rounded-lg border border-border-subtle bg-surface p-4 hover:border-primary/40">
            <div className="flex items-center justify-between text-xs font-medium text-text-muted">
              <span>Pending distribution reports</span>
              <FileCheck2 className="h-4 w-4 text-primary" />
            </div>
            <div className="font-data mt-2 text-2xl font-bold text-text-primary">{pendingReports.length}</div>
          </Link>

          <div className="rounded-lg border border-border-subtle bg-surface p-4">
            <div className="flex items-center justify-between text-xs font-medium text-text-muted">
              <span>Submitted reports</span>
              <CheckCircle2 className="h-4 w-4 text-success" />
            </div>
            <div className="font-data mt-2 text-2xl font-bold text-success">{completedReports.length}</div>
          </div>
        </div>

        {/* Live Capacity Summary */}
        {myOrg && (
          <div className="rounded-xl border border-border-subtle bg-surface p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-base font-semibold text-text-primary">Current Availability Snapshot</h2>
              <span className="font-data text-xs text-text-muted">
                Updated {formatTimeIST(myOrg.last_availability_updated_at)}
              </span>
            </div>
            <div className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-4 font-data text-xs">
              <div className="rounded-md bg-canvas p-3">
                <div className="text-[11px] text-text-muted">Available capacity</div>
                <div className="mt-1 text-lg font-bold text-primary">
                  {myOrg.available_intake_capacity} {myOrg.unit_code}
                </div>
              </div>
              <div className="rounded-md bg-canvas p-3">
                <div className="text-[11px] text-text-muted">Current demand</div>
                <div className="mt-1 text-lg font-bold text-text-primary">
                  {myOrg.current_demand} {myOrg.unit_code}
                </div>
              </div>
              <div className="rounded-md bg-canvas p-3">
                <div className="text-[11px] text-text-muted">Minimum offer</div>
                <div className="mt-1 text-lg font-bold text-warning">
                  {myOrg.minimum_quantity} {myOrg.unit_code}
                </div>
              </div>
              <div className="rounded-md bg-canvas p-3">
                <div className="text-[11px] text-text-muted">Thermal support</div>
                <div className="mt-1 font-sans text-xs font-semibold text-text-primary">
                  {myOrg.storage_capability.hot_holding ? 'Hot + ' : ''}
                  {myOrg.storage_capability.cold_storage ? 'Chilled' : 'Ambient'}
                </div>
              </div>
            </div>
          </div>
        )}

        {/* Recent Offers / Allocations */}
        {isLoading ? (
          <SkeletonCardList rows={3} />
        ) : isError ? (
          <ErrorBanner message={COPY.empty.loadError} onRetry={() => refetch()} />
        ) : (
          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold text-text-primary">Recent Allocation Activity</h2>
              <Link to="/recipient/offers" className="inline-flex items-center gap-1 text-xs font-semibold text-primary hover:underline">
                <span>Manage offers</span>
                <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </div>
            {allocations.length === 0 ? (
              <div className="rounded-lg border border-dashed border-border-strong bg-surface p-6 text-center text-sm text-text-secondary">
                {COPY.empty.ngoOffers}
              </div>
            ) : (
              allocations.slice(0, 4).map((alloc) => (
                <div
                  key={alloc.id}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border-subtle bg-surface p-4 text-xs"
                >
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-data font-bold text-text-primary">{alloc.donation_reference}</span>
                      <StatusBadge status={alloc.status} context="ALLOCATION" />
                    </div>
                    <div className="mt-1 text-text-secondary">
                      From {alloc.donor_display_name} · {alloc.items.map((i) => `${i.quantity_offered} ${i.food_name}`).join(', ')}
                    </div>
                  </div>
                  <Link
                    to={alloc.status === 'OFFERED' ? '/recipient/offers' : '/recipient/active'}
                    className="inline-flex min-h-[38px] items-center rounded-md border border-border-strong bg-canvas px-3 font-semibold hover:bg-elevated"
                  >
                    Open workflow
                  </Link>
                </div>
              ))
            )}
          </div>
        )}
      </div>
    </AppShell>
  );
}
