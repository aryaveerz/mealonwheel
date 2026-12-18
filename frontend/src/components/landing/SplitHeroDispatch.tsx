import { useRef, type CSSProperties, type MouseEvent } from 'react';
import { Link } from 'react-router-dom';
import { motion } from 'framer-motion';
import { COPY } from '@/content/copy';
import photoLight from '../../assets/brand/Hands Sharing a Steaming Meal light.png';
import photoDark from '../../assets/brand/Hands Sharing Warm Food dark.png';

const ease: [number, number, number, number] = [0.22, 1, 0.36, 1];

export function HeroSection() {
  const sectionRef = useRef<HTMLElement | null>(null);

  const handleMove = (event: MouseEvent<HTMLElement>) => {
    const el = sectionRef.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    el.style.setProperty('--mx', `${((event.clientX - rect.left) / rect.width) * 100}%`);
    el.style.setProperty('--my', `${((event.clientY - rect.top) / rect.height) * 100}%`);
  };

  return (
    <section
      ref={sectionRef}
      onMouseMove={handleMove}
      className="relative flex min-h-[calc(100svh-72px)] flex-col justify-center overflow-hidden"
      style={{ '--mx': '50%', '--my': '40%' } as CSSProperties}
    >
      {/* Soft pointer-follow glow, kept very light on white */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 opacity-80"
        style={{
          background:
            'radial-gradient(640px circle at var(--mx) var(--my), rgba(63, 82, 56, 0.07), transparent 68%)',
        }}
      />


      <div
        aria-hidden="true"
        className="absolute inset-0 hidden"
        style={{
          backgroundImage: 'var(--rf-hero-bg-light)',
          backgroundPosition: 'center',
          backgroundSize: 'cover',
          filter: 'blur(40px) saturate(1.05)',
          opacity: 0.45,
        }}
      />

      <div className="relative flex min-h-[calc(100svh-72px)] justify-center px-6 py-24 lg:px-8">
        <motion.div
          initial={{ opacity: 0, y: 18 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.8, delay: 0.34, ease }}
          className="relative grid w-full max-w-6xl items-center gap-10 lg:grid-cols-[minmax(0,1fr)_minmax(0,360px)]"
        >
          <div className="absolute inset-auto left-6 top-[34%]">
            <motion.p
              initial={{ opacity: 0, y: 14 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.7, ease }}
              className="flex items-center gap-3 text-xs font-medium uppercase tracking-[0.24em] text-text-muted"
            >
              <span className="h-1.5 w-1.5 rounded-full bg-primary" aria-hidden="true" />
              {COPY.home.hero.eyebrow}
            </motion.p>
          </div>

            <div className="mx-auto max-w-4xl lg:mx-0 lg:max-w-none">
            <h1 className="font-bodoni text-[clamp(2.6rem,4.8vw,4.2rem)] leading-[1.02] tracking-[-0.02em] text-text-primary">
              <motion.span
                className="block"
                initial={{ opacity: 0, y: 24 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.8, delay: 0.08, ease }}
              >
                {COPY.home.hero.headingLine1}
              </motion.span>
              <motion.span
                className="block text-primary"
                initial={{ opacity: 0, y: 24 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.8, delay: 0.2, ease }}
              >
                {COPY.home.hero.headingLine2}
              </motion.span>
            </h1>

            <motion.p
              initial={{ opacity: 0, y: 18 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.8, delay: 0.34, ease }}
              className="mt-9 max-w-2xl text-xl font-light leading-relaxed text-text-secondary sm:text-2xl"
            >
              {COPY.home.hero.subhead}
            </motion.p>

            <motion.div
              initial={{ opacity: 0, y: 16 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.8, delay: 0.46, ease }}
              className="mt-11 flex flex-wrap items-center gap-4"
            >
              <Link
                to="/signup?role=donor"
                className="inline-flex min-h-[56px] items-center rounded-full bg-primary px-8 text-base font-medium text-primary-foreground transition-opacity hover:opacity-90"
              >
                {COPY.home.hero.ctaPrimary}
              </Link>
              <Link
                to="/signup?role=ngo"
                className="inline-flex min-h-[56px] items-center rounded-full border border-border-strong bg-surface px-8 text-base font-medium text-text-primary transition-colors hover:bg-elevated"
              >
                {COPY.home.hero.ctaSecondary}
              </Link>
            </motion.div>

            <motion.p
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              transition={{ duration: 0.8, delay: 0.6, ease }}
              className="mt-7 text-sm text-text-muted"
            >
              {COPY.home.hero.signInPrompt}{' '}
              <Link to="/login" className="font-medium text-text-primary underline decoration-border-strong underline-offset-4 transition-colors hover:text-primary">
                {COPY.home.nav.signIn}
              </Link>
            </motion.p>
          </div>

          <motion.div
            initial={{ opacity: 0, y: 24 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.9, delay: 0.4, ease }}
            className="hidden justify-self-end lg:block"
          >
            <div className="group relative w-full max-w-[360px] rounded-[1.75rem] border border-white/60 bg-white/35 p-2.5 shadow-[0_24px_60px_-32px_rgba(0,0,0,0.35),inset_0_1px_0_rgba(255,255,255,0.85)] backdrop-blur-2xl backdrop-saturate-150 transition-all duration-500 ease-[cubic-bezier(0.22,1,0.36,1)] will-change-transform hover:-translate-y-2 hover:scale-[1.03] hover:border-white/90 hover:bg-white/55 hover:shadow-[0_38px_80px_-30px_rgba(63,82,56,0.5),inset_0_1px_0_rgba(255,255,255,0.95)] dark:border-white/15 dark:bg-white/[0.07] dark:shadow-[0_24px_60px_-30px_rgba(0,0,0,0.65),inset_0_1px_0_rgba(255,255,255,0.16)] dark:hover:border-white/30 dark:hover:bg-white/[0.12] dark:hover:shadow-[0_38px_80px_-26px_rgba(0,0,0,0.85),inset_0_1px_0_rgba(255,255,255,0.22)]">
              <span
                aria-hidden="true"
                className="pointer-events-none absolute inset-0 rounded-[1.75rem] bg-gradient-to-br from-white/45 via-transparent to-transparent opacity-80 transition-opacity duration-500 group-hover:opacity-100 dark:from-white/[0.1]"
              />
              <img
                src={photoLight}
                alt="Hands sharing a steaming meal"
                className="relative w-full rounded-[1.25rem] object-cover shadow-[0_10px_25px_-18px_rgba(0,0,0,0.4)] transition-transform duration-700 ease-[cubic-bezier(0.22,1,0.36,1)] group-hover:scale-[1.02] dark:hidden"
              />
              <img
                src={photoDark}
                alt="Hands sharing warm food"
                className="relative hidden w-full rounded-[1.25rem] object-cover shadow-[0_10px_25px_-18px_rgba(0,0,0,0.6)] transition-transform duration-700 ease-[cubic-bezier(0.22,1,0.36,1)] group-hover:scale-[1.02] dark:block"
              />
            </div>
          </motion.div>
        </motion.div>
      </div>

      <motion.div
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        transition={{ duration: 1, delay: 0.9 }}
        className="pointer-events-none absolute bottom-8 left-1/2 hidden -translate-x-1/2 flex-col items-center gap-3 sm:flex"
      >
        <span className="text-[11px] uppercase tracking-[0.22em] text-text-muted">
          {COPY.home.hero.scrollHint}
        </span>
        <span className="h-10 w-px bg-border-strong" aria-hidden="true" />
      </motion.div>
    </section>
  );
}
