import { beforeEach, describe, expect, it } from 'vitest';
import { demoStore } from '@/api/demo-store';

describe('DemoStore end-to-end state machine & privacy gates', () => {
  beforeEach(() => {
    localStorage.clear();
    demoStore.reset();
  });

  it('blocks served food via INELIGIBLE / REJECTED_SAFETY', () => {
    const created = demoStore.createDonation({
      pickup_location_id: 'loc-convention',
      pickup_ready_at: new Date().toISOString(),
      pickup_deadline_at: new Date(Date.now() + 7200000).toISOString(),
      collection_preference: 'NGO_OWN',
      containers_provided_by: 'DONOR',
      donor_confirmation: true,
      items: [
        {
          food_name: 'Buffet leftovers',
          category: 'PREPARED_MEAL',
          dietary_tags: ['VEGETARIAN'],
          allergens: [],
          thermal_regime: 'HOT_HOLDING',
          quantity_offered: 40,
          unit_code: 'SERVINGS',
          prepared_at: new Date().toISOString(),
          last_suitable_consumption_time: new Date(Date.now() + 7200000).toISOString(),
          served_to_customers: true,
          contamination_status: 'NO_KNOWN_CONTAMINATION',
          storage_method: 'Chafing dish',
          temp_at_submission_c: 64,
          reading_source: 'MANUAL_PROBE',
        },
      ],
    });
    expect(created.status).toBe('REJECTED_SAFETY');
    expect(created.items[0].safety_status).toBe('INELIGIBLE');
  });

  it('runs RF-DEMO-0001 split, reject release, reallocation, stage-gated DTO, PIN handover, and distribution cap', () => {
    const don = demoStore.getDonation('don-demo-0001');
    demoStore.createAllocations(don.id, {
      donor_confirmed: true,
      allocations: [
        {
          ngo_id: 'ngo-sahyog',
          items: [
            { donation_item_id: 'item-veg-rice', quantity_offered: 60, unit_code: 'SERVINGS' },
            { donation_item_id: 'item-dal', quantity_offered: 40, unit_code: 'SERVINGS' },
          ],
        },
        {
          ngo_id: 'ngo-seva',
          items: [
            { donation_item_id: 'item-veg-rice', quantity_offered: 30, unit_code: 'SERVINGS' },
            { donation_item_id: 'item-dal', quantity_offered: 20, unit_code: 'SERVINGS' },
          ],
        },
      ],
    });

    // Stage-gated DTO masks address while OFFERED
    demoStore.switchPersona('user-ngo-sahyog');
    const sahyogOffers = demoStore.getMyAllocations('ngo-sahyog');
    expect(sahyogOffers[0].exact_address).toBeUndefined();
    expect(sahyogOffers[0].donor_contact_phone).toBeUndefined();

    // Seva rejects -> releases 50 servings back to pool
    demoStore.switchPersona('user-ngo-seva');
    const sevaOffers = demoStore.getMyAllocations('ngo-seva');
    demoStore.rejectAllocation(sevaOffers[0].id, 'LOGISTICS_UNAVAILABLE');
    const afterReject = demoStore.getDonation('don-demo-0001');
    expect(afterReject.items.find((i) => i.id === 'item-veg-rice')?.quantity_remaining).toBe(90);

    // Sahyog accepts -> exact address unlocked -> wrong PIN rejected -> valid PIN succeeds
    demoStore.switchPersona('user-ngo-sahyog');
    const accepted = demoStore.acceptAllocation(sahyogOffers[0].id);
    expect(accepted.exact_address).toBeTruthy();

    expect(() =>
      demoStore.verifyHandover(accepted.id, {
        pin: '000000',
        temperature_c: 67.2,
        reading_source: 'MANUAL_PROBE',
        packaging_condition: 'INTACT',
        collected_quantities: accepted.items.map((it) => ({
          allocation_item_id: it.id,
          quantity_collected: it.quantity_offered,
        })),
      })
    ).toThrow();

    const collected = demoStore.verifyHandover(accepted.id, {
      pin: accepted.handover_pin,
      temperature_c: 67.2,
      reading_source: 'MANUAL_PROBE',
      packaging_condition: 'INTACT',
      collected_quantities: accepted.items.map((it) => ({
        allocation_item_id: it.id,
        quantity_collected: it.quantity_offered,
      })),
    });
    expect(collected.status).toBe('IN_TRANSIT');

    const received = demoStore.recordReceipt(accepted.id, {
      received_quantities: accepted.items.map((it) => ({
        allocation_item_id: it.id,
        quantity_received: it.quantity_offered,
      })),
      temperature_c: 65.5,
      reading_source: 'MANUAL_PROBE',
      condition_ok: true,
    });
    expect(received.status).toBe('RECEIVED');

    // Cannot report distributed > received
    expect(() =>
      demoStore.submitDistributionReport(accepted.id, {
        distributed_at: new Date().toISOString(),
        distribution_area: 'Pratap Nagar',
        description: 'Over-report test',
        items: [{ allocation_item_id: accepted.items[0].id, quantity_distributed: 999 }],
      })
    ).toThrow();

    const reported = demoStore.submitDistributionReport(accepted.id, {
      distributed_at: new Date().toISOString(),
      distribution_area: 'Pratap Nagar',
      description: 'Distributed cleanly',
      items: accepted.items.map((it) => ({
        allocation_item_id: it.id,
        quantity_distributed: it.quantity_offered,
      })),
    });
    expect(reported.status).toBe('DISTRIBUTION_REPORTED');
  });

  it('flags stale capacity and T_total-excluded candidates and blocks offers to them', () => {
    const candidates = demoStore.getMatchingCandidates('don-demo-0001');
    const udaan = candidates.find((c) => c.id === 'ngo-udaan');
    expect(udaan?.is_availability_stale).toBe(true);
    expect(udaan?.eligible).toBe(false);
    expect(() =>
      demoStore.createAllocations('don-demo-0001', {
        donor_confirmed: true,
        allocations: [
          {
            ngo_id: 'ngo-udaan',
            items: [
              { donation_item_id: 'item-veg-rice', quantity_offered: 100, unit_code: 'SERVINGS' },
            ],
          },
        ],
      })
    ).toThrow(/needs confirmation/i);

    const outer = candidates.find((c) => c.id === 'ngo-jaipur-outer');
    expect(outer?.eligible).toBe(false);
    expect(outer?.exclusion_reasons.join(' ')).toContain(
      'Filtered: estimated 240 min exceeds 180 min remaining safe window.'
    );
    expect(() =>
      demoStore.createAllocations('don-demo-0001', {
        donor_confirmed: true,
        allocations: [
          {
            ngo_id: 'ngo-jaipur-outer',
            items: [
              { donation_item_id: 'item-veg-rice', quantity_offered: 100, unit_code: 'SERVINGS' },
            ],
          },
        ],
      })
    ).toThrow(/exceeds the remaining safe window/i);

    const fridge = candidates.find((c) => c.id === 'ngo-fridge-central');
    expect(fridge?.eligible).toBe(true);
    expect(fridge?.exclusion_reasons.join(' ')).toContain('HOT_HOLDING');
    expect(() =>
      demoStore.createAllocations('don-demo-0001', {
        donor_confirmed: true,
        allocations: [
          {
            ngo_id: 'ngo-fridge-central',
            items: [
              { donation_item_id: 'item-veg-rice', quantity_offered: 50, unit_code: 'SERVINGS' },
            ],
          },
        ],
      })
    ).toThrow(/Community fridges cannot accept HOT_HOLDING/i);
  });

  it('handles amendment approve/decline and stores UNAVAILABLE custody readings with notes', () => {
    demoStore.createAllocations('don-demo-0001', {
      donor_confirmed: true,
      allocations: [
        {
          ngo_id: 'ngo-sahyog',
          items: [
            { donation_item_id: 'item-veg-rice', quantity_offered: 60, unit_code: 'SERVINGS' },
            { donation_item_id: 'item-dal', quantity_offered: 40, unit_code: 'SERVINGS' },
          ],
        },
        {
          ngo_id: 'ngo-seva',
          items: [
            { donation_item_id: 'item-veg-rice', quantity_offered: 30, unit_code: 'SERVINGS' },
            { donation_item_id: 'item-dal', quantity_offered: 20, unit_code: 'SERVINGS' },
          ],
        },
      ],
    });

    // Seva proposes a partial amendment, donor declines -> offer cancelled
    demoStore.switchPersona('user-ngo-seva');
    const sevaAlloc = demoStore.getMyAllocations('ngo-seva')[0];
    demoStore.proposeAmendment(sevaAlloc.id, [
      { allocation_item_id: sevaAlloc.items[0].id, quantity: 30 },
      { allocation_item_id: sevaAlloc.items[1].id, quantity: 20 },
    ]);
    expect(demoStore.getMyAllocations('ngo-seva')[0].status).toBe('AMENDMENT_REQUESTED');
    expect(demoStore.confirmAmendment(sevaAlloc.id, false).status).toBe('CANCELLED');

    // Sahyog proposes a partial amendment, donor approves -> quantities reduced
    demoStore.switchPersona('user-ngo-sahyog');
    const sahyogAlloc = demoStore.getMyAllocations('ngo-sahyog')[0];
    demoStore.proposeAmendment(sahyogAlloc.id, [
      { allocation_item_id: sahyogAlloc.items[0].id, quantity: 50 },
      { allocation_item_id: sahyogAlloc.items[1].id, quantity: 30 },
    ]);
    const approved = demoStore.confirmAmendment(sahyogAlloc.id, true);
    expect(approved.status).toBe('ACCEPTED');
    expect(approved.items.map((i) => i.quantity_accepted)).toEqual([50, 30]);

    const accepted = demoStore.getMyAllocations('ngo-sahyog')[0];
    const inTransit = demoStore.verifyHandover(accepted.id, {
      pin: accepted.handover_pin,
      temperature_c: null,
      reading_source: 'UNAVAILABLE',
      packaging_condition: 'INTACT',
      collected_quantities: accepted.items.map((it) => ({
        allocation_item_id: it.id,
        quantity_collected: it.quantity_offered,
      })),
      notes: 'Probe not available at donor bay',
    });
    const pickupLog = inTransit.custody_checkpoints.find((c) => c.stage === 'PICKUP');
    expect(pickupLog?.reading_source).toBe('UNAVAILABLE');
    expect(pickupLog?.temperature_c).toBeNull();
    expect(pickupLog?.notes).toBe('Probe not available at donor bay');

    const transit = demoStore.addCustodyCheckpoint(inTransit.id, {
      stage: 'TRANSPORT',
      temperature_c: null,
      reading_source: 'UNAVAILABLE',
      packaging_condition: 'INTACT',
      transport_mode: 'NGO_OWN',
      notes: 'No logger on carrier',
    });
    const transitLog = transit.custody_checkpoints.find((c) => c.stage === 'TRANSPORT');
    expect(transitLog?.reading_source).toBe('UNAVAILABLE');
    expect(transitLog?.notes).toBe('No logger on carrier');

    const received = demoStore.recordReceipt(inTransit.id, {
      received_quantities: accepted.items.map((it) => ({
        allocation_item_id: it.id,
        quantity_received: it.quantity_offered,
      })),
      temperature_c: null,
      reading_source: 'UNAVAILABLE',
      condition_ok: true,
      discrepancy_note: 'Receipt probe unavailable; sealed packaging verified',
    });
    expect(received.status).toBe('RECEIVED');
    const handoverLog = received.custody_checkpoints.find((c) => c.stage === 'HANDOVER');
    expect(handoverLog?.reading_source).toBe('UNAVAILABLE');
    expect(handoverLog?.notes).toBe('Receipt probe unavailable; sealed packaging verified');
  });

  it('uses fallback flags across AI features only when AI is simulated unavailable', () => {
    expect(demoStore.explainMatches('don-demo-0001').is_fallback).toBe(false);
    expect(demoStore.getOpsSummary().is_fallback).toBe(false);

    localStorage.setItem('rf-demo-ai-unavailable', 'true');
    expect(() => demoStore.extractAiIntake('150 rice at 68C, 50 dessert at 5C')).toThrow(
      /unavailable/i
    );
    expect(demoStore.explainMatches('don-demo-0001').is_fallback).toBe(true);
    expect(demoStore.getOpsSummary().is_fallback).toBe(true);
    expect(demoStore.runNgoDocReview('ngo-navjeevan').extraction_status).toBe('FAILED');

    localStorage.removeItem('rf-demo-ai-unavailable');
    expect(demoStore.explainMatches('don-demo-0001').is_fallback).toBe(false);
    expect(demoStore.getOpsSummary().is_fallback).toBe(false);
  });

  it('runs asynchronous AI document review extraction states', () => {
    expect(demoStore.getAdminNgo('ngo-navjeevan').extraction_status).toBe('COMPLETED');
    expect(demoStore.runNgoDocReview('ngo-navjeevan').extraction_status).toBe('PROCESSING');
    expect(demoStore.getAdminNgo('ngo-navjeevan').extraction_status).toBe('PROCESSING');
    // Simulate the background job completing after the polling window.
    const snap = JSON.parse(localStorage.getItem('mealonwheel_demo_state_v1') || '{}') as {
      recipients: Array<{ id: string; extraction_started_at?: string }>;
    };
    const rec = snap.recipients?.find((r) => r.id === 'ngo-navjeevan');
    if (rec) {
      rec.extraction_started_at = new Date(Date.now() - 3000).toISOString();
      localStorage.setItem('mealonwheel_demo_state_v1', JSON.stringify(snap));
    }
    expect(demoStore.getAdminNgo('ngo-navjeevan').extraction_status).toBe('COMPLETED');
  });
});
