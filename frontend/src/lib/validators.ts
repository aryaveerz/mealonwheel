import { z } from 'zod';

export const donationItemSchema = z
  .object({
    food_name: z.string().min(2, 'Enter a descriptive food name.'),
    category: z.enum(['PREPARED_MEAL', 'PRE_PACKED', 'BAKERY_DRY', 'PRODUCE']),
    dietary_tags: z.array(z.string()).min(1, 'Select at least one dietary tag.'),
    allergens: z.array(z.string()),
    thermal_regime: z.enum(['HOT_HOLDING', 'CHILLED', 'FROZEN', 'AMBIENT']),
    quantity_offered: z.coerce
      .number()
      .int('Quantity must be a whole integer.')
      .positive('Quantity must be greater than zero.'),
    unit_code: z.enum(['SERVINGS', 'KG', 'TRAYS', 'PACKS']),
    estimated_servings: z.coerce.number().int().positive().nullable().optional(),
    prepared_at: z.string().min(1, 'Preparation date/time is required.'),
    last_suitable_consumption_time: z
      .string()
      .min(1, 'Last suitable consumption cutoff time is required.'),
    served_to_customers: z.boolean(),
    contamination_status: z.enum(['NO_KNOWN_CONTAMINATION', 'SUSPECTED', 'UNKNOWN']),
    storage_method: z.string().min(2, 'Describe how the food has been held.'),
    temp_at_submission_c: z.coerce.number().nullable(),
    reading_source: z.enum(['MANUAL_PROBE', 'LOGGER', 'UNAVAILABLE']),
    reheating_instructions: z.string().optional(),
    batch_number: z.string().optional(),
    fssai_license: z.string().optional(),
    mfg_date: z.string().optional(),
    expiry_or_best_before: z.string().optional(),
    packaging_intact: z.boolean().optional(),
  })
  .superRefine((val, ctx) => {
    if ((val.unit_code === 'KG' || val.unit_code === 'TRAYS') && !val.estimated_servings) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        path: ['estimated_servings'],
        message: 'Provide estimated servings when unit is KG or TRAYS so NGO capacities match safely.',
      });
    }
    if (val.category === 'PRE_PACKED') {
      if (!val.batch_number?.trim()) {
        ctx.addIssue({
          code: z.ZodIssueCode.custom,
          path: ['batch_number'],
          message: 'Batch / lot number is required for pre-packed FSSAI items.',
        });
      }
      if (!val.expiry_or_best_before?.trim()) {
        ctx.addIssue({
          code: z.ZodIssueCode.custom,
          path: ['expiry_or_best_before'],
          message: 'Expiry / best-before date is required for pre-packed food.',
        });
      }
      if (val.packaging_intact !== true) {
        ctx.addIssue({
          code: z.ZodIssueCode.custom,
          path: ['packaging_intact'],
          message: 'Original packaging must be intact for pre-packed food.',
        });
      }
    }
  });

export const createDonationFormSchema = z.object({
  pickup_location_id: z.string().min(1, 'Select a pickup location.'),
  pickup_ready_at: z.string().min(1, 'Pickup-ready time is required.'),
  pickup_deadline_at: z.string().min(1, 'Latest pickup time is required.'),
  collection_preference: z.enum(['NGO_OWN', 'DONOR_DELIVERY', 'THIRD_PARTY', 'NO_PREFERENCE']),
  containers_provided_by: z.enum(['DONOR', 'COLLECTOR_REQUIRED']),
  donor_confirmation: z.literal(true, {
    errorMap: () => ({ message: 'Confirm the food safety declaration before submitting.' }),
  }),
  items: z.array(donationItemSchema).min(1, 'Add at least one surplus food item.'),
});

export const handoverPinSchema = z.object({
  pin: z.string().regex(/^\d{6}$/, 'Enter the exact 6-digit handover PIN.'),
  temperature_c: z.coerce.number().nullable(),
  reading_source: z.enum(['MANUAL_PROBE', 'LOGGER', 'UNAVAILABLE']),
  packaging_condition: z.enum(['INTACT', 'MINOR_DAMAGE', 'BREACHED']),
  notes: z.string().optional(),
});
