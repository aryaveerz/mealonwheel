import { useState } from 'react';
import { Link } from 'react-router-dom';
import { FileCheck2, ShieldCheck } from 'lucide-react';
import { toast } from 'sonner';
import { useQueryClient } from '@tanstack/react-query';
import { apiClient } from '@/api/client';
import { useAdminReports, useAdminUsers, useAuditLogs, useDonations } from '@/api/hooks';
import { AppShell } from '@/components/layout/AppShell';
import { StatusBadge } from '@/components/common/StatusBadge';
import { DemoDataBadge } from '@/components/common/DemoDataBadge';
import { formatDateTimeIST } from '@/lib/format';
import type { EvidenceStatus } from '@/types/domain';

export function AdminDonationsPage() {
  const { data: donations = [] } = useDonations();

  return (
    <AppShell role="ADMIN">
      <div className="space-y-6">
        <div>
          <h1 className="text-2xl font-semibold text-text-primary">All Donations & Child Allocations</h1>
          <p className="mt-1 text-sm text-text-secondary">
            Inspect parent donations and individual recipient lifecycles without collapsing rows.
          </p>
        </div>

        <div className="space-y-4">
          {donations.length === 0 && (
            <div className="rounded-xl border border-dashed border-border-strong bg-surface p-8 text-center text-sm text-text-muted">
              No donations recorded yet.
            </div>
          )}
          {donations.map((don) => (
            <div key={don.id} className="space-y-3 rounded-xl border border-border-subtle bg-surface p-5 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="font-data text-sm font-bold">{don.reference}</span>
                  <StatusBadge status={don.status} />
                  <span className="text-text-secondary">{don.donor_display_name}</span>
                </div>
                <Link to={`/donor/donations/${don.id}`} className="font-semibold text-primary hover:underline">
                  Inspect full custody timeline
                </Link>
              </div>
              {don.allocations.length > 0 && (
                <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                  {don.allocations.map((a) => (
                    <div key={a.id} className="flex items-center justify-between rounded bg-canvas p-2.5">
                      <span className="font-semibold">{a.ngo_name}</span>
                      <StatusBadge status={a.status} context="ALLOCATION" />
                    </div>
                  ))}
                </div>
              )}
            </div>
          ))}
        </div>
      </div>
    </AppShell>
  );
}

