import { QRCodeSVG } from 'qrcode.react';
import { KeyRound, ShieldCheck } from 'lucide-react';
import { COPY } from '@/content/copy';

export function HandoverPinQrCard({
  allocationId,
  pin,
  collectorToken,
  ngoName,
}: {
  allocationId: string;
  pin: string;
  collectorToken: string;
  ngoName: string;
}) {
  const qrPayload = JSON.stringify({
    allocation_id: allocationId,
    pin,
    collector_token: collectorToken,
  });

  const collectorUrl = `${window.location.origin}/collect/${collectorToken}`;

  return (
    <div className="flex flex-col gap-4 rounded-lg border border-primary/30 bg-primary-soft/20 p-4 sm:flex-row sm:items-center sm:justify-between">
      <div className="space-y-2">
        <div className="inline-flex items-center gap-1.5 rounded-full bg-primary-soft px-2.5 py-0.5 text-xs font-semibold text-primary">
          <KeyRound className="h-3.5 w-3.5" aria-hidden="true" />
          <span>Handover Verification Active</span>
        </div>
        <h4 className="text-sm font-semibold text-text-primary">
          6-Digit Handover PIN for {ngoName}
        </h4>
        <p className="text-xs text-text-secondary">{COPY.handover.donorPinPrompt}</p>
        <div className="flex flex-wrap items-center gap-3 pt-1">
          <div className="font-data rounded-md border border-border-strong bg-surface px-4 py-2 text-2xl font-bold tracking-[0.22em] text-text-primary">
            {pin}
          </div>
          <a
            href={collectorUrl}
            target="_blank"
            rel="noreferrer"
            className="inline-flex min-h-[44px] items-center gap-1.5 rounded-md border border-border-subtle bg-surface px-3 py-2 text-xs font-semibold text-primary hover:bg-elevated"
          >
            <ShieldCheck className="h-4 w-4" aria-hidden="true" />
            <span>Open Scoped Collector Link</span>
          </a>
        </div>
      </div>

      <div className="flex flex-col items-center rounded-lg border border-border-subtle bg-white p-3 shrink-0">
        <QRCodeSVG value={qrPayload} size={108} level="M" />
        <span className="font-data mt-1.5 text-[10px] font-medium text-slate-600">
          PIN {pin}
        </span>
      </div>
    </div>
  );
}
