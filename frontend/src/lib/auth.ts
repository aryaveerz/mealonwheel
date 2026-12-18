import { clearAccessToken, supabase } from './supabase';

export type AuthRole = 'DONOR' | 'NGO' | 'ADMIN';

/** Built-in Operations Admin credentials for the local admin login page. */
export const ADMIN_EMAIL = 'admin@mealonwheel.test';
export const ADMIN_PASSWORD = 'admin123';

export interface Account {
  id: string;
  name: string;
  email: string;
  password: string;
  role: AuthRole;
  createdAt: string;
}

export interface Session {
  name: string;
  email: string;
  role: AuthRole;
}

export type AuthErrorKey = 'accountExists' | 'noAccount' | 'wrongPassword';

export type AuthResult =
  | { ok: true; session: Session }
  | { ok: false; error: AuthErrorKey };

const ACCOUNTS_KEY = 'rf-accounts';
const SESSION_KEY = 'rf-session';

function canUseStorage(): boolean {
  try {
    return typeof window !== 'undefined' && Boolean(window.localStorage);
  } catch {
    return false;
  }
}

function readAccounts(): Account[] {
  if (!canUseStorage()) return [];
  try {
    const raw = window.localStorage.getItem(ACCOUNTS_KEY);
    if (!raw) return [];
    const parsed: unknown = JSON.parse(raw);
    return Array.isArray(parsed) ? (parsed as Account[]) : [];
  } catch {
    return [];
  }
}

function writeAccounts(accounts: Account[]): void {
  try {
    window.localStorage.setItem(ACCOUNTS_KEY, JSON.stringify(accounts));
  } catch {
    // Storage can be full or blocked.
  }
}

function saveSession(session: Session): void {
  try {
    window.localStorage.setItem(SESSION_KEY, JSON.stringify(session));
  } catch {
    // Storage can be blocked.
  }
}

export function getSession(): Session | null {
  if (!canUseStorage()) return null;
  try {
    const raw = window.localStorage.getItem(SESSION_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Partial<Session>;
    if (!parsed || typeof parsed.email !== 'string') return null;
    if (parsed.role !== 'DONOR' && parsed.role !== 'NGO' && parsed.role !== 'ADMIN') return null;
    return {
      name: typeof parsed.name === 'string' ? parsed.name : '',
      email: parsed.email,
      role: parsed.role,
    };
  } catch {
    return null;
  }
}

export function signUp(input: {
  name: string;
  email: string;
  password: string;
  role: AuthRole;
}): AuthResult {
  const email = input.email.trim().toLowerCase();
  const accounts = readAccounts();
  if (accounts.some((account) => account.email === email)) {
    return { ok: false, error: 'accountExists' };
  }

  const account: Account = {
    id: `acc-${Date.now().toString(36)}`,
    name: input.name.trim(),
    email,
    password: input.password,
    role: input.role,
    createdAt: new Date().toISOString(),
  };
  writeAccounts([...accounts, account]);

  const session: Session = { name: account.name, email: account.email, role: account.role };
  saveSession(session);
  return { ok: true, session };
}

export function signIn(emailInput: string, password: string): AuthResult {
  const email = emailInput.trim().toLowerCase();
  const account = readAccounts().find((item) => item.email === email);
  if (!account) return { ok: false, error: 'noAccount' };
  if (account.password !== password) return { ok: false, error: 'wrongPassword' };

  const session: Session = { name: account.name, email: account.email, role: account.role };
  saveSession(session);
  return { ok: true, session };
}

export function adminSignIn(emailInput: string, password: string): AuthResult {
  const email = emailInput.trim().toLowerCase();
  if (email !== ADMIN_EMAIL || password !== ADMIN_PASSWORD) {
    return { ok: false, error: 'wrongPassword' };
  }
  const session: Session = {
    name: 'MealOnWheel Operations Admin',
    email: ADMIN_EMAIL,
    role: 'ADMIN',
  };
  saveSession(session);
  return { ok: true, session };
}

export function persistSession(session: Session): void {
  saveSession(session);
}

export function signOut(): void {
  try {
    window.localStorage.removeItem(SESSION_KEY);
  } catch {
    // Storage can be blocked.
  }
  clearAccessToken();
  void supabase?.auth.signOut();
}

/** Persist a local session for a seeded live-demo persona. Used only when the backend runs DEMO_MODE. */
export function activateLivePersona(personaId: string, persona: { email: string; display_name: string; role: 'DONOR' | 'NGO' | 'ADMIN' }): Session {
  const session: Session = {
    name: persona.display_name,
    email: persona.email,
    role: persona.role,
  };
  saveSession(session);
  try {
    window.localStorage.setItem('mealonwheel_live_persona', personaId);
  } catch {
    // Storage can be blocked.
  }
  return session;
}
