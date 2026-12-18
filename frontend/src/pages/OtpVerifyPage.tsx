import { useEffect, useMemo, useRef, useState, type ClipboardEvent, type KeyboardEvent } from 'react';
import { Link, Navigate, useLocation, useNavigate, useSearchParams } from 'react-router-dom';
import { ArrowLeft, ArrowRight, CheckCircle2, Loader2, LockKeyhole, MailCheck, RotateCcw } from 'lucide-react';
import { toast } from 'sonner';
import { ApiRequestError, apiClient } from '@/api/client';
import { ThemeToggle } from '@/components/layout/ThemeToggle';
import { BRAND_LOGO_SRC } from '@/lib/brand';
import { persistProfileSession } from '@/lib/supabase-auth';
import { storeAccessToken, clearAccessToken } from '@/lib/supabase';
import { IS_DEMO_MODE } from '@/lib/env';
import type { UserProfile } from '@/types/domain';

const OTP_LENGTH = 6;

function maskEmail(email: string): string {
  const [local, domain] = email.split('@');
  if (!local || !domain) return email;
  const visible = local.slice(0, Math.min(2, local.length));
  return `${visible}${'*'.repeat(Math.max(2, local.length - visible.length))}@${domain}`;
}

function homeForProfile(profile: UserProfile): string {
  if (profile.role === 'ADMIN') return '/admin';
  if (profile.role === 'NGO_MEMBER') return '/recipient';
  return '/donor';
}

