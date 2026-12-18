-- MealOnWheel Supabase PostgREST Lockdown Script
-- Purpose: Enforce FastAPI as the sole data-access boundary.
-- FastAPI connects via DATABASE_URL / service_role and performs JWT verification,
-- RBAC, active account/membership checks, and stage-gated DTO filtering.
-- Direct PostgREST table access for anon and authenticated roles is revoked.

BEGIN;

REVOKE ALL ON SCHEMA public FROM anon, authenticated;
REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM anon, authenticated;
REVOKE ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public FROM anon, authenticated;
REVOKE ALL PRIVILEGES ON ALL FUNCTIONS IN SCHEMA public FROM anon, authenticated;

ALTER DEFAULT PRIVILEGES IN SCHEMA public
  REVOKE ALL ON TABLES FROM anon, authenticated;

ALTER DEFAULT PRIVILEGES IN SCHEMA public
  REVOKE ALL ON SEQUENCES FROM anon, authenticated;

-- Enable RLS on every operational table with zero permissive policies for anon/authenticated.
-- service_role / postgres table owner continues to operate via FastAPI.
DO $$
DECLARE
  tbl text;
  tables text[] := ARRAY[
    'profiles',
    'donor_profiles',
    'locations',
    'ngos',
    'ngo_memberships',
    'ngo_documents',
    'ngo_capacity_windows',
    'donations',
    'donation_items',
    'allocations',
    'allocation_groups',
    'custody_checkpoints',
    'distribution_reports',
    'evidence_attachments',
    'notifications',
    'auth_otp_challenges',
    'audit_logs',
    'idempotency_keys',
    'operational_exceptions',
    'ai_runs'
  ];
BEGIN
  FOREACH tbl IN ARRAY tables LOOP
    IF to_regclass(format('public.%I', tbl)) IS NOT NULL THEN
      EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', tbl);
    END IF;
  END LOOP;
END $$;

COMMIT;
