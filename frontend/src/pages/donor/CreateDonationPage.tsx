import { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  Cpu,
  Plus,
  ShieldAlert,
  Trash2,
} from 'lucide-react';
import { toast } from 'sonner';
import { useQueryClient } from '@tanstack/react-query';
import { apiClient } from '@/api/client';
import { QUERY_KEYS, useLocations } from '@/api/hooks';
import { AppShell } from '@/components/layout/AppShell';
import { COPY } from '@/content/copy';
import { cn } from '@/lib/format';
import { createDonationFormSchema } from '@/lib/validators';
import type {
  AiIntakeDraft,
  ContaminationStatus,
  FoodCategory,
  ReadingSource,
  ThermalRegime,
  TransportMode,
  UnitCode,
} from '@/types/domain';

interface DraftItemState {
  food_name: string;
  category: FoodCategory;
  dietary_tags: string[];
  allergens: string[];
  thermal_regime: ThermalRegime;
  quantity_offered: number;
  unit_code: UnitCode;
  estimated_servings: number | null;
  prepared_at: string;
  last_suitable_consumption_time: string;
  served_to_customers: boolean;
  contamination_status: ContaminationStatus;
  storage_method: string;
  temp_at_submission_c: number | null;
  reading_source: ReadingSource;
  reheating_instructions: string;
  batch_number: string;
  fssai_license: string;
  mfg_date: string;
  expiry_or_best_before: string;
  packaging_intact: boolean;
  ai_extracted?: boolean;
  evidence_span?: string;
}

const DRAFT_STORAGE_KEY = 'rf_donor_intake_draft_v1';

