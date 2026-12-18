import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { CheckCircle2, KeyRound, MapPin, Phone, ShieldCheck } from 'lucide-react';
import { toast } from 'sonner';
import { apiClient } from '@/api/client';
import { QUERY_KEYS } from '@/api/hooks';
import { ThemeToggle } from '@/components/layout/ThemeToggle';
import { StatusBadge } from '@/components/common/StatusBadge';
import { ThermalBadge } from '@/components/common/ThermalBadge';
import { ErrorBanner } from '@/components/common/EmptyState';
import type { ReadingSource } from '@/types/domain';

/**
 * Scoped single-allocation COLLECTOR handover view (/collect/:token).
 * Exposes ONLY pickup address, site contact, item list, 6-digit PIN entry,
 * and transit temperature logging — never NGO documents or unrelated offers.
 */
export function ScopedCollectorPage() {
  const { token = '' } = useParams();
  const qc = useQueryClient();
  const { data: alloc, isLoading, isError } = useQuery({
    queryKey: QUERY_KEYS.collector(token),
    queryFn: () => apiClient.getAllocationByCollectorToken(token),
    enabled: Boolean(token),
  });

  const [pin, setPin] = useState('');
  const [temp, setTemp] = useState('67.2');
  const [source, setSource] = useState<ReadingSource>('MANUAL_PROBE');
  const [submitting, setSubmitting] = useState(false);

  const handleConfirm = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!alloc) return;
    setSubmitting(true);
    try {
      await apiClient.verifyCollectorHandover(token, {
        pin: pin.trim(),
        temperature_c: source === 'UNAVAILABLE' ? null : Number(temp),
        reading_source: source,
        packaging_condition: 'INTACT',
        collected_quantities: alloc.items.map((i) => ({
          allocation_item_id: i.id,
          quantity_collected: i.quantity_accepted ?? i.quantity_offered,
        })),
      });
      await qc.invalidateQueries({ queryKey: QUERY_KEYS.collector(token) });
      await qc.invalidateQueries({ queryKey: ['my-allocations'] });
      toast.success('Collection verified via scoped collector link.');
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Invalid handover PIN.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="relative min-h-screen text-text-primary">
      <div className="page-gradient-bg" aria-hidden="true" />
      <header className="relative z-10 border-b border-border-subtle bg-surface px-4 py-3">
        <div className="mx-auto flex max-w-[600px] items-center justify-between">
          <div className="flex items-center gap-2 text-sm font-bold">
            <ShieldCheck className="h-4 w-4 text-primary" />
            <span>Scoped Collector Handover</span>
          </div>
          <ThemeToggle />
        </div>
      </header>

      <main className="relative z-10 mx-auto max-w-[600px] space-y-5 px-4 py-6 pb-24">
        {isLoading ? (
          <div className="h-40 animate-pulse rounded-xl bg-elevated" />
        ) : isError || !alloc ? (
          <ErrorBanner message="This collector handover token is invalid or expired." />
        ) : (
          <>
            <div className="rounded-xl border border-border-subtle bg-surface p-5 space-y-3">
              <div className="flex items-center justify-between">
                <span className="font-data text-sm font-bold">{alloc.donation_reference}</span>
                <StatusBadge status={alloc.status} context="ALLOCATION" />
              </div>
              <div className="text-xs text-text-secondary">
                Recipient: <span className="font-semibold text-text-primary">{alloc.ngo_name}</span>
              </div>
              <div className="space-y-2 rounded-lg border border-border-subtle bg-canvas p-3 text-xs">
                <div className="flex items-start gap-2">
                  <MapPin className="mt-0.5 h-4 w-4 text-primary" />
                  <div>
                    <div className="font-semibold">Pickup Site Address</div>
                    <div className="text-text-secondary">{alloc.exact_address}</div>
                    {alloc.site_access_notes && (
                      <div className="text-[11px] text-text-muted">{alloc.site_access_notes}</div>
                    )}
                  </div>
                </div>
                <div className="flex items-start gap-2">
                  <Phone className="mt-0.5 h-4 w-4 text-primary" />
                  <div>
                    <div className="font-semibold">{alloc.donor_contact_name}</div>
                    <div className="font-data text-primary">{alloc.donor_contact_phone}</div>
                  </div>
                </div>
              </div>
            </div>

            <div className="rounded-xl border border-border-subtle bg-surface p-5 space-y-2">
              <h2 className="text-sm font-semibold">Items to Collect</h2>
              {alloc.items.map((it) => (
                <div key={it.id} className="flex items-center justify-between rounded bg-canvas p-2.5 text-xs">
                  <span className="font-medium">
                    {it.quantity_accepted ?? it.quantity_offered} {it.unit_code} {it.food_name}
                  </span>
                  <ThermalBadge regime={it.thermal_regime} />
                </div>
              ))}
            </div>

            {alloc.status === 'ACCEPTED' ? (
              <form onSubmit={handleConfirm} className="rounded-xl border border-border-subtle bg-surface p-5 space-y-4">
                <div className="flex items-center gap-2 text-sm font-semibold">
                  <KeyRound className="h-4 w-4 text-primary" />
                  <span>Confirm Handover at Kitchen Door</span>
                </div>
                <div>
                  <label className="block text-xs font-semibold">6-Digit Donor PIN</label>
                  <input
                    required
                    inputMode="numeric"
                    maxLength={6}
                    value={pin}
                    onChange={(e) => setPin(e.target.value)}
                    placeholder="Enter 6-digit PIN"
                    className="font-data mt-1 h-12 w-full rounded-md border border-border-strong bg-canvas px-3 text-base tracking-[0.25em]"
                  />
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="block text-xs font-semibold">Reading source</label>
                    <select
                      value={source}
                      onChange={(e) => setSource(e.target.value as ReadingSource)}
                      className="mt-1 h-11 w-full rounded-md border border-border-strong bg-canvas px-2.5 text-xs"
                    >
                      <option value="MANUAL_PROBE">Manual probe</option>
                      <option value="LOGGER">Digital logger</option>
                      <option value="UNAVAILABLE">UNAVAILABLE</option>
                    </select>
                  </div>
                  <div>
                    <label className="block text-xs font-semibold">Pickup temp (°C)</label>
                    <input
                      type="number"
                      step="0.1"
                      disabled={source === 'UNAVAILABLE'}
                      value={temp}
                      onChange={(e) => setTemp(e.target.value)}
                      className="font-data mt-1 h-11 w-full rounded-md border border-border-strong bg-canvas px-3 text-base disabled:opacity-50"
                    />
                  </div>
                </div>
                <button
                  type="submit"
                  disabled={submitting}
                  className="min-h-[48px] w-full rounded-md bg-primary text-sm font-semibold text-primary-foreground"
                >
                  {submitting ? 'Verifying...' : 'Verify PIN & Mark Collected'}
                </button>
              </form>
            ) : (
              <div className="flex items-center justify-between rounded-xl border border-success/30 bg-success-soft/30 p-4 text-xs">
                <span className="inline-flex items-center gap-2 font-semibold text-success">
                  <CheckCircle2 className="h-4 w-4" />
                  <span>Handover completed ({alloc.status}).</span>
                </span>
                <Link to="/recipient/active" className="font-semibold text-primary underline">
                  Go to Recipient Panel
                </Link>
              </div>
            )}
          </>
        )}
      </main>
    </div>
  );
}
