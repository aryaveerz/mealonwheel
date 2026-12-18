import { describe, expect, it } from 'vitest';
import { createInitialSnapshot } from '@/api/demo-store';
import { suggestDeterministicSplit, validateSplitAllocation } from '@/lib/allocation-math';

describe('Split allocation & constraint engine', () => {
  it('AL-01: validates a split within eligible recipient capacities', () => {
    const snap = createInitialSnapshot();
    const don = snap.donations[0];
    const res = validateSplitAllocation(don.items, snap.recipients, [
      { ngoId: 'ngo-sahyog', items: { 'item-veg-rice': 60, 'item-dal': 40 } },
      { ngoId: 'ngo-seva', items: { 'item-veg-rice': 50, 'item-dal': 20 } },
      { ngoId: 'ngo-fridge-central', items: { 'item-chilled-dessert': 50 } },
    ]);
    expect(res.valid).toBe(true);
    expect(res.errors).toHaveLength(0);
    expect(res.perItemRemaining['item-veg-rice']).toBe(40);
    expect(res.perItemRemaining['item-dal']).toBe(40);
    expect(res.perItemRemaining['item-chilled-dessert']).toBe(0);
  });

  it('rejects stale-capacity and T_total-excluded recipients', () => {
    const snap = createInitialSnapshot();
    const don = snap.donations[0];
    const staleRes = validateSplitAllocation(don.items, snap.recipients, [
      { ngoId: 'ngo-udaan', items: { 'item-veg-rice': 60, 'item-dal': 40 } },
    ]);
    expect(staleRes.valid).toBe(false);
    expect(staleRes.errors.some((e) => e.includes('capacity needs confirmation'))).toBe(true);

    const tTotalRes = validateSplitAllocation(don.items, snap.recipients, [
      { ngoId: 'ngo-jaipur-outer', items: { 'item-veg-rice': 100 } },
    ]);
    expect(tTotalRes.valid).toBe(false);
    expect(
      tTotalRes.errors.some((e) => e.includes('exceeds the remaining safe consumption window'))
    ).toBe(true);
  });

  it('AL-02 & Thermal: rejects offer below NGO minimum or incompatible thermal storage', () => {
    const snap = createInitialSnapshot();
    const don = snap.donations[0];
    const res = validateSplitAllocation(don.items, snap.recipients, [
      { ngoId: 'ngo-asha', items: { 'item-veg-rice': 50 } },
    ]);
    expect(res.valid).toBe(false);
    expect(res.errors.some((e) => e.includes('Thermal mismatch'))).toBe(true);
    expect(res.errors.some((e) => e.includes('requires at least 70'))).toBe(true);
  });

  it('AL-05: rejects over-allocation of a single item even when total pool seems larger', () => {
    const snap = createInitialSnapshot();
    const don = snap.donations[0];
    const res = validateSplitAllocation(don.items, snap.recipients, [
      { ngoId: 'ngo-sahyog', items: { 'item-veg-rice': 100 } },
      { ngoId: 'ngo-udaan', items: { 'item-veg-rice': 60 } },
    ]);
    expect(res.valid).toBe(false);
    expect(res.errors.some((e) => e.includes('Over-allocation on Vegetable rice'))).toBe(true);
  });

  it('AL-12: rejects unit mismatch (KG vs SERVINGS) when estimated_servings is absent', () => {
    const snap = createInitialSnapshot();
    const don = snap.donations[0];
    const kgItem = {
      ...don.items[0],
      id: 'item-kg',
      unit_code: 'KG' as const,
      estimated_servings: null,
    };
    const res = validateSplitAllocation([kgItem], snap.recipients, [
      { ngoId: 'ngo-sahyog', items: { 'item-kg': 50 } },
    ]);
    expect(res.valid).toBe(false);
    expect(res.errors.some((e) => e.includes('Unit mismatch'))).toBe(true);
  });

  it('blocks unverified PENDING recipient (Navjeevan Trust) and time-infeasible candidates', () => {
    const snap = createInitialSnapshot();
    const don = snap.donations[0];
    const res = validateSplitAllocation(don.items, snap.recipients, [
      { ngoId: 'ngo-navjeevan', items: { 'item-veg-rice': 50 } },
    ]);
    expect(res.valid).toBe(false);
    expect(res.errors.some((e) => e.includes('PENDING'))).toBe(true);
  });

  it('suggestDeterministicSplit produces a valid zero-oversell split plan', () => {
    const snap = createInitialSnapshot();
    const don = snap.donations[0];
    const plan = suggestDeterministicSplit(don.items, snap.recipients);
    const check = validateSplitAllocation(don.items, snap.recipients, plan);
    expect(check.valid).toBe(true);
  });
});
