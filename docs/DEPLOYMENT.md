# Deployment Guide

This guide covers the production setup for:

- Backend API on Render (Docker)
- Frontend on Vercel (Vite)
- PostgreSQL, Auth, and Storage on Supabase
- Email on Brevo
- Optional Maps on Google Cloud

## 1. Supabase Setup

Create a Supabase project and collect:

- Project URL (`SUPABASE_URL`)
- Service role key (`SUPABASE_SERVICE_ROLE_KEY`) - server only
- Publishable / anon key (`VITE_SUPABASE_ANON_KEY`) - browser safe
- JWKS URL (`SUPABASE_JWT_SECRET_OR_JWKS_URL`)
- PostgreSQL connection string (`DATABASE_URL`) with `postgresql+psycopg://` prefix, URL-encoded password characters, and `?sslmode=require`

Keep the repository `.env` pointed at local Docker PostgreSQL. Run backend tests only against a local or temporary database because test fixtures reset tables. Set the remote URL only in Render or in a shell command that does not run tests.

Create two private Storage buckets:

- `ngo-verification`
- `distribution-evidence`

Apply database migrations and RLS lockdown:

```bash
cd backend
export DATABASE_URL="postgresql+psycopg://..."
alembic upgrade head
python -m app.scripts.seed_supabase_auth
python -m app.scripts.setup_supabase
```

`setup_supabase` checks the database, applies `infra/supabase_rls_lockdown.sql`, checks private buckets, and verifies Auth JWKS.

Add your Vercel production URL to Supabase Auth URL Configuration and redirect URLs. For email/password signup confirmation through Brevo, configure Authentication > SMTP Settings with the Brevo SMTP relay (`smtp-relay.brevo.com`, port 587) and a Brevo SMTP key. The custom OTP flow already sends through the Brevo API from the backend.

## 2. Brevo Setup

1. Create a Brevo account and verify the sender email under Senders & Domains.
2. Create an API key with transactional email permission.
3. Set backend environment values:
   - `EMAIL_PROVIDER=brevo`
   - `EMAIL_API_KEY=<key>`
   - `EMAIL_FROM_ADDRESS=<verified sender>`
   - `EMAIL_FROM_NAME=MealOnWheel`

The backend sends:
- OTP verification emails with the branded MealOnWheel HTML template.
- New-offer notification emails to active NGO members.

Email failures are logged and never break allocation creation. OTP requests return `503 EMAIL_DELIVERY_FAILED` if delivery fails.

## 3. Google Maps Setup

1. Create a Google Cloud API key restricted to the backend server.
2. Enable **Routes API** and **Places API (New)** for the project.
3. Set:
   - `ROUTING_PROVIDER=google_routes`
   - `PLACES_PROVIDER=google_places`
   - `GOOGLE_MAPS_API_KEY=<server key>`

If Google APIs are disabled or unavailable, matching falls back to deterministic Haversine ETA. Check the response field `eta_source` in matching candidates to confirm whether live routing is active.

## 4. Render Backend

The repository includes `render.yaml` for a Render Blueprint deployment.

Manual settings:

- Runtime: Docker
- Root directory: repository root
- Dockerfile path: `backend/Dockerfile`
- Docker context: `backend`
- Health check path: `/health`
- Port: Render supplies `PORT`; the Docker command passes it to Uvicorn

Required environment variables:

```text
APP_ENV=production
DEMO_MODE=false
API_BASE_URL=https://<render-service>.onrender.com
CORS_ALLOWED_ORIGINS=https://<your-app>.vercel.app
DATABASE_URL=postgresql+psycopg://...
SUPABASE_URL=https://<project>.supabase.co
SUPABASE_SERVICE_ROLE_KEY=...
SUPABASE_JWT_SECRET_OR_JWKS_URL=https://<project>.supabase.co/auth/v1/.well-known/jwks.json
STORAGE_PROVIDER=supabase
STORAGE_SIGNING_SECRET=<long random string>
STORAGE_BUCKET_NGO_DOCS=ngo-verification
STORAGE_BUCKET_EVIDENCE=distribution-evidence
HANDOVER_PIN_HMAC_SECRET=<long random string>
EMAIL_PROVIDER=brevo
EMAIL_API_KEY=<brevo key>
EMAIL_FROM_NAME=MealOnWheel
EMAIL_FROM_ADDRESS=<verified sender>
AUTH_OTP_REDIRECT_URL=https://<your-app>.vercel.app/auth/callback
LLM_PROVIDER=gemini
LLM_API_KEY=<gemini key or leave empty>
ROUTING_PROVIDER=google_routes
PLACES_PROVIDER=google_places
GOOGLE_MAPS_API_KEY=<google key>
```

Production guards fail startup if `DEMO_MODE=true`, wildcard CORS is used, or default development secrets remain.

## 5. Vercel Frontend

Create a Vercel project with:

- Root directory: `frontend`
- Framework preset: Vite
- Build command: `npm run build`
- Output directory: `dist`

Environment variables:

```text
VITE_API_BASE_URL=https://<render-service>.onrender.com
VITE_SUPABASE_URL=https://<project>.supabase.co
VITE_SUPABASE_ANON_KEY=<publishable key>
VITE_DEMO_MODE=false
VITE_LIVE_DEMO_AUTH=false
```

`frontend/vercel.json` adds SPA rewrites so deep links such as `/verify-otp` and `/admin/login` resolve to `index.html`.

After deploying Vercel, update Render `CORS_ALLOWED_ORIGINS` and `AUTH_OTP_REDIRECT_URL` with the final Vercel domain.

## 6. Post-Deployment Checklist

1. `GET https://<render-service>.onrender.com/health` returns `status: ok` and `demo_mode: false`.
2. Open the Vercel landing page and sign in with a seeded or real account.
3. Test password login and email OTP login.
4. Confirm a Brevo OTP email arrives with the branded HTML code template.
5. Create a donation, match candidates, and check `eta_source`.
6. Split an offer and verify the NGO notification and email.
7. Complete collector PIN, custody checkpoints, receipt, and report.
8. Review admin exception, evidence, audit log, and summary endpoints.
9. Confirm direct PostgREST table access with anon key is denied.
10. Confirm private Storage buckets reject unauthenticated object access.
