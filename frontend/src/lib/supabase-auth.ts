import { ApiRequestError, apiClient } from '@/api/client';
import type { UserProfile } from '@/types/domain';
import { persistSession, type Session } from './auth';
import { clearAccessToken, storeAccessToken, supabase } from './supabase';

export type SupabaseAuthResult =
  | { ok: true; session: Session; requiresEmailConfirmation?: boolean }
  | { ok: false; error: string };

export function persistProfileSession(
  me: UserProfile,
  emailFallback: string,
  nameFallback: string
): Session {
  const role = me.role === 'ADMIN' ? 'ADMIN' : me.role === 'NGO_MEMBER' ? 'NGO' : 'DONOR';
  const session: Session = {
    name: me.display_name || nameFallback,
    email: me.email || emailFallback,
    role,
  };
  persistSession(session);
  return session;
}

function friendlyAuthError(message: string | undefined): string {
  const lower = (message ?? '').toLowerCase();
  if (lower.includes('invalid login credentials')) {
    return 'Wrong email or password.';
  }
  if (lower.includes('email not confirmed')) {
    return 'Confirm your email address before signing in.';
  }
  if (lower.includes('already registered') || lower.includes('already exists')) {
    return 'An account with this email already exists. Sign in instead.';
  }
  return message || 'Authentication failed.';
}

export async function supabaseSignIn(email: string, password: string): Promise<SupabaseAuthResult> {
  if (!supabase) {
    return { ok: false, error: 'Supabase Auth is not configured for this build.' };
  }
  const normalizedEmail = email.trim().toLowerCase();
  const { data, error } = await supabase.auth.signInWithPassword({
    email: normalizedEmail,
    password,
  });
  if (error || !data.session) {
    return { ok: false, error: friendlyAuthError(error?.message) };
  }
  storeAccessToken(data.session.access_token);
  try {
    const me = await apiClient.getMe();
    const session = persistProfileSession(me, normalizedEmail, normalizedEmail);
    return { ok: true, session };
  } catch (err) {
    clearAccessToken();
    await supabase.auth.signOut();
    return {
      ok: false,
      error:
        err instanceof Error
          ? err.message
          : 'No application profile exists for this account. Sign up first.',
    };
  }
}

export async function supabaseSignUp(input: {
  name: string;
  email: string;
  password: string;
  role: 'DONOR' | 'NGO';
}): Promise<SupabaseAuthResult> {
  if (!supabase) {
    return { ok: false, error: 'Supabase Auth is not configured for this build.' };
  }
  const normalizedEmail = input.email.trim().toLowerCase();
  const { data, error } = await supabase.auth.signUp({
    email: normalizedEmail,
    password: input.password,
    options: {
      data: { display_name: input.name.trim(), requested_role: input.role },
    },
  });
  if (error) {
    return { ok: false, error: friendlyAuthError(error.message) };
  }
  if (!data.session) {
    return {
      ok: true,
      session: { name: input.name.trim(), email: normalizedEmail, role: input.role },
      requiresEmailConfirmation: true,
    };
  }
  storeAccessToken(data.session.access_token);
  try {
    let profile: UserProfile | null = null;
    try {
      profile = await apiClient.bootstrapProfile({
        display_name: input.name.trim(),
        role: input.role === 'NGO' ? 'NGO_MEMBER' : 'DONOR',
      });
    } catch (err) {
      if (!(err instanceof ApiRequestError && err.code === 'PROFILE_ALREADY_EXISTS')) {
        throw err;
      }
    }
    let me: UserProfile;
    if (profile) {
      me = profile;
    } else if (input.role === 'NGO') {
      // A fresh NGO account has no active membership until onboarding submits an application.
      me = {
        id: data.session.user.id,
        email: normalizedEmail,
        display_name: input.name.trim(),
        role: 'NGO_MEMBER',
        account_status: 'ACTIVE',
      };
    } else {
      me = await apiClient.getMe();
    }
    const session = persistProfileSession(me, normalizedEmail, input.name.trim());
    return { ok: true, session };
  } catch (err) {
    clearAccessToken();
    await supabase.auth.signOut();
    return { ok: false, error: err instanceof Error ? err.message : 'Unable to create profile.' };
  }
}
