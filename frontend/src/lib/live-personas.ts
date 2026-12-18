import type { AuthRole } from './auth';
import type { RecipientType, UserProfile } from '@/types/domain';

export interface LivePersona {
  id: string;
  email: string;
  display_name: string;
  role: AuthRole;
  organization_name: string;
  recipient_type?: RecipientType;
  verification_status?: string;
}

/** Seeded UUID personas from backend/app/scripts/seed_synthetic.py. */
export const LIVE_PERSONAS: LivePersona[] = [
  {
    id: '11111111-1111-1111-1111-111111111101',
    email: 'donor@mealonwheel.demo',
    display_name: 'Demo Convention Centre',
    role: 'DONOR',
    organization_name: 'Demo Convention Centre',
  },
  {
    id: '22222222-2222-2222-2222-222222222201',
    email: 'sahyog@mealonwheel.demo',
    display_name: 'Sahyog Coordinator',
    role: 'NGO',
    organization_name: 'Sahyog Shelter',
    recipient_type: 'NGO_SHELTER',
    verification_status: 'VERIFIED',
  },
  {
    id: '22222222-2222-2222-2222-222222222202',
    email: 'udaan@mealonwheel.demo',
    display_name: 'Udaan Coordinator',
    role: 'NGO',
    organization_name: 'Udaan Foundation',
    recipient_type: 'NGO_SHELTER',
    verification_status: 'VERIFIED',
  },
  {
    id: '22222222-2222-2222-2222-222222222203',
    email: 'seva@mealonwheel.demo',
    display_name: 'Seva Coordinator',
    role: 'NGO',
    organization_name: 'Seva Community Kitchen',
    recipient_type: 'NGO_SHELTER',
    verification_status: 'VERIFIED',
  },
  {
    id: '22222222-2222-2222-2222-222222222204',
    email: 'karuna@mealonwheel.demo',
    display_name: 'Karuna Coordinator',
    role: 'NGO',
    organization_name: 'Karuna Relief Kitchen',
    recipient_type: 'NGO_SHELTER',
    verification_status: 'VERIFIED',
  },
  {
    id: '22222222-2222-2222-2222-222222222205',
    email: 'fridge@mealonwheel.demo',
    display_name: 'Civic Fridge Operator',
    role: 'NGO',
    organization_name: 'Jaipur Central Community Fridge',
    recipient_type: 'COMMUNITY_FRIDGE',
    verification_status: 'VERIFIED',
  },
  {
    id: '22222222-2222-2222-2222-222222222206',
    email: 'asha@mealonwheel.demo',
    display_name: 'Asha Coordinator',
    role: 'NGO',
    organization_name: 'Asha Night Shelter',
    recipient_type: 'NGO_SHELTER',
    verification_status: 'VERIFIED',
  },
  {
    id: '22222222-2222-2222-2222-222222222207',
    email: 'navjeevan@mealonwheel.demo',
    display_name: 'Navjeevan Coordinator',
    role: 'NGO',
    organization_name: 'Navjeevan Trust',
    recipient_type: 'NGO_SHELTER',
    verification_status: 'PENDING',
  },
  {
    id: '22222222-2222-2222-2222-222222222208',
    email: 'outer@mealonwheel.demo',
    display_name: 'Outer Shelter Coordinator',
    role: 'NGO',
    organization_name: 'Outer Shelter',
    recipient_type: 'NGO_SHELTER',
    verification_status: 'VERIFIED',
  },
  {
    id: '33333333-3333-3333-3333-333333333301',
    email: 'admin@mealonwheel.demo',
    display_name: 'Jaipur Ops Admin',
    role: 'ADMIN',
    organization_name: 'MealOnWheel Operations',
  },
];

const PERSONA_STORAGE_KEY = 'mealonwheel_live_persona';
const DEFAULT_PERSONA_ID = LIVE_PERSONAS[0].id;

function storageAvailable(): boolean {
  try {
    return typeof window !== 'undefined' && Boolean(window.localStorage);
  } catch {
    return false;
  }
}

export function getActiveLivePersonaId(): string {
  if (!storageAvailable()) return DEFAULT_PERSONA_ID;
  try {
    const stored = window.localStorage.getItem(PERSONA_STORAGE_KEY);
    if (stored && LIVE_PERSONAS.some((p) => p.id === stored)) return stored;
  } catch {
    // Storage can be blocked.
  }
  return DEFAULT_PERSONA_ID;
}

export function setActiveLivePersonaId(personaId: string): void {
  if (!LIVE_PERSONAS.some((p) => p.id === personaId)) return;
  try {
    window.localStorage.setItem(PERSONA_STORAGE_KEY, personaId);
  } catch {
    // Storage can be blocked.
  }
}

export function getActiveLivePersona(): LivePersona {
  const id = getActiveLivePersonaId();
  return LIVE_PERSONAS.find((p) => p.id === id) ?? LIVE_PERSONAS[0];
}

export function livePersonaById(personaId: string): LivePersona | undefined {
  return LIVE_PERSONAS.find((p) => p.id === personaId);
}

/**
 * Resolve which seeded persona to use for a live-demo sign-in.
 * Known seeded emails win. Otherwise pick the first persona with the chosen role.
 */
export function resolveLivePersonaForLogin(email: string, roleHint: AuthRole): LivePersona {
  const normalized = email.trim().toLowerCase();
  const byEmail = LIVE_PERSONAS.find((p) => p.email.toLowerCase() === normalized);
  if (byEmail) return byEmail;
  if (roleHint === 'ADMIN') {
    return LIVE_PERSONAS.find((p) => p.role === 'ADMIN') ?? LIVE_PERSONAS[0];
  }
  if (roleHint === 'NGO') {
    return LIVE_PERSONAS.find((p) => p.role === 'NGO') ?? LIVE_PERSONAS[0];
  }
  return LIVE_PERSONAS[0];
}

export function livePersonaToProfile(persona: LivePersona): UserProfile {
  return {
    id: persona.id,
    email: persona.email,
    display_name: persona.display_name,
    role: persona.role === 'NGO' ? 'NGO_MEMBER' : persona.role,
    account_status: 'ACTIVE',
    organization_name: persona.organization_name,
    recipient_type: persona.recipient_type,
  };
}
