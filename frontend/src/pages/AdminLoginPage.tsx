import { useState, type FormEvent } from 'react';
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom';
import { ArrowRight, ShieldCheck } from 'lucide-react';
import { toast } from 'sonner';
import { demoStore } from '@/api/demo-store';
import { ThemeToggle } from '@/components/layout/ThemeToggle';
import { BRAND_LOGO_SRC } from '@/lib/brand';
import { IS_DEMO_MODE, LIVE_DEMO_AUTH } from '@/lib/env';
import { resolveLivePersonaForLogin } from '@/lib/live-personas';
import {
  ADMIN_EMAIL,
  ADMIN_PASSWORD,
  activateLivePersona,
  adminSignIn,
  getSession,
  signOut,
} from '@/lib/auth';
import { supabaseSignIn } from '@/lib/supabase-auth';

const INPUT_CLASS =
  'mt-2 h-12 w-full rounded-xl border border-border-strong bg-surface px-4 text-base text-text-primary placeholder:text-text-muted focus:border-primary';

export function AdminLoginPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');

  const session = getSession();
  if (session?.role === 'ADMIN') {
    return <Navigate to="/admin" replace />;
  }

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setError('');

    if (!email.trim() || !password) {
      setError('Enter the admin email and password.');
      return;
    }

    if (LIVE_DEMO_AUTH) {
      const persona = resolveLivePersonaForLogin(email, 'ADMIN');
      activateLivePersona(persona.id, persona);
      toast.success('Signed in as Operations Admin.');
      navigate('/admin', { replace: true });
      return;
    }

    if (!IS_DEMO_MODE) {
      const result = await supabaseSignIn(email, password);
      if (!result.ok) {
        setError(result.error);
        return;
      }
      if (result.session.role !== 'ADMIN') {
        signOut();
        setError('This account is not an Operations Admin.');
        return;
      }
      toast.success('Signed in as Operations Admin.');
      navigate('/admin', { replace: true });
      return;
    }

    const result = adminSignIn(email, password);
    if (!result.ok) {
      setError('Wrong admin email or password. Use the demo credentials shown on this page.');
      return;
    }

    if (!LIVE_DEMO_AUTH) demoStore.switchPersona('user-admin-1');
    toast.success('Signed in as Operations Admin.');
    const from = (location.state as { from?: string } | null)?.from;
    const target = from && from.startsWith('/admin') && from !== '/admin/login' ? from : '/admin';
    navigate(target, { replace: true });
  };

  return (
    <div className="relative min-h-screen text-text-primary">
      <div className="page-gradient-bg" aria-hidden="true" />
      <div className="relative z-10 flex items-center justify-between gap-4 p-6">
        <Link to="/" className="flex items-center gap-2">
          <img
            src={BRAND_LOGO_SRC}
            alt="MealOnWheel"
            className="h-9 w-auto rounded-lg bg-white object-contain"
          />
          <span className="font-bodoni text-xl tracking-tight text-text-primary">MealOnWheel</span>
        </Link>
        <div className="flex items-center gap-4">
          <Link
            to="/login"
            className="text-sm text-text-secondary transition-colors hover:text-text-primary"
          >
            User sign in
          </Link>
          <ThemeToggle compact />
        </div>
      </div>

      <main className="relative z-10 mx-auto flex w-full max-w-md flex-1 flex-col justify-center px-6 pb-20">
        <p className="flex items-center gap-3 text-xs font-medium uppercase tracking-[0.24em] text-text-muted">
          <span className="h-1.5 w-1.5 rounded-full bg-primary" aria-hidden="true" />
          Operations Admin
        </p>
        <h1 className="mt-5 font-bodoni text-3xl leading-tight tracking-tight text-text-primary sm:text-4xl">
          Admin sign in
        </h1>
        <p className="mt-3 text-base font-light leading-relaxed text-text-secondary">
          Sign in to review NGOs, resolve exceptions, manage safety actions, and audit activity.
        </p>

        <div className="mt-6 rounded-xl border border-border-subtle bg-elevated/60 p-4 text-sm text-text-secondary">
          <p className="flex items-center gap-2 font-medium text-text-primary">
            <ShieldCheck className="h-4 w-4 shrink-0 text-primary" aria-hidden="true" />
            Local demo admin credentials
          </p>
          <p className="mt-2">
            Email: <span className="font-mono text-text-primary">{ADMIN_EMAIL}</span>
          </p>
          <p className="mt-1">
            Password: <span className="font-mono text-text-primary">{ADMIN_PASSWORD}</span>
          </p>
        </div>

        <form onSubmit={handleSubmit} className="mt-8 space-y-5 rounded-2xl border border-border-subtle bg-surface/70 p-5 sm:p-7" noValidate>
          <div>
            <label htmlFor="admin-email" className="block text-sm font-medium text-text-primary">
              Admin email
            </label>
            <input
              id="admin-email"
              type="email"
              autoComplete="username"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              placeholder="admin@mealonwheel.test"
              className={INPUT_CLASS}
            />
          </div>

          <div>
            <label htmlFor="admin-password" className="block text-sm font-medium text-text-primary">
              Password
            </label>
            <input
              id="admin-password"
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              placeholder="Enter admin password"
              className={INPUT_CLASS}
            />
          </div>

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
            <span>Sign in to admin panel</span>
            <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </button>
        </form>

        <p className="mt-8 border-t border-border-subtle pt-5 text-xs leading-relaxed text-text-muted">
          This admin login is for the local demo setup. It uses the built-in Operations Admin profile
          to show and change demo data in your browser.
        </p>
      </main>
    </div>
  );
}
