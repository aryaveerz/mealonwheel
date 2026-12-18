import { X } from 'lucide-react';
import { AnimatePresence, motion } from 'framer-motion';
import { formatDateTimeIST } from '@/lib/format';
import type { AuditLogEntry } from '@/types/domain';

export function AuditDrawer({
  open,
  onClose,
  title,
  logs,
  evidenceLabel,
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  logs: AuditLogEntry[];
  evidenceLabel?: string;
}) {
  return (
    <AnimatePresence>
      {open && (
        <div className="fixed inset-0 z-50 flex justify-end" role="dialog" aria-modal="true" aria-label={title}>
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.2 }}
            onClick={onClose}
            className="fixed inset-0 bg-slate-950/45 backdrop-blur-[1px]"
          />
          <motion.aside
            initial={{ x: '100%' }}
            animate={{ x: 0 }}
            exit={{ x: '100%' }}
            transition={{ duration: 0.24, ease: [0.22, 1, 0.36, 1] }}
            className="relative z-10 flex h-full w-full max-w-[480px] flex-col border-l border-border-subtle bg-surface shadow-xl"
          >
            <div className="flex items-center justify-between border-b border-border-subtle px-5 py-4">
              <div>
                <h3 className="text-base font-semibold text-text-primary">{title}</h3>
                <p className="text-xs text-text-muted">Append-only audit trail & provenance</p>
              </div>
              <button
                type="button"
                onClick={onClose}
                aria-label="Close audit drawer"
                className="inline-flex h-10 w-10 items-center justify-center rounded-md border border-border-subtle text-text-secondary hover:bg-elevated"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="flex-1 space-y-4 overflow-y-auto p-5" data-lenis-prevent>
              {evidenceLabel && (
                <div className="rounded-md border border-border-subtle bg-elevated/60 p-3 text-xs">
                  <span className="font-semibold text-text-primary">Attached Evidence: </span>
                  <span className="text-text-secondary">{evidenceLabel}</span>
                </div>
              )}

              {logs.length === 0 ? (
                <p className="text-sm text-text-muted">No audit events recorded yet for this entity.</p>
              ) : (
                <ol className="space-y-3 border-l border-border-strong pl-4">
                  {logs.map((entry) => (
                    <li key={entry.id} className="relative space-y-1">
                      <span className="absolute -left-[21px] top-1.5 h-2.5 w-2.5 rounded-full border-2 border-surface bg-primary" />
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="rounded bg-elevated px-1.5 py-0.5 text-[10px] font-semibold uppercase text-text-secondary">
                          {entry.actor_role}
                        </span>
                        <span className="font-data text-[11px] font-semibold text-text-primary">
                          {entry.action}
                        </span>
                      </div>
                      <p className="text-xs text-text-secondary">{entry.summary}</p>
                      {entry.reason && (
                        <p className="text-[11px] text-warning">Reason: {entry.reason}</p>
                      )}
                      <p className="font-data text-[10px] text-text-muted">
                        {entry.actor_name} · {formatDateTimeIST(entry.timestamp)}
                      </p>
                    </li>
                  ))}
                </ol>
              )}
            </div>
          </motion.aside>
        </div>
      )}
    </AnimatePresence>
  );
}
