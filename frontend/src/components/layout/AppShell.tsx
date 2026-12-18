import React, { useEffect, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import {
  Activity,
  AlertTriangle,
  Bell,
  Building2,
  ClipboardCheck,
  FileCheck2,
  Gauge,
  HelpCircle,
  LayoutDashboard,
  LogOut,
  PackagePlus,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  Truck,
  Users,
  WifiOff,
} from 'lucide-react';
import { toast } from 'sonner';
import { IS_DEMO_MODE } from '@/api/client';
import { DEMO_PERSONAS } from '@/api/demo-store';
import { LIVE_DEMO_AUTH } from '@/lib/env';
import { LIVE_PERSONAS } from '@/lib/live-personas';
import {
  useLiveEvents,
  useMe,
  useNotifications,
  useResetDemoState,
  useSwitchDemoPersona,
} from '@/api/hooks';
import { ThemeToggle } from './ThemeToggle';
import { DemoDataBadge } from '../common/DemoDataBadge';
import { cn, formatTimeIST } from '@/lib/format';
import { signOut } from '@/lib/auth';
import { BRAND_LOGO_SRC } from '@/lib/brand';
import { getOfflineQueue } from '@/lib/offline-queue';
import type { UserRole } from '@/types/domain';

interface NavItem {
  to: string;
  label: string;
  icon: typeof LayoutDashboard;
}

const NAV_BY_ROLE: Record<UserRole, NavItem[]> = {
  DONOR: [
    { to: '/donor', label: 'Overview', icon: LayoutDashboard },
    { to: '/donor/create', label: 'Report food', icon: PackagePlus },
    { to: '/donor/donations', label: 'My donations', icon: ClipboardCheck },
    { to: '/donor/profile', label: 'Profile & sites', icon: Building2 },
    { to: '/donor/help', label: 'Safety guide', icon: HelpCircle },
  ],
  NGO_MEMBER: [
    { to: '/recipient', label: 'Overview', icon: LayoutDashboard },
    { to: '/recipient/offers', label: 'Incoming offers', icon: Bell },
    { to: '/recipient/active', label: 'Pickup & receipt', icon: Truck },
    { to: '/recipient/capacity', label: 'Live capacity', icon: Gauge },
    { to: '/recipient/reports', label: 'Distribution', icon: FileCheck2 },
    { to: '/recipient/verification', label: 'Verification', icon: ShieldCheck },
  ],
  ADMIN: [
    { to: '/admin', label: 'Ops overview', icon: Activity },
    { to: '/admin/verification', label: 'NGO verification', icon: ShieldCheck },
    { to: '/admin/exceptions', label: 'Exception queue', icon: AlertTriangle },
    { to: '/admin/safety', label: 'Safety & recalls', icon: ShieldAlert },
    { to: '/admin/donations', label: 'Donations', icon: ClipboardCheck },
    { to: '/admin/reports', label: 'Evidence review', icon: FileCheck2 },
    { to: '/admin/users', label: 'Users & donors', icon: Users },
    { to: '/admin/audit', label: 'Audit & config', icon: Building2 },
  ],
};

export function AppShell({
  role,
  children,
}: {
  role: UserRole;
  children: React.ReactNode;
}) {
  const { pathname } = useLocation();
  const navigate = useNavigate();
  useLiveEvents();
  const { data: me } = useMe();
  const { data: notifications = [] } = useNotifications();
  const switchPersona = useSwitchDemoPersona();
  const resetDemo = useResetDemoState();
  const [notifOpen, setNotifOpen] = useState(false);
  const [offlineCount, setOfflineCount] = useState(() => getOfflineQueue().length);
  const [isOnline, setIsOnline] = useState(() => (typeof navigator !== 'undefined' ? navigator.onLine : true));

  useEffect(() => {
    const onStatus = () => {
      setIsOnline(navigator.onLine);
      setOfflineCount(getOfflineQueue().length);
    };
    window.addEventListener('online', onStatus);
    window.addEventListener('offline', onStatus);
    const id = window.setInterval(() => setOfflineCount(getOfflineQueue().length), 2500);
    return () => {
      window.removeEventListener('online', onStatus);
      window.removeEventListener('offline', onStatus);
      window.clearInterval(id);
    };
  }, []);

  const navItems = NAV_BY_ROLE[role];
  const unreadCount = notifications.filter((n) => !n.read).length;

  const handlePersonaSwitch = async (personaId: string) => {
    const profile = await switchPersona.mutateAsync(personaId);
    toast.success(`Switched demo account to ${profile.organization_name || profile.display_name}`);
    if (profile.role === 'DONOR') navigate('/donor');
    else if (profile.role === 'NGO_MEMBER') navigate('/recipient');
    else navigate('/admin');
  };

  return (
    <div className="relative min-h-screen overflow-x-clip text-text-primary">
      <div className="page-gradient-bg" aria-hidden="true" />
      {/* Sticky 64px Top Bar */}
      <header className="sticky top-0 z-40 h-16 border-b border-border-subtle bg-surface/90 backdrop-blur-md">
        <div className="mx-auto flex h-full max-w-[1520px] items-center justify-between gap-3 px-4 lg:px-6">
          <div className="flex min-w-0 items-center gap-2 sm:gap-3">
            <Link to="/" className="flex shrink-0 items-center gap-2 font-bold tracking-tight text-text-primary">
              <img
                src={BRAND_LOGO_SRC}
                alt="MealOnWheel"
                className="h-9 w-auto rounded-lg bg-white object-contain"
              />
              <span className="hidden text-base sm:inline">MealOnWheel</span>
            </Link>
            <span className="hidden rounded-full border border-border-subtle bg-elevated px-2.5 py-0.5 text-xs font-semibold text-text-secondary sm:inline-flex">
              {role === 'DONOR'
                ? 'Panel A · Donor'
                : role === 'NGO_MEMBER'
                  ? `Panel B · ${me?.recipient_type === 'COMMUNITY_FRIDGE' ? 'Community Fridge' : 'Recipient NGO'}`
                  : 'Panel C · Operations Admin'}
            </span>
          </div>

          <div className="flex items-center gap-2">
            {(IS_DEMO_MODE || LIVE_DEMO_AUTH) && (
              <div className="flex items-center gap-1.5">
                <label htmlFor="demo-role-switcher" className="sr-only">
                  Demo Role Switcher
                </label>
                <select
                  id="demo-role-switcher"
                  value={me?.id ?? ''}
                  onChange={(e) => handlePersonaSwitch(e.target.value)}
                  className="h-10 max-w-[135px] truncate rounded-md border border-border-strong bg-elevated px-2 text-xs font-semibold text-text-primary sm:max-w-[210px] sm:px-2.5"
                >
                  {IS_DEMO_MODE
                    ? DEMO_PERSONAS.map((p) => (
                        <option key={p.id} value={p.id}>
                          {p.role === 'DONOR'
                            ? `Donor: ${p.display_name}`
                            : p.role === 'ADMIN'
                              ? `Admin: ${p.display_name}`
                              : `${p.recipient_type === 'COMMUNITY_FRIDGE' ? 'Fridge' : 'NGO'}: ${p.organization_name}`}
                        </option>
                      ))
                    : LIVE_PERSONAS.map((p) => (
                        <option key={p.id} value={p.id}>
                          {p.role === 'DONOR'
                            ? `Donor: ${p.display_name}`
                            : p.role === 'ADMIN'
                              ? `Admin: ${p.display_name}`
                              : `${p.recipient_type === 'COMMUNITY_FRIDGE' ? 'Fridge' : 'NGO'}: ${p.organization_name}`}
                        </option>
                      ))}
                </select>
                {IS_DEMO_MODE && (
                  <button
                    type="button"
                    onClick={() => {
                      resetDemo.mutate();
                      toast.success('Demo dataset RF-DEMO-0001 reset.');
                    }}
                    title="Reset synthetic demo data"
                    aria-label="Reset demo data"
                    className="hidden h-10 items-center gap-1 rounded-md border border-border-subtle bg-surface px-2.5 text-xs font-medium text-text-secondary hover:bg-elevated sm:inline-flex"
                  >
                    <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>Reset</span>
                  </button>
                )}
              </div>
            )}

            <div className="relative">
              <button
                type="button"
                onClick={() => setNotifOpen((o) => !o)}
                aria-label="Notifications"
                className="relative inline-flex h-10 w-10 items-center justify-center rounded-md border border-border-subtle bg-surface text-text-secondary hover:bg-elevated hover:text-text-primary"
              >
                <Bell className="h-4 w-4" />
                {unreadCount > 0 && (
                  <span className="font-data absolute -right-1 -top-1 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-danger px-1 text-[10px] font-bold text-white">
                    {unreadCount}
                  </span>
                )}
              </button>

              {notifOpen && (
                <div className="absolute right-0 mt-2 w-80 rounded-lg border border-border-subtle bg-surface p-3 shadow-lg">
                  <div className="mb-2 flex items-center justify-between">
                    <span className="text-xs font-semibold text-text-primary">Notifications</span>
                    <DemoDataBadge label="SIMULATED NOTIFICATION" />
                  </div>
                  <div className="max-h-72 space-y-2 overflow-y-auto" data-lenis-prevent>
                    {notifications.length === 0 ? (
                      <p className="py-4 text-center text-xs text-text-muted">No notifications for this role.</p>
                    ) : (
                      notifications.slice(0, 6).map((n) => (
                        <Link
                          key={n.id}
                          to={n.link || '#'}
                          onClick={() => setNotifOpen(false)}
                          className="block rounded-md border border-border-subtle bg-canvas p-2.5 text-xs hover:bg-elevated"
                        >
                          <div className="font-semibold text-text-primary">{n.title}</div>
                          <p className="mt-0.5 text-text-secondary">{n.body}</p>
                          <div className="font-data mt-1 text-[10px] text-text-muted">
                            {formatTimeIST(n.created_at)}
                          </div>
                        </Link>
                      ))
                    )}
                  </div>
                </div>
              )}
            </div>

            <ThemeToggle />

            <button
              type="button"
              onClick={() => {
                const wasAdmin = role === 'ADMIN';
                signOut();
                navigate(wasAdmin ? '/admin/login' : '/');
              }}
              aria-label="Sign out"
              title="Sign out"
              className="inline-flex h-10 w-10 items-center justify-center rounded-md border border-border-subtle bg-surface text-text-secondary hover:bg-elevated hover:text-text-primary"
            >
              <LogOut className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>
        </div>
      </header>

      {(!isOnline || offlineCount > 0) && (
        <div className="relative z-10 border-b border-warning/30 bg-warning-soft px-4 py-2 text-xs font-medium text-warning">
          <div className="mx-auto flex max-w-[1520px] items-center justify-between gap-2">
            <span className="inline-flex items-center gap-2">
              <WifiOff className="h-3.5 w-3.5" aria-hidden="true" />
              {!isOnline
                ? 'Offline mode active — receipt and temperature logs are saved locally and will sync when online.'
                : `${offlineCount} locally queued field record(s) ready to sync.`}
            </span>
          </div>
        </div>
      )}

      <div className="relative z-10 mx-auto flex max-w-[1520px]">
        {/* Desktop 240px Left Rail */}
        <aside className="hidden w-[240px] shrink-0 border-r border-border-subtle bg-surface/60 p-4 lg:block">
          <div className="mb-4 rounded-md border border-border-subtle bg-canvas p-3">
            <div className="text-[11px] font-semibold uppercase tracking-wider text-text-muted">
              Active Account
            </div>
            <div className="mt-1 truncate text-sm font-semibold text-text-primary">
              {me?.organization_name || me?.display_name}
            </div>
            <div className="truncate text-xs text-text-secondary">{me?.email}</div>
          </div>

          <nav aria-label="Primary panel navigation" className="space-y-1">
            {navItems.map((item) => {
              const active =
                item.to === `/${role === 'DONOR' ? 'donor' : role === 'NGO_MEMBER' ? 'recipient' : 'admin'}`
                  ? pathname === item.to
                  : pathname.startsWith(item.to);
              const Icon = item.icon;
              return (
                <Link
                  key={item.to}
                  to={item.to}
                  className={cn(
                    'flex min-h-[42px] items-center gap-2.5 rounded-md px-3 py-2 text-sm font-medium transition-colors duration-150',
                    active
                      ? 'bg-primary-soft text-primary font-semibold'
                      : 'text-text-secondary hover:bg-elevated hover:text-text-primary'
                  )}
                >
                  <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                  <span>{item.label}</span>
                </Link>
              );
            })}
          </nav>

          {IS_DEMO_MODE && (
            <div className="mt-6 rounded-md border border-border-subtle bg-elevated/60 p-3 text-[11px] text-text-secondary">
              <DemoDataBadge />
              <p className="mt-1.5 leading-relaxed">
                Synthetic Jaipur venue & NGO data active. No real partner or safety certification claimed.
              </p>
            </div>
          )}
        </aside>

        {/* Main 1280px Content Canvas */}
        <main className="min-w-0 flex-1 px-4 pb-24 pt-6 sm:px-6 lg:px-8 lg:pb-12">
          <div className="mx-auto max-w-[1280px]">{children}</div>
        </main>
      </div>

      {/* Mobile Bottom Navigation (< 768px) with >= 44x44px touch targets */}
      <nav
        aria-label="Mobile bottom navigation"
        className="fixed bottom-0 left-0 right-0 z-40 grid grid-cols-5 border-t border-border-subtle bg-surface/95 backdrop-blur-md lg:hidden"
      >
        {navItems.slice(0, 5).map((item) => {
          const active =
            item.to === `/${role === 'DONOR' ? 'donor' : role === 'NGO_MEMBER' ? 'recipient' : 'admin'}`
              ? pathname === item.to
              : pathname.startsWith(item.to);
          const Icon = item.icon;
          return (
            <Link
              key={item.to}
              to={item.to}
              className={cn(
                'flex min-h-[54px] flex-col items-center justify-center gap-0.5 px-1 text-[10px] font-semibold',
                active ? 'text-primary' : 'text-text-secondary'
              )}
            >
              <Icon className="h-4 w-4" aria-hidden="true" />
              <span className="truncate max-w-full">{item.label}</span>
            </Link>
          );
        })}
      </nav>
    </div>
  );
}
