import { AlertTriangle, Flame, Snowflake, Thermometer } from 'lucide-react';
import { cn, formatTempC, isThermalExcursion } from '@/lib/format';
import type { ThermalRegime } from '@/types/domain';

export function ThermalBadge({
  regime,
  tempC,
  className,
}: {
  regime: ThermalRegime;
  tempC?: number | null;
  className?: string;
}) {
  const excursion = isThermalExcursion(regime, tempC);

  const Icon =
    excursion
      ? AlertTriangle
      : regime === 'HOT_HOLDING'
        ? Flame
        : regime === 'CHILLED' || regime === 'FROZEN'
          ? Snowflake
          : Thermometer;

  const tone = excursion
    ? 'bg-danger-soft text-danger border-danger/30'
    : regime === 'HOT_HOLDING'
      ? 'bg-warning-soft text-warning border-warning/30'
      : regime === 'CHILLED' || regime === 'FROZEN'
        ? 'bg-cold-chain-soft text-cold-chain border-cold-chain/25'
        : 'bg-elevated text-text-secondary border-border-subtle';

  const regimeText =
    regime === 'HOT_HOLDING'
      ? 'HOT'
      : regime === 'CHILLED'
        ? 'CHILLED'
        : regime === 'FROZEN'
          ? 'FROZEN'
          : 'AMBIENT';

  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 rounded-md border px-2 py-0.5 text-xs font-semibold whitespace-nowrap',
        tone,
        className
      )}
    >
      <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
      <span>{regimeText}</span>
      {tempC !== undefined && (
        <span className="font-data text-[11px] font-medium">
          {formatTempC(tempC)}
          {excursion ? ' EXCURSION' : ''}
        </span>
      )}
    </span>
  );
}
