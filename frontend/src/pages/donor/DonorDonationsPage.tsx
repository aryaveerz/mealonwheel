import { Link } from 'react-router-dom';
import { ArrowRight, PackagePlus } from 'lucide-react';
import { useDonations } from '@/api/hooks';
import { AppShell } from '@/components/layout/AppShell';
import { StatusBadge } from '@/components/common/StatusBadge';
import { EmptyState, ErrorBanner, SkeletonCardList } from '@/components/common/EmptyState';
import { COPY } from '@/content/copy';
import { formatDateTimeIST } from '@/lib/format';

export function DonorDonationsPage() {
  const { data: donations = [], isLoading, isError, refetch } = useDonations();

  return (
    <AppShell role="DONOR">
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight text-text-primary">My Donations</h1>
            <p className="mt-1 text-sm text-text-secondary">
              Every parent batch tracks independent child allocation states and custody checkpoints.
            </p>
          </div>
          <Link
            to="/donor/create"
            className="inline-flex min-h-[42px] items-center gap-1.5 rounded-md bg-primary px-4 text-xs font-semibold text-primary-foreground"
          >
            <PackagePlus className="h-4 w-4" />
            <span>Report surplus food</span>
          </Link>
        </div>

        {isLoading ? (
          <SkeletonCardList rows={4} />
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
          <div className="overflow-x-auto rounded-xl border border-border-subtle bg-surface">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-border-subtle bg-elevated/60 text-text-muted">
                <tr>
                  <th className="px-4 py-3 font-semibold">Reference</th>
                  <th className="px-4 py-3 font-semibold">Food items</th>
                  <th className="px-4 py-3 font-semibold">Status</th>
                  <th className="px-4 py-3 font-semibold">Allocations</th>
                  <th className="px-4 py-3 font-semibold">Updated</th>
                  <th className="px-4 py-3 text-right font-semibold">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border-subtle">
                {donations.map((don) => (
                  <tr key={don.id} className="hover:bg-elevated/40">
                    <td className="font-data px-4 py-3.5 font-bold text-text-primary">{don.reference}</td>
                    <td className="px-4 py-3.5 text-text-secondary">
                      {don.items.map((i) => `${i.quantity_offered} ${i.unit_code} ${i.food_name}`).join(', ')}
                    </td>
                    <td className="px-4 py-3.5">
                      <StatusBadge status={don.status} />
                    </td>
                    <td className="font-data px-4 py-3.5 text-text-secondary">
                      {don.allocations.length} recipient(s)
                    </td>
                    <td className="font-data px-4 py-3.5 text-text-muted">
                      {formatDateTimeIST(don.updated_at)}
                    </td>
                    <td className="px-4 py-3.5 text-right">
                      <Link
                        to={`/donor/donations/${don.id}`}
                        className="inline-flex items-center gap-1 font-semibold text-primary hover:underline"
                      >
                        <span>Details</span>
                        <ArrowRight className="h-3.5 w-3.5" />
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </AppShell>
  );
}
