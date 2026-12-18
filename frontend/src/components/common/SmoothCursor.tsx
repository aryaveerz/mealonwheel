import { useEffect, useRef, useState } from 'react';

/**
 * Minimal desktop cursor follower.
 * A small dot tracks the pointer exactly and a thin ring trails behind it.
 * Disabled on touch devices and when reduced motion is requested.
 */
export function SmoothCursor() {
  const rootRef = useRef<HTMLDivElement>(null);
  const dotRef = useRef<HTMLDivElement>(null);
  const ringRef = useRef<HTMLDivElement>(null);
  const [enabled, setEnabled] = useState(false);

  useEffect(() => {
    if (typeof window === 'undefined') return;
    const fine = window.matchMedia('(pointer: fine)').matches;
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (!fine || reduced) return;

    setEnabled(true);
    document.documentElement.classList.add('rf-custom-cursor');

    let targetX = window.innerWidth / 2;
    let targetY = window.innerHeight / 2;
    let dotX = targetX;
    let dotY = targetY;
    let ringX = targetX;
    let ringY = targetY;
    let hover = false;
    let frame = 0;

    const onMove = (event: MouseEvent) => {
      targetX = event.clientX;
      targetY = event.clientY;
      rootRef.current?.classList.add('is-visible');
      dotRef.current?.classList.add('is-visible');
      ringRef.current?.classList.add('is-visible');
      const el = event.target as Element | null;
      const nextHover = Boolean(el && el.closest('a, button, [role="button"]'));
      if (nextHover !== hover) {
        hover = nextHover;
        ringRef.current?.classList.toggle('is-hover', hover);
      }
    };

    const onLeave = () => {
      rootRef.current?.classList.remove('is-visible');
      dotRef.current?.classList.remove('is-visible');
      ringRef.current?.classList.remove('is-visible');
    };

    const tick = () => {
      dotX += (targetX - dotX) * 0.35;
      dotY += (targetY - dotY) * 0.35;
      ringX += (targetX - ringX) * 0.14;
      ringY += (targetY - ringY) * 0.14;
      if (dotRef.current) {
        dotRef.current.style.transform = `translate3d(${dotX}px, ${dotY}px, 0)`;
      }
      if (ringRef.current) {
        ringRef.current.style.transform = `translate3d(${ringX}px, ${ringY}px, 0)`;
      }
      frame = window.requestAnimationFrame(tick);
    };

    window.addEventListener('mousemove', onMove, { passive: true });
    document.addEventListener('mouseleave', onLeave);
    frame = window.requestAnimationFrame(tick);

    return () => {
      window.removeEventListener('mousemove', onMove);
      document.removeEventListener('mouseleave', onLeave);
      window.cancelAnimationFrame(frame);
      document.documentElement.classList.remove('rf-custom-cursor');
    };
  }, []);

  if (!enabled) return null;

  return (
    <div ref={rootRef} aria-hidden="true" className="rf-cursor pointer-events-none fixed inset-0 z-[100]">
      <div ref={ringRef} className="rf-cursor-ring" />
      <div ref={dotRef} className="rf-cursor-dot" />
    </div>
  );
}
