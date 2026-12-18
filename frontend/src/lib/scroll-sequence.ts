// Frames are discovered from src/assets/hero-frames/ at build time.
// Drop more numbered images into src/assets/hero-frames/ and they are picked up automatically in order.
const frameModules = import.meta.glob('../assets/hero-frames/*.{jpg,jpeg,png,webp}', {
  eager: true,
  query: '?url',
  import: 'default',
}) as Record<string, string>;

export const BG_FRAME_URLS: string[] = Object.keys(frameModules)
  .sort((a, b) => a.localeCompare(b, undefined, { numeric: true }))
  .map((key) => frameModules[key]);

export const BG_FRAME_COUNT = BG_FRAME_URLS.length;

const SCROLL_ANCHOR_START = 0.00;
const SCROLL_ANCHOR_END = 1.24;

export function frameIndexForScrollProgress(progress: number): number {
  const mapped = Math.max(SCROLL_ANCHOR_START, Math.min(SCROLL_ANCHOR_END, progress));
  return Math.round((mapped - SCROLL_ANCHOR_START) / Math.max(0.00001, SCROLL_ANCHOR_END - SCROLL_ANCHOR_START) * (BG_FRAME_COUNT - 1));
}

export interface ScrollFrameState {
  progress: number; // 0..1
  actIndex: 0 | 1 | 2 | 3;
  actTitle: string;
  actSubtitle: string;
  telemetryLabel: string;
  hasCustomFrames: boolean;
}

export const SCROLL_ACTS: Array<{
  title: string;
  subtitle: string;
  telemetry: string;
  range: [number, number];
}> = [
  {
    title: 'Every meal starts somewhere.',
    subtitle:
      'A kitchen ends service with good, unserved food. A tray is set aside instead of thrown away.',
    telemetry: 'STAGE 01 — SURPLUS SET ASIDE',
    range: [0, 0.24],
  },
  {
    title: 'Good food finds a route.',
    subtitle:
      'We match the surplus with nearby verified NGOs and community fridges that can receive it safely.',
    telemetry: 'STAGE 02 — MATCHED TO VERIFIED RECIPIENTS',
    range: [0.24, 0.56],
  },
  {
    title: 'On the road, on time.',
    subtitle:
      'A collector carries the food within the safe time window and confirms the handover with a simple PIN.',
    telemetry: 'STAGE 03 — PICKUP AND HANDOVER',
    range: [0.56, 0.8],
  },
  {
    title: 'A place at the table.',
    subtitle:
      'The food reaches a shelter, community kitchen or fridge, and is shared with people who need it.',
    telemetry: 'STAGE 04 — DELIVERED AND SHARED',
    range: [0.8, 1.0],
  },
];

export function getActForProgress(progress: number): ScrollFrameState {
  const clamped = Math.max(0, Math.min(1, progress));
  let idx: 0 | 1 | 2 | 3 = 0;
  if (clamped >= 0.8) idx = 3;
  else if (clamped >= 0.56) idx = 2;
  else if (clamped >= 0.24) idx = 1;

  const act = SCROLL_ACTS[idx];
  return {
    progress: clamped,
    actIndex: idx,
    actTitle: act.title,
    actSubtitle: act.subtitle,
    telemetryLabel: act.telemetry,
    hasCustomFrames: BG_FRAME_COUNT > 0,
  };
}
