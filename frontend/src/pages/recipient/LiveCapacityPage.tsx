import { useEffect, useState } from 'react';
import { Gauge, Save } from 'lucide-react';
import { toast } from 'sonner';
import { useQueryClient } from '@tanstack/react-query';
import { apiClient } from '@/api/client';
import { useMyNgo } from '@/api/hooks';
import { AppShell } from '@/components/layout/AppShell';
import { formatTimeIST } from '@/lib/format';
import type { FoodCategory, TransportMode } from '@/types/domain';

export function LiveCapacityPage() {
  const { data: myOrg } = useMyNgo();
  const qc = useQueryClient();

  const [demand, setDemand] = useState(100);
  const [capacity, setCapacity] = useState(120);
  const [minimum, setMinimum] = useState(40);
  const [partial, setPartial] = useState(true);
  const [windowHours, setWindowHours] = useState('18:00 - 23:30 IST');
  const [transport, setTransport] = useState<TransportMode>('NGO_OWN');
  const [insulated, setInsulated] = useState(true);
  const [coldStorage, setColdStorage] = useState(true);
  const [hotHolding, setHotHolding] = useState(true);
  const [frozenStorage, setFrozenStorage] = useState(false);
  const [reheat, setReheat] = useState(true);
  const [categories, setCategories] = useState<FoodCategory[]>(['PREPARED_MEAL', 'PRE_PACKED']);

  useEffect(() => {
    if (myOrg) {
      setDemand(myOrg.current_demand);
      setCapacity(myOrg.available_intake_capacity);
      setMinimum(myOrg.minimum_quantity);
      setPartial(myOrg.partial_acceptance);
      setWindowHours(myOrg.collection_availability);
      setTransport(myOrg.collection_capability.transport_mode);
      setInsulated(myOrg.collection_capability.can_provide_insulated_containers);
      setColdStorage(myOrg.storage_capability.cold_storage);
      setHotHolding(myOrg.storage_capability.hot_holding);
      setFrozenStorage(myOrg.storage_capability.frozen_storage);
      setReheat(myOrg.storage_capability.reheating_available);
      setCategories(myOrg.food_categories_accepted);
    }
  }, [myOrg]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!myOrg) return;
    try {
      await apiClient.updateRecipientCapacity(myOrg.id, {
        current_demand: demand,
        available_intake_capacity: capacity,
        minimum_quantity: minimum,
        partial_acceptance: partial,
        collection_availability: windowHours,
        transport_mode: transport,
        can_provide_insulated_containers: insulated,
        cold_storage: coldStorage,
        hot_holding: hotHolding,
        frozen_storage: frozenStorage,
        reheating_available: reheat,
        food_categories_accepted: categories,
      });
      await qc.invalidateQueries();
      toast.success('Live availability and thermal capabilities updated.');
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Unable to update capacity.');
    }
  };

  return (
    <AppShell role="NGO_MEMBER">
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h1 className="text-2xl font-semibold text-text-primary">Live Availability & Capacity</h1>
            <p className="mt-1 text-sm text-text-secondary">
              Demand, available intake capacity, and minimum offer size are independent constraints in matching.
            </p>
          </div>
          {myOrg && (
            <span className="font-data rounded-full border border-border-subtle bg-surface px-3 py-1 text-xs text-text-muted">
              Last refreshed: {formatTimeIST(myOrg.last_availability_updated_at)}
            </span>
          )}
        </div>

        <form onSubmit={handleSave} className="space-y-6 rounded-xl border border-border-subtle bg-surface p-6">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <div>
              <label className="block text-xs font-semibold">Available intake capacity (SERVINGS)</label>
              <input
                type="number"
                min={0}
                value={capacity}
                onChange={(e) => setCapacity(Number(e.target.value))}
                className="font-data mt-1 h-11 w-full rounded-md border border-border-strong bg-canvas px-3 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold">Current requested demand (SERVINGS)</label>
              <input
                type="number"
                min={0}
                value={demand}
                onChange={(e) => setDemand(Number(e.target.value))}
                className="font-data mt-1 h-11 w-full rounded-md border border-border-strong bg-canvas px-3 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold">Minimum accepted per offer</label>
              <input
                type="number"
                min={1}
                value={minimum}
                onChange={(e) => setMinimum(Number(e.target.value))}
                className="font-data mt-1 h-11 w-full rounded-md border border-border-strong bg-canvas px-3 text-sm"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label className="block text-xs font-semibold">Collection / receiving hours</label>
              <input
                value={windowHours}
                onChange={(e) => setWindowHours(e.target.value)}
                className="mt-1 h-11 w-full rounded-md border border-border-strong bg-canvas px-3 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold">Transport / collection mode</label>
              <select
                value={transport}
                onChange={(e) => setTransport(e.target.value as TransportMode)}
                className="mt-1 h-11 w-full rounded-md border border-border-strong bg-canvas px-3 text-sm"
              >
                <option value="NGO_OWN">NGO_OWN (Own vehicle / volunteer)</option>
                <option value="DONOR_DELIVERY">DONOR_DELIVERY</option>
                <option value="THIRD_PARTY">THIRD_PARTY</option>
                <option value="NONE">NONE</option>
              </select>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3 rounded-lg border border-border-subtle bg-canvas p-4 sm:grid-cols-3 text-xs font-semibold">
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={partial} onChange={(e) => setPartial(e.target.checked)} className="h-4 w-4 accent-primary" />
              <span>Accepts partial quantities</span>
            </label>
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={hotHolding} onChange={(e) => setHotHolding(e.target.checked)} className="h-4 w-4 accent-primary" />
              <span>Hot-holding (&gt;= 60°C)</span>
            </label>
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={coldStorage} onChange={(e) => setColdStorage(e.target.checked)} className="h-4 w-4 accent-primary" />
              <span>Cold storage (&lt; 7°C)</span>
            </label>
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={frozenStorage} onChange={(e) => setFrozenStorage(e.target.checked)} className="h-4 w-4 accent-primary" />
              <span>Frozen storage (&lt;= -18°C)</span>
            </label>
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={insulated} onChange={(e) => setInsulated(e.target.checked)} className="h-4 w-4 accent-primary" />
              <span>Insulated carriers available</span>
            </label>
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={reheat} onChange={(e) => setReheat(e.target.checked)} className="h-4 w-4 accent-primary" />
              <span>Reheating to &gt;= 70°C</span>
            </label>
          </div>

          <div className="flex justify-end">
            <button
              type="submit"
              className="inline-flex min-h-[44px] items-center gap-2 rounded-md bg-primary px-5 text-sm font-semibold text-primary-foreground"
            >
              <Save className="h-4 w-4" />
              <span>Publish live availability</span>
            </button>
          </div>
        </form>

        {myOrg?.weekly_schedule && myOrg.weekly_schedule.length > 0 && (
          <div className="rounded-xl border border-border-subtle bg-surface p-5">
            <div className="flex items-center gap-2 text-sm font-semibold text-text-primary">
              <Gauge className="h-4 w-4 text-primary" />
              <span>Standing Weekly Capacity Schedule</span>
            </div>
            <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
              {myOrg.weekly_schedule.map((slot) => (
                <div key={slot.day} className="rounded-md border border-border-subtle bg-canvas p-3 text-xs">
                  <div className="font-semibold text-text-primary">{slot.day}</div>
                  <div className="text-text-secondary">{slot.shift}</div>
                  <div className="font-data mt-1 text-primary">Default cap: {slot.capacity} servings</div>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </AppShell>
  );
}
