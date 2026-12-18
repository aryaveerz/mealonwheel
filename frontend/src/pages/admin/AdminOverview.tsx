import { Link } from 'react-router-dom';
import { Activity, AlertTriangle, ArrowRight, Cpu, ShieldCheck } from 'lucide-react';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { useAdminOverview, useOpsSummary } from '@/api/hooks';
import { AppShell } from '@/components/layout/AppShell';
import { DemoDataBadge } from '@/components/common/DemoDataBadge';

export function AdminOverview() {
  const { data: overview, isLoading, isError } = useAdminOverview();
  const { data: opsSummary } = useOpsSummary();

  const funnels = overview?.funnels_by_unit ?? [];
  const primaryFunnel = funnels.find((row) => row.unit_code === 'SERVINGS') ?? funnels[0];
  const chartData = primaryFunnel
    ? [
        { stage: 'Offered', quantity: primaryFunnel.offered },
        { stage: 'Allocated', quantity: primaryFunnel.allocated },
        { stage: 'Received', quantity: primaryFunnel.received },
        { stage: 'Reported', quantity: primaryFunnel.distributed_reported },
      ]
    : [];

  return (
    <AppShell role="ADMIN">
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight text-text-primary">
              Operations Overview
            </h1>
            <p className="mt-1 text-sm text-text-secondary">
              Prioritises operator actions: recipient verification, P0/P1 exceptions, and
              unit-separated lifecycle reconciliation.
            </p>
          </div>
          <DemoDataBadge />
        </div>

        {isError && (
          <div className="rounded-lg border border-danger/30 bg-danger-soft/40 p-3 text-xs text-danger">
            Overview metrics could not be loaded. Refresh the page to try again.
          </div>
        )}

        {/* Action-oriented KPIs */}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Link
            to="/admin/exceptions"
            className="rounded-lg border border-danger/30 bg-surface p-4 hover:bg-elevated/40"
          >
            <div className="flex items-center justify-between text-xs font-medium text-danger">
              <span>Open P0/P1 exceptions</span>
              <AlertTriangle className="h-4 w-4" />
            </div>
            <div className="font-data mt-2 text-2xl font-bold text-text-primary">
              {isLoading ? '...' : (overview?.open_exceptions ?? 0)}
            </div>
            <div className="mt-1 text-xs text-text-secondary">
              {overview?.p0_open_exceptions ?? 0} P0 critical
            </div>
          </Link>

          <Link
            to="/admin/verification"
            className="rounded-lg border border-border-subtle bg-surface p-4 hover:border-primary/40"
          >
            <div className="flex items-center justify-between text-xs font-medium text-text-muted">
              <span>NGOs awaiting review</span>
              <ShieldCheck className="h-4 w-4 text-warning" />
            </div>
            <div className="font-data mt-2 text-2xl font-bold text-text-primary">
              {isLoading ? '...' : (overview?.pending_verifications ?? 0)}
            </div>
            <div className="mt-1 text-xs text-text-secondary">Pending or under review</div>
          </Link>

          <Link
            to="/admin/donations"
            className="rounded-lg border border-border-subtle bg-surface p-4 hover:border-primary/40"
          >
            <div className="flex items-center justify-between text-xs font-medium text-text-muted">
              <span>Donations tracked</span>
              <Activity className="h-4 w-4 text-primary" />
            </div>
            <div className="font-data mt-2 text-2xl font-bold text-text-primary">
              {isLoading ? '...' : (overview?.total_donations ?? 0)}
            </div>
            <div className="mt-1 text-xs text-text-secondary">
              {overview?.total_allocations ?? 0} child allocation(s)
            </div>
          </Link>

          <Link
            to="/admin/reports"
            className="rounded-lg border border-border-subtle bg-surface p-4 hover:border-primary/40"
          >
            <div className="flex items-center justify-between text-xs font-medium text-text-muted">
              <span>Evidence review</span>
              <ArrowRight className="h-4 w-4 text-primary" />
            </div>
            <div className="font-data mt-2 text-2xl font-bold text-text-primary">
              {overview?.total_allocations ?? 0}
            </div>
            <div className="mt-1 text-xs text-text-secondary">Allocations tracked to report</div>
          </Link>
        </div>

        {/* Ops Summary AI Digest Card */}
        {opsSummary && (
          <div className="rounded-xl border border-dashed border-primary/40 bg-surface p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-sm font-semibold text-text-primary">
                <Cpu className="h-4 w-4 text-primary" />
                <span>Operations Digest (AI-assisted)</span>
              </div>
              <span className="rounded bg-elevated px-2 py-0.5 text-[10px] font-semibold text-text-muted">
                Human review required. AI summary only.
              </span>
            </div>
            {opsSummary.is_fallback && (
              <p className="mt-2 rounded border border-warning/30 bg-warning-soft/40 px-2.5 py-1.5 text-[11px] text-warning">
                AI digest unavailable. Showing deterministic fallback summary.
              </p>
            )}
            <p className="mt-2 text-xs font-medium text-text-primary">{opsSummary.headline}</p>
            <ul className="mt-2 list-disc space-y-1 pl-5 text-xs text-text-secondary">
              {opsSummary.critical_items.map((item) => (
                <li key={item}>{item}</li>
              ))}
              {opsSummary.recommended_checks.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          </div>
        )}

        {/* Unit-Separated Quantity Funnel */}
        <div className="rounded-xl border border-border-subtle bg-surface p-5">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-semibold text-text-primary">
                Quantity Funnel (Unit: {primaryFunnel?.unit_code ?? 'SERVINGS'} only)
              </h2>
              <p className="text-xs text-text-secondary">
                Provenance stages stay separate. Kilograms and servings are never combined.
              </p>
            </div>
          </div>
          {funnels.length === 0 ? (
            <div className="rounded-lg border border-dashed border-border-strong p-6 text-center text-xs text-text-muted">
              No donation quantities recorded yet.
            </div>
          ) : (
            <>
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData}>
                    <CartesianGrid strokeDasharray="3 3" strokeOpacity={0.15} />
                    <XAxis dataKey="stage" tick={{ fontSize: 12 }} />
                    <YAxis tick={{ fontSize: 12 }} />
                    <Tooltip />
                    <Bar dataKey="quantity" fill="#0f766e" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
              {funnels.length > 1 && (
                <div className="mt-4 overflow-x-auto rounded-lg border border-border-subtle">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-border-subtle bg-elevated/60 text-text-muted">
                      <tr>
                        <th className="px-3 py-2 font-semibold">Unit</th>
                        <th className="px-3 py-2 font-semibold">Offered</th>
                        <th className="px-3 py-2 font-semibold">Allocated</th>
                        <th className="px-3 py-2 font-semibold">Received</th>
                        <th className="px-3 py-2 font-semibold">Reported</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border-subtle">
                      {funnels.map((row) => (
                        <tr key={row.unit_code}>
                          <td className="font-data px-3 py-2 font-semibold text-text-primary">
                            {row.unit_code}
                          </td>
                          <td className="font-data px-3 py-2">{row.offered}</td>
                          <td className="font-data px-3 py-2">{row.allocated}</td>
                          <td className="font-data px-3 py-2">{row.received}</td>
                          <td className="font-data px-3 py-2">{row.distributed_reported}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </AppShell>
  );
}
