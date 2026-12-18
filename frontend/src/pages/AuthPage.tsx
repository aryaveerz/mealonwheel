import { useState, type FormEvent } from 'react';
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router-dom';
import { ArrowRight, Mail } from 'lucide-react';
import { toast } from 'sonner';
import { COPY } from '@/content/copy';
import { apiClient } from '@/api/client';
import { demoStore } from '@/api/demo-store';
import { ThemeToggle } from '@/components/layout/ThemeToggle';
import { BRAND_LOGO_SRC } from '@/lib/brand';
import { IS_DEMO_MODE, LIVE_DEMO_AUTH } from '@/lib/env';
import { resolveLivePersonaForLogin } from '@/lib/live-personas';
import { activateLivePersona, signIn, signUp, type AuthRole } from '@/lib/auth';
import { supabaseSignIn, supabaseSignUp } from '@/lib/supabase-auth';
import { cn } from '@/lib/format';

const INPUT_CLASS =
  'mt-2 h-12 w-full rounded-xl border border-border-strong bg-surface px-4 text-base text-text-primary placeholder:text-text-muted focus:border-primary';

export function AuthPage({ mode }: { mode: 'login' | 'signup' }) {
  const navigate = useNavigate();
  const location = useLocation();
  const [searchParams] = useSearchParams();

  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [role, setRole] = useState<AuthRole>(
    searchParams.get('role') === 'ngo' ? 'NGO' : 'DONOR'
  );
  const [error, setError] = useState('');
  const [otpSending, setOtpSending] = useState(false);

  const eyebrow = mode === 'login' ? COPY.auth.login.eyebrow : COPY.auth.signup.eyebrow;
  const heading = mode === 'login' ? COPY.auth.login.heading : COPY.auth.signup.heading;
  const helper = mode === 'login' ? COPY.auth.login.helper : COPY.auth.signup.helper;

  const enterDemoPersona = (nextRole: AuthRole) => {
    demoStore.switchPersona(
      nextRole === 'NGO' ? 'user-ngo-sahyog' : nextRole === 'ADMIN' ? 'user-admin-1' : 'user-donor-1'
    );
  };

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setError('');

    if (!email.includes('@')) {
      setError(COPY.auth.errors.email);
      return;
    }

    if (LIVE_DEMO_AUTH) {
      const persona = resolveLivePersonaForLogin(email, role);
      activateLivePersona(persona.id, persona);
      toast.success(`Signed in as ${persona.organization_name}.`);
      navigate(persona.role === 'NGO' ? '/recipient' : persona.role === 'ADMIN' ? '/admin' : '/donor', {
        replace: true,
      });
      return;
    }

    if (mode === 'signup') {
      if (!name.trim()) {
        setError(COPY.auth.errors.name);
        return;
      }
      if (password.length < 6) {
        setError(COPY.auth.errors.passwordShort);
        return;
      }
      if (password !== confirm) {
        setError(COPY.auth.errors.passwordMismatch);
        return;
      }
    } else if (password.length < 6) {
      setError(COPY.auth.errors.passwordShort);
      return;
    }

    if (!IS_DEMO_MODE) {
      if (mode === 'signup') {
        const result = await supabaseSignUp({
          name,
          email,
          password,
          role: role === 'ADMIN' ? 'DONOR' : role,
        });
        if (!result.ok) {
          setError(result.error);
          return;
        }
        if (result.requiresEmailConfirmation) {
          toast.success('Account created. Confirm your email, then sign in.');
          navigate('/login', { replace: true });
          return;
        }
        toast.success(COPY.auth.signedUp);
        navigate(result.session.role === 'NGO' ? '/onboarding?role=ngo' : '/onboarding?role=donor');
        return;
      }

      const result = await supabaseSignIn(email, password);
      if (!result.ok) {
        setError(result.error);
        return;
      }
      if (result.needsOnboarding) {
        toast.info('Complete your organization onboarding to continue.');
        navigate(result.session.role === 'NGO' ? '/onboarding?role=ngo' : '/onboarding?role=donor', {
          replace: true,
        });
        return;
      }
      toast.success(COPY.auth.signedIn);
      const from = (location.state as { from?: string } | null)?.from;
      const fallback = result.session.role === 'NGO' ? '/recipient' : '/donor';
      const target = from && from !== '/login' && from !== '/signup' ? from : fallback;
      navigate(target, { replace: true });
      return;
    }

    if (mode === 'signup') {
      const result = signUp({ name, email, password, role });
      if (!result.ok) {
        setError(COPY.auth.errors[result.error]);
        return;
      }

      enterDemoPersona(result.session.role);
      toast.success(COPY.auth.signedUp);
      navigate(result.session.role === 'NGO' ? '/onboarding?role=ngo' : '/onboarding?role=donor');
      return;
    }

    const result = signIn(email, password);
    if (!result.ok) {
      setError(COPY.auth.errors[result.error]);
      return;
    }

    enterDemoPersona(result.session.role);
    toast.success(COPY.auth.signedIn);

    const from = (location.state as { from?: string } | null)?.from;
    const fallback = result.session.role === 'NGO' ? '/recipient' : '/donor';
    const target = from && from !== '/login' && from !== '/signup' ? from : fallback;
    navigate(target, { replace: true });
  };

  const handleEmailCode = async () => {
    setError('');
    if (!email.includes('@') || !email.split('@')[1]?.includes('.')) {
      setError(COPY.auth.errors.email);
      return;
    }
    if (mode === 'signup' && !name.trim()) {
      setError(COPY.auth.errors.name);
      return;
    }
    setOtpSending(true);
    try {
      const result = await apiClient.requestEmailOtp(email.trim());
      toast.success('Verification code sent. Check your inbox.');
      navigate(
        `/verify-otp?email=${encodeURIComponent(email.trim().toLowerCase())}&role=${
          role === 'NGO' ? 'ngo' : 'donor'
        }&mode=${mode}`,
        { state: { name: name.trim(), resendAfter: result.resend_after_seconds } }
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to send the verification code.');
    } finally {
      setOtpSending(false);
    }
  };

  return (
    <div className="relative grid min-h-screen text-text-primary lg:grid-cols-[1.05fr_1fr]">
      <div className="page-gradient-bg" aria-hidden="true" />
      <aside className="relative z-10 hidden flex-col justify-between overflow-hidden border-r border-border-subtle bg-elevated/60 p-12 lg:flex xl:p-16">
                <Link to="/" className="flex items-center gap-2 w-fit">
          <img
            src={BRAND_LOGO_SRC}
            alt="MealOnWheel"
            className="h-9 w-auto rounded-lg bg-white object-contain"
          />
          <span className="font-bodoni text-xl tracking-tight text-text-primary">MealOnWheel</span>
        </Link>

        <div className="max-w-lg">
          <p className="flex items-center gap-3 text-xs font-medium uppercase tracking-[0.24em] text-text-muted">
            <span className="h-1.5 w-1.5 rounded-full bg-primary" aria-hidden="true" />
            {eyebrow}
          </p>
          <h1 className="mt-6 font-bodoni text-[clamp(2.2rem,4.4vw,3.4rem)] leading-[1.02] tracking-[-0.02em] text-text-primary">
            Good food deserves
            <span className="block italic text-primary">a second table.</span>
          </h1>
          <p className="mt-7 max-w-md text-xl font-light leading-relaxed text-text-secondary">
            {COPY.auth.brandText}
          </p>

          <div className="mt-12 max-w-sm border-t border-border-strong pt-6">
            <p className="font-bodoni text-xl leading-snug text-text-primary">
              {COPY.auth.sideStat}
            </p>
            <p className="mt-3 text-[11px] uppercase tracking-[0.18em] text-text-muted">
              {COPY.auth.sideStatSource}
            </p>
          </div>
        </div>

        <p className="max-w-sm text-xs leading-relaxed text-text-muted">{COPY.auth.localNote}</p>
      </aside>

      <main className="relative z-10 flex min-h-screen flex-col">
        <div className="flex items-center justify-between gap-4 p-6 lg:justify-end">
          <Link to="/" className="font-bodoni text-xl tracking-tight text-text-primary lg:hidden">
            MealOnWheel
          </Link>
          <div className="flex items-center gap-4">
            <Link
              to="/"
              className="text-sm text-text-secondary transition-colors hover:text-text-primary"
            >
              {COPY.auth.backHome}
            </Link>
            <ThemeToggle compact />
          </div>
        </div>

        <div className="mx-auto flex w-full max-w-md flex-1 flex-col justify-center px-6 pb-16">
          <h2 className="font-bodoni text-2xl leading-tight tracking-tight text-text-primary sm:text-4xl">
            {heading}
          </h2>
          <p className="mt-3 text-base font-light leading-relaxed text-text-secondary">{helper}</p>

          <form onSubmit={handleSubmit} className="mt-8 space-y-5 rounded-2xl border border-border-subtle bg-surface/70 p-5 sm:p-7" noValidate>
            {mode === 'signup' && (
              <>
                <div>
                  <span className="block text-sm font-medium text-text-primary">
                    {COPY.auth.signup.roleLabel}
                  </span>
                  <div className="mt-2.5 grid grid-cols-1 gap-3 sm:grid-cols-2">
                    {COPY.auth.signup.roles.map((option) => {
                      const selected = role === option.value;
                      return (
                        <button
                          key={option.value}
                          type="button"
                          aria-pressed={selected}
                          onClick={() => setRole(option.value)}
                          className={cn(
                            'rounded-xl border p-4 text-left transition-colors',
                            selected
                              ? 'border-primary bg-primary-soft'
                              : 'border-border-subtle bg-surface hover:bg-elevated'
                          )}
                        >
                          <span className="block text-sm font-medium text-text-primary">
                            {option.title}
                          </span>
                          <span className="mt-1 block text-xs leading-relaxed text-text-secondary">
                            {option.text}
                          </span>
                        </button>
                      );
                    })}
                  </div>
                </div>

                <div>
                  <label htmlFor="auth-name" className="block text-sm font-medium text-text-primary">
                    {COPY.auth.signup.name}
                  </label>
                  <input
                    id="auth-name"
                    type="text"
                    autoComplete="name"
                    value={name}
                    onChange={(event) => setName(event.target.value)}
                    placeholder={COPY.auth.signup.namePlaceholder}
                    className={INPUT_CLASS}
                  />
                </div>
              </>
            )}

            <div>
              <label htmlFor="auth-email" className="block text-sm font-medium text-text-primary">
                {mode === 'login' ? COPY.auth.login.email : COPY.auth.signup.email}
              </label>
              <input
                id="auth-email"
                type="email"
                autoComplete="email"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                placeholder={
                  mode === 'login' ? COPY.auth.login.emailPlaceholder : COPY.auth.signup.emailPlaceholder
                }
                className={INPUT_CLASS}
              />
            </div>

            <div>
              <label htmlFor="auth-password" className="block text-sm font-medium text-text-primary">
                {mode === 'login' ? COPY.auth.login.password : COPY.auth.signup.password}
              </label>
              <input
                id="auth-password"
                type="password"
                autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                placeholder={
                  mode === 'login'
                    ? COPY.auth.login.passwordPlaceholder
                    : COPY.auth.signup.passwordPlaceholder
                }
                className={INPUT_CLASS}
              />
            </div>

            {mode === 'signup' && (
              <div>
                <label htmlFor="auth-confirm" className="block text-sm font-medium text-text-primary">
                  {COPY.auth.signup.confirm}
                </label>
                <input
                  id="auth-confirm"
                  type="password"
                  autoComplete="new-password"
                  value={confirm}
                  onChange={(event) => setConfirm(event.target.value)}
                  placeholder={COPY.auth.signup.confirmPlaceholder}
                  className={INPUT_CLASS}
                />
              </div>
            )}

            {error && (
              <p
                role="alert"
                className="rounded-xl border border-danger/25 bg-danger-soft px-4 py-3 text-sm text-danger"
              >
                {error}
              </p>
            )}

            <button
              type="submit"
              className="inline-flex min-h-[54px] w-full items-center justify-center gap-2 rounded-full bg-primary px-6 text-base font-medium text-primary-foreground transition-opacity hover:opacity-90"
            >
              <span>{mode === 'login' ? COPY.auth.login.submit : COPY.auth.signup.submit}</span>
              <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </button>

            {!IS_DEMO_MODE && !LIVE_DEMO_AUTH && (
              <>
                <div className="my-5 flex items-center gap-3">
                  <div className="h-px flex-1 bg-border-subtle" />
                  <span className="text-[11px] font-semibold uppercase tracking-[0.16em] text-text-muted">
                    or
                  </span>
                  <div className="h-px flex-1 bg-border-subtle" />
                </div>
                <button
                  type="button"
                  onClick={() => void handleEmailCode()}
                  disabled={otpSending}
                  className="inline-flex min-h-[52px] w-full items-center justify-center gap-2 rounded-full border border-border-strong bg-surface px-6 text-sm font-semibold text-text-primary transition-colors hover:border-primary/50 hover:bg-elevated disabled:opacity-60"
                >
                  <Mail className="h-4 w-4 text-primary" aria-hidden="true" />
                  <span>
                    {otpSending
                      ? 'Sending verification code...'
                      : mode === 'login'
                        ? 'Email me a one-time code'
                        : 'Create account with email code'}
                  </span>
                </button>
              </>
            )}
          </form>

          {mode === 'login' && (
            <p className="mt-5 text-sm">
              <Link
                to="/admin/login"
                className="font-medium text-text-secondary underline decoration-border-subtle underline-offset-4 transition-colors hover:text-primary"
              >
                Operations admin sign in
              </Link>
            </p>
          )}

          <p className="mt-7 text-sm text-text-secondary">
            {mode === 'login' ? COPY.auth.login.noAccount : COPY.auth.signup.haveAccount}{' '}
            {mode === 'login' ? (
              <Link
                to="/signup"
                className="font-medium text-text-primary underline decoration-border-strong underline-offset-4 transition-colors hover:text-primary"
              >
                {COPY.auth.login.switchLink}
              </Link>
            ) : (
              <Link
                to="/login"
                className="font-medium text-text-primary underline decoration-border-strong underline-offset-4 transition-colors hover:text-primary"
              >
                {COPY.auth.signup.switchLink}
              </Link>
            )}
          </p>

          <p className="mt-8 border-t border-border-subtle pt-5 text-xs leading-relaxed text-text-muted lg:hidden">
            {COPY.auth.localNote}
          </p>
        </div>
      </main>
    </div>
  );
}
