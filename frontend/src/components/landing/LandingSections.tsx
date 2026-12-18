import { useState, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { motion } from 'framer-motion';
import { COPY } from '@/content/copy';
import { BRAND_LOGO_SRC } from '@/lib/brand';

const ease: [number, number, number, number] = [0.22, 1, 0.36, 1];

const fadeUp = (delay = 0) => ({
  initial: { opacity: 0, y: 22 },
  whileInView: { opacity: 1, y: 0 },
  viewport: { once: true, margin: '-80px' },
  transition: { duration: 0.7, delay, ease },
});

function Eyebrow({ children }: { children: ReactNode }) {
  return (
    <p className="flex items-center gap-3 text-xs font-medium uppercase tracking-[0.24em] text-text-muted">
      <span className="h-1.5 w-1.5 rounded-full bg-primary" aria-hidden="true" />
      {children}
    </p>
  );
}

export function WhySection() {
  return (
    <section id="why" className="scroll-mt-20">
      <div className="mx-auto max-w-6xl px-6 py-28 sm:py-36 lg:px-8">
        <motion.div {...fadeUp()} className="max-w-4xl">
          <Eyebrow>{COPY.home.why.eyebrow}</Eyebrow>
          <h2 className="mt-6 font-bodoni text-[clamp(2.2rem,4.6vw,3.6rem)] leading-[1.04] tracking-[-0.01em] text-text-primary">
            {COPY.home.why.heading}
          </h2>
          <p className="mt-8 max-w-3xl text-xl font-light leading-relaxed text-text-secondary sm:text-2xl">
            {COPY.home.why.lead}
          </p>
        </motion.div>

        <div className="mt-14 grid gap-10 sm:mt-16 md:grid-cols-2">
          {COPY.home.why.paragraphs.map((paragraph, index) => (
            <motion.p
              key={paragraph.slice(0, 24)}
              {...fadeUp(index * 0.08)}
              className="text-lg font-light leading-relaxed text-text-secondary sm:text-xl"
            >
              {paragraph}
            </motion.p>
          ))}
        </div>

        <div className="mt-16 grid gap-10 border-t border-border-subtle pt-12 sm:mt-20 md:grid-cols-3">
          {COPY.home.why.pillars.map((pillar, index) => (
            <motion.div key={pillar.title} {...fadeUp(index * 0.08)}>
              <h3 className="font-bodoni text-xl text-text-primary sm:text-2xl">{pillar.title}</h3>
              <p className="mt-3 max-w-sm text-lg font-light leading-relaxed text-text-secondary">
                {pillar.text}
              </p>
            </motion.div>
          ))}
        </div>
      </div>
    </section>
  );
}

export function IndiaSection() {
  return (
    <section id="india" className="scroll-mt-20 border-y border-border-subtle bg-elevated/60">
      <div className="mx-auto max-w-6xl px-6 py-28 sm:py-36 lg:px-8">
        <motion.div {...fadeUp()} className="max-w-4xl">
          <Eyebrow>{COPY.home.india.eyebrow}</Eyebrow>
          <h2 className="mt-6 font-bodoni text-[clamp(2.2rem,4.6vw,3.6rem)] leading-[1.04] tracking-[-0.01em] text-text-primary">
            {COPY.home.india.heading}
          </h2>
          <p className="mt-8 max-w-3xl text-xl font-light leading-relaxed text-text-secondary sm:text-2xl">
            {COPY.home.india.lead}
          </p>
        </motion.div>

        <div className="mt-16 grid gap-x-12 gap-y-12 sm:grid-cols-2 lg:grid-cols-3">
          {COPY.home.india.stats.map((stat, index) => (
            <motion.div
              key={stat.value}
              {...fadeUp(index * 0.06)}
              className="border-t border-border-strong/70 pt-6"
            >
              <div className="font-bodoni text-[clamp(2rem,3.4vw,3rem)] leading-[1.05] tracking-tight text-text-primary">
                {stat.value}
              </div>
              <p className="mt-4 text-lg font-light leading-relaxed text-text-secondary">{stat.label}</p>
              <p className="mt-4 text-[11px] uppercase tracking-[0.16em] text-text-muted">
                {stat.source}
              </p>
            </motion.div>
          ))}
        </div>

        <motion.p
          {...fadeUp(0.1)}
          className="mt-14 max-w-3xl border-l-2 border-primary/40 pl-5 text-sm leading-relaxed text-text-muted"
        >
          {COPY.home.india.note}
        </motion.p>
      </div>
    </section>
  );
}

export function HowItWorksSection() {
  return (
    <section id="how-it-works" className="scroll-mt-20 border-b border-border-subtle">
      <div className="mx-auto max-w-6xl px-6 py-28 sm:py-36 lg:px-8">
        <motion.div {...fadeUp()} className="max-w-4xl">
          <Eyebrow>{COPY.home.how.eyebrow}</Eyebrow>
          <h2 className="mt-6 font-bodoni text-[clamp(2.2rem,4.6vw,3.6rem)] leading-[1.04] tracking-[-0.01em] text-text-primary">
            {COPY.home.how.heading}
          </h2>
          <p className="mt-8 max-w-2xl text-xl font-light leading-relaxed text-text-secondary sm:text-2xl">
            {COPY.home.how.lead}
          </p>
        </motion.div>

        <div className="mt-16 grid gap-10 sm:mt-20 md:grid-cols-2 lg:grid-cols-4">
          {COPY.home.how.steps.map((step, index) => (
            <motion.div
              key={step.number}
              {...fadeUp(index * 0.08)}
              className="border-t border-border-subtle pt-7"
            >
              <span className="font-bodoni text-lg italic text-text-muted">{step.number}</span>
              <h3 className="mt-4 text-xl font-medium leading-snug text-text-primary sm:text-2xl">
                {step.title}
              </h3>
              <p className="mt-3 text-base font-light leading-relaxed text-text-secondary sm:text-lg">
                {step.text}
              </p>
            </motion.div>
          ))}
        </div>

        <div className="mt-24 sm:mt-28">
          <motion.div {...fadeUp()} className="max-w-3xl">
            <Eyebrow>{COPY.home.how.rolesEyebrow}</Eyebrow>
            <h3 className="mt-5 font-bodoni text-2xl leading-tight tracking-tight text-text-primary sm:text-4xl">
              {COPY.home.how.rolesHeading}
            </h3>
          </motion.div>

          <div className="mt-12 grid gap-6 md:grid-cols-3">
            {COPY.home.how.roles.map((role, index) => (
              <motion.div
                key={role.title}
                {...fadeUp(index * 0.08)}
                className="rounded-2xl border border-border-subtle bg-surface p-7 sm:p-8"
              >
                <h4 className="text-xl font-medium text-text-primary">{role.title}</h4>
                <p className="mt-4 text-base font-light leading-relaxed text-text-secondary sm:text-lg">
                  {role.text}
                </p>
              </motion.div>
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}

export function ImpactSection() {
  return (
    <section id="impact" className="scroll-mt-20">
      <div className="mx-auto max-w-6xl px-6 py-28 sm:py-36 lg:px-8">
        <motion.div {...fadeUp()} className="max-w-4xl">
          <Eyebrow>{COPY.home.impact.eyebrow}</Eyebrow>
          <h2 className="mt-6 font-bodoni text-[clamp(2.2rem,4.6vw,3.6rem)] leading-[1.04] tracking-[-0.01em] text-text-primary">
            {COPY.home.impact.heading}
          </h2>
          <p className="mt-8 max-w-3xl text-xl font-light leading-relaxed text-text-secondary sm:text-2xl">
            {COPY.home.impact.lead}
          </p>
        </motion.div>

        <div className="mt-16 sm:mt-20">
          <motion.h3 {...fadeUp()} className="text-xs font-medium uppercase tracking-[0.24em] text-text-muted">
            {COPY.home.impact.audienceEyebrow}
          </motion.h3>
          <div className="mt-8 grid gap-x-12 gap-y-10 md:grid-cols-2">
            {COPY.home.impact.audiences.map((audience, index) => (
              <motion.div
                key={audience.title}
                {...fadeUp(index * 0.05)}
                className="border-t border-border-subtle pt-6"
              >
                <h3 className="font-bodoni text-xl text-text-primary sm:text-2xl">{audience.title}</h3>
                <p className="mt-3 text-base font-light leading-relaxed text-text-secondary sm:text-lg">
                  {audience.text}
                </p>
              </motion.div>
            ))}
          </div>
        </div>

        <motion.div
          {...fadeUp()}
          className="mt-20 rounded-3xl border border-border-subtle bg-elevated/50 p-8 sm:mt-24 sm:p-12"
        >
          <h3 className="text-xs font-medium uppercase tracking-[0.24em] text-text-muted">
            {COPY.home.impact.societyEyebrow}
          </h3>
          <div className="mt-8 grid gap-x-12 gap-y-10 md:grid-cols-2">
            {COPY.home.impact.societyPoints.map((point) => (
              <div key={point.title}>
                <h4 className="text-xl font-medium text-text-primary">{point.title}</h4>
                <p className="mt-3 text-base font-light leading-relaxed text-text-secondary sm:text-lg">
                  {point.text}
                </p>
              </div>
            ))}
          </div>
        </motion.div>

        <motion.p {...fadeUp(0.1)} className="mt-10 max-w-3xl text-sm leading-relaxed text-text-muted">
          {COPY.home.impact.note}
        </motion.p>
      </div>
    </section>
  );
}

export function EssentialsSection() {
  return (
    <section id="essentials" className="scroll-mt-20 border-y border-border-subtle bg-elevated/60">
      <div className="mx-auto max-w-6xl px-6 py-28 sm:py-36 lg:px-8">
        <motion.div {...fadeUp()} className="max-w-4xl">
          <Eyebrow>{COPY.home.essentials.eyebrow}</Eyebrow>
          <h2 className="mt-6 font-bodoni text-[clamp(2.2rem,4.6vw,3.6rem)] leading-[1.04] tracking-[-0.01em] text-text-primary">
            {COPY.home.essentials.heading}
          </h2>
          <p className="mt-8 max-w-2xl text-xl font-light leading-relaxed text-text-secondary sm:text-2xl">
            {COPY.home.essentials.lead}
          </p>
        </motion.div>

        <div className="mt-16 grid gap-x-12 gap-y-10 sm:mt-20 sm:grid-cols-2 lg:grid-cols-3">
          {COPY.home.essentials.items.map((item, index) => (
            <motion.div
              key={item.title}
              {...fadeUp(index * 0.05)}
              className="border-t border-border-strong/70 pt-6"
            >
              <h3 className="text-lg font-medium text-text-primary sm:text-xl">{item.title}</h3>
              <p className="mt-3 text-base font-light leading-relaxed text-text-secondary">
                {item.text}
              </p>
            </motion.div>
          ))}
        </div>
      </div>
    </section>
  );
}

export function SolveSection() {
  return (
    <section id="solve" className="scroll-mt-20 border-b border-border-subtle">
      <div className="mx-auto max-w-6xl px-6 py-28 sm:py-36 lg:px-8">
        <motion.div {...fadeUp()} className="max-w-4xl">
          <Eyebrow>{COPY.home.solve.eyebrow}</Eyebrow>
          <h2 className="mt-6 font-bodoni text-[clamp(2.2rem,4.6vw,3.6rem)] leading-[1.04] tracking-[-0.01em] text-text-primary">
            {COPY.home.solve.heading}
          </h2>
          <p className="mt-8 max-w-3xl text-xl font-light leading-relaxed text-text-secondary sm:text-2xl">
            {COPY.home.solve.lead}
          </p>
        </motion.div>

        <div className="mt-16 grid gap-x-14 gap-y-12 sm:mt-20 md:grid-cols-2">
          {COPY.home.solve.points.map((point, index) => (
            <motion.div key={point.number} {...fadeUp(index * 0.05)} className="flex gap-5">
              <span className="font-bodoni text-lg italic leading-none text-text-muted">
                {point.number}
              </span>
              <div>
                <h3 className="text-xl font-medium text-text-primary sm:text-2xl">{point.title}</h3>
                <p className="mt-3 max-w-xl text-base font-light leading-relaxed text-text-secondary sm:text-lg">
                  {point.text}
                </p>
              </div>
            </motion.div>
          ))}
        </div>
      </div>
    </section>
  );
}

export function ClosingSection() {
  const [copied, setCopied] = useState(false);

  const shareUrl = typeof window !== 'undefined' ? window.location.origin : 'https://mealonwheel.in';
  const shareText = 'MealOnWheel — good food deserves a second table.';

  const openShare = (url: string) => {
    window.open(url, '_blank', 'noopener,noreferrer');
  };

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(shareUrl);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2200);
    } catch {
      // Clipboard access can be blocked by the browser.
    }
  };

  return (
        <section>
               <div className="mx-auto max-w-6xl px-6 py-28 sm:py-36 lg:px-8">
        <div className="mx-auto max-w-4xl text-center">
          <motion.div {...fadeUp()} className="flex justify-center">
            <Eyebrow>{COPY.home.closing.eyebrow}</Eyebrow>
          </motion.div>
          <motion.h2
            {...fadeUp(0.05)}
            className="mt-7 font-bodoni text-[clamp(2.4rem,5.4vw,4.2rem)] leading-[1.02] tracking-[-0.02em] text-text-primary"
          >
            <span className="block">{COPY.home.closing.heading}</span>
            <span className="block italic text-primary">{COPY.home.closing.headingAccent}</span>
          </motion.h2>
          <motion.p
            {...fadeUp(0.1)}
            className="mx-auto mt-8 max-w-2xl text-lg font-light leading-relaxed text-text-secondary sm:text-xl"
          >
            {COPY.home.closing.text}
          </motion.p>
          <motion.div
            {...fadeUp(0.15)}
            className="mt-11 flex flex-wrap items-center justify-center gap-4"
          >
            <Link
              to="/signup"
              className="inline-flex min-h-[56px] items-center rounded-full bg-primary px-8 text-base font-medium text-primary-foreground transition-opacity hover:opacity-90"
            >
              {COPY.home.closing.cta}
            </Link>
            <Link
              to="/signup?role=ngo"
              className="inline-flex min-h-[56px] items-center rounded-full border border-border-strong bg-surface px-8 text-base font-medium text-text-primary transition-colors hover:bg-elevated"
            >
              {COPY.home.closing.ctaSecondary}
            </Link>
          </motion.div>
        </div>

        <motion.div
          {...fadeUp(0.1)}
          className="mt-20 flex flex-col items-center gap-4 border-t border-border-subtle pt-10"
        >
          <p className="text-xs font-medium uppercase tracking-[0.24em] text-text-muted">
            {COPY.home.closing.shareEyebrow}
          </p>
          <div className="flex flex-wrap items-center justify-center gap-3">
            <button
              type="button"
              onClick={() =>
                openShare(`https://wa.me/?text=${encodeURIComponent(`${shareText} ${shareUrl}`)}`)
              }
              className="inline-flex min-h-[44px] items-center rounded-full border border-border-strong px-5 text-sm text-text-secondary transition-colors hover:border-text-primary hover:text-text-primary"
            >
              {COPY.home.closing.shareWhatsApp}
            </button>
            <button
              type="button"
              onClick={() =>
                openShare(
                  `https://www.linkedin.com/sharing/share-offsite/?url=${encodeURIComponent(shareUrl)}`
                )
              }
              className="inline-flex min-h-[44px] items-center rounded-full border border-border-strong px-5 text-sm text-text-secondary transition-colors hover:border-text-primary hover:text-text-primary"
            >
              {COPY.home.closing.shareLinkedIn}
            </button>
            <button
              type="button"
              onClick={handleCopy}
              className="inline-flex min-h-[44px] items-center rounded-full border border-border-strong px-5 text-sm text-text-secondary transition-colors hover:border-text-primary hover:text-text-primary"
            >
              {copied ? COPY.home.closing.shareCopied : COPY.home.closing.shareCopy}
            </button>
          </div>
        </motion.div>
      </div>
    </section>
  );
}

export function LandingFooter() {
  return (
    <footer className="border-t border-border-subtle">
      <div className="mx-auto max-w-6xl px-6 py-16 lg:px-8">
        <div className="grid gap-12 md:grid-cols-[1.6fr_1fr_1fr]">
          <div>
            <Link to="/" className="flex items-center gap-2">
              <img
                src={BRAND_LOGO_SRC}
                alt="MealOnWheel"
                className="h-10 w-auto rounded-lg bg-white object-contain"
              />
              <span className="font-bodoni text-2xl text-text-primary">MealOnWheel</span>
            </Link>
            <p className="mt-3 text-sm text-text-muted">{COPY.home.footer.tagline}</p>
            <p className="mt-5 max-w-md text-base font-light leading-relaxed text-text-secondary">
              {COPY.home.footer.mission}
            </p>
          </div>

          <div>
            <p className="text-xs uppercase tracking-[0.2em] text-text-muted">Explore</p>
            <nav aria-label="Footer" className="mt-5 flex flex-col gap-3 text-sm text-text-secondary">
              {COPY.home.footer.links.map((link) => (
                <Link
                  key={link.to}
                  to={link.to}
                  className="w-fit transition-colors hover:text-text-primary"
                >
                  {link.label}
                </Link>
              ))}
            </nav>
          </div>

          <div>
            <p className="text-xs uppercase tracking-[0.2em] text-text-muted">
              {COPY.home.footer.contactLabel}
            </p>
            <a
              href={`mailto:${COPY.home.footer.contactEmail}`}
              className="mt-5 inline-block text-sm text-text-secondary transition-colors hover:text-text-primary"
            >
              {COPY.home.footer.contactEmail}
            </a>
            <p className="mt-6 text-sm leading-relaxed text-text-muted">
              Built for kitchens, NGOs and community fridges.
            </p>
          </div>
        </div>

        <div className="mt-14 flex flex-col gap-4 border-t border-border-subtle pt-6 sm:flex-row sm:items-start sm:justify-between">
          <p className="max-w-3xl text-xs leading-relaxed text-text-muted">
            {COPY.home.footer.disclaimer}
          </p>
          <p className="shrink-0 text-xs text-text-muted">© 2026 MealOnWheel</p>
        </div>
      </div>
    </footer>
  );
}
