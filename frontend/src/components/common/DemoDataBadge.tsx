import { Database } from 'lucide-react';
import { cn } from '@/lib/format';

export function DemoDataBadge({
  label = 'DEMO DATA',
  className,
}: {
  label?: 'DEMO DATA' | 'SYNTHETIC READING' | 'SYNTHETIC EVIDENCE' | 'SIMULATED NOTIFICATION';
  className?: string;
}) {
  return (
    <span
      className={cn(
        'font-data inline-flex items-center gap-1 rounded border border-border-strong bg-elevated px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-text-secondary',
        className
      )}
    >
      <Database className="h-2.5 w-2.5" aria-hidden="true" />
      <span>{label}</span>
    </span>
  );
}