export function AdminReportsPage() {
  const { data: reports = [], isLoading } = useAdminReports();
  const qc = useQueryClient();
  const [notesById, setNotesById] = useState<Record<string, string>>({});
  const [busyId, setBusyId] = useState<string | null>(null);

  const handleReview = async (allocationId: string, status: EvidenceStatus) => {
    const note =
      notesById[allocationId]?.trim() ||
      'Checked submitted items, timestamps, and disposition balance.';
    setBusyId(allocationId);
    try {
      await apiClient.reviewEvidence(allocationId, status, note);
      await qc.invalidateQueries();
      toast.success(`Evidence updated to ${status}.`);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Unable to review evidence.');
    } finally {
      setBusyId(null);
    }
  };

  return (
    <AppShell role="ADMIN">
      <div className="space-y-6">
        <div>
          <h1 className="text-2xl font-semibold text-text-primary">
            Distribution Reports & Evidence Review
          </h1>
          <p className="mt-1 text-sm text-text-secondary">
            Evidence review is distinct from allocation lifecycle. REVIEWED confirms checklist review,
            not beneficiary consumption proof.
          </p>
        </div>

        {isLoading && reports.length === 0 ? (
          <div className="h-32 animate-pulse rounded-xl bg-elevated" />
        ) : reports.length === 0 ? (
          <div className="rounded-xl border border-dashed border-border-strong bg-surface p-8 text-center text-sm text-text-muted">
            No NGO distribution reports submitted yet. Complete a handover and submit a report in Panel
            B to review it here.
          </div>
        ) : (
          <div className="space-y-4">
            {reports.map((report) => (
              <div key={report.id} className="space-y-3 rounded-xl border border-border-subtle bg-surface p-5 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <FileCheck2 className="h-4 w-4 text-primary" />
                    <span className="font-data font-bold">
                      Allocation {report.allocation_id.slice(0, 8)}
                    </span>
                    <span className="text-text-secondary">
                      NGO {report.ngo_id.slice(0, 8)}
                    </span>
                    <StatusBadge status={report.review_status} context="EVIDENCE" />
                  </div>
                  <DemoDataBadge label="SYNTHETIC EVIDENCE" />
                </div>
                <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                  <div className="rounded bg-canvas p-2">
                    <div className="text-[10px] text-text-muted">Distributed</div>
                    <div className="font-data font-semibold">{report.distributed_quantity}</div>
                  </div>
                  <div className="rounded bg-canvas p-2">
                    <div className="text-[10px] text-text-muted">Unaccounted</div>
                    <div className="font-data font-semibold">{report.unaccounted_quantity}</div>
                  </div>
                  <div className="rounded bg-canvas p-2">
                    <div className="text-[10px] text-text-muted">Disposition</div>
                    <div className="font-data font-semibold">{report.disposition_code}</div>
                  </div>
                </div>
                <p className="text-text-primary">
                  {report.distribution_location}
                  {report.notes ? ` · ${report.notes}` : ''}
                </p>
                <div className="font-data text-text-muted">
                  Distributed at {formatDateTimeIST(report.distributed_at)}
                </div>
                {report.review_status !== 'REVIEWED' && (
                  <div className="flex flex-wrap gap-2">
                    <input
                      value={notesById[report.allocation_id] ?? ''}
                      onChange={(e) =>
                        setNotesById((prev) => ({ ...prev, [report.allocation_id]: e.target.value }))
                      }
                      placeholder="Reviewer note (optional)"
                      className="h-9 flex-1 rounded border border-border-strong bg-canvas px-2.5"
                    />
                    <button
                      type="button"
                      disabled={busyId === report.allocation_id}
                      onClick={() => handleReview(report.allocation_id, 'REVIEWED')}
                      className="min-h-[36px] rounded bg-success px-3 font-semibold text-white disabled:opacity-60"
                    >
                      Mark REVIEWED
                    </button>
                    <button
                      type="button"
                      disabled={busyId === report.allocation_id}
                      onClick={() => handleReview(report.allocation_id, 'NEEDS_CLARIFICATION')}
                      className="min-h-[36px] rounded border border-warning/40 bg-warning-soft px-3 font-semibold text-warning disabled:opacity-60"
                    >
                      Request Clarification
                    </button>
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

export function AdminUsersPage() {
  const { data: users = [], isLoading } = useAdminUsers();

  return (
    <AppShell role="ADMIN">
      <div className="space-y-6">
        <div>
          <h1 className="text-2xl font-semibold text-text-primary">Users & Donor Directory</h1>
          <p className="mt-1 text-sm text-text-secondary">
            Role-based accounts with per-request server status validation.
          </p>
        </div>
        {isLoading && users.length === 0 ? (
          <div className="h-32 animate-pulse rounded-xl bg-elevated" />
        ) : (
          <div className="overflow-x-auto rounded-xl border border-border-subtle bg-surface">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-border-subtle bg-elevated/60 text-text-muted">
                <tr>
                  <th className="px-4 py-3 font-semibold">Organisation / User</th>
                  <th className="px-4 py-3 font-semibold">Role</th>
                  <th className="px-4 py-3 font-semibold">Email</th>
                  <th className="px-4 py-3 font-semibold">Phone</th>
                  <th className="px-4 py-3 font-semibold">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border-subtle">
                {users.map((user) => (
                  <tr key={user.id}>
                    <td className="px-4 py-3 font-semibold">{user.display_name}</td>
                    <td className="font-data px-4 py-3">{user.primary_role}</td>
                    <td className="font-data px-4 py-3 text-text-secondary">{user.email}</td>
                    <td className="font-data px-4 py-3 text-text-secondary">{user.phone ?? '-'}</td>
                    <td className="px-4 py-3">
                      <span className="inline-flex items-center gap-1 rounded-full bg-success-soft px-2 py-0.5 text-[11px] font-semibold text-success">
                        <ShieldCheck className="h-3 w-3" />
                        {user.account_status}
                      </span>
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

export function AdminAuditConfigPage() {
  const { data: logs = [] } = useAuditLogs();
  const [freshnessMins, setFreshnessMins] = useState(120);
  const [offerTtlMins, setOfferTtlMins] = useState(45);

  return (
    <AppShell role="ADMIN">
      <div className="space-y-6">
        <div>
          <h1 className="text-2xl font-semibold text-text-primary">
            Append-Only Audit Log & System Thresholds
          </h1>
          <p className="mt-1 text-sm text-text-secondary">
            Every allocation, verification decision, safety override, and exception resolution is
            recorded immutably.
          </p>
        </div>

        <div className="space-y-2 rounded-xl border border-border-subtle bg-surface p-5">
          <div className="text-xs text-text-muted">
            These threshold inputs are browser session values. Server configuration stays in backend
            environment settings.
          </div>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3 text-xs">
            <div>
              <label className="block font-semibold">Capacity freshness threshold (minutes)</label>
              <input
                type="number"
                value={freshnessMins}
                onChange={(e) => setFreshnessMins(Number(e.target.value))}
                className="font-data mt-1 h-10 w-full rounded border border-border-strong bg-canvas px-3"
              />
            </div>
            <div>
              <label className="block font-semibold">Default offer TTL (minutes)</label>
              <input
                type="number"
                value={offerTtlMins}
                onChange={(e) => setOfferTtlMins(Number(e.target.value))}
                className="font-data mt-1 h-10 w-full rounded border border-border-strong bg-canvas px-3"
              />
            </div>
            <div className="flex items-end">
              <button
                type="button"
                onClick={() => toast.success('Operational thresholds saved for this browser session.')}
                className="min-h-[40px] rounded-md bg-primary px-4 font-semibold text-primary-foreground"
              >
                Save configuration
              </button>
            </div>
          </div>
        </div>

        <div className="overflow-x-auto rounded-xl border border-border-subtle bg-surface">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-border-subtle bg-elevated/60 text-text-muted">
              <tr>
                <th className="px-4 py-3 font-semibold">Time (IST)</th>
                <th className="px-4 py-3 font-semibold">Actor</th>
                <th className="px-4 py-3 font-semibold">Action</th>
                <th className="px-4 py-3 font-semibold">Entity</th>
                <th className="px-4 py-3 font-semibold">Summary</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border-subtle">
              {logs.map((log) => (
                <tr key={log.id}>
                  <td className="font-data whitespace-nowrap px-4 py-3 text-text-muted">
                    {formatDateTimeIST(log.timestamp)}
                  </td>
                  <td className="px-4 py-3 font-semibold">
                    {log.actor_name} <span className="text-text-muted">({log.actor_role})</span>
                  </td>
                  <td className="font-data px-4 py-3 font-semibold text-primary">{log.action}</td>
                  <td className="font-data px-4 py-3">{log.entity_id}</td>
                  <td className="px-4 py-3 text-text-secondary">{log.summary}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </AppShell>
  );
}
