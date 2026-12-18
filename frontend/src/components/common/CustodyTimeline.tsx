import { AlertTriangle, CheckCircle2, Clock, ShieldCheck, Thermometer } from 'lucide-react';
import { cn, formatDateTimeIST, formatTempC } from '@/lib/format';
import type { CustodyCheckpoint, CustodyStage } from '@/types/domain';

const STAGES: Array<{ key: CustodyStage; title: string }> = [
  { key: 'DONOR_PREP', title: '1. Donor Prep' },
  { key: 'PICKUP', title: '2. Pickup' },
  { key: 'TRANSPORT', title: '3. Transport' },
  { key: 'HANDOVER', title: '4. Handover' },
  { key: 'DISTRIBUTION', title: '5. Distribution' },
];

export function CustodyTimeline({ checkpoints }: { checkpoints: CustodyCheckpoint[] }) {
  return (
    <div className="rounded-lg border border-border-subtle bg-surface p-4">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h4 className="text-xs font-semibold uppercase tracking-wider text-text-muted">
          5-Stage Custody & Temperature Timeline
        </h4>
        <span className="inline-flex items-center gap-1 text-[11px] font-medium text-text-muted">
          <Thermometer className="h-3.5 w-3.5" aria-hidden="true" />
          Missing readings marked UNAVAILABLE (never interpolated)
        </span>
      </div>

      <div className="grid grid-cols-1 gap-3 md:grid-cols-5">
        {STAGES.map((stage) => {
          const cp = checkpoints.find((c) => c.stage === stage.key);
          const hasExcursion = cp?.excursion_alert;
          return (
            <div
              key={stage.key}
              className={cn(
                'relative flex flex-col justify-between rounded-md border p-3 transition-colors',
                !cp
                  ? 'border-dashed border-border-subtle bg-elevated/40 text-text-muted'
                  : hasExcursion
                    ? 'border-danger/40 bg-danger-soft/50 text-text-primary'
                    : 'border-border-subtle bg-canvas text-text-primary'
              )}
            >
              <div>
                <div className="flex items-center justify-between gap-1.5">
                  <span className="text-xs font-semibold">{stage.title}</span>
                  {!cp ? (
                    <Clock className="h-3.5 w-3.5 text-text-muted" aria-hidden="true" />
                  ) : hasExcursion ? (
                    <AlertTriangle className="h-3.5 w-3.5 text-danger" aria-hidden="true" />
                  ) : stage.key === 'DISTRIBUTION' ? (
                    <ShieldCheck className="h-3.5 w-3.5 text-success" aria-hidden="true" />
                  ) : (
                    <CheckCircle2 className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                  )}
                </div>

                {cp ? (
                  <div className="mt-2 space-y-1">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span
                        className={cn(
                          'font-data inline-flex items-center rounded px-1.5 py-0.5 text-[11px] font-semibold',
                          cp.reading_source === 'UNAVAILABLE' || cp.temperature_c === null
                            ? 'bg-elevated text-text-muted'
                            : hasExcursion
                              ? 'bg-danger text-white'
                              : 'bg-cold-chain-soft text-cold-chain'
                        )}
                      >
                        {formatTempC(cp.temperature_c)}
                      </span>
                      {hasExcursion && (
                        <span className="text-[10px] font-bold uppercase text-danger">ALERT</span>
                      )}
                    </div>
                    <p className="text-[11px] font-medium text-text-secondary">
                      {cp.actor_role} · {cp.actor_name}
                    </p>
                    <p className="font-data text-[10px] text-text-muted">
                      {formatDateTimeIST(cp.recorded_at)}
                    </p>
                    {cp.notes && (
                      <p className="line-clamp-2 text-[11px] text-text-secondary">{cp.notes}</p>
                    )}
                  </div>
                ) : (
                  <p className="mt-2 text-[11px]">Awaiting stage log</p>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