export function OtpVerifyPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const [searchParams] = useSearchParams();

  const email = (searchParams.get('email') || '').trim().toLowerCase();
  const roleParam = searchParams.get('role') === 'ngo' ? 'NGO' : 'DONOR';
  const modeParam = searchParams.get('mode') === 'signup' ? 'signup' : 'login';
  const state = (location.state as { name?: string; resendAfter?: number } | null) ?? {};
  const displayName = (state.name || '').trim();

  const [digits, setDigits] = useState<string[]>(Array.from({ length: OTP_LENGTH }, () => ''));
  const [verifying, setVerifying] = useState(false);
  const [resending, setResending] = useState(false);
  const [cooldown, setCooldown] = useState(state.resendAfter ?? 60);
  const [error, setError] = useState('');
  const [verified, setVerified] = useState(false);
  const inputs = useRef<Array<HTMLInputElement | null>>([]);

  const code = useMemo(() => digits.join(''), [digits]);
  const isComplete = code.length === OTP_LENGTH;

  useEffect(() => {
    if (cooldown <= 0) return;
    const timer = window.setInterval(() => {
      setCooldown((value) => (value <= 1 ? 0 : value - 1));
    }, 1000);
    return () => window.clearInterval(timer);
  }, [cooldown]);

  useEffect(() => {
    if (email) inputs.current[0]?.focus();
  }, [email]);

  if (!email) {
    return <Navigate to="/login" replace />;
  }

  const setCodeAt = (index: number, rawValue: string) => {
    const clean = rawValue.replace(/\D/g, '');
    if (!clean) return;
    setError('');
    setDigits((prev) => {
      const next = [...prev];
      const chars = clean.slice(0, OTP_LENGTH - index).split('');
      chars.forEach((char, offset) => {
        if (index + offset < OTP_LENGTH) next[index + offset] = char;
      });
      return next;
    });
    const nextIndex = Math.min(OTP_LENGTH - 1, index + clean.length);
    inputs.current[nextIndex]?.focus();
  };

  const handleChange = (index: number, value: string) => {
    const clean = value.replace(/\D/g, '');
    if (clean.length > 1) {
      setCodeAt(index, clean);
      return;
    }
    setError('');
    setDigits((prev) => {
      const next = [...prev];
      next[index] = clean;
      return next;
    });
    if (clean && index < OTP_LENGTH - 1) inputs.current[index + 1]?.focus();
  };

  const handleKeyDown = (index: number, event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === 'Backspace') {
      event.preventDefault();
      setError('');
      setDigits((prev) => {
        const next = [...prev];
        if (next[index]) {
          next[index] = '';
        } else if (index > 0) {
          next[index - 1] = '';
          inputs.current[index - 1]?.focus();
        }
        return next;
      });
    } else if (event.key === 'ArrowLeft' && index > 0) {
      inputs.current[index - 1]?.focus();
    } else if (event.key === 'ArrowRight' && index < OTP_LENGTH - 1) {
      inputs.current[index + 1]?.focus();
    } else if (event.key === 'Enter' && isComplete && !verifying) {
      void handleVerify();
    }
  };

  const handlePaste = (event: ClipboardEvent<HTMLInputElement>) => {
    const pasted = event.clipboardData.getData('text').replace(/\D/g, '');
    if (!pasted) return;
    event.preventDefault();
    setError('');
    const chars = pasted.slice(0, OTP_LENGTH).split('');
    const next = Array.from({ length: OTP_LENGTH }, (_, idx) => chars[idx] ?? '');
    setDigits(next);
    inputs.current[Math.min(chars.length, OTP_LENGTH - 1)]?.focus();
  };

  const handleResend = async () => {
    if (resending || cooldown > 0) return;
    setResending(true);
    setError('');
    try {
      const res = await apiClient.requestEmailOtp(email);
      setCooldown(res.resend_after_seconds);
      setDigits(Array.from({ length: OTP_LENGTH }, () => ''));
      inputs.current[0]?.focus();
      toast.success('A fresh verification code is on its way.');
    } catch (err) {
      if (err instanceof ApiRequestError && err.status === 429) {
        const retryAfter = Number(err.details?.retry_after ?? 60);
        setCooldown(Number.isFinite(retryAfter) && retryAfter > 0 ? retryAfter : 60);
      }
      setError(err instanceof Error ? err.message : 'Unable to resend the code.');
    } finally {
      setResending(false);
    }
  };

  const handleVerify = async () => {
    if (!isComplete || verifying) {
      if (!isComplete) setError('Enter all six digits from your email.');
      return;
    }
    setVerifying(true);
    setError('');
    try {
      const result = await apiClient.verifyEmailOtp({ email, code });
      storeAccessToken(result.access_token);

      let me: UserProfile | null = null;
      let created = false;
      let needsOnboarding = false;
      if (result.profile_exists) {
        try {
          me = await apiClient.getMe();
        } catch (err) {
          if (err instanceof ApiRequestError && err.code === 'MEMBERSHIP_INACTIVE') {
            needsOnboarding = true;
            me = {
              id: result.user_id,
              email,
              display_name: displayName || email.split('@')[0].slice(0, 60),
              role: 'NGO_MEMBER',
              account_status: 'ACTIVE',
            };
          } else if (!(err instanceof ApiRequestError && err.code === 'PROFILE_NOT_FOUND')) {
            throw err;
          }
        }
      }
      if (!me) {
        created = true;
        needsOnboarding = true;
        me = await apiClient.bootstrapProfile({
          display_name: displayName || email.split('@')[0].slice(0, 60),
          role: roleParam === 'NGO' ? 'NGO_MEMBER' : 'DONOR',
        });
      }
      persistProfileSession(me, email, displayName || email.split('@')[0]);
      setVerified(true);
      toast.success(created ? 'Account verified and created.' : 'Signed in with email code.');
      window.setTimeout(() => {
        if (needsOnboarding) {
          navigate(
            me?.role === 'NGO_MEMBER' || roleParam === 'NGO'
              ? '/onboarding?role=ngo'
              : '/onboarding?role=donor',
            {
              replace: true,
            }
          );
        } else {
          navigate(homeForProfile(me as UserProfile), { replace: true });
        }
      }, 500);
    } catch (err) {
      clearAccessToken();
      setDigits(Array.from({ length: OTP_LENGTH }, () => ''));
      inputs.current[0]?.focus();
      setError(
        err instanceof Error
          ? err.message
          : 'We could not verify that code. Request a new one and try again.'
      );
    } finally {
      setVerifying(false);
    }
  };

  return (
    <div className="relative grid min-h-screen text-text-primary lg:grid-cols-[1.05fr_1fr]">
      <div className="page-gradient-bg" aria-hidden="true" />

      <aside className="relative z-10 hidden flex-col justify-between overflow-hidden border-r border-border-subtle bg-elevated/60 p-12 lg:flex xl:p-16">
        <Link to="/" className="flex w-fit items-center gap-2.5">
          <img
            src={BRAND_LOGO_SRC}
            alt="MealOnWheel"
            className="h-10 w-auto rounded-xl bg-white object-contain"
          />
          <span className="text-lg font-semibold tracking-tight">MealOnWheel</span>
        </Link>

        <div className="max-w-md space-y-7">
          <div>
            <p className="text-xs font-semibold uppercase tracking-[0.18em] text-primary">
              Email verification
            </p>
            <h1 className="mt-3 text-4xl font-semibold leading-tight tracking-tight text-text-primary">
              One code. Secure entry to your food rescue network.
            </h1>
            <p className="mt-4 text-base leading-relaxed text-text-secondary">
              Verify your email to create or open your MealOnWheel account. No password is
              needed for this step.
            </p>
          </div>

          <div className="space-y-3 rounded-2xl border border-border-subtle bg-surface/70 p-5">
            {[
              ['6-digit code', 'Sent to your inbox and valid for 10 minutes.'],
              ['Single use', 'Each code works once, then expires automatically.'],
              ['Protected account', 'Codes are hashed and never stored in plain text.'],
            ].map(([title, text]) => (
              <div key={title} className="flex gap-3">
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-primary" aria-hidden="true" />
                <div>
                  <div className="text-sm font-semibold text-text-primary">{title}</div>
                  <div className="text-xs leading-relaxed text-text-secondary">{text}</div>
                </div>
              </div>
            ))}
          </div>
        </div>

        <p className="text-xs leading-relaxed text-text-muted">
          Surplus food recovery with clear custody, safety checks, and measurable community
          impact.
        </p>
      </aside>

      <main className="relative z-10 flex min-h-screen items-center justify-center px-4 py-12 sm:px-8">
        <div className="w-full max-w-md">
          <div className="mb-6 flex items-center justify-between lg:hidden">
            <Link to="/" className="flex items-center gap-2">
              <img
                src={BRAND_LOGO_SRC}
                alt="MealOnWheel"
                className="h-8 w-auto rounded-lg bg-white object-contain"
              />
              <span className="font-semibold">MealOnWheel</span>
            </Link>
            <ThemeToggle />
          </div>

          <div className="rounded-2xl border border-border-subtle bg-surface/80 p-6 shadow-xl shadow-black/5 backdrop-blur sm:p-8">
            <div className="flex items-center justify-between">
              <Link
                to="/login"
                className="inline-flex items-center gap-1.5 text-xs font-medium text-text-secondary transition-colors hover:text-primary"
              >
                <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
                Change email
              </Link>
              <span className="rounded-full border border-border-subtle bg-elevated px-3 py-1 text-[11px] font-semibold text-text-secondary">
                {modeParam === 'signup' ? 'Create account' : 'Secure sign in'}
              </span>
            </div>

            <div className="mt-6 flex h-12 w-12 items-center justify-center rounded-2xl bg-primary-soft text-primary">
              <MailCheck className="h-6 w-6" aria-hidden="true" />
            </div>

            <h2 className="mt-5 text-2xl font-semibold tracking-tight text-text-primary">
              Check your inbox
            </h2>
            <p className="mt-2 text-sm leading-relaxed text-text-secondary">
              We sent a 6-digit verification code to{' '}
              <span className="font-semibold text-text-primary">{maskEmail(email)}</span>. Enter
              it below to continue to MealOnWheel.
            </p>

            <div className="mt-6 flex items-center gap-2 rounded-xl border border-border-subtle bg-elevated/60 px-3.5 py-2.5 text-xs text-text-secondary">
              <LockKeyhole className="h-3.5 w-3.5 shrink-0 text-primary" aria-hidden="true" />
              <span>
                {roleParam === 'NGO'
                  ? 'New NGO accounts finish verification, then continue to onboarding.'
                  : 'New accounts are created automatically after the code is verified.'}
              </span>
            </div>

            <div className="mt-6" aria-label="Six digit verification code">
              <div className="grid grid-cols-6 gap-2 sm:gap-2.5">
                {digits.map((digit, index) => (
                  <input
                    key={index}
                    ref={(element) => {
                      inputs.current[index] = element;
                    }}
                    type="text"
                    inputMode="numeric"
                    pattern="[0-9]*"
                    autoComplete={index === 0 ? 'one-time-code' : 'off'}
                    maxLength={1}
                    value={digit}
                    aria-label={`Digit ${index + 1}`}
                    disabled={verifying || verified}
                    onChange={(event) => handleChange(index, event.target.value)}
                    onKeyDown={(event) => handleKeyDown(index, event)}
                    onPaste={handlePaste}
                    onFocus={(event) => event.currentTarget.select()}
                    className="font-data h-14 w-full rounded-xl border border-border-strong bg-canvas text-center text-2xl font-bold text-text-primary outline-none transition-all focus:border-primary focus:ring-2 focus:ring-primary/20 disabled:opacity-60"
                  />
                ))}
              </div>
            </div>

            {error && (
              <p
                role="alert"
                className="mt-4 rounded-xl border border-danger/25 bg-danger-soft px-4 py-3 text-sm text-danger"
              >
                {error}
              </p>
            )}

            {verified && (
              <div className="mt-4 flex items-center gap-2 rounded-xl border border-success/25 bg-success-soft px-4 py-3 text-sm font-medium text-success">
                <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                Email verified. Taking you to your workspace...
              </div>
            )}

            <button
              type="button"
              onClick={() => void handleVerify()}
              disabled={!isComplete || verifying || verified}
              className="mt-5 inline-flex min-h-[52px] w-full items-center justify-center gap-2 rounded-full bg-primary px-6 text-base font-medium text-primary-foreground transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {verifying ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                  Verifying code...
                </>
              ) : (
                <>
                  Verify and continue
                  <ArrowRight className="h-4 w-4" aria-hidden="true" />
                </>
              )}
            </button>

            <div className="mt-5 flex flex-wrap items-center justify-between gap-3 text-xs text-text-secondary">
              <span>Did not receive the email? Check spam or promotions.</span>
              <button
                type="button"
                onClick={() => void handleResend()}
                disabled={resending || cooldown > 0 || verified}
                className="inline-flex items-center gap-1.5 font-semibold text-primary transition-opacity hover:opacity-80 disabled:cursor-not-allowed disabled:text-text-muted"
              >
                {resending ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                ) : (
                  <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                )}
                {cooldown > 0 ? `Resend code in ${cooldown}s` : 'Resend code'}
              </button>
            </div>
          </div>

          <p className="mt-5 text-center text-xs leading-relaxed text-text-muted">
            {IS_DEMO_MODE
              ? 'Demo mode is active. Any six digits work in this preview.'
              : 'Your code is sent by MealOnWheel. Never share it with anyone.'}
          </p>
        </div>
      </main>
    </div>
  );
}
