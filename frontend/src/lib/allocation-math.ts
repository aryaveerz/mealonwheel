import type { DonationItem, RecipientCandidate, ThermalRegime, UnitCode } from '@/types/domain';

export interface SplitAllocationEntry {
  ngoId: string;
  items: Record<string, number>; // donationItemId -> quantity
}

export interface SplitValidationResult {
  valid: boolean;
  errors: string[];
  perItemAllocated: Record<string, number>;
  perItemRemaining: Record<string, number>;
  perNgoTotals: Record<string, number>;
}

export function isThermalCompatible(
  regime: ThermalRegime,
  recipient: Pick<RecipientCandidate, 'storage_capability'>
): boolean {
  switch (regime) {
    case 'HOT_HOLDING':
      return recipient.storage_capability.hot_holding;
    case 'CHILLED':
      return recipient.storage_capability.cold_storage;
    case 'FROZEN':
      return recipient.storage_capability.frozen_storage;
    case 'AMBIENT':
      return true;
  }
}

export function isUnitCompatible(
  item: Pick<DonationItem, 'unit_code' | 'estimated_servings'>,
  recipientUnit: UnitCode
): boolean {
  if (item.unit_code === recipientUnit) return true;
  if (
    recipientUnit === 'SERVINGS' &&
    (item.unit_code === 'KG' || item.unit_code === 'TRAYS') &&
    typeof item.estimated_servings === 'number' &&
    item.estimated_servings > 0
  ) {
    return true;
  }
  return false;
}

export function getEffectiveServings(item: Pick<DonationItem, 'quantity_remaining' | 'unit_code' | 'estimated_servings'>): number {
  if (item.unit_code === 'SERVINGS') return item.quantity_remaining;
  if ((item.unit_code === 'KG' || item.unit_code === 'TRAYS') && item.estimated_servings) {
    return item.estimated_servings;
  }
  return item.quantity_remaining;
}

export function validateSplitAllocation(
  items: DonationItem[],
  recipients: RecipientCandidate[],
  entries: SplitAllocationEntry[]
): SplitValidationResult {
  const errors: string[] = [];
  const perItemAllocated: Record<string, number> = {};
  const perItemRemaining: Record<string, number> = {};
  const perNgoTotals: Record<string, number> = {};

  for (const item of items) {
    perItemAllocated[item.id] = 0;
  }

  for (const entry of entries) {
    const recipient = recipients.find((r) => r.id === entry.ngoId);
    if (!recipient) continue;

    let ngoTotal = 0;

    for (const item of items) {
      const qty = entry.items[item.id] ?? 0;
      if (qty === 0) continue;

      if (!Number.isInteger(qty) || qty < 0) {
        errors.push(`Quantity for ${item.food_name} (${recipient.display_name}) must be a positive whole integer.`);
        continue;
      }

      if (!isUnitCompatible(item, recipient.unit_code)) {
        errors.push(
          `Unit mismatch: ${item.food_name} (${item.unit_code}) cannot allocate to ${recipient.display_name} (${recipient.unit_code}) without estimated servings.`
        );
      }

      if (!isThermalCompatible(item.thermal_regime, recipient)) {
        errors.push(
          `Thermal mismatch: ${recipient.display_name} lacks ${item.thermal_regime} storage capability for ${item.food_name}.`
        );
      }

      if (recipient.verification_status !== 'VERIFIED') {
        errors.push(`${recipient.display_name} is ${recipient.verification_status} and cannot receive offers.`);
      }

      if (!recipient.time_feasibility.time_feasible) {
        errors.push(
          `${recipient.display_name} exceeds the remaining safe consumption window (T_total ${recipient.time_feasibility.t_total_min} min > ${recipient.time_feasibility.remaining_safe_window_min} min).`
        );
      }

      if (recipient.is_availability_stale) {
        errors.push(
          `${recipient.display_name} capacity needs confirmation before receiving offers.`
        );
      }

      perItemAllocated[item.id] = (perItemAllocated[item.id] ?? 0) + qty;
      ngoTotal += qty;
    }

    perNgoTotals[entry.ngoId] = ngoTotal;

    if (ngoTotal > 0) {
      if (ngoTotal < recipient.minimum_quantity) {
        errors.push(
          `${recipient.display_name} requires at least ${recipient.minimum_quantity} ${recipient.unit_code.toLowerCase()} per offer (proposed ${ngoTotal}).`
        );
      }
      if (ngoTotal > recipient.available_intake_capacity) {
        errors.push(
          `${recipient.display_name} has ${recipient.available_intake_capacity} available intake capacity (proposed ${ngoTotal}).`
        );
      }
    }
  }

  for (const item of items) {
    const allocated = perItemAllocated[item.id] ?? 0;
    const remaining = item.quantity_remaining - allocated;
    perItemRemaining[item.id] = remaining;
    if (allocated > item.quantity_remaining) {
      errors.push(
        `Over-allocation on ${item.food_name}: proposed ${allocated} ${item.unit_code}, only ${item.quantity_remaining} available.`
      );
    }
  }

  const totalProposed = Object.values(perNgoTotals).reduce((acc, v) => acc + v, 0);
  if (totalProposed <= 0) {
    errors.push('Assign at least one recipient quantity before sending offers.');
  }

  return {
    valid: errors.length === 0,
    errors,
    perItemAllocated,
    perItemRemaining,
    perNgoTotals,
  };
}

