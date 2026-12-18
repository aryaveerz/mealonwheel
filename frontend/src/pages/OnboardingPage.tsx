import { useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { Building2, Refrigerator, ShieldCheck, User } from 'lucide-react';
import { toast } from 'sonner';
import { apiClient } from '@/api/client';
import { demoStore } from '@/api/demo-store';
import { IS_DEMO_MODE } from '@/lib/env';
import { ThemeToggle } from '@/components/layout/ThemeToggle';
import { cn } from '@/lib/format';
import type { DonorSubtype, RecipientType } from '@/types/domain';

export function OnboardingPage() {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const initialMode = searchParams.get('role') === 'ngo' ? 'RECIPIENT' : 'DONOR';

  const [panelChoice, setPanelChoice] = useState<'DONOR' | 'RECIPIENT'>(initialMode);
  const [donorType, setDonorType] = useState<DonorSubtype>('CORPORATE_CAFETERIA');
  const [recipientType, setRecipientType] = useState<RecipientType>('NGO_SHELTER');
  const [orgName, setOrgName] = useState('');
  const [legalName, setLegalName] = useState('');
  const [city, setCity] = useState('Jaipur');
  const [area, setArea] = useState('');
  const [operatorName, setOperatorName] = useState('');
  const [operatingHours, setOperatingHours] = useState('06:00 - 23:00 IST');
  const [accessibilityNotes, setAccessibilityNotes] = useState('');
  const [maintenanceResp, setMaintenanceResp] = useState('');
  const [tempProbe, setTempProbe] = useState<'DIGITAL_PROBE' | 'MANUAL_PROBE' | 'LOGGER' | 'NONE'>('DIGITAL_PROBE');
  const [submitting, setSubmitting] = useState(false);

  const handleComplete = async (e: React.FormEvent) => {
    e.preventDefault();
    if (panelChoice === 'DONOR') {
      if (IS_DEMO_MODE) demoStore.switchPersona('user-donor-1');
      toast.success(`Donor profile (${donorType}) configured.`);
      navigate('/donor/create');
      return;
    }

    setSubmitting(true);
    try {
      await apiClient.submitNgoApplication({
        recipient_type: recipientType,
        legal_name: legalName || orgName,
        display_name: orgName,
        city,
        area_label: area || `${city} Central`,
        operator_name: recipientType === 'COMMUNITY_FRIDGE' ? operatorName : undefined,
        operating_hours: recipientType === 'COMMUNITY_FRIDGE' ? operatingHours : undefined,
        accessibility_notes: recipientType === 'COMMUNITY_FRIDGE' ? accessibilityNotes : undefined,
        maintenance_responsibility: recipientType === 'COMMUNITY_FRIDGE' ? maintenanceResp : undefined,
        temp_monitoring_capability: tempProbe,
      });
      if (IS_DEMO_MODE) demoStore.switchPersona('user-ngo-sahyog');
      toast.success('Recipient application submitted as PENDING for Admin verification.');
      navigate('/recipient/verification');
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Unable to submit application.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="relative min-h-screen text-text-primary">
      <div className="page-gradient-bg" aria-hidden="true" />
      <header className="relative z-10 border-b border-border-subtle bg-surface px-4 py-3">
        <div className="mx-auto flex max-w-[900px] items-center justify-between">
          <Link to="/" className="flex items-center gap-2 font-bold">
            <span className="flex h-8 w-8 items-center justify-center rounded-md bg-primary text-xs font-bold text-primary-foreground">
              MW
            </span>
            <span>MealOnWheel Onboarding</span>
          </Link>
          <ThemeToggle />
        </div>
      </header>

      <main className="relative z-10 mx-auto max-w-[900px] px-4 py-10">
        <form onSubmit={handleComplete} className="space-y-6 rounded-xl border border-border-subtle bg-surface p-6">
          <div>
            <h1 className="text-xl font-bold text-text-primary">How will you use MealOnWheel?</h1>
            <p className="mt-1 text-sm text-text-secondary">
              Unified 3-panel architecture: Individuals and businesses share Panel A; NGO Shelters
              and Community Fridges share Panel B.
            </p>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <button
              type="button"
              onClick={() => setPanelChoice('DONOR')}
              className={cn(
                'flex min-h-[72px] items-start gap-3 rounded-lg border p-4 text-left transition-colors',
                panelChoice === 'DONOR'
                  ? 'border-primary bg-primary-soft/30'
                  : 'border-border-subtle bg-canvas hover:bg-elevated'
              )}
            >
              <Building2 className="mt-0.5 h-5 w-5 text-primary" />
              <div>
                <div className="text-sm font-semibold">Panel A · Surplus Food Donor</div>
                <div className="text-xs text-text-secondary">
                  Individual, Corporate Cafeteria, Hotel, Restaurant, or Banquet
                </div>
              </div>
            </button>

            <button
              type="button"
              onClick={() => setPanelChoice('RECIPIENT')}
              className={cn(
                'flex min-h-[72px] items-start gap-3 rounded-lg border p-4 text-left transition-colors',
                panelChoice === 'RECIPIENT'
                  ? 'border-primary bg-primary-soft/30'
                  : 'border-border-subtle bg-canvas hover:bg-elevated'
              )}
            >
              <ShieldCheck className="mt-0.5 h-5 w-5 text-primary" />
              <div>
                <div className="text-sm font-semibold">Panel B · Recovery Recipient</div>
                <div className="text-xs text-text-secondary">
                  Verified NGO Shelter / Kitchen or Community Fridge Operator
                </div>
              </div>
            </button>
          </div>

          {panelChoice === 'DONOR' ? (
            <div className="space-y-4 border-t border-border-subtle pt-5">
              <label className="block text-xs font-semibold text-text-primary">Donor profile type</label>
              <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3">
                {(
                  [
                    ['INDIVIDUAL', 'Individual', User],
                    ['CORPORATE_CAFETERIA', 'Corporate Cafeteria', Building2],
                    ['WEDDING_BANQUET', 'Wedding / Banquet', Building2],
                    ['HOTEL', 'Hotel', Building2],
                    ['RESTAURANT', 'Restaurant', Building2],
                    ['BUSINESS', 'Other Food Business', Building2],
                  ] as const
                ).map(([code, label, Icon]) => (
                  <button
                    key={code}
                    type="button"
                    onClick={() => setDonorType(code)}
                    className={cn(
                      'flex min-h-[44px] items-center gap-2 rounded-md border px-3 py-2 text-xs font-semibold',
                      donorType === code
                        ? 'border-primary bg-primary-soft text-primary'
                        : 'border-border-subtle bg-canvas text-text-secondary'
                    )}
                  >
                    <Icon className="h-3.5 w-3.5" />
                    <span>{label}</span>
                  </button>
                ))}
              </div>
              <div>
                <label htmlFor="donor-org" className="block text-xs font-semibold text-text-primary">
                  Display / Organisation name
                </label>
                <input
                  id="donor-org"
                  required
                  value={orgName}
                  onChange={(e) => setOrgName(e.target.value)}
                  placeholder="e.g., Demo Convention Centre"
                  className="mt-1.5 h-11 w-full rounded-md border border-border-strong bg-canvas px-3 text-sm"
                />
              </div>
            </div>
          ) : (
            <div className="space-y-4 border-t border-border-subtle pt-5">
              <label className="block text-xs font-semibold text-text-primary">
                Recipient type (Unified Panel B)
              </label>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <button
                  type="button"
                  onClick={() => setRecipientType('NGO_SHELTER')}
                  className={cn(
                    'flex min-h-[52px] items-center gap-2.5 rounded-md border p-3 text-left text-xs font-semibold',
                    recipientType === 'NGO_SHELTER'
                      ? 'border-primary bg-primary-soft text-primary'
                      : 'border-border-subtle bg-canvas text-text-secondary'
                  )}
                >
                  <ShieldCheck className="h-4 w-4" />
                  <span>NGO_SHELTER (Shelter, Soup Kitchen, Relief Org)</span>
                </button>
                <button
                  type="button"
                  onClick={() => setRecipientType('COMMUNITY_FRIDGE')}
                  className={cn(
                    'flex min-h-[52px] items-center gap-2.5 rounded-md border p-3 text-left text-xs font-semibold',
                    recipientType === 'COMMUNITY_FRIDGE'
                      ? 'border-cold-chain bg-cold-chain-soft text-cold-chain'
                      : 'border-border-subtle bg-canvas text-text-secondary'
                  )}
                >
                  <Refrigerator className="h-4 w-4" />
                  <span>COMMUNITY_FRIDGE (Public Chilled Fridge Point)</span>
                </button>
              </div>

              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <div>
                  <label htmlFor="rec-display" className="block text-xs font-semibold">
                    Display name
                  </label>
                  <input
                    id="rec-display"
                    required
                    value={orgName}
                    onChange={(e) => setOrgName(e.target.value)}
                    placeholder="e.g., Vaishali Community Fridge"
                    className="mt-1 h-11 w-full rounded-md border border-border-strong bg-canvas px-3 text-sm"
                  />
                </div>
                <div>
                  <label htmlFor="rec-legal" className="block text-xs font-semibold">
                    Legal / Trust name
                  </label>
                  <input
                    id="rec-legal"
                    required
                    value={legalName}
                    onChange={(e) => setLegalName(e.target.value)}
                    placeholder="Registered Trust or Society"
                    className="mt-1 h-11 w-full rounded-md border border-border-strong bg-canvas px-3 text-sm"
                  />
                </div>
                <div>
                  <label htmlFor="rec-city" className="block text-xs font-semibold">
                    City
                  </label>
                  <input
                    id="rec-city"
                    required
                    value={city}
                    onChange={(e) => setCity(e.target.value)}
                    className="mt-1 h-11 w-full rounded-md border border-border-strong bg-canvas px-3 text-sm"
                  />
                </div>
                <div>
                  <label htmlFor="rec-area" className="block text-xs font-semibold">
                    Locality / Area label
                  </label>
                  <input
                    id="rec-area"
                    required
                    value={area}
                    onChange={(e) => setArea(e.target.value)}
                    placeholder="e.g., Vaishali Nagar, Jaipur"
                    className="mt-1 h-11 w-full rounded-md border border-border-strong bg-canvas px-3 text-sm"
                  />
                </div>
              </div>

              {recipientType === 'COMMUNITY_FRIDGE' && (
                <div className="grid grid-cols-1 gap-4 rounded-lg border border-cold-chain/30 bg-cold-chain-soft/20 p-4 sm:grid-cols-2">
                  <div>
                    <label htmlFor="cf-operator" className="block text-xs font-semibold">
                      Verified operator organisation
                    </label>
                    <input
                      id="cf-operator"
                      required
                      value={operatorName}
                      onChange={(e) => setOperatorName(e.target.value)}
                      placeholder="Responsible organisation name"
                      className="mt-1 h-11 w-full rounded-md border border-border-strong bg-canvas px-3 text-sm"
                    />
                  </div>
                  <div>
                    <label htmlFor="cf-hours" className="block text-xs font-semibold">
                      Stock-in & public access hours
                    </label>
                    <input
                      id="cf-hours"
                      required
                      value={operatingHours}
                      onChange={(e) => setOperatingHours(e.target.value)}
                      className="mt-1 h-11 w-full rounded-md border border-border-strong bg-canvas px-3 text-sm"
                    />
                  </div>
                  <div>
                    <label htmlFor="cf-probe" className="block text-xs font-semibold">
                      Temperature monitoring (&lt; 7°C)
                    </label>
                    <select
                      id="cf-probe"
                      value={tempProbe}
                      onChange={(e) => setTempProbe(e.target.value as typeof tempProbe)}
                      className="mt-1 h-11 w-full rounded-md border border-border-strong bg-canvas px-3 text-sm"
                    >
                      <option value="DIGITAL_PROBE">Digital probe (&lt; 7°C)</option>
                      <option value="LOGGER">Continuous temperature logger</option>
                      <option value="MANUAL_PROBE">Manual calibrated probe</option>
                      <option value="NONE">None</option>
                    </select>
                  </div>
                  <div>
                    <label htmlFor="cf-maint" className="block text-xs font-semibold">
                      Maintenance & sanitation lead
                    </label>
                    <input
                      id="cf-maint"
                      required
                      value={maintenanceResp}
                      onChange={(e) => setMaintenanceResp(e.target.value)}
                      placeholder="Named operator & cleaning schedule"
                      className="mt-1 h-11 w-full rounded-md border border-border-strong bg-canvas px-3 text-sm"
                    />
                  </div>
                  <div className="sm:col-span-2">
                    <label htmlFor="cf-access" className="block text-xs font-semibold">
                      Physical location & accessibility notes
                    </label>
                    <input
                      id="cf-access"
                      required
                      value={accessibilityNotes}
                      onChange={(e) => setAccessibilityNotes(e.target.value)}
                      placeholder="Step-free bay, lighting, security contact"
                      className="mt-1 h-11 w-full rounded-md border border-border-strong bg-canvas px-3 text-sm"
                    />
                  </div>
                </div>
              )}
            </div>
          )}

          <div className="flex justify-end gap-3 pt-2">
            <button
              type="submit"
              disabled={submitting}
              className="inline-flex min-h-[44px] items-center rounded-md bg-primary px-5 text-sm font-semibold text-primary-foreground hover:opacity-90 disabled:opacity-60"
            >
              {submitting ? 'Submitting...' : panelChoice === 'DONOR' ? 'Continue to Donor Panel' : 'Submit Verification Application'}
            </button>
          </div>
        </form>
      </main>
    </div>
  );
}
