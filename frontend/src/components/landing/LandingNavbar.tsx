import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { COPY } from '@/content/copy';
import { useAppLenis } from '@/components/layout/AppLenisProvider';
import { ThemeToggle } from '@/components/layout/ThemeToggle';
import { BRAND_LOGO_SRC } from '@/lib/brand';

const SECTION_LINKS = [
  { target: '#why', label: COPY.home.nav.why },
  { target: '#how-it-works', label: COPY.home.nav.howItWorks },
  { target: '#impact', label: COPY.home.nav.impact },
  { target: '#india', label: COPY.home.nav.india },
];

const EASE = 'ease-[cubic-bezier(0.22,1,0.36,1)]';

export function LandingNavbar() {
  const { scrollTo } = useAppLenis();
  const [scrolled, setScrolled] = useState(false);

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 24);
    onScroll();
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => window.removeEventListener('scroll', onScroll);
  }, []);

  return (
    <header
      className={`landing-header fixed inset-x-0 top-0 z-50 transition-[padding] duration-500 ${EASE} ${
        scrolled ? 'px-4 pt-3 sm:px-6 sm:pt-4' : 'px-0 pt-0'
      }`}
    >
      <div
        className={`relative mx-auto flex items-center justify-between gap-3 overflow-hidden border backdrop-blur-2xl backdrop-saturate-150 transition-all duration-500 ${EASE} ${
          scrolled
            ? 'h-[58px] max-w-5xl rounded-full border-white/50 bg-white/45 px-4 shadow-[0_18px_45px_-24px_rgba(0,0,0,0.28),inset_0_1px_0_rgba(255,255,255,0.7)] dark:border-white/15 dark:bg-white/[0.07] dark:shadow-[0_18px_45px_-20px_rgba(0,0,0,0.7),inset_0_1px_0_rgba(255,255,255,0.12)] sm:px-6'
            : 'h-[72px] max-w-6xl rounded-none border-white/40 border-b-white/50 bg-white/35 px-6 shadow-[inset_0_1px_0_rgba(255,255,255,0.65)] dark:border-white/10 dark:bg-white/[0.05] dark:shadow-[inset_0_1px_0_rgba(255,255,255,0.1)] lg:px-8'
        }`}
      >
        {/* Soft glass sheen across the top edge */}
        <span
          aria-hidden="true"
          className="pointer-events-none absolute inset-x-0 top-0 h-1/2 bg-gradient-to-b from-white/45 to-transparent dark:from-white/[0.08]"
        />

        <Link
          to="/"
          className={`relative z-10 group flex items-center gap-2 transition-transform duration-500 ${EASE} hover:scale-[1.02]`}
          aria-label="MealOnWheel home"
        >
          <img
            src={BRAND_LOGO_SRC}
            alt="MealOnWheel"
            className={`w-auto rounded-lg bg-white object-contain transition-all duration-500 ${EASE} ${
              scrolled ? 'h-8' : 'h-9'
            }`}
          />
          <span className="font-bodoni text-[1.4rem] leading-none tracking-tight text-text-primary">
            MealOnWheel
          </span>
        </Link>

        <div className="relative z-10 flex items-center gap-2 sm:gap-5">
          <nav
            aria-label="Landing sections"
            className="hidden items-center gap-1 rounded-full border border-white/60 bg-white/40 p-1 shadow-[inset_0_1px_0_rgba(255,255,255,0.8),0_10px_25px_-18px_rgba(0,0,0,0.35)] backdrop-blur-xl backdrop-saturate-150 dark:border-white/15 dark:bg-white/[0.07] dark:shadow-[inset_0_1px_0_rgba(255,255,255,0.12)] lg:flex"
          >
            {SECTION_LINKS.map((item) => (
              <button
                key={item.target}
                type="button"
                onClick={() => scrollTo(item.target, { offset: scrolled ? -84 : -72 })}
                className={`group relative rounded-full px-4 py-2 text-sm text-text-secondary transition-all duration-500 ${EASE} hover:bg-white/70 hover:text-text-primary hover:shadow-[inset_0_1px_0_rgba(255,255,255,0.9)] dark:hover:bg-white/10`}
              >
                {item.label}
                <span
                  aria-hidden="true"
                  className="absolute bottom-1 left-1/2 h-px w-4 -translate-x-1/2 origin-center scale-x-0 bg-primary transition-transform duration-500 ease-[cubic-bezier(0.22,1,0.36,1)] group-hover:scale-x-100"
                />
              </button>
            ))}
          </nav>

          <div className="flex items-center gap-2 sm:gap-3">
            <ThemeToggle compact />
            <Link
              to="/login"
              className="rounded-full px-3 py-2 text-sm text-text-secondary transition-all duration-500 ease-[cubic-bezier(0.22,1,0.36,1)] hover:bg-white/60 hover:text-text-primary dark:hover:bg-white/10"
            >
              {COPY.home.nav.signIn}
            </Link>
            <Link
              to="/signup"
              className={`inline-flex min-h-[42px] items-center rounded-full bg-text-primary px-5 text-sm font-medium text-canvas transition-all duration-500 ${EASE} hover:-translate-y-0.5 hover:opacity-90 hover:shadow-[0_12px_28px_-14px_rgba(0,0,0,0.45)] active:translate-y-0`}
            >
              {COPY.home.nav.signUp}
            </Link>
          </div>
        </div>
      </div>
    </header>
  );
}
