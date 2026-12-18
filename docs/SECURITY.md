# Security Model

## Access Control

- FastAPI is the only application data boundary. Direct PostgREST access is revoked by `infra/supabase_rls_lockdown.sql`.
- Every protected route verifies a JWT and checks `profiles.account_status = ACTIVE`.
- NGO routes also require `ngo_memberships.membership_status = ACTIVE`, except onboarding application submission for new NGO accounts.
- Admin routes require the `ADMIN` primary role.
- Public collector routes are scoped to one collector token and expose only that group's pickup details.

## Secrets

- `SUPABASE_SERVICE_ROLE_KEY`, Brevo API key, Google Maps key, Gemini key, database URL, storage signing secret, and handover HMAC secret remain server-side.
- The browser receives only `VITE_SUPABASE_URL` and `VITE_SUPABASE_ANON_KEY`.
- `.env`, `.env.local`, and production secrets are excluded by `.gitignore`.
- `APP_ENV=production` rejects `DEMO_MODE=true`, wildcard CORS, and default dev signing/HMAC secrets at startup.

## OTP Security

- OTP codes are 6 digits generated with a cryptographically secure RNG.
- Only HMAC-SHA256 hashes are stored in `auth_otp_challenges`.
- Challenges expire after 10 minutes, are single use, enforce a 60 second resend cooldown, and allow at most 5 incorrect attempts.
- Email subjects and structured logs do not contain the OTP code.
- Verification exchanges the identity for a real Supabase Auth session through the server-side service role. Existing passwords are not changed.
- OTP request and verify routes are rate limited.

## Privacy

- Exact pickup address and donor contact details are hidden from NGO offers until acceptance with a pickup owner.
- Collector links return a minimal token-scoped payload and never return the handover PIN.
- AI runs store metadata only, without raw donor or recipient PII.
- Distribution evidence and verification documents stay in private Supabase Storage buckets and are opened through short-lived signed URLs.

## Data Integrity

- Multi-row allocation and acceptance locks follow deterministic ID ordering to prevent deadlocks and capacity oversell.
- Lazy expiry is evaluated in read and accept handlers.
- State-mutating POST routes support `Idempotency-Key`; mismatched replay returns `409`.
- Audit logs record security and safety actions with actor, role, resource, and reason code.

## Reporting

If you find a vulnerability, do not open a public issue with exploit details. Contact the repository maintainers privately with steps to reproduce and the affected endpoint or component.
