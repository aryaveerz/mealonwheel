import { useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertTriangle,
  CheckCircle2,
  KeyRound,
  MapPin,
  Phone,
  ShieldAlert,
  Thermometer,
  Truck,
} from 'lucide-react';
import { toast } from 'sonner';
import { useQueryClient } from '@tanstack/react-query';
import { apiClient } from '@/api/client';
import { useMe, useMyAllocations } from '@/api/hooks';
import { AppShell } from '@/components/layout/AppShell';
import { StatusBadge } from '@/components/common/StatusBadge';
import { CustodyTimeline } from '@/components/common/CustodyTimeline';
import { EmptyState, ErrorBanner, SkeletonCardList } from '@/components/common/EmptyState';
import { COPY } from '@/content/copy';
import { enqueueOfflineEvent, getOfflineQueue, removeOfflineEvent } from '@/lib/offline-queue';
import type { Allocation, ReadingSource } from '@/types/domain';

export function ActiveAllocationsPage() {
  const { data: me } = useMe();
  const { data: allocations = [], isLoading, isError, refetch } = useMyAllocations(me?.ngo_id);
  const qc = useQueryClient();

  const [selectedAlloc, setSelectedAlloc] = useState<Allocation | null>(null);
  const [pinInput, setPinInput] = useState('');
  const [tempInput, setTempInput] = useState<string>('67.2');
  const [readingSource, setReadingSource] = useState<ReadingSource>('MANUAL_PROBE');
  const [transitTemp, setTransitTemp] = useState<string>('');
  const [transitSource, setTransitSource] = useState<ReadingSource>('UNAVAILABLE');
  const [receiptTemp, setReceiptTemp] = useState<string>('65.5');
  const [receiptSource, setReceiptSource] = useState<ReadingSource>('MANUAL_PROBE');
  const [receiptQtys, setReceiptQtys] = useState<Record<string, number>>({});
  const [handoverNote, setHandoverNote] = useState('');
  const [transitNote, setTransitNote] = useState('');
  const [receiptNote, setReceiptNote] = useState('');
  const [offlineQueue, setOfflineQueue] = useState(() => getOfflineQueue());

  const validateReading = (
    source: ReadingSource,
    rawTemp: string,
    note: string,
    label: string
  ): string | null => {
    if (source === 'UNAVAILABLE') {
      if (!note.trim()) return `Add a short note for the ${label} reading marked UNAVAILABLE.`;
      return null;
    }
    if (rawTemp.trim() === '' || !Number.isFinite(Number(rawTemp))) {
      return `Enter the measured ${label} temperature or select UNAVAILABLE.`;
    }
    return null;
  };

  const activeList = allocations.filter(
    (a) => !['OFFERED', 'REJECTED', 'EXPIRED', 'CANCELLED'].includes(a.status)
  );

  const handleVerifyHandover = async (alloc: Allocation) => {
    const readingError = validateReading(readingSource, tempInput, handoverNote, 'pickup');
    if (readingError) {
      toast.error(readingError);
      return;
    }
    try {
      await apiClient.verifyHandover(alloc.id, {
        pin: pinInput.trim(),
        temperature_c: readingSource === 'UNAVAILABLE' ? null : Number(tempInput),
        reading_source: readingSource,
        packaging_condition: 'INTACT',
        collected_quantities: alloc.items.map((it) => ({
          allocation_item_id: it.id,
          quantity_collected: it.quantity_accepted ?? it.quantity_offered,
        })),
        notes: handoverNote.trim() || undefined,
      });
      await qc.invalidateQueries();
      setSelectedAlloc(null);
      setPinInput('');
      setHandoverNote('');
      toast.success('Handover PIN verified. Allocation is now COLLECTED.');
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'PIN verification failed.');
    }
  };

  const handleLogTransit = async (alloc: Allocation, spoilage = false) => {
    const readingError = validateReading(transitSource, transitTemp, transitNote, 'transit');
    if (readingError) {
      toast.error(readingError);
      return;
    }
    const payload = {
      stage: 'TRANSPORT' as const,
      temperature_c: transitSource === 'UNAVAILABLE' ? null : Number(transitTemp),
      reading_source: transitSource,
      packaging_condition: spoilage ? ('BREACHED' as const) : ('INTACT' as const),
      transport_mode: alloc.transport_mode,
      notes: spoilage
        ? `Mid-transit cold-chain excursion reported by collector.${transitNote.trim() ? ` ${transitNote.trim()}` : ''}`
        : transitNote.trim() || 'Insulated carrier checked during transit.',
      spoilage_detected: spoilage,
    };

    if (!navigator.onLine) {
      enqueueOfflineEvent({
        allocationId: alloc.id,
        kind: 'CUSTODY_CHECKPOINT',
        payload,
        summary: `Transit log for ${alloc.donation_reference}`,
      });
      setOfflineQueue(getOfflineQueue());
      toast.warning(COPY.handover.offlineBanner);
      return;
    }

    try {
      await apiClient.addCustodyCheckpoint(alloc.id, payload);
      await qc.invalidateQueries();
      toast.success(
        spoilage
          ? 'Marked SPOILED_IN_TRANSIT. Admin and Donor alerted.'
          : 'Stage 3 Transit checkpoint recorded.'
      );
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Unable to log transit.');
    }
  };

  const handleRecordReceipt = async (alloc: Allocation, simulateOffline = false) => {
    const readingError = validateReading(receiptSource, receiptTemp, receiptNote, 'receipt');
    if (readingError) {
      toast.error(readingError);
      return;
    }
    const payload = {
      received_quantities: alloc.items.map((it) => ({
        allocation_item_id: it.id,
        quantity_received:
          receiptQtys[it.id] ?? it.quantity_collected ?? it.quantity_accepted ?? it.quantity_offered,
      })),
      temperature_c: receiptSource === 'UNAVAILABLE' ? null : Number(receiptTemp),
      reading_source: receiptSource,
      condition_ok: true,
      discrepancy_note: receiptNote.trim() || undefined,
    };

    if (simulateOffline || !navigator.onLine) {
      enqueueOfflineEvent({
        allocationId: alloc.id,
        kind: 'RECEIPT',
        payload,
        summary: `Offline receipt for ${alloc.donation_reference}`,
      });
      setOfflineQueue(getOfflineQueue());
      toast.warning(COPY.handover.offlineBanner);
      return;
    }

    try {
      await apiClient.recordReceipt(alloc.id, payload);
      await qc.invalidateQueries();
      toast.success('Stage 4 Handover receipt confirmed.');
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Unable to confirm receipt.');
    }
  };

  const syncOfflineQueue = async () => {
    const items = getOfflineQueue();
    for (const ev of items) {
      try {
        if (ev.kind === 'CUSTODY_CHECKPOINT') {
          await apiClient.addCustodyCheckpoint(ev.allocationId, ev.payload as never);
        } else if (ev.kind === 'RECEIPT') {
          await apiClient.recordReceipt(ev.allocationId, ev.payload as never);
        }
        removeOfflineEvent(ev.id);
      } catch (err) {
        toast.error(err instanceof Error ? err.message : 'Sync conflict routed to Admin.');
      }
    }
    setOfflineQueue(getOfflineQueue());
    await qc.invalidateQueries();
    toast.success('Offline queue synced.');
  };

  return (
    <AppShell role="NGO_MEMBER">
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight text-text-primary">
              Pickup, Transit & Receipt Handover
            </h1>
            <p className="mt-1 text-sm text-text-secondary">
              Verify donor 6-digit handover PIN, log Stage 2-4 temperatures (or UNAVAILABLE), and confirm receipt.
            </p>
          </div>
          {offlineQueue.length > 0 && (
            <button
              type="button"
              onClick={syncOfflineQueue}
              className="inline-flex min-h-[42px] items-center gap-2 rounded-md bg-warning px-4 text-xs font-semibold text-white"
            >
              <span>Sync {offlineQueue.length} offline log(s)</span>
            </button>
          )}
        </div>

        {isLoading ? (
          <SkeletonCardList rows={3} />
        ) : isError ? (
          <ErrorBanner message={COPY.empty.loadError} onRetry={() => refetch()} />
        ) : activeList.length === 0 ? (
          <EmptyState
            icon={Truck}
            title="No accepted allocations yet"
            description="Accept an incoming offer first to unlock exact donor pickup address and handover PIN verification."
          />
        ) : (
          <div className="space-y-5">
            {activeList.map((alloc) => (
              <div key={alloc.id} className="space-y-4 rounded-xl border border-border-subtle bg-surface p-5">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-data text-sm font-bold text-text-primary">
                        {alloc.donation_reference}
                      </span>
                      <StatusBadge status={alloc.status} context="ALLOCATION" />
                    </div>
                    <div className="mt-1 text-xs text-text-secondary">
                      {alloc.items.map((i) => `${i.quantity_accepted ?? i.quantity_offered} ${i.unit_code} ${i.food_name}`).join(' · ')}
                    </div>
                  </div>
                  {alloc.collector_token && (
                    <Link
                      to={`/collect/${alloc.collector_token}`}
                      className="inline-flex min-h-[38px] items-center gap-1.5 rounded-md border border-border-strong bg-canvas px-3 text-xs font-semibold text-primary hover:bg-elevated"
                    >
                      <KeyRound className="h-3.5 w-3.5" />
                      <span>Scoped Collector View</span>
                    </Link>
                  )}
                </div>

                {/* Unlocked Contact & Address Box (only present post-ACCEPTED) */}
                <div className="grid grid-cols-1 gap-3 rounded-lg border border-primary/25 bg-primary-soft/20 p-3.5 text-xs sm:grid-cols-2">
                  <div className="flex items-start gap-2">
                    <MapPin className="mt-0.5 h-4 w-4 shrink-0 text-primary" />
                    <div>
                      <div className="font-semibold text-text-primary">Unlocked Pickup Address</div>
                      <div className="text-text-secondary">{alloc.exact_address}</div>
                      {alloc.site_access_notes && (
                        <div className="mt-0.5 text-[11px] text-text-muted">{alloc.site_access_notes}</div>
                      )}
                    </div>
                  </div>
                  <div className="flex items-start gap-2">
                    <Phone className="mt-0.5 h-4 w-4 shrink-0 text-primary" />
                    <div>
                      <div className="font-semibold text-text-primary">Authorised Site Contact</div>
                      <div className="text-text-secondary">{alloc.donor_contact_name}</div>
                      <div className="font-data text-primary">{alloc.donor_contact_phone}</div>
                    </div>
                  </div>
                </div>

                {/* Stage 2: Handover PIN Verification */}
                {alloc.status === 'ACCEPTED' && (
                  <div className="rounded-lg border border-border-subtle bg-canvas p-4">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <h3 className="text-sm font-semibold text-text-primary">
                          Stage 2 · Verify Pickup Handover PIN
                        </h3>
                        <p className="text-xs text-text-secondary">{COPY.handover.collectorPinPrompt}</p>
                      </div>
                      <button
                        type="button"
                        onClick={() => {
                          setSelectedAlloc(selectedAlloc?.id === alloc.id ? null : alloc);
                          setTempInput(alloc.items[0]?.thermal_regime === 'CHILLED' ? '4.2' : '67.2');
                          setHandoverNote('');
                        }}
                        className="min-h-[44px] rounded-md bg-primary px-4 text-xs font-semibold text-primary-foreground"
                      >
                        Enter Handover PIN
                      </button>
                    </div>

                    {selectedAlloc?.id === alloc.id && (
                      <div className="mt-4 grid grid-cols-1 gap-3 border-t border-border-subtle pt-4 sm:grid-cols-4">
                        <div>
                          <label className="block text-xs font-semibold">6-Digit PIN (Donor screen)</label>
                          <input
                            type="text"
                            inputMode="numeric"
                            maxLength={6}
                            value={pinInput}
                            onChange={(e) => setPinInput(e.target.value)}
                            placeholder={alloc.handover_pin || 'Enter 6-digit PIN'}
                            className="font-data mt-1 h-11 w-full rounded-md border border-border-strong bg-surface px-3 text-sm tracking-widest"
                          />
                        </div>
                        <div>
                          <label className="block text-xs font-semibold">Reading source</label>
                          <select
                            aria-label="Pickup reading source"
                            value={readingSource}
                            onChange={(e) => setReadingSource(e.target.value as ReadingSource)}
                            className="mt-1 h-11 w-full rounded-md border border-border-strong bg-surface px-3 text-xs"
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
                            aria-label="Pickup temperature"
                            disabled={readingSource === 'UNAVAILABLE'}
                            value={tempInput}
                            onChange={(e) => setTempInput(e.target.value)}
                            className="font-data mt-1 h-11 w-full rounded-md border border-border-strong bg-surface px-3 text-sm disabled:opacity-50"
                          />
                        </div>
                        {readingSource === 'UNAVAILABLE' && (
                          <div className="sm:col-span-4">
                            <label className="block text-xs font-semibold">
                              Short note (required when UNAVAILABLE)
                            </label>
                            <input
                              type="text"
                              aria-label="Pickup reading note"
                              value={handoverNote}
                              onChange={(e) => setHandoverNote(e.target.value)}
                              placeholder="e.g., Probe not available at donor bay"
                              className="mt-1 h-11 w-full rounded-md border border-border-strong bg-surface px-3 text-sm"
                            />
                          </div>
                        )}
                        <div className="flex items-end">
                          <button
                            type="button"
                            onClick={() => handleVerifyHandover(alloc)}
                            className="min-h-[44px] w-full rounded-md bg-primary px-4 text-xs font-semibold text-primary-foreground"
                          >
                            Confirm Pickup
                          </button>
                        </div>
                      </div>
                    )}
                  </div>
                )}

                {/* Stage 3 & Stage 4: Transit & Receipt */}
                {['IN_TRANSIT', 'COLLECTED', 'PARTIALLY_COLLECTED'].includes(alloc.status) && (
                  <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                    <div className="space-y-3 rounded-lg border border-border-subtle bg-canvas p-4 text-xs">
                      <div className="flex items-center gap-1.5 font-semibold text-text-primary">
                        <Thermometer className="h-4 w-4 text-cold-chain" />
                        <span>Stage 3 · Transit Telemetry / Incident</span>
                      </div>
                      <div className="grid grid-cols-2 gap-2">
                        <select
                          aria-label="Transit reading source"
                          value={transitSource}
                          onChange={(e) => setTransitSource(e.target.value as ReadingSource)}
                          className="h-10 rounded-md border border-border-strong bg-surface px-2.5"
                        >
                          <option value="UNAVAILABLE">UNAVAILABLE (No logger)</option>
                          <option value="MANUAL_PROBE">Manual probe</option>
                          <option value="LOGGER">Carrier logger</option>
                        </select>
                        <input
                          type="number"
                          step="0.1"
                          aria-label="Transit temperature"
                          disabled={transitSource === 'UNAVAILABLE'}
                          value={transitTemp}
                          onChange={(e) => setTransitTemp(e.target.value)}
                          placeholder="Temp °C"
                          className="font-data h-10 rounded-md border border-border-strong bg-surface px-2.5 disabled:opacity-50"
                        />
                      </div>
                      {transitSource === 'UNAVAILABLE' && (
                        <input
                          type="text"
                          aria-label="Transit reading note"
                          value={transitNote}
                          onChange={(e) => setTransitNote(e.target.value)}
                          placeholder="Short note: why no temperature reading was taken"
                          className="h-10 w-full rounded-md border border-border-strong bg-surface px-2.5"
                        />
                      )}
                      <div className="flex flex-wrap gap-2">
                        <button
                          type="button"
                          onClick={() => handleLogTransit(alloc, false)}
                          className="min-h-[40px] rounded-md border border-border-strong bg-surface px-3 font-semibold hover:bg-elevated"
                        >
                          Log transit checkpoint
                        </button>
                        <button
                          type="button"
                          onClick={() => handleLogTransit(alloc, true)}
                          className="inline-flex min-h-[40px] items-center gap-1 rounded-md border border-danger/30 bg-danger-soft px-3 font-semibold text-danger"
                        >
                          <ShieldAlert className="h-3.5 w-3.5" />
                          <span>Report Spoilage (SPOILED_IN_TRANSIT)</span>
                        </button>
                      </div>
                    </div>

                    <div className="space-y-3 rounded-lg border border-border-subtle bg-canvas p-4 text-xs">
                      <div className="flex items-center gap-1.5 font-semibold text-text-primary">
                        <CheckCircle2 className="h-4 w-4 text-success" />
                        <span>Stage 4 · Confirm Receipt at Recipient Dock</span>
                      </div>
                      <p className="text-text-secondary">{COPY.handover.receiptPrompt}</p>
                      <div className="grid grid-cols-2 gap-2">
                        <select
                          aria-label="Receipt reading source"
                          value={receiptSource}
                          onChange={(e) => setReceiptSource(e.target.value as ReadingSource)}
                          className="h-10 rounded-md border border-border-strong bg-surface px-2.5"
                        >
                          <option value="MANUAL_PROBE">Manual probe</option>
                          <option value="LOGGER">Fridge digital probe</option>
                          <option value="UNAVAILABLE">UNAVAILABLE</option>
                        </select>
                        <input
                          type="number"
                          step="0.1"
                          aria-label="Receipt temperature"
                          disabled={receiptSource === 'UNAVAILABLE'}
                          value={receiptTemp}
                          onChange={(e) => setReceiptTemp(e.target.value)}
                          placeholder="Receipt temp °C"
                          className="font-data h-10 rounded-md border border-border-strong bg-surface px-2.5 disabled:opacity-50"
                        />
                      </div>
                      {receiptSource === 'UNAVAILABLE' && (
                        <input
                          type="text"
                          aria-label="Receipt reading note"
                          value={receiptNote}
                          onChange={(e) => setReceiptNote(e.target.value)}
                          placeholder="Short note: why no temperature reading was taken"
                          className="h-10 w-full rounded-md border border-border-strong bg-surface px-2.5"
                        />
                      )}
                      {alloc.items.map((it) => (
                        <div key={it.id} className="flex items-center justify-between gap-2">
                          <span>{it.food_name} received qty:</span>
                          <input
                            type="number"
                            min={0}
                            value={receiptQtys[it.id] ?? it.quantity_collected ?? it.quantity_offered}
                            onChange={(e) =>
                              setReceiptQtys((p) => ({ ...p, [it.id]: Number(e.target.value) }))
                            }
                            className="font-data h-9 w-24 rounded border border-border-strong bg-surface px-2 text-center"
                          />
                        </div>
                      ))}
                      <div className="flex flex-wrap gap-2">
                        <button
                          type="button"
                          onClick={() => handleRecordReceipt(alloc, false)}
                          className="min-h-[42px] rounded-md bg-primary px-4 font-semibold text-primary-foreground"
                        >
                          Confirm food received
                        </button>
                        <button
                          type="button"
                          onClick={() => handleRecordReceipt(alloc, true)}
                          className="min-h-[42px] rounded-md border border-warning/40 bg-warning-soft px-3 font-semibold text-warning"
                        >
                          Queue offline test
                        </button>
                      </div>
                    </div>
                  </div>
                )}

                {alloc.status === 'RECEIVED' && (
                  <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-success/30 bg-success-soft/30 p-3 text-xs">
                    <span className="font-semibold text-success">
                      Receipt confirmed. Submit Stage 5 distribution or fridge stock-in report.
                    </span>
                    <Link
                      to="/recipient/reports"
                      className="inline-flex min-h-[38px] items-center rounded-md bg-primary px-3 font-semibold text-primary-foreground"
                    >
                      Submit Stage 5 Report
                    </Link>
                  </div>
                )}

                {alloc.status === 'SPOILED_IN_TRANSIT' && (
                  <div className="flex items-center gap-2 rounded-lg border border-danger/30 bg-danger-soft p-3 text-xs font-semibold text-danger">
                    <AlertTriangle className="h-4 w-4 shrink-0" />
                    <span>
                      Allocation quarantined as SPOILED_IN_TRANSIT. Do not distribute; awaiting verified Admin disposal log.
                    </span>
                  </div>
                )}

                <CustodyTimeline checkpoints={alloc.custody_checkpoints} />
              </div>
            ))}
          </div>
        )}
      </div>
    </AppShell>
  );
}
