import { createClient, type SupabaseClient } from '@supabase/supabase-js';
import { IS_DEMO_MODE, LIVE_DEMO_AUTH } from './env';

const supabaseUrl = (import.meta.env.VITE_SUPABASE_URL || '').trim();
const supabaseAnonKey = (import.meta.env.VITE_SUPABASE_ANON_KEY || '').trim();
const TOKEN_KEY = 'rf-supabase-access-token';

/** Real Supabase Auth is active only when demo mode and live demo persona auth are both off. */
export const SUPABASE_AUTH_ENABLED =
  !IS_DEMO_MODE && !LIVE_DEMO_AUTH && Boolean(supabaseUrl && supabaseAnonKey);

export const supabase: SupabaseClient | null = SUPABASE_AUTH_ENABLED
  ? createClient(supabaseUrl, supabaseAnonKey, {
      auth: {
        persistSession: true,
        autoRefreshToken: true,
        detectSessionInUrl: true,
      },
    })
  : null;

export function clearAccessToken(): void {
  storeAccessToken(null);
}

export function storeAccessToken(token: string | null): void {
  try {
    if (token) {
      window.localStorage.setItem(TOKEN_KEY, token);
    } else {
      window.localStorage.removeItem(TOKEN_KEY);
    }
  } catch {
    // Browser storage can be unavailable.
  }
}

export async function initSupabaseAuth(): Promise<void> {
  if (!supabase) return;
  try {
    const { data } = await supabase.auth.getSession();
    storeAccessToken(data.session?.access_token ?? null);
  } catch {
    // A failed restore leaves the user signed out.
  }
  supabase.auth.onAuthStateChange((_event, session) => {
    storeAccessToken(session?.access_token ?? null);
  });
}
