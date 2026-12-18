import { useState } from 'react';
import { MapPin, Plus, ShieldCheck } from 'lucide-react';
import { toast } from 'sonner';
import { useQueryClient } from '@tanstack/react-query';
import { apiClient } from '@/api/client';
import { QUERY_KEYS, useLocations, useMe } from '@/api/hooks';
import { AppShell } from '@/components/layout/AppShell';
import { COPY } from '@/content/copy';

export function DonorProfilePage() {
  const { data: me } = useMe();
  const { data: locations = [] } = useLocations();
  const qc = useQueryClient();

  const [label, setLabel] = useState('');
  const [address, setAddress] = useState('');
  const [area, setArea] = useState('');

  const handleAddLocation = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!label.trim() || !address.trim()) return;
    await apiClient.createLocation({
      label,
      address_line: address,
      area_label: area || 'Jaipur',
      city: 'Jaipur',
      state: 'Rajasthan',
      postal_code: '302022',
      lat: 26.85,
      lng: 75.81,
    });
    await qc.invalidateQueries({ queryKey: QUERY_KEYS.locations });
    setLabel('');
    setAddress('');
    setArea('');
    toast.success('Pickup site added.');
  };

  return (
    <AppShell role="DONOR">
      <div className="space-y-6">
        <div>
          <h1 className="text-2xl font-semibold text-text-primary">Donor Profile & Pickup Sites</h1>
          <p className="mt-1 text-sm text-text-secondary">
            Manage organisation profile and verified loading-bay locations.
          </p>
        </div>

        <div className="rounded-xl border border-border-subtle bg-surface p-5">
          <div className="text-xs font-semibold uppercase tracking-wider text-text-muted">Account</div>
          <div className="mt-2 grid grid-cols-1 gap-3 text-sm sm:grid-cols-3">
            <div>
              <div className="text-xs text-text-muted">Display / Organisation</div>
              <div className="font-semibold text-text-primary">{me?.organization_name || me?.display_name}</div>
            </div>
            <div>
              <div className="text-xs text-text-muted">Donor Subtype</div>
              <div className="font-data font-semibold text-primary">{me?.donor_type || 'BUSINESS'}</div>
            </div>
            <div>
              <div className="text-xs text-text-muted">Authorised Email</div>
              <div className="font-data text-text-secondary">{me?.email}</div>
            </div>
          </div>
        </div>

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <div className="space-y-3 rounded-xl border border-border-subtle bg-surface p-5">
            <h2 className="text-base font-semibold text-text-primary">Saved Pickup Locations</h2>
            {locations.map((loc) => (
              <div key={loc.id} className="rounded-md border border-border-subtle bg-canvas p-3 text-xs">
                <div className="flex items-center gap-1.5 font-semibold text-text-primary">
                  <MapPin className="h-3.5 w-3.5 text-primary" />
                  <span>{loc.label}</span>
                </div>
                <div className="mt-1 text-text-secondary">{loc.address_line}</div>
                <div className="mt-0.5 text-text-muted">{loc.area_label}</div>
              </div>
            ))}
          </div>

          <form onSubmit={handleAddLocation} className="space-y-3 rounded-xl border border-border-subtle bg-surface p-5">
            <h2 className="text-base font-semibold text-text-primary">Add New Pickup Site</h2>
            <div>
              <label className="block text-xs font-semibold">Site label *</label>
              <input
                required
                value={label}
                onChange={(e) => setLabel(e.target.value)}
                placeholder="e.g., Central Kitchen Bay 1"
                className="mt-1 h-10 w-full rounded-md border border-border-strong bg-canvas px-3 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold">Street address *</label>
              <input
                required
                value={address}
                onChange={(e) => setAddress(e.target.value)}
                placeholder="Plot, lane, loading dock details"
                className="mt-1 h-10 w-full rounded-md border border-border-strong bg-canvas px-3 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold">Coarse locality label</label>
              <input
                value={area}
                onChange={(e) => setArea(e.target.value)}
                placeholder="e.g., C-Scheme, Jaipur"
                className="mt-1 h-10 w-full rounded-md border border-border-strong bg-canvas px-3 text-sm"
              />
            </div>
            <button
              type="submit"
              className="inline-flex min-h-[42px] items-center gap-1.5 rounded-md bg-primary px-4 text-xs font-semibold text-primary-foreground"
            >
              <Plus className="h-4 w-4" />
              <span>Save location</span>
            </button>
          </form>
        </div>
      </div>
    </AppShell>
  );
}

export function DonorHelpPage() {
  return (
    <AppShell role="DONOR">
      <div className="space-y-6">
        <div>
          <h1 className="text-2xl font-semibold text-text-primary">FSSAI Food-Handling & Cold-Chain Guide</h1>
          <p className="mt-1 text-sm text-text-secondary">{COPY.safety.safetyNote}</p>
        </div>

        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <div className="rounded-xl border border-border-subtle bg-surface p-5 text-sm">
            <div className="flex items-center gap-2 font-semibold text-text-primary">
              <ShieldCheck className="h-4 w-4 text-primary" />
              <span>Thermal Regimes & Danger Zone (5°C – 60°C)</span>
            </div>
            <ul className="mt-3 list-disc space-y-2 pl-5 text-xs text-text-secondary">
              <li>HOT_HOLDING: Transport at &gt;= 65.0°C and serve above 60.0°C within 4 hours.</li>
              <li>CHILLED: Transport at &lt;= 5.0°C; Community Fridge storage must stay below 7.0°C.</li>
              <li>FROZEN: Maintain &lt;= -18.0°C in dedicated freezer transport.</li>
              <li>Missing probe readings must be recorded as UNAVAILABLE — never fabricated.</li>
            </ul>
          </div>

          <div className="rounded-xl border border-border-subtle bg-surface p-5 text-sm">
            <div className="font-semibold text-text-primary">Eligibility Boundary</div>
            <ul className="mt-3 list-disc space-y-2 pl-5 text-xs text-text-secondary">
              <li>Only unused, unserved surplus food is eligible for standard donation matching.</li>
              <li>Plate returns or suspected contamination must never enter the ordinary donor flow.</li>
              <li>Exact street address and phone numbers remain masked until an NGO accepts an offer.</li>
            </ul>
          </div>
        </div>
      </div>
    </AppShell>
  );
}