export function suggestDeterministicSplit(
  items: DonationItem[],
  recipients: RecipientCandidate[]
): SplitAllocationEntry[] {
  const eligibleRecipients = recipients.filter(
    (r) => r.verification_status === 'VERIFIED' && r.time_feasibility.time_feasible && !r.is_availability_stale
  );

  const remainingByItem: Record<string, number> = {};
  for (const item of items) {
    remainingByItem[item.id] = item.quantity_remaining;
  }

  const plan: SplitAllocationEntry[] = [];

  for (const recipient of eligibleRecipients) {
    const capLeft = recipient.available_intake_capacity;
    if (capLeft < recipient.minimum_quantity) continue;

    const itemAllocation: Record<string, number> = {};
    let ngoAssigned = 0;

    // Prioritize items matching this recipient's thermal regime cleanly
    const compatibleItems = items.filter(
      (item) =>
        remainingByItem[item.id] > 0 &&
        isThermalCompatible(item.thermal_regime, recipient) &&
        isUnitCompatible(item, recipient.unit_code)
    );

    if (compatibleItems.length === 0) continue;

    // Target up to recipient's demand or capacity
    const targetForNgo = Math.min(capLeft, Math.max(recipient.current_demand, recipient.minimum_quantity));
    const totalCompatibleRemaining = compatibleItems.reduce((s, it) => s + remainingByItem[it.id], 0);
    const desiredNgoTotal = Math.min(targetForNgo, totalCompatibleRemaining);

    if (desiredNgoTotal < recipient.minimum_quantity) continue;

    let remainingTarget = desiredNgoTotal;
    for (let i = 0; i < compatibleItems.length; i++) {
      const item = compatibleItems[i];
      const avail = remainingByItem[item.id];
      if (avail <= 0 || remainingTarget <= 0) continue;

      const share =
        i === compatibleItems.length - 1
          ? Math.min(avail, remainingTarget)
          : Math.min(avail, Math.round((avail / totalCompatibleRemaining) * desiredNgoTotal));

      if (share > 0) {
        itemAllocation[item.id] = share;
        remainingByItem[item.id] -= share;
        ngoAssigned += share;
        remainingTarget -= share;
      }
    }

    if (ngoAssigned >= recipient.minimum_quantity) {
      plan.push({ ngoId: recipient.id, items: itemAllocation });
    } else {
      // Roll back partial assignment if below minimum
      for (const [itemId, qty] of Object.entries(itemAllocation)) {
        remainingByItem[itemId] += qty;
      }
    }
  }

  return plan;
}
