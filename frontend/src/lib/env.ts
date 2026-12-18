const explicitDemo = import.meta.env.VITE_DEMO_MODE;

// Production builds default to live mode. Local dev stays in demo mode unless
// VITE_DEMO_MODE=false is set explicitly.
export const IS_DEMO_MODE =
  explicitDemo === 'true' || (import.meta.env.DEV && explicitDemo !== 'false');

// Stage mode: live backend with DEMO_MODE=true and seeded UUID personas.
export const LIVE_DEMO_AUTH =
  !IS_DEMO_MODE && import.meta.env.VITE_LIVE_DEMO_AUTH === 'true';

function resolveApiBase(): string {
  const raw = (import.meta.env.VITE_API_BASE_URL || '').trim().replace(/\/+$/, '');
  if (!raw) return '/api/v1';
  return raw.endsWith('/api/v1') ? raw : `${raw}/api/v1`;
}

export const API_BASE = resolveApiBase();
