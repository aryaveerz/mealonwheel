import { useEffect, useRef, useState } from 'react';
import {
  BG_FRAME_COUNT,
  BG_FRAME_URLS,
  SCROLL_ACTS,
  frameIndexForScrollProgress,
  getActForProgress,
} from '@/lib/scroll-sequence';
import { cn } from '@/lib/format';

// The frames are drawn at a reduced backing resolution so that scrubbing stays
// light on the GPU even when the source photos are large.
const MAX_CANVAS_EDGE = 1440;
const MAX_DPR = 1.5;

export function ScrollStoryCanvas() {
  const sectionRef = useRef<HTMLElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [actIndex, setActIndex] = useState<0 | 1 | 2 | 3>(0);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    const section = sectionRef.current;
    const canvas = canvasRef.current;
    if (!section || !canvas || BG_FRAME_COUNT === 0) return;
    const ctx = canvas.getContext('2d', { alpha: false });
    if (!ctx) return;

    let disposed = false;
    let raf = 0;
    let lastTime = performance.now();
    let smoothedProgress = 0;
    let currentFrame = 0;
    let drawnFrame = -1;
    let activeAct: 0 | 1 | 2 | 3 = 0;
    let loadedCount = 0;

    const frames: Array<HTMLImageElement | null> = new Array(BG_FRAME_COUNT).fill(null);
    const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    const nearestLoaded = (index: number): number | null => {
      if (frames[index]) return index;
      for (let offset = 1; offset < BG_FRAME_COUNT; offset += 1) {
        if (frames[index - offset]) return index - offset;
        if (frames[index + offset]) return index + offset;
      }
      return null;
    };

    const draw = (index: number, force = false) => {
      const img = frames[index];
      if (!img || !img.naturalWidth || !img.naturalHeight) return;
      if (canvas.width < 2 || canvas.height < 2) return;
      if (!force && index === drawnFrame) return;

      const cw = canvas.width;
      const ch = canvas.height;
      const imageRatio = img.naturalWidth / img.naturalHeight;
      const canvasRatio = cw / ch;

      let sx = 0;
      let sy = 0;
      let sw = img.naturalWidth;
      let sh = img.naturalHeight;

      if (imageRatio > canvasRatio) {
        sw = img.naturalHeight * canvasRatio;
        sx = (img.naturalWidth - sw) / 2;
      } else {
        sh = img.naturalWidth / canvasRatio;
        sy = (img.naturalHeight - sh) / 2;
      }

      ctx.imageSmoothingEnabled = true;
      ctx.imageSmoothingQuality = 'high';
      ctx.drawImage(img, sx, sy, sw, sh, 0, 0, cw, ch);
      drawnFrame = index;
    };

    const redraw = () => {
      const nearest = nearestLoaded(currentFrame);
      if (nearest !== null) draw(nearest, true);
    };

    const resize = () => {
      const rect = canvas.getBoundingClientRect();
      if (rect.width < 1 || rect.height < 1) return;
      const dpr = Math.min(window.devicePixelRatio || 1, MAX_DPR);
      const longestEdge = Math.max(rect.width, rect.height) * dpr;
      const scale = longestEdge > MAX_CANVAS_EDGE ? MAX_CANVAS_EDGE / longestEdge : 1;
      const width = Math.max(1, Math.round(rect.width * dpr * scale));
      const height = Math.max(1, Math.round(rect.height * dpr * scale));
      if (canvas.width !== width || canvas.height !== height) {
        canvas.width = width;
        canvas.height = height;
      }
      redraw();
    };

    // Load every frame once. Frames load in order and draw as soon as they arrive.
    BG_FRAME_URLS.forEach((url, index) => {
      const img = new Image();
      img.decoding = 'async';
      img.onload = () => {
        if (disposed) return;
        frames[index] = img;
        loadedCount += 1;
        redraw();
        if (loadedCount === 1) setReady(true);
      };
      img.src = url;
    });

    const tick = (now: number) => {
      if (disposed) return;
      const dt = Math.min(0.05, Math.max(0.001, (now - lastTime) / 1000));
      lastTime = now;

      const rect = section.getBoundingClientRect();
      const scrollable = rect.height - window.innerHeight;
      const raw = scrollable > 0 ? -rect.top / scrollable : 0;
      const target = Math.max(0, Math.min(1, raw));

      if (reduceMotion) {
        smoothedProgress = target;
      } else {
        // Exponential damping keeps the image flow soft instead of rigid to scroll steps.
        smoothedProgress += (target - smoothedProgress) * (1 - Math.exp(-dt * 6.5));
        if (Math.abs(target - smoothedProgress) < 0.0005) smoothedProgress = target;
      }

      const nextFrame = frameIndexForScrollProgress(smoothedProgress);
      if (nextFrame !== currentFrame) {
        currentFrame = nextFrame;
        const nearest = nearestLoaded(nextFrame);
        if (nearest !== null) draw(nearest);
      }

      const nextAct = getActForProgress(smoothedProgress).actIndex;
      if (nextAct !== activeAct) {
        activeAct = nextAct;
        setActIndex(nextAct);
      }

      raf = window.requestAnimationFrame(tick);
    };

    resize();
    const observer = new ResizeObserver(resize);
    observer.observe(canvas);
    window.addEventListener('resize', resize, { passive: true });
    raf = window.requestAnimationFrame(tick);

    return () => {
      disposed = true;
      window.cancelAnimationFrame(raf);
      observer.disconnect();
      window.removeEventListener('resize', resize);
    };
  }, []);

  const act = SCROLL_ACTS[actIndex];

  return (
    <section
      ref={sectionRef}
      id="story"
      data-testid="landing-scroll-story"
      aria-label="How a shared meal travels"
      className="relative h-[360vh] bg-[#e9e9e7] dark:bg-[#101010]"
    >
      <div className="sticky top-0 h-[100svh] w-full overflow-hidden">
        <canvas
          ref={canvasRef}
          aria-hidden="true"
          className={cn(
            'absolute inset-0 h-full w-full transition-opacity duration-700 ease-out',
            ready ? 'opacity-100' : 'opacity-0'
          )}
        />

        {/* Soft fades keep the caption readable over the light frames. */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-x-0 top-0 h-32 bg-gradient-to-b from-canvas via-canvas/70 to-transparent"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-x-0 bottom-0 h-[58%] bg-gradient-to-t from-canvas via-canvas/85 to-transparent"
        />

        <div className="absolute inset-x-0 bottom-0 z-10">
          <div className="mx-auto w-full max-w-6xl px-6 pb-14 sm:pb-16 lg:px-8">
            <div key={actIndex} className="rf-story-caption">
              <p className="flex items-center gap-3 text-xs font-medium uppercase tracking-[0.24em] text-text-muted">
                <span className="font-data not-italic normal-case tracking-normal">
                  {String(actIndex + 1).padStart(2, '0')} / {String(SCROLL_ACTS.length).padStart(2, '0')}
                </span>
                <span className="h-px w-10 bg-border-strong" aria-hidden="true" />
                The journey of a meal
              </p>
              <h2 className="mt-5 max-w-3xl font-bodoni text-[clamp(2rem,4.4vw,3.4rem)] leading-[1.02] tracking-[-0.01em] text-text-primary">
                {act.title}
              </h2>
              <p className="mt-4 max-w-xl text-lg font-light leading-relaxed text-text-secondary sm:text-xl">
                {act.subtitle}
              </p>
            </div>

            <div className="mt-9 flex max-w-md gap-2" aria-hidden="true">
              {SCROLL_ACTS.map((item, index) => (
                <span
                  key={item.title}
                  className={cn(
                    'h-[3px] flex-1 rounded-full transition-colors duration-500',
                    index <= actIndex ? 'bg-primary' : 'bg-border-strong/60'
                  )}
                />
              ))}
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
