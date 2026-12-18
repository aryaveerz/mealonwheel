import { useState } from 'react';
import { AlertTriangle, CheckCircle2 } from 'lucide-react';
import { toast } from 'sonner';
import { useQueryClient } from '@tanstack/react-query';
import { apiClient } from '@/api/client';
import { useAdminExceptions } from '@/api/hooks';
import { AppShell } from '@/components/layout/AppShell';
import { cn, formatDateTimeIST } from '@/lib/format';

export function AdminExceptionsPage() {
  const { data: exceptions = [], isLoading } = useAdminExceptions();
  const qc = useQueryClient();
  const [notesById, setNotesById] = useState<Record<string, string>>({});
  const [resolvingId, setResolvingId] = useState<string | null>(null);

  const handleResolve = async (id: string) => {
    const note = notesById[id]?.trim();
    if (!note || note.length < 3) {
      toast.error('Enter a mandatory resolution reason of at least 3 characters for the audit log.');
      return;
    }
    setResolvingId(id);
    try {
      await apiClient.resolveException(id, note);
      await qc.invalidateQueries();
      toast.success('Exception resolved and logged to append-only audit trail.');
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Unable to resolve exception.');
    } finally {
      setResolvingId(null);
    }
  };

  return (
    <AppShell role="ADMIN">
      <div className="space-y-6">
        <div>
          <h1 className="text-2xl font-semibold text-text-primary">
            Operational Exception & SLA Queue
          </h1>
          <p className="mt-1 text-sm text-text-secondary">
            P0 critical alerts (under 60 min safe window, cold-chain excursions, recalls) auto-escalate
            to the top.
          </p>
        </div>

        {isLoading && exceptions.length === 0 ? (
          <div className="h-32 animate-pulse rounded-xl bg-elevated" />
        ) : exceptions.length === 0 ? (
          <div className="rounded-xl border border-dashed border-border-strong bg-surface p-8 text-center text-sm text-text-muted">
            No operational exceptions recorded.
          </div>
        ) : (
          <div className="space-y-4">
            {exceptions.map((exc) => (
              <div
                key={exc.id}
                className={cn(
                  'space-y-3 rounded-xl border bg-surface p-5',
                  exc.status === 'RESOLVED'
                    ? 'border-border-subtle opacity-75'
                    : exc.severity === 'P0'
                      ? 'border-danger/40'
                      : 'border-warning/40'
                )}
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span
                      className={cn(
                        'font-data rounded px-2 py-0.5 text-xs font-bold',
                        exc.severity === 'P0'
                          ? 'bg-danger text-white'
                          : exc.severity === 'P1'
                            ? 'bg-warning text-white'
                            : 'bg-elevated text-text-primary'
                      )}
                    >
                      {exc.severity}
                    </span>
                    <span className="font-data text-sm font-bold text-text-primary">{exc.reference}</span>
                    <span className="font-data rounded bg-elevated px-2 py-0.5 text-[11px] font-semibold text-text-secondary">
                      {exc.exception_type}
                    </span>
                  </div>
                  <span className="font-data text-xs text-text-muted">
                    Created {formatDateTimeIST(exc.created_at)} · {exc.status}
                  </span>
                </div>

                <p className="text-sm text-text-primary">{exc.summary}</p>
                <div className="text-xs text-text-secondary">
                  Resource: <span className="font-data font-semibold">{exc.resource_type ?? 'UNKNOWN'}</span>{' '}
                  <span className="font-data">{exc.resource_id ?? exc.donation_reference}</span>
                  {exc.owner ? ` · Owner: ${exc.owner}` : ''}
                </div>

                {exc.status === 'RESOLVED' ? (
                  <div className="flex items-center gap-2 rounded bg-success-soft/40 p-2.5 text-xs font-semibold text-success">
                    <CheckCircle2 className="h-4 w-4" />
                    <span>Resolved: {exc.resolution_notes}</span>
                  </div>
                ) : (
                  <div className="flex flex-col gap-2 border-t border-border-subtle pt-3 sm:flex-row">
                    <input
                      value={notesById[exc.id] ?? ''}
                      onChange={(e) => setNotesById((prev) => ({ ...prev, [exc.id]: e.target.value }))}
                      placeholder="Mandatory resolution / disposal verification note..."
                      className="h-10 flex-1 rounded-md border border-border-strong bg-canvas px-3 text-xs"
                    />
                    <button
                      type="button"
                      disabled={resolvingId === exc.id}
                      onClick={() => handleResolve(exc.id)}
                      className="inline-flex min-h-[40px] items-center gap-1.5 rounded-md bg-primary px-4 text-xs font-semibold text-primary-foreground disabled:opacity-60"
                    >
                      <AlertTriangle className="h-3.5 w-3.5" />
                      <span>{resolvingId === exc.id ? 'Resolving...' : 'Resolve & Log Audit'}</span>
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