function defaultLocalDatetime(offsetMin: number): string {
  const d = new Date(Date.now() + offsetMin * 60000);
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

function toLocalDatetimeInput(iso: string | null | undefined): string | null {
  if (!iso) return null;
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return null;
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

function emptyItem(): DraftItemState {
  return {
    food_name: '',
    category: 'PREPARED_MEAL',
    dietary_tags: ['VEGETARIAN'],
    allergens: [],
    thermal_regime: 'HOT_HOLDING',
    quantity_offered: 50,
    unit_code: 'SERVINGS',
    estimated_servings: null,
    prepared_at: defaultLocalDatetime(-60),
    last_suitable_consumption_time: defaultLocalDatetime(180),
    served_to_customers: false,
    contamination_status: 'NO_KNOWN_CONTAMINATION',
    storage_method: 'Insulated hot-holding cambro',
    temp_at_submission_c: 68.0,
    reading_source: 'MANUAL_PROBE',
    reheating_instructions: '',
    batch_number: '',
    fssai_license: '',
    mfg_date: '',
    expiry_or_best_before: '',
    packaging_intact: true,
  };
}

const SAMPLE_AI_NOTE =
  'We have 150 servings of Vegetable Rice and 100 servings of Dal held hot at 68.0C, plus 50 servings of Chilled Dessert Trays at 4.2C from our corporate banquet.';

export function CreateDonationPage() {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const { data: locations = [] } = useLocations();

  const [step, setStep] = useState<1 | 2 | 3 | 4>(1);
  const [aiNote, setAiNote] = useState('');
  const [aiLoading, setAiLoading] = useState(false);
  const [aiDraft, setAiDraft] = useState<AiIntakeDraft | null>(null);
  const [autoSavedAt, setAutoSavedAt] = useState<string | null>(null);

  const [items, setItems] = useState<DraftItemState[]>(() => {
    try {
      const saved = localStorage.getItem(DRAFT_STORAGE_KEY);
      if (saved) {
        const parsed = JSON.parse(saved);
        if (Array.isArray(parsed.items) && parsed.items.length > 0) return parsed.items;
      }
    } catch {
      // ignore
    }
    return [emptyItem()];
  });

  const [locationId, setLocationId] = useState('loc-convention');
  const [pickupReadyAt, setPickupReadyAt] = useState(() => defaultLocalDatetime(15));
  const [pickupDeadlineAt, setPickupDeadlineAt] = useState(() => defaultLocalDatetime(120));
  const [collectionPref, setCollectionPref] = useState<TransportMode | 'NO_PREFERENCE'>('NO_PREFERENCE');
  const [containersBy, setContainersBy] = useState<'DONOR' | 'COLLECTOR_REQUIRED'>('DONOR');
  // Must stay UNCHECKED by default per safety guardrail!
  const [donorConfirmed, setDonorConfirmed] = useState(false);
  const [safetyReviewedChecked, setSafetyReviewedChecked] = useState(false);
  const [validationErrors, setValidationErrors] = useState<string[]>([]);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (locations.length > 0 && !locations.some((l) => l.id === locationId)) {
      setLocationId(locations[0].id);
    }
  }, [locations, locationId]);

  useEffect(() => {
    try {
      localStorage.setItem(DRAFT_STORAGE_KEY, JSON.stringify({ items, locationId }));
      setAutoSavedAt(new Date().toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit' }));
    } catch {
      // ignore
    }
  }, [items, locationId]);

  const [aiUnavailable, setAiUnavailable] = useState(false);

  const handleAiExtract = async () => {
    const text = aiNote.trim();
    if (!text) {
      toast.error('Enter a short description of your surplus food first.');
      return;
    }
    setAiLoading(true);
    setAiUnavailable(false);
    try {
      const draft = await apiClient.extractAiIntake(text);
      setAiDraft(draft);
      const preparedAt = toLocalDatetimeInput(draft.prepared_at);
      const safeUntil = toLocalDatetimeInput(draft.last_suitable_consumption_time);
      const readyAt = toLocalDatetimeInput(draft.pickup_ready_at);
      if (readyAt) setPickupReadyAt(readyAt);
      const mapped: DraftItemState[] = draft.items.map((it) => ({
        ...emptyItem(),
        prepared_at: preparedAt ?? defaultLocalDatetime(-60),
        last_suitable_consumption_time: safeUntil ?? defaultLocalDatetime(180),
        food_name: it.food_name,
        category: it.category,
        dietary_tags: it.dietary_tags.length ? it.dietary_tags : ['VEGETARIAN'],
        allergens: it.allergens,
        thermal_regime: it.thermal_regime ?? 'HOT_HOLDING',
        quantity_offered: it.quantity_offered ?? 50,
        unit_code: it.unit_code,
        temp_at_submission_c: it.temp_at_submission_c,
        reading_source: it.temp_at_submission_c !== null ? 'MANUAL_PROBE' : 'UNAVAILABLE',
        // Guardrail: keep contamination & served unconfirmed until human checks them
        contamination_status: 'NO_KNOWN_CONTAMINATION',
        served_to_customers: false,
        ai_extracted: true,
        evidence_span: it.evidence_span,
      }));
      setItems(mapped);
      setDonorConfirmed(false);
      setSafetyReviewedChecked(false);
      toast.success(COPY.aiIntake.draftReady);
    } catch {
      setAiUnavailable(true);
      toast.error(COPY.aiIntake.unavailable);
    } finally {
      setAiLoading(false);
    }
  };

  const updateItem = (idx: number, patch: Partial<DraftItemState>) => {
    setItems((prev) => prev.map((it, i) => (i === idx ? { ...it, ...patch } : it)));
  };

  const handleSubmit = async () => {
    setValidationErrors([]);

    if (!safetyReviewedChecked) {
      setValidationErrors(['Please confirm that you manually checked all safety and consumption cutoff fields.']);
      return;
    }

    const payload = {
      pickup_location_id: locationId,
      pickup_ready_at: new Date(pickupReadyAt).toISOString(),
      pickup_deadline_at: new Date(pickupDeadlineAt).toISOString(),
      collection_preference: collectionPref,
      containers_provided_by: containersBy,
      donor_confirmation: donorConfirmed,
      items: items.map((it) => ({
        ...it,
        prepared_at: new Date(it.prepared_at).toISOString(),
        last_suitable_consumption_time: new Date(it.last_suitable_consumption_time).toISOString(),
        temp_at_submission_c: it.reading_source === 'UNAVAILABLE' ? null : it.temp_at_submission_c,
      })),
    };

    const parsed = createDonationFormSchema.safeParse(payload);
    if (!parsed.success) {
      setValidationErrors(parsed.error.issues.map((iss) => `${iss.path.join('.')}: ${iss.message}`));
      toast.error('Please resolve the highlighted form validation fields.');
      return;
    }

    setSubmitting(true);
    try {
      const created = await apiClient.createDonation(parsed.data);
      localStorage.removeItem(DRAFT_STORAGE_KEY);
      await qc.invalidateQueries({ queryKey: QUERY_KEYS.donations });
      toast.success(`Donation ${created.reference} submitted (${created.status}).`);
      if (created.status === 'MATCHABLE') {
        navigate(`/donor/match/${created.id}`);
      } else {
        navigate(`/donor/donations/${created.id}`);
      }
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Unable to submit donation.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AppShell role="DONOR">
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight text-text-primary">
              Report Eligible Surplus Food
            </h1>
            <p className="mt-1 text-sm text-text-secondary">{COPY.safety.intro}</p>
          </div>
          {autoSavedAt && (
            <span className="font-data rounded-full border border-border-subtle bg-surface px-3 py-1 text-[11px] text-text-muted">
              Draft auto-saved locally ({autoSavedAt})
            </span>
          )}
        </div>

        {/* Optional Non-Authoritative AI Intake Assistant */}
        <section className="rounded-xl border border-dashed border-primary/40 bg-surface p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Cpu className="h-4 w-4 text-primary" aria-hidden="true" />
              <h2 className="text-sm font-semibold text-text-primary">{COPY.aiIntake.heading}</h2>
              <span className="rounded bg-primary-soft px-2 py-0.5 text-[10px] font-semibold text-primary">
                Optional AI Draft · Human Confirmation Required
              </span>
            </div>
            <button
              type="button"
              onClick={() => setAiNote(SAMPLE_AI_NOTE)}
              className="text-xs font-semibold text-primary hover:underline"
            >
              Load demo caterer note
            </button>
          </div>

          <p className="mt-1 text-xs text-text-secondary">{COPY.aiIntake.helper}</p>

          <div className="mt-3 flex flex-col gap-3 sm:flex-row">
            <textarea
              rows={2}
              value={aiNote}
              onChange={(e) => setAiNote(e.target.value)}
              aria-label="Describe surplus food in plain language"
              placeholder="e.g., 150 servings Vegetable Rice and 100 servings Dal held at 68C..."
              className="w-full rounded-md border border-border-strong bg-canvas px-3 py-2 text-sm text-text-primary"
            />
            <button
              type="button"
              disabled={aiLoading}
              onClick={handleAiExtract}
              className="inline-flex min-h-[44px] shrink-0 items-center justify-center rounded-md bg-primary px-4 text-xs font-semibold text-primary-foreground hover:opacity-90 disabled:opacity-60"
            >
              {aiLoading ? COPY.aiIntake.processing : 'Draft form from note'}
            </button>
          </div>

          {aiUnavailable && (
            <p
              role="status"
              className="mt-3 rounded-md border border-warning/30 bg-warning-soft/40 p-3 text-xs text-warning"
            >
              {COPY.aiIntake.unavailable}
            </p>
          )}

          {aiDraft && (
            <div className="mt-3 rounded-md border border-warning/30 bg-warning-soft/40 p-3 text-xs text-text-primary">
              <div className="font-semibold text-warning">
                Missing required fields (AI never guesses safety or cutoff times):
              </div>
              <div className="mt-1 text-text-secondary">{aiDraft.missing_fields.join(' · ')}</div>
            </div>
          )}
        </section>

        {/* Step Indicator */}
        <div className="grid grid-cols-4 gap-2">
          {(
            [
              [1, '1. Food Items'],
              [2, '2. Prep & Safety'],
              [3, '3. Pickup Logistics'],
              [4, '4. Review & Sign-Off'],
            ] as const
          ).map(([s, label]) => (
            <button
              key={s}
              type="button"
              onClick={() => setStep(s)}
              className={cn(
                'min-h-[42px] rounded-md border px-2 py-2 text-xs font-semibold transition-colors',
                step === s
                  ? 'border-primary bg-primary text-primary-foreground'
                  : step > s
                    ? 'border-primary/40 bg-primary-soft/50 text-primary'
                    : 'border-border-subtle bg-surface text-text-secondary'
              )}
            >
              {label}
            </button>
          ))}
        </div>

        {/* Step 1: Food Items */}
        {step === 1 && (
          <div className="space-y-4">
            {items.map((item, idx) => (
              <div
                key={idx}
                className={cn(
                  'space-y-4 rounded-xl border bg-surface p-5',
                  item.ai_extracted ? 'border-dashed border-primary/50' : 'border-border-subtle'
                )}
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="text-sm font-semibold text-text-primary">Item #{idx + 1}</h3>
                    {item.ai_extracted && (
                      <span
                        title={item.evidence_span ? `Source quote: "${item.evidence_span}"` : undefined}
                        className="rounded bg-primary-soft px-2 py-0.5 text-[10px] font-semibold text-primary"
                      >
                        {COPY.aiIntake.chip}
                      </span>
                    )}
                  </div>
                  {items.length > 1 && (
                    <button
                      type="button"
                      onClick={() => setItems((prev) => prev.filter((_, i) => i !== idx))}
                      className="inline-flex items-center gap-1 text-xs font-semibold text-danger hover:underline"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                      <span>Remove</span>
                    </button>
                  )}
                </div>

                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
                  <div>
                    <label className="block text-xs font-semibold">Food name *</label>
                    <input
                      value={item.food_name}
                      onChange={(e) => updateItem(idx, { food_name: e.target.value })}
                      placeholder="e.g., Vegetable rice"
                      className="mt-1 h-11 w-full rounded-md border border-border-strong bg-canvas px-3 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold">Category *</label>
                    <select
                      value={item.category}
                      onChange={(e) => updateItem(idx, { category: e.target.value as FoodCategory })}
                      className="mt-1 h-11 w-full rounded-md border border-border-strong bg-canvas px-3 text-sm"
                    >
                      <option value="PREPARED_MEAL">Prepared Meal</option>
                      <option value="PRE_PACKED">Pre-Packed (FSSAI labelled)</option>
                      <option value="BAKERY_DRY">Bakery / Dry</option>
                      <option value="PRODUCE">Fresh Produce</option>
                    </select>
                  </div>
                  <div>
                    <label className="block text-xs font-semibold">Thermal regime *</label>
                    <select
                      value={item.thermal_regime}
                      onChange={(e) => updateItem(idx, { thermal_regime: e.target.value as ThermalRegime })}
                      className="mt-1 h-11 w-full rounded-md border border-border-strong bg-canvas px-3 text-sm"
                    >
                      <option value="HOT_HOLDING">HOT_HOLDING (&gt;= 60°C)</option>
                      <option value="CHILLED">CHILLED (&lt;= 5°C / Fridge &lt; 7°C)</option>
                      <option value="FROZEN">FROZEN (&lt;= -18°C)</option>
                      <option value="AMBIENT">AMBIENT (Sealed dry)</option>
                    </select>
                  </div>

                  <div>
                    <label className="block text-xs font-semibold">Quantity available *</label>
                    <input
                      type="number"
                      inputMode="numeric"
                      min={1}
                      step={1}
                      value={item.quantity_offered}
                      onChange={(e) => updateItem(idx, { quantity_offered: Number(e.target.value) })}
                      className="font-data mt-1 h-11 w-full rounded-md border border-border-strong bg-canvas px-3 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold">Unit code *</label>
                    <select
                      value={item.unit_code}
                      onChange={(e) => updateItem(idx, { unit_code: e.target.value as UnitCode })}
                      className="mt-1 h-11 w-full rounded-md border border-border-strong bg-canvas px-3 text-sm"
                    >
                      <option value="SERVINGS">SERVINGS</option>
                      <option value="KG">KG</option>
                      <option value="TRAYS">TRAYS</option>
                      <option value="PACKS">PACKS</option>
                    </select>
                  </div>

                  {(item.unit_code === 'KG' || item.unit_code === 'TRAYS') && (
                    <div>
                      <label className="block text-xs font-semibold">Estimated servings *</label>
                      <input
                        type="number"
                        inputMode="numeric"
                        min={1}
                        value={item.estimated_servings ?? ''}
                        onChange={(e) =>
                          updateItem(idx, {
                            estimated_servings: e.target.value ? Number(e.target.value) : null,
                          })
                        }
                        placeholder="Required for NGO capacity match"
                        className="font-data mt-1 h-11 w-full rounded-md border border-border-strong bg-canvas px-3 text-sm"
                      />
                    </div>
                  )}

                  <div>
                    <label className="block text-xs font-semibold">Dietary suitability</label>
                    <select
                      value={item.dietary_tags[0] || 'VEGETARIAN'}
                      onChange={(e) => updateItem(idx, { dietary_tags: [e.target.value] })}
                      className="mt-1 h-11 w-full rounded-md border border-border-strong bg-canvas px-3 text-sm"
                    >
                      <option value="VEGETARIAN">Vegetarian</option>
                      <option value="VEGAN">Vegan</option>
                      <option value="JAIN">Jain</option>
                      <option value="HALAL">Halal</option>
                      <option value="NON_VEGETARIAN">Non-Vegetarian</option>
                    </select>
                  </div>
                </div>
              </div>
            ))}

            <div className="flex flex-wrap items-center justify-between gap-3">
              <button
                type="button"
                onClick={() => setItems((prev) => [...prev, emptyItem()])}
                className="inline-flex min-h-[44px] items-center gap-1.5 rounded-md border border-border-strong bg-surface px-4 text-xs font-semibold text-text-primary hover:bg-elevated"
              >
                <Plus className="h-4 w-4" />
                <span>Add another food item</span>
              </button>
              <button
                type="button"
                onClick={() => setStep(2)}
                className="inline-flex min-h-[44px] items-center gap-1.5 rounded-md bg-primary px-5 text-sm font-semibold text-primary-foreground"
              >
                <span>Next: Prep & safety</span>
                <ArrowRight className="h-4 w-4" />
              </button>
            </div>
          </div>
        )}

        {/* Step 2: Preparation, Safety & Conditional FSSAI Pre-packed fields */}
        {step === 2 && (
          <div className="space-y-4">
            {items.map((item, idx) => (
              <div key={idx} className="space-y-4 rounded-xl border border-border-subtle bg-surface p-5">
                <h3 className="text-sm font-semibold text-text-primary">
                  Safety & Handling · {item.food_name || `Item #${idx + 1}`}
                </h3>

                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                  <div>
                    <label className="block text-xs font-semibold">Preparation date & time (IST) *</label>
                    <input
                      type="datetime-local"
                      value={item.prepared_at}
                      onChange={(e) => updateItem(idx, { prepared_at: e.target.value })}
                      className="font-data mt-1 h-11 w-full rounded-md border border-border-strong bg-canvas px-3 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold">Safe to consume until (IST) *</label>
                    <input
                      type="datetime-local"
                      value={item.last_suitable_consumption_time}
                      onChange={(e) =>
                        updateItem(idx, { last_suitable_consumption_time: e.target.value })
                      }
                      className="font-data mt-1 h-11 w-full rounded-md border border-border-strong bg-canvas px-3 text-sm"
                    />
                    <p className="mt-1 text-[11px] text-text-muted">{COPY.safety.deadlineHelper}</p>
                  </div>
                </div>

                {/* Served to customers & contamination checks */}
                <div className="grid grid-cols-1 gap-4 rounded-lg border border-border-subtle bg-canvas p-4 sm:grid-cols-2">
                  <div className="space-y-2">
                    <label className="flex items-start gap-2.5 text-xs font-semibold text-text-primary">
                      <input
                        type="checkbox"
                        checked={item.served_to_customers}
                        onChange={(e) => updateItem(idx, { served_to_customers: e.target.checked })}
                        className="mt-0.5 h-5 w-5 rounded border-border-strong accent-danger"
                      />
                      <span>Food was served to customers or returned from plates</span>
                    </label>
                    {item.served_to_customers && (
                      <div className="flex items-start gap-2 rounded bg-danger-soft p-2.5 text-xs text-danger">
                        <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" />
                        <span>{COPY.safety.servedWarning}</span>
                      </div>
                    )}
                  </div>

                  <div>
                    <label className="block text-xs font-semibold">Contamination status *</label>
                    <select
                      value={item.contamination_status}
                      onChange={(e) =>
                        updateItem(idx, { contamination_status: e.target.value as ContaminationStatus })
                      }
                      className="mt-1 h-11 w-full rounded-md border border-border-strong bg-canvas px-3 text-sm"
                    >
                      <option value="NO_KNOWN_CONTAMINATION">No known contamination</option>
                      <option value="UNKNOWN">Unknown — route to Admin review</option>
                      <option value="SUSPECTED">Suspected contamination — block flow</option>
                    </select>
                  </div>
                </div>

                {/* Storage & Measured Temp */}
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
                  <div>
                    <label className="block text-xs font-semibold">Storage / holding method *</label>
                    <input
                      value={item.storage_method}
                      onChange={(e) => updateItem(idx, { storage_method: e.target.value })}
                      className="mt-1 h-11 w-full rounded-md border border-border-strong bg-canvas px-3 text-sm"
                    />
                    <p className="mt-1 text-[11px] text-text-muted">{COPY.safety.storageHelper}</p>
                  </div>
                  <div>
                    <label className="block text-xs font-semibold">Reading source</label>
                    <select
                      value={item.reading_source}
                      onChange={(e) =>
                        updateItem(idx, {
                          reading_source: e.target.value as ReadingSource,
                          temp_at_submission_c: e.target.value === 'UNAVAILABLE' ? null : item.temp_at_submission_c,
                        })
                      }
                      className="mt-1 h-11 w-full rounded-md border border-border-strong bg-canvas px-3 text-sm"
                    >
                      <option value="MANUAL_PROBE">Manual calibrated probe</option>
                      <option value="LOGGER">Digital chiller/hot logger</option>
                      <option value="UNAVAILABLE">UNAVAILABLE (Not measured)</option>
                    </select>
                  </div>
                  <div>
                    <label className="block text-xs font-semibold">Measured temperature (°C)</label>
                    <input
                      type="number"
                      step="0.1"
                      inputMode="decimal"
                      disabled={item.reading_source === 'UNAVAILABLE'}
                      value={item.temp_at_submission_c ?? ''}
                      onChange={(e) =>
                        updateItem(idx, {
                          temp_at_submission_c: e.target.value === '' ? null : Number(e.target.value),
                        })
                      }
                      placeholder="e.g., 68.0"
                      className="font-data mt-1 h-11 w-full rounded-md border border-border-strong bg-canvas px-3 text-sm disabled:opacity-50"
                    />
                    <p className="mt-1 text-[11px] text-text-muted">{COPY.safety.temperatureHelper}</p>
                  </div>
                </div>

                {item.category === 'PRE_PACKED' && (
                  <div className="grid grid-cols-1 gap-3 rounded-lg border border-cold-chain/30 bg-cold-chain-soft/20 p-4 sm:grid-cols-4">
                    <div>
                      <label className="block text-xs font-semibold">Batch / lot # *</label>
                      <input
                        value={item.batch_number}
                        onChange={(e) => updateItem(idx, { batch_number: e.target.value })}
                        className="font-data mt-1 h-10 w-full rounded-md border border-border-strong bg-canvas px-2.5 text-xs"
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-semibold">FSSAI license</label>
                      <input
                        value={item.fssai_license}
                        onChange={(e) => updateItem(idx, { fssai_license: e.target.value })}
                        className="font-data mt-1 h-10 w-full rounded-md border border-border-strong bg-canvas px-2.5 text-xs"
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-semibold">Best before *</label>
                      <input
                        value={item.expiry_or_best_before}
                        onChange={(e) => updateItem(idx, { expiry_or_best_before: e.target.value })}
                        placeholder="2026-12-17T23:30"
                        className="font-data mt-1 h-10 w-full rounded-md border border-border-strong bg-canvas px-2.5 text-xs"
                      />
                    </div>
                    <label className="flex items-center gap-2 pt-5 text-xs font-semibold">
                      <input
                        type="checkbox"
                        checked={item.packaging_intact}
                        onChange={(e) => updateItem(idx, { packaging_intact: e.target.checked })}
                        className="h-4 w-4 accent-primary"
                      />
                      <span>Original seal intact *</span>
                    </label>
                  </div>
                )}
              </div>
            ))}

            <div className="flex justify-between">
              <button
                type="button"
                onClick={() => setStep(1)}
                className="inline-flex min-h-[44px] items-center gap-1.5 rounded-md border border-border-strong bg-surface px-4 text-sm font-semibold"
              >
                <ArrowLeft className="h-4 w-4" />
                <span>Back</span>
              </button>
              <button
                type="button"
                onClick={() => setStep(3)}
                className="inline-flex min-h-[44px] items-center gap-1.5 rounded-md bg-primary px-5 text-sm font-semibold text-primary-foreground"
              >
                <span>Next: Pickup logistics</span>
                <ArrowRight className="h-4 w-4" />
              </button>
            </div>
          </div>
        )}

        {/* Step 3: Pickup Logistics */}
        {step === 3 && (
          <div className="space-y-4 rounded-xl border border-border-subtle bg-surface p-5">
            <h3 className="text-base font-semibold text-text-primary">Pickup Location & Collection Window</h3>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div className="sm:col-span-2">
                <label className="block text-xs font-semibold">Pickup site *</label>
                <select
                  value={locationId}
                  onChange={(e) => setLocationId(e.target.value)}
                  className="mt-1 h-11 w-full rounded-md border border-border-strong bg-canvas px-3 text-sm"
                >
                  {locations.map((loc) => (
                    <option key={loc.id} value={loc.id}>
                      {loc.label} ({loc.area_label})
                    </option>
                  ))}
                </select>
                <p className="mt-1 text-[11px] text-text-muted">
                  Exact street address and contact remain hidden until an NGO accepts an offer.
                </p>
                {locations.length === 0 && (
                  <p className="mt-2 rounded-md border border-warning/30 bg-warning-soft/40 p-2.5 text-xs text-warning">
                    No pickup site is saved yet. Add one in{' '}
                    <Link to="/donor/profile" className="font-semibold underline">
                      Donor Profile
                    </Link>{' '}
                    before submitting.
                  </p>
                )}
              </div>

              <div>
                <label className="block text-xs font-semibold">Ready for pickup at (IST) *</label>
                <input
                  type="datetime-local"
                  value={pickupReadyAt}
                  onChange={(e) => setPickupReadyAt(e.target.value)}
                  className="font-data mt-1 h-11 w-full rounded-md border border-border-strong bg-canvas px-3 text-sm"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold">Latest pickup deadline (IST) *</label>
                <input
                  type="datetime-local"
                  value={pickupDeadlineAt}
                  onChange={(e) => setPickupDeadlineAt(e.target.value)}
                  className="font-data mt-1 h-11 w-full rounded-md border border-border-strong bg-canvas px-3 text-sm"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold">Collection arrangement</label>
                <select
                  value={collectionPref}
                  onChange={(e) => setCollectionPref(e.target.value as typeof collectionPref)}
                  className="mt-1 h-11 w-full rounded-md border border-border-strong bg-canvas px-3 text-sm"
                >
                  <option value="NO_PREFERENCE">No preference (Match any capable)</option>
                  <option value="NGO_OWN">NGO collects with own transport</option>
                  <option value="DONOR_DELIVERY">Donor delivers to recipient</option>
                  <option value="THIRD_PARTY">Third-party insulated courier</option>
                </select>
              </div>

              <div>
                <label className="block text-xs font-semibold">Insulated containers</label>
                <select
                  value={containersBy}
                  onChange={(e) => setContainersBy(e.target.value as typeof containersBy)}
                  className="mt-1 h-11 w-full rounded-md border border-border-strong bg-canvas px-3 text-sm"
                >
                  <option value="DONOR">Provided by Donor kitchen</option>
                  <option value="COLLECTOR_REQUIRED">Collector must bring insulated carriers</option>
                </select>
              </div>
            </div>

            <div className="flex justify-between pt-2">
              <button
                type="button"
                onClick={() => setStep(2)}
                className="inline-flex min-h-[44px] items-center gap-1.5 rounded-md border border-border-strong bg-surface px-4 text-sm font-semibold"
              >
                <ArrowLeft className="h-4 w-4" />
                <span>Back</span>
              </button>
              <button
                type="button"
                onClick={() => setStep(4)}
                className="inline-flex min-h-[44px] items-center gap-1.5 rounded-md bg-primary px-5 text-sm font-semibold text-primary-foreground"
              >
                <span>Next: Review & sign-off</span>
                <ArrowRight className="h-4 w-4" />
              </button>
            </div>
          </div>
        )}

        {/* Step 4: Review & Unchecked Mandatory Safety Confirmation */}
        {step === 4 && (
          <div className="space-y-4 rounded-xl border border-border-subtle bg-surface p-5">
            <h3 className="text-base font-semibold text-text-primary">Review & Human Safety Confirmation</h3>

            <div className="space-y-2">
              {items.map((it, idx) => (
                <div
                  key={idx}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-border-subtle bg-canvas p-3 text-xs"
                >
                  <div>
                    <span className="font-semibold text-text-primary">
                      {it.quantity_offered} {it.unit_code} · {it.food_name || 'Unnamed item'}
                    </span>
                    <div className="text-text-secondary">
                      {it.thermal_regime} · Temp:{' '}
                      {it.reading_source === 'UNAVAILABLE' || it.temp_at_submission_c === null
                        ? 'UNAVAILABLE'
                        : `${it.temp_at_submission_c}°C`}{' '}
                      · Contamination: {it.contamination_status}
                    </div>
                  </div>
                  <CheckCircle2 className="h-4 w-4 text-primary" />
                </div>
              ))}
            </div>

            <div className="space-y-3 rounded-lg border border-warning/30 bg-warning-soft/30 p-4">
              <div className="flex items-start gap-2 text-xs font-medium text-text-primary">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-warning" />
                <span>{COPY.safety.safetyNote}</span>
              </div>

              <label className="flex min-h-[44px] items-start gap-3 text-xs font-medium text-text-primary">
                <input
                  type="checkbox"
                  checked={safetyReviewedChecked}
                  onChange={(e) => setSafetyReviewedChecked(e.target.checked)}
                  className="mt-0.5 h-5 w-5 rounded border-border-strong accent-primary"
                />
                <span>
                  I manually verified preparation time, storage regime, measured temperature (or
                  UNAVAILABLE), and safe consumption cutoff for each item.
                </span>
              </label>

              <label className="flex min-h-[44px] items-start gap-3 text-xs font-medium text-text-primary">
                <input
                  type="checkbox"
                  checked={donorConfirmed}
                  onChange={(e) => setDonorConfirmed(e.target.checked)}
                  className="mt-0.5 h-5 w-5 rounded border-border-strong accent-primary"
                />
                <span>{COPY.safety.confirmation}</span>
              </label>
            </div>

            {validationErrors.length > 0 && (
              <div className="space-y-2 rounded-md border border-danger/30 bg-danger-soft p-3 text-xs text-danger">
                <ul className="list-disc space-y-1 pl-4">
                  {validationErrors.map((err) => (
                    <li key={err}>{err}</li>
                  ))}
                </ul>
                <button
                  type="button"
                  onClick={() => setStep(2)}
                  className="font-semibold underline"
                >
                  Return to Step 2 (Prep & Safety) to fix item fields
                </button>
              </div>
            )}

            <div className="flex justify-between pt-2">
              <button
                type="button"
                onClick={() => setStep(3)}
                className="inline-flex min-h-[44px] items-center gap-1.5 rounded-md border border-border-strong bg-surface px-4 text-sm font-semibold"
              >
                <ArrowLeft className="h-4 w-4" />
                <span>Back</span>
              </button>
              <button
                type="button"
                disabled={submitting}
                onClick={handleSubmit}
                className="inline-flex min-h-[46px] items-center gap-2 rounded-md bg-primary px-6 text-sm font-semibold text-primary-foreground hover:opacity-90 disabled:opacity-60"
              >
                <span>{submitting ? 'Validating & submitting...' : 'Submit donation'}</span>
                <ArrowRight className="h-4 w-4" />
              </button>
            </div>
          </div>
        )}
      </div>
    </AppShell>
  );
}
