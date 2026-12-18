import { useMemo, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowRight,
  ChevronDown,
  Clock,
  Cpu,
  MapPin,
  Refrigerator,
  ShieldCheck,
} from 'lucide-react';
import { toast } from 'sonner';
import { useQueryClient } from '@tanstack/react-query';
import { apiClient } from '@/api/client';
import { QUERY_KEYS, useDonation, useMatchExplain, useMatchingCandidates } from '@/api/hooks';
import { AppShell } from '@/components/layout/AppShell';
import { StatusBadge } from '@/components/common/StatusBadge';
import { ThermalBadge } from '@/components/common/ThermalBadge';
import { ErrorBanner, SkeletonCardList } from '@/components/common/EmptyState';
import { COPY } from '@/content/copy';
import {
  isThermalCompatible,
  isUnitCompatible,
  suggestDeterministicSplit,
  validateSplitAllocation,
} from '@/lib/allocation-math';
import { cn, formatTimeIST } from '@/lib/format';

export function MatchAndSplitPage() {
  const { donationId = 'don-demo-0001' } = useParams();
  const navigate = useNavigate();
  const qc = useQueryClient();

  const { data: donation, isLoading: donLoading, isError: donErr } = useDonation(donationId);
  const { data: candidates = [], isLoading: candLoading } = useMatchingCandidates(donationId);
  const [explainOpen, setExplainOpen] = useState(false);
  const { data: explanation } = useMatchExplain(donationId, explainOpen);

  const [hoveredNgoId, setHoveredNgoId] = useState<string | null>(null);
  const [mobileView, setMobileView] = useState<'LIST' | 'MAP'>('LIST');
  const [splitMap, setSplitMap] = useState<Record<string, Record<string, number>>>({});
  const [submitting, setSubmitting] = useState(false);

  const splitEntries = useMemo(
    () => Object.entries(splitMap).map(([ngoId, items]) => ({ ngoId, items })),
    [splitMap]
  );

  const validation = useMemo(() => {
    if (!donation) return null;
    return validateSplitAllocation(donation.items, candidates, splitEntries);
  }, [donation, candidates, splitEntries]);

  const setQty = (ngoId: string, itemId: string, qty: number) => {
    const safe = Number.isFinite(qty) ? Math.max(0, Math.floor(qty)) : 0;
    setSplitMap((prev) => ({
      ...prev,
      [ngoId]: {
        ...(prev[ngoId] ?? {}),
        [itemId]: safe,
      },
    }));
  };

  const handleSuggestSplit = () => {
    if (!donation) return;
    const plan = suggestDeterministicSplit(donation.items, candidates);
    const next: Record<string, Record<string, number>> = {};
    for (const entry of plan) {
      next[entry.ngoId] = entry.items;
    }
    setSplitMap(next);
    toast.success('Populated deterministic split respecting capacities, minimums, and thermal regimes.');
  };

  const handleSendOffers = async () => {
    if (!donation || !validation || !validation.valid) {
      toast.error(validation?.errors[0] || 'Fix allocation constraints before sending offers.');
      return;
    }

    const allocations = splitEntries
      .map((entry) => {
        const candidate = candidates.find((c) => c.id === entry.ngoId);
        return {
          ngo_id: entry.ngoId,
          capacity_window_id: candidate?.capacity_window_id,
          items: Object.entries(entry.items)
            .filter(([, q]) => q > 0)
            .map(([donation_item_id, quantity_offered]) => {
              const dItem = donation.items.find((i) => i.id === donation_item_id)!;
              return {
                donation_item_id,
                quantity_offered,
                unit_code: dItem.unit_code,
                capacity_window_id: candidate?.capacity_window_id,
              };
            }),
        };
      })
      .filter((a) => a.items.length > 0);

    setSubmitting(true);
    try {
      await apiClient.createAllocations(donation.id, {
        allocations,
        donor_confirmed: true,
      });
      await qc.invalidateQueries({ queryKey: QUERY_KEYS.donation(donation.id) });
      await qc.invalidateQueries({ queryKey: QUERY_KEYS.donations });
      await qc.invalidateQueries({ queryKey: QUERY_KEYS.matches(donation.id) });
      toast.success(`Dispatched ${allocations.length} allocation offer(s) atomically.`);
      navigate(`/donor/donations/${donation.id}`);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Allocation failed.');
    } finally {
      setSubmitting(false);
    }
  };

  if (donLoading || candLoading) {
    return (
      <AppShell role="DONOR">
        <SkeletonCardList rows={4} />
      </AppShell>
    );
  }

  if (donErr || !donation) {
    return (
      <AppShell role="DONOR">
        <ErrorBanner message={COPY.empty.loadError} />
      </AppShell>
    );
  }

  const totalRemainingPool = donation.items.reduce((s, i) => s + i.quantity_remaining, 0);
  const totalProposed = Object.values(validation?.perItemAllocated ?? {}).reduce((s, v) => s + v, 0);

  return (
    <AppShell role="DONOR">
      <div className="space-y-5">
        <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-end">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-data text-xs font-bold text-primary">{donation.reference}</span>
              <StatusBadge status={donation.status} />
            </div>
            <h1 className="mt-1 text-2xl font-semibold tracking-tight text-text-primary">
              {COPY.matching.heading}
            </h1>
            <p className="mt-1 text-xs text-text-secondary">{COPY.matching.explanation}</p>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={handleSuggestSplit}
              className="inline-flex min-h-[42px] items-center gap-1.5 rounded-md border border-primary/40 bg-primary-soft px-3.5 text-xs font-semibold text-primary hover:bg-primary-soft/80"
            >
              <span>Suggest deterministic split</span>
            </button>

            <div className="inline-flex rounded-md border border-border-subtle bg-surface p-0.5 lg:hidden">
              {(['LIST', 'MAP'] as const).map((v) => (
                <button
                  key={v}
                  type="button"
                  onClick={() => setMobileView(v)}
                  className={cn(
                    'min-h-[36px] rounded px-3 text-xs font-semibold',
                    mobileView === v ? 'bg-primary text-primary-foreground' : 'text-text-secondary'
                  )}
                >
                  {v}
                </button>
              ))}
            </div>
          </div>
        </div>

        {/* Sticky Multi-Item Split-Allocation Summary Bar */}
        <div className="sticky top-16 z-30 rounded-xl border border-border-strong bg-surface/95 p-4 shadow-lg backdrop-blur-md">
          <div className="flex flex-col justify-between gap-3 lg:flex-row lg:items-center">
            <div className="flex-1 space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                <span className="font-semibold text-text-primary">
                  Split-Allocation Builder · Proposed{' '}
                  <span className="font-data text-primary">{totalProposed}</span> of{' '}
                  <span className="font-data">{totalRemainingPool}</span> remaining
                </span>
                <span className="font-data text-text-muted">
                  Unallocated after split: {Math.max(0, totalRemainingPool - totalProposed)}
                </span>
              </div>

              <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                {donation.items.map((item) => {
                  const alloc = validation?.perItemAllocated[item.id] ?? 0;
                  const pct =
                    item.quantity_remaining > 0
                      ? Math.min(100, Math.round((alloc / item.quantity_remaining) * 100))
                      : 0;
                  return (
                    <div key={item.id} className="rounded border border-border-subtle bg-canvas p-2">
                      <div className="flex items-center justify-between gap-1 text-[11px]">
                        <span className="truncate font-semibold text-text-primary">{item.food_name}</span>
                        <span className="font-data text-text-secondary">
                          {alloc}/{item.quantity_remaining} {item.unit_code}
                        </span>
                      </div>
                      <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-elevated">
                        <div
                          style={{ width: `${pct}%` }}
                          className={cn(
                            'h-full rounded-full transition-all duration-200',
                            alloc > item.quantity_remaining ? 'bg-danger' : 'bg-primary'
                          )}
                        />
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>

            <button
              type="button"
              disabled={submitting || !validation?.valid}
              onClick={handleSendOffers}
              className="inline-flex min-h-[46px] shrink-0 items-center justify-center gap-2 rounded-md bg-primary px-5 text-sm font-semibold text-primary-foreground hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <span>{submitting ? 'Reserving...' : 'Send allocation offers'}</span>
              <ArrowRight className="h-4 w-4" />
            </button>
          </div>

          {validation && validation.errors.length > 0 && totalProposed > 0 && (
            <div className="mt-2.5 flex items-start gap-2 rounded border border-danger/30 bg-danger-soft px-3 py-2 text-xs text-danger">
              <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              <span>{validation.errors[0]}</span>
            </div>
          )}
        </div>

        {/* Collapsible Matching Explanation AI Card */}
        <div className="rounded-lg border border-border-subtle bg-surface">
          <button
            type="button"
            onClick={() => setExplainOpen((o) => !o)}
            className="flex min-h-[46px] w-full items-center justify-between px-4 py-2.5 text-left text-xs font-semibold text-text-primary"
          >
            <span className="inline-flex items-center gap-2">
              <Cpu className="h-4 w-4 text-primary" />
              <span>{COPY.matching.aiSummaryTitle}</span>
              <span className="rounded bg-elevated px-2 py-0.5 text-[10px] font-medium text-text-muted">
                {COPY.matching.aiSummaryDisclaimer}
              </span>
            </span>
            <ChevronDown className={cn('h-4 w-4 transition-transform', explainOpen && 'rotate-180')} />
          </button>
          {explainOpen && explanation && (
            <div className="space-y-2 border-t border-border-subtle px-4 py-3 text-xs text-text-secondary">
              <p>{explanation.summary}</p>
              {explanation.is_fallback && (
                <p className="rounded border border-warning/30 bg-warning-soft/40 px-2.5 py-1.5 text-[11px] text-warning">
                  AI summary unavailable — showing deterministic rule explanation.
                </p>
              )}
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                {explanation.candidate_notes.map((n) => (
                  <div key={n.ngo_id} className="rounded border border-border-subtle bg-canvas p-2.5">
                    <div className="flex items-center justify-between font-semibold text-text-primary">
                      <span>{n.ngo_name}</span>
                      <span
                        className={cn(
                          'font-data text-[10px]',
                          n.status === 'RECOMMENDED' ? 'text-success' : 'text-danger'
                        )}
                      >
                        {n.status}
                      </span>
                    </div>
                    <p className="mt-1 text-[11px] text-text-secondary">{n.reason}</p>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* 55% Recipient List / 45% Proximity Map */}
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <div className={cn('space-y-4 lg:col-span-7', mobileView === 'MAP' && 'hidden lg:block')}>
            {candidates.map((cand) => {
              const ngoTotal = validation?.perNgoTotals[cand.id] ?? 0;
              const isBlocked = !cand.eligible;

              return (
                <div
                  key={cand.id}
                  onMouseEnter={() => setHoveredNgoId(cand.id)}
                  onMouseLeave={() => setHoveredNgoId(null)}
                  className={cn(
                    'rounded-xl border p-4 transition-colors',
                    isBlocked
                      ? 'border-border-subtle bg-elevated/40 opacity-75'
                      : hoveredNgoId === cand.id
                        ? 'border-primary bg-surface shadow-sm'
                        : 'border-border-subtle bg-surface'
                  )}
                >
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <h3 className="text-base font-semibold text-text-primary">
                          {cand.display_name}
                        </h3>
                        <span
                          className={cn(
                            'inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-semibold',
                            cand.recipient_type === 'COMMUNITY_FRIDGE'
                              ? 'bg-cold-chain-soft text-cold-chain'
                              : 'bg-primary-soft text-primary'
                          )}
                        >
                          {cand.recipient_type === 'COMMUNITY_FRIDGE' ? (
                            <Refrigerator className="h-3 w-3" />
                          ) : (
                            <ShieldCheck className="h-3 w-3" />
                          )}
                          <span>{cand.recipient_type}</span>
                        </span>
                        <StatusBadge status={cand.verification_status} context="NGO" />
                      </div>
                      <div className="mt-1 flex flex-wrap items-center gap-3 text-xs text-text-secondary">
                        <span>{cand.area_label}</span>
                        <span className="font-data">
                          About {cand.approx_distance_km.toFixed(1)} km (straight-line)
                        </span>
                        <span className="font-data inline-flex items-center gap-1 text-text-muted">
                          <Clock className="h-3 w-3" />
                          Updated {formatTimeIST(cand.last_availability_updated_at)}
                        </span>
                        {cand.is_availability_stale && (
                          <span
                            title={COPY.matching.staleTooltip}
                            className="inline-flex items-center gap-1 rounded-full border border-warning/40 bg-warning-soft px-2 py-0.5 text-[10px] font-semibold text-warning"
                          >
                            <AlertTriangle className="h-3 w-3" />
                            <span>Capacity needs confirmation</span>
                          </span>
                        )}
                      </div>
                    </div>

                    <div className="text-right font-data text-xs">
                      <div className="font-semibold text-primary">
                        {cand.time_feasibility.t_total_min} min total
                      </div>
                      <div className="text-[10px] text-text-muted">
                        vs {cand.time_feasibility.remaining_safe_window_min} min safe window
                      </div>
                    </div>
                  </div>

                  {/* Tri-partite Capacity vs Demand vs Minimum */}
                  <div className="mt-3 grid grid-cols-3 gap-2 rounded-md border border-border-subtle bg-canvas p-2.5 font-data text-xs">
                    <div>
                      <div className="text-[10px] text-text-muted">Available capacity</div>
                      <div className="font-bold text-primary">
                        {cand.available_intake_capacity} {cand.unit_code.toLowerCase()}
                      </div>
                    </div>
                    <div>
                      <div className="text-[10px] text-text-muted">Current demand</div>
                      <div className="font-bold text-text-primary">
                        {cand.current_demand} {cand.unit_code.toLowerCase()}
                      </div>
                    </div>
                    <div>
                      <div className="text-[10px] text-text-muted">Minimum offer</div>
                      <div className="font-bold text-warning">
                        {cand.minimum_quantity} {cand.unit_code.toLowerCase()}
                      </div>
                    </div>
                  </div>

                  {/* T_total Breakdown + Thermal Badges */}
                  <div className="mt-2.5 flex flex-wrap items-center gap-2 text-[11px] text-text-secondary">
                    <span className="font-data rounded bg-elevated px-2 py-0.5">
                      T_total: {cand.time_feasibility.t_dispatch_min}m dispatch +{' '}
                      {cand.time_feasibility.t_pickup_min}m pickup + {cand.time_feasibility.t_travel_min}m
                      travel + {cand.time_feasibility.t_handover_min}m handover
                    </span>
                    {cand.storage_capability.hot_holding && (
                      <span className="rounded bg-warning-soft px-2 py-0.5 font-semibold text-warning">
                        Hot-holding ready
                      </span>
                    )}
                    {cand.storage_capability.cold_storage && (
                      <span className="rounded bg-cold-chain-soft px-2 py-0.5 font-semibold text-cold-chain">
                        Cold storage (&lt; 7°C)
                      </span>
                    )}
                  </div>

                  {/* Community Fridge Governance Inset */}
                  {cand.recipient_type === 'COMMUNITY_FRIDGE' && (
                    <div className="mt-3 rounded-md border border-cold-chain/30 bg-cold-chain-soft/20 p-3 text-xs">
                      <div className="font-semibold text-cold-chain">
                        Operator, Hours & Monitoring
                      </div>
                      <div className="mt-1 text-text-secondary">
                        Operator: {cand.operator_name} · Hours: {cand.operating_hours} · Probe:{' '}
                        {cand.temp_monitoring_capability}
                      </div>
                      <div className="mt-0.5 text-text-secondary">
                        Maintenance: {cand.maintenance_responsibility}
                      </div>
                      <div className="mt-0.5 text-[11px] text-text-muted">{cand.accessibility_notes}</div>
                    </div>
                  )}

                  {cand.recipient_type === 'COMMUNITY_FRIDGE' &&
                    donation.items.some(
                      (i) => i.thermal_regime === 'HOT_HOLDING' && i.quantity_remaining > 0
                    ) && (
                      <div className="mt-3 rounded-md border border-warning/30 bg-warning-soft/40 p-2.5 text-xs font-medium text-warning">
                        HOT_HOLDING items are blocked for community fridges. Only CHILLED, FROZEN or AMBIENT items can be offered.
                      </div>
                    )}

                  {!cand.time_feasibility.time_feasible && (
                    <div className="mt-3 rounded-md border border-danger/30 bg-danger-soft/50 p-2.5 text-xs font-medium text-danger">
                      Filtered: estimated {cand.time_feasibility.t_total_min} min exceeds{' '}
                      {cand.time_feasibility.remaining_safe_window_min} min remaining safe window.
                    </div>
                  )}

                  {cand.exclusion_reasons.filter((reason) => !reason.startsWith('Filtered: estimated')).length > 0 && (
                    <div className="mt-3 rounded-md border border-warning/30 bg-warning-soft/40 p-2.5 text-xs text-warning">
                      {cand.exclusion_reasons
                        .filter((reason) => !reason.startsWith('Filtered: estimated'))
                        .join(' · ')}
                    </div>
                  )}

                  {/* Per-item Quantity Steppers */}
                  {!isBlocked && (
                    <div className="mt-4 space-y-2 border-t border-border-subtle pt-3">
                      {donation.items
                        .filter((it) => it.quantity_remaining > 0)
                        .map((item) => {
                          const compatible =
                            isThermalCompatible(item.thermal_regime, cand) &&
                            isUnitCompatible(item, cand.unit_code);
                          const currentVal = splitMap[cand.id]?.[item.id] ?? 0;

                          return (
                            <div
                              key={item.id}
                              className="flex flex-wrap items-center justify-between gap-2 text-xs"
                            >
                              <div className="flex items-center gap-2">
                                <span className="font-medium text-text-primary">{item.food_name}</span>
                                <ThermalBadge regime={item.thermal_regime} />
                              </div>

                              {compatible ? (
                                <div className="flex items-center gap-2">
                                  <button
                                    type="button"
                                    aria-label={`Decrease ${item.food_name} for ${cand.display_name}`}
                                    onClick={() => setQty(cand.id, item.id, currentVal - 10)}
                                    className="h-9 min-w-[36px] rounded border border-border-strong bg-canvas px-2 font-data font-bold hover:bg-elevated"
                                  >
                                    -10
                                  </button>
                                  <input
                                    type="number"
                                    min={0}
                                    max={item.quantity_remaining}
                                    value={currentVal}
                                    aria-label={`${item.food_name} quantity for ${cand.display_name}`}
                                    onChange={(e) => setQty(cand.id, item.id, Number(e.target.value))}
                                    className="font-data h-9 w-20 rounded border border-border-strong bg-canvas px-2 text-center font-semibold"
                                  />
                                  <button
                                    type="button"
                                    aria-label={`Increase ${item.food_name} for ${cand.display_name}`}
                                    onClick={() => setQty(cand.id, item.id, currentVal + 10)}
                                    className="h-9 min-w-[36px] rounded border border-border-strong bg-canvas px-2 font-data font-bold hover:bg-elevated"
                                  >
                                    +10
                                  </button>
                                </div>
                              ) : (
                                <span className="text-[11px] font-medium text-text-muted">
                                  Excluded ({item.thermal_regime})
                                </span>
                              )}
                            </div>
                          );
                        })}

                      {ngoTotal > 0 && (
                        <div className="flex justify-end pt-1 font-data text-xs font-semibold text-primary">
                          Total proposed to {cand.display_name}: {ngoTotal} {cand.unit_code.toLowerCase()}
                        </div>
                      )}
                    </div>
                  )}
                </div>
              );
            })}
          </div>

          {/* 45% Sticky Spatial Proximity Map (Offline-resilient SVG + Pin Sync) */}
          <div className={cn('lg:col-span-5', mobileView === 'LIST' && 'hidden lg:block')}>
            <div className="sticky top-48 rounded-xl border border-border-subtle bg-surface p-4">
              <div className="mb-3 flex items-center justify-between">
                <div>
                  <h3 className="text-sm font-semibold text-text-primary">
                    Jaipur Proximity Map (Haversine)
                  </h3>
                  <p className="text-[11px] text-text-muted">
                    Coarse locality pins only — exact street addresses withheld until ACCEPTED.
                  </p>
                </div>
                <MapPin className="h-4 w-4 text-primary" />
              </div>

              <div className="relative h-[420px] w-full overflow-hidden rounded-lg border border-border-subtle bg-canvas">
                <svg viewBox="0 0 400 400" className="h-full w-full">
                  <defs>
                    <pattern id="rf-map-grid" width="40" height="40" patternUnits="userSpaceOnUse">
                      <path
                        d="M 40 0 L 0 0 0 40"
                        fill="none"
                        stroke="currentColor"
                        strokeOpacity="0.08"
                        strokeWidth="1"
                      />
                    </pattern>
                  </defs>
                  <rect width="400" height="400" fill="url(#rf-map-grid)" />
                  <circle cx="200" cy="210" r="140" fill="none" stroke="#0f766e" strokeOpacity="0.18" strokeDasharray="4 4" />
                  <circle cx="200" cy="210" r="80" fill="none" stroke="#0f766e" strokeOpacity="0.25" strokeDasharray="4 4" />

                  {/* Donor Hub Pin */}
                  <g transform="translate(200, 210)">
                    <circle r="10" fill="#0f766e" />
                    <text y="24" textAnchor="middle" className="fill-current text-[10px] font-bold">
                      Donor Site
                    </text>
                  </g>

                  {candidates.map((cand, idx) => {
                    const angle = (idx / Math.max(1, candidates.length)) * Math.PI * 2 - 0.6;
                    const distPx = Math.min(165, cand.approx_distance_km * 30);
                    const x = 200 + Math.cos(angle) * distPx;
                    const y = 210 + Math.sin(angle) * distPx;
                    const active = hoveredNgoId === cand.id;
                    const fill = !cand.eligible
                      ? '#94a3b8'
                      : cand.recipient_type === 'COMMUNITY_FRIDGE'
                        ? '#0284c7'
                        : '#15803d';

                    return (
                      <g
                        key={cand.id}
                        transform={`translate(${x}, ${y})`}
                        className="cursor-pointer"
                        onMouseEnter={() => setHoveredNgoId(cand.id)}
                        onMouseLeave={() => setHoveredNgoId(null)}
                      >
                        {cand.eligible && (
                          <line
                            x1={200 - x}
                            y1={210 - y}
                            x2={0}
                            y2={0}
                            stroke={fill}
                            strokeOpacity={active ? 0.65 : 0.2}
                            strokeWidth={active ? 2 : 1}
                          />
                        )}
                        <circle r={active ? 11 : 8} fill={fill} stroke="#ffffff" strokeWidth="2" />
                        <text
                          y="-14"
                          textAnchor="middle"
                          className="fill-current text-[10px] font-semibold"
                        >
                          {cand.display_name.split(' ')[0]} ({cand.approx_distance_km}km)
                        </text>
                      </g>
                    );
                  })}
                </svg>
              </div>
            </div>
          </div>
        </div>
      </div>
    </AppShell>
  );
}
