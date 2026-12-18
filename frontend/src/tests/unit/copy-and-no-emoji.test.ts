import fs from 'node:fs';
import path from 'node:path';
import { describe, expect, it } from 'vitest';
import { COPY } from '@/content/copy';
import { BG_FRAME_COUNT, BG_FRAME_URLS, getActForProgress } from '@/lib/scroll-sequence';
import { isThermalExcursion } from '@/lib/format';

// Matches Unicode emoji presentation blocks
const EMOJI_REGEX = /[\u{1F300}-\u{1FAFF}\u{2600}-\u{27BF}]/u;

describe('UI copy governance, zero emojis & thermal rules', () => {
  it('contains zero emojis or AI gimmick symbols across src/content and src/pages', () => {
    const scanDirs = [
      path.resolve(process.cwd(), 'src/content'),
      path.resolve(process.cwd(), 'src/components'),
      path.resolve(process.cwd(), 'src/pages'),
    ];
    for (const dir of scanDirs) {
      const stack = [dir];
      while (stack.length > 0) {
        const current = stack.pop()!;
        for (const entry of fs.readdirSync(current, { withFileTypes: true })) {
          const full = path.join(current, entry.name);
          if (entry.isDirectory()) {
            stack.push(full);
          } else if (entry.name.endsWith('.ts') || entry.name.endsWith('.tsx')) {
            const text = fs.readFileSync(full, 'utf8');
            expect(EMOJI_REGEX.test(text), `Found emoji in ${full}`).toBe(false);
          }
        }
      }
    }
  });

  it('never uses banned overclaiming safety copy', () => {
    const serialized = JSON.stringify(COPY).toLowerCase();
    expect(serialized).not.toContain('ai-certified safe');
    expect(serialized).not.toContain('guaranteed food rescue');
    expect(serialized).not.toContain('100% verified impact');
  });

  it('enforces FSSAI thermal danger-zone thresholds', () => {
    expect(isThermalExcursion('HOT_HOLDING', 59.5)).toBe(true);
    expect(isThermalExcursion('HOT_HOLDING', 68.0)).toBe(false);
    expect(isThermalExcursion('CHILLED', 7.2)).toBe(true);
    expect(isThermalExcursion('CHILLED', 4.2)).toBe(false);
    expect(isThermalExcursion('CHILLED', null)).toBe(false);
  });

  it('maps scroll progress to all 4 acts', () => {
    expect(getActForProgress(0.1).actIndex).toBe(0);
    expect(getActForProgress(0.35).actIndex).toBe(1);
    expect(getActForProgress(0.65).actIndex).toBe(2);
    expect(getActForProgress(0.9).actIndex).toBe(3);
  });

  it('discovers the BG story frames in order', () => {
    expect(BG_FRAME_COUNT).toBeGreaterThan(0);
    expect(BG_FRAME_URLS).toHaveLength(BG_FRAME_COUNT);
    expect(BG_FRAME_URLS[0]).toContain('ezgif-frame-001');
  });
});
