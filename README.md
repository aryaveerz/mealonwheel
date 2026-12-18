# MealOnWheel

**Surplus food rescue and cold-chain coordination for NGOs, community fridges, and food donors.**

[![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=111111)](https://react.dev/)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.7-3178C6?logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-2ea44f.svg)](LICENSE)

MealOnWheel connects food donors with verified NGOs, shelters, and community fridges. It handles the full recovery workflow: donation intake, time-feasible matching, split allocation, offer acceptance, collector handover PIN, five-stage custody logging, distribution reports, and admin safety operations.

The backend is the single data-access boundary. The frontend is a separate React application deployed to Vercel. The backend runs as a container on Render and uses PostgreSQL, Supabase Auth, Supabase Storage, Brevo email, and optional Google Maps routing.

## What It Does

| Actor | Core workflows |
| --- | --- |
| **Donor** | Create donations with food-safety checks, match eligible recipients, split quantities across multiple NGOs, track offers, view handover PINs, confirm amendments, cancel donations |
| **NGO / Shelter** | Maintain live intake capacity, receive and accept or reject offers, propose quantity amendments, verify pickup, log transport and handover readings, submit distribution reports |
| **Community Fridge** | Receive chilled or ambient surplus, record fridge stock-in temperature, report stock cleared or disposed |
| **Collector** | Open a public token link without an account, view one pickup only, verify the 6-digit handover PIN |
| **Admin** | Verify NGO documents with advisory AI extraction, resolve operational exceptions, freeze recalled donations, verify disposal, review evidence, inspect audit logs |
| **Platform** | Email OTP sign-in and signup via Brevo, Supabase password auth, role-based access, private document storage, SSE notifications, idempotent state mutations |

## Architecture

```mermaid
flowchart LR
    subgraph Client["Vercel Frontend"]
        UI["React 18 + TypeScript + Vite"]
        OTP["OTP Verification Page"]
        Collector["Public Collector Page"]
    end

    subgraph API["Render Backend"]
        FastAPI["FastAPI /api/v1"]
        Auth["JWT Auth + OTP Service"]
        Matching["Deterministic Matching + T_total"]
        Custody["Custody + Distribution Rules"]
        AdminSvc["Admin Safety + Audit"]
        AI["4 Advisory AI Assistants"]
    end

    subgraph Data["Managed Services"]
        PG["PostgreSQL 16"]
        SupaAuth["Supabase Auth"]
        SupaStore["Supabase Storage (private buckets)"]
        Brevo["Brevo Transactional Email"]
    end

    subgraph External["Optional Integrations"]
        Maps["Google Routes + Places API"]
        LLM["Gemini LLM"]
    end

    UI -->|HTTPS JSON + SSE| FastAPI
    OTP -->|Request + verify code| Auth
    Collector -->|Token-scoped pickup| Custody
    FastAPI --> Auth
    FastAPI --> Matching
    FastAPI --> Custody
    FastAPI --> AdminSvc
    FastAPI --> AI
    Auth --> PG
    Auth --> SupaAuth
    Auth --> Brevo
    Matching --> PG
    Matching -.->|ETA + fallback| Maps
    Custody --> PG
    AdminSvc --> PG
    FastAPI --> SupaStore
    AI -.->|strict schema, fallback on failure| LLM
```

### Donation Lifecycle

```mermaid
sequenceDiagram
    participant D as Donor
    participant B as FastAPI Backend
    participant N as NGO / Fridge
    participant C as Collector
    participant A as Admin

    D->>B: Create donation + safety checks
    B-->>D: Eligible items + T_total matches
    D->>B: Split allocation offers
    B-->>N: Offer + in-app notification + Brevo email
    alt Reject or capacity full
        N->>B: Reject offer
        B-->>D: Quantities released for reallocation
    else Accept
        N->>B: Accept offer
        B-->>D: Exact pickup details + PIN + collector token
        D->>B: Log donor-prep checkpoint
        C->>B: Verify PIN via public token link
        B-->>N: Pickup recorded, exact address unlocked
        N->>B: Transport, receipt, distribution checkpoints
        N->>B: Submit shelter or fridge report
        A->>B: Review evidence, resolve exceptions, verify disposal
    end
```

## Repository Layout

```text
.
├── .github/workflows/ci.yml       # CI: backend checks and frontend checks
├── backend/
│   ├── app/
│   │   ├── api/v1/                # FastAPI routes (auth, donations, groups, admin, AI)
│   │   ├── core/                  # Settings, security, DB, logging, rate limits
│   │   ├── integrations/          # Email (Brevo), geo (Google/OSRM), LLM, storage
│   │   ├── models/                # SQLAlchemy models and enums
│   │   ├── schemas/               # Pydantic request/response contracts
│   │   ├── scripts/               # Seed, Supabase setup, OpenAPI export, auth seed
│   │   └── services/              # Matching, allocation, custody, OTP, verification
│   ├── migrations/                # Alembic migrations
│   ├── scripts/live_smoke_phase6.py
│   ├── tests/                     # Unit, integration, concurrency, evals, benchmarks, stress
│   ├── Dockerfile
│   ├── openapi.json               # Exported OpenAPI 3.1 contract
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── api/                   # Client, adapters, hooks, demo store
│   │   ├── components/
│   │   ├── pages/                 # Landing, auth, OTP, donor, recipient, collector, admin
│   │   ├── lib/                   # Supabase auth, session, env, formatting
│   │   ├── tests/                 # Vitest unit tests and Playwright specs
│   │   └── types/                 # Domain types and generated OpenAPI types
│   ├── .env.example
│   ├── vercel.json                # SPA rewrites for Vercel
│   └── package.json
├── docs/
│   ├── ARCHITECTURE.md
│   ├── DEPLOYMENT.md
│   └── SECURITY.md
├── infra/
│   └── supabase_rls_lockdown.sql  # Revokes PostgREST access, enables RLS
├── .env.example
├── docker-compose.yml
├── render.yaml                    # Render blueprint for the backend
├── LICENSE
└── README.md
```

## Tech Stack

| Layer | Choice |
| --- | --- |
| API | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2 async, Alembic |
| Database | PostgreSQL 16 |
| Auth | Supabase Auth JWTs + Brevo email OTP (6-digit, hashed, limited attempts) |
| Storage | Supabase Storage private buckets, local HMAC-signed adapter for offline tests |
| Email | Brevo v3 transactional API |
| Frontend | React 18, TypeScript, Vite, TanStack Query, Tailwind CSS, Recharts, Framer Motion |
| Testing | pytest, httpx, Vitest, Playwright |
| AI (advisory only) | Gemini with deterministic fallback for intake, document review, match explanations, operations digest |
| Maps (optional) | Google Routes computeRouteMatrix and Places API (New), with Haversine fallback |

## Local Development

### Prerequisites

- Docker Desktop
- Python 3.12
- Node.js 20 or newer
- A Supabase project (Auth, JWKS, and two private Storage buckets)
- A Brevo API key with a verified sender address

### 1. Start PostgreSQL and the backend

```bash
cp .env.example .env
# Fill in the values in .env. Never commit this file.

docker compose up -d --build postgres backend
```

### 2. Prepare the database and local accounts

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
source .venv/bin/activate
pip install -r requirements.txt

alembic upgrade head
python -m app.scripts.seed_synthetic --reset
python -m app.scripts.seed_supabase_auth
```

The local seed includes demo donors, verified NGOs, one community fridge, one pending NGO, one open exception, and donation `RF-DEMO-0001`. Seeded auth accounts use `SEED_AUTH_PASSWORD` (default `MealOnWheel@2026` for local development only).

Check the API:

```bash
curl http://localhost:8000/health
```

### 3. Start the frontend

```bash
cd frontend
cp .env.example .env.local
# Fill in VITE_API_BASE_URL, VITE_SUPABASE_URL, and VITE_SUPABASE_ANON_KEY.
npm install
npm run dev
```

Open `http://localhost:5173`.

### Offline demo mode

To run the frontend without the backend, set `VITE_DEMO_MODE=true` in `frontend/.env.local`. The in-browser demo store uses the same workflows and data model as the live API.

## Email OTP Authentication

The login and signup pages support two paths:

1. **Password auth** through Supabase Auth.
2. **Email code auth** through MealOnWheel + Brevo.

```mermaid
sequenceDiagram
    participant U as User
    participant F as Frontend
    participant A as Backend
    participant E as Brevo
    participant S as Supabase Auth

    U->>F: Enter email on login or signup
    F->>A: POST /api/v1/auth/otp/request
    A->>A: Hash 6-digit code, store challenge (10 min TTL)
    A->>E: Send branded MealOnWheel HTML email
    E-->>U: OTP email
    U->>F: Enter 6 digits on /verify-otp
    F->>A: POST /api/v1/auth/otp/verify
    A->>A: Check hash, expiry, attempts
    A->>S: Create or find user, generate admin link
    S-->>A: Verified session tokens
    A-->>F: Access + refresh tokens, profile_exists
    alt New account
        F->>A: POST /api/v1/auth/bootstrap
        A-->>F: New profile
    end
    F-->>U: Route to donor, recipient, or onboarding
```

OTP rules:

- 6 digits, stored only as an HMAC-SHA256 hash.
- 10 minute expiry, 60 second resend cooldown, 5 attempt limit, single use.
- Branded HTML email contains the code and expiry message.
- Existing Supabase password accounts keep working because the OTP session exchange never changes the account password.

## Matching and Safety Rules

Matching is deterministic and rule-based. AI never decides safety or eligibility.

- `T_total = t_dispatch + t_pickup + t_travel + t_handover`
- A recipient is eligible only when `now + T_total + safety_buffer <= last_suitable_consumption_time`.
- Thermal rules follow FSSAI / IFSA guidance:
  - Hot holding: `>= 65 C` in transport, `> 60 C` to serve, 4 hour window.
  - Chilled: `<= 5 C` in transport, `< 7 C` fridge storage.
  - Frozen: `<= -18 C`.
  - Ambient: dry shelf-stable items only.
- Five custody stages are supported: `DONOR_PREP`, `PICKUP`, `TRANSPORT`, `HANDOVER`, `DISTRIBUTION`.
- Multi-recipient allocations lock `donation_items` by ascending id, then `ngo_capacity_windows` by `ngo_id, id` to prevent deadlocks and oversell.
- Protected mutations accept `Idempotency-Key`; a reused key with a different payload returns `409 Conflict`.

## Environment Variables

| Variable | Scope | Purpose |
| --- | --- | --- |
| `APP_ENV` | Backend | `development`, `test`, `staging`, or `production` |
| `DEMO_MODE` | Backend | Demo headers; must be `false` in production |
| `DATABASE_URL` | Backend | PostgreSQL async URL (`postgresql+psycopg://...`) |
| `SUPABASE_URL` | Backend | Supabase project URL |
| `SUPABASE_SERVICE_ROLE_KEY` | Backend | Server-side Supabase admin key; never expose to the browser |
| `SUPABASE_JWT_SECRET_OR_JWKS_URL` | Backend | Supabase JWKS URL or HMAC secret for JWT verification |
| `STORAGE_PROVIDER` | Backend | `supabase` for live buckets, `local` for offline tests |
| `STORAGE_SIGNING_SECRET` | Backend | HMAC secret for the local signed URL adapter |
| `STORAGE_BUCKET_NGO_DOCS` | Backend | Private bucket for NGO verification documents |
| `STORAGE_BUCKET_EVIDENCE` | Backend | Private bucket for distribution evidence |
| `HANDOVER_PIN_HMAC_SECRET` | Backend | HMAC secret for handover PINs and OTP hashes |
| `EMAIL_PROVIDER` | Backend | `brevo` in production, `console` for tests |
| `EMAIL_API_KEY` | Backend | Brevo v3 API key |
| `EMAIL_FROM_ADDRESS` | Backend | Brevo-verified sender email |
| `EMAIL_FROM_NAME` | Backend | Sender display name |
| `AUTH_OTP_REDIRECT_URL` | Backend | Redirect used when Supabase issues the OTP session |
| `ROUTING_PROVIDER` | Backend | `google_routes` or `haversine` |
| `PLACES_PROVIDER` | Backend | `google_places` or `none` |
| `GOOGLE_MAPS_API_KEY` | Backend | Server key for Routes and Places API (New) |
| `LLM_PROVIDER` | Backend | `gemini` or `none` |
| `LLM_API_KEY` | Backend | Gemini API key; AI falls back cleanly when unavailable |
| `CORS_ALLOWED_ORIGINS` | Backend | Comma-separated frontend origins |
| `VITE_API_BASE_URL` | Frontend | Render backend base URL |
| `VITE_SUPABASE_URL` | Frontend | Supabase project URL |
| `VITE_SUPABASE_ANON_KEY` | Frontend | Supabase publishable key (browser-safe) |
| `VITE_DEMO_MODE` | Frontend | `false` for live API, `true` for local demo store |
| `VITE_LIVE_DEMO_AUTH` | Frontend | `false` for real auth, `true` for seeded persona demo |

Copy `.env.example` and `frontend/.env.example` for all keys. Never commit `.env`, `.env.local`, or provider keys.

## Testing

### Backend

```bash
cd backend
ruff check app tests
mypy app
pytest tests/unit tests/integration tests/concurrency tests/ai_evals tests/benchmarks tests/stress -q
python -m app.scripts.export_openapi
```

The test suite uses real PostgreSQL and the local signed URL storage adapter. `tests/conftest.py` forces `STORAGE_PROVIDER=local` and `EMAIL_PROVIDER=console` so tests stay offline and deterministic.

### Frontend

```bash
cd frontend
npm run gen:types
npm run typecheck
npm run lint
npm test -- --run
npm run build
```

### Browser tests

```bash
cd frontend
# Demo flows with local demo store:
VITE_DEMO_MODE=true VITE_LIVE_DEMO_AUTH=false npx playwright test src/tests/e2e/mealonwheel.spec.ts src/tests/e2e/demo-journey.spec.ts

# Live Supabase login flow (backend must be running):
PLAYWRIGHT_LIVE=true npx playwright test src/tests/e2e/live-auth.spec.ts
```

### Full live API smoke

```bash
cd backend
python -m app.scripts.seed_synthetic --reset
python scripts/live_smoke_phase6.py
```

The script covers donor creation, matching, split offers, reject and reallocate, collector PIN, five custody stages, shelter and fridge reports, spoilage, admin disposal, evidence review, notifications, and audit logs.

## API Contract

- Interactive docs: `http://localhost:8000/docs`
- Exported schema: `backend/openapi.json`
- Frontend type generation: `npm run gen:types`

Main route groups:

- `/api/v1/auth` - bootstrap, email OTP request and verify
- `/api/v1/me`, `/api/v1/notifications`, `/api/v1/events/stream`
- `/api/v1/donations` - create, match, allocate, cancel, audit logs
- `/api/v1/allocation-groups` - accept, reject, amend, receipt, custody, spoilage, reports
- `/api/v1/collector/{token}` - public pickup view and PIN verification
- `/api/v1/ngos` - profile, verification documents, capacity
- `/api/v1/uploads` and `/api/v1/files` - signed upload and download URLs
- `/api/v1/admin` - overview, NGO decisions, exceptions, recall, disposal, evidence review, users, audit logs
- `/api/v1/ai` - four advisory zero-tool JSON assistants

## Deployment

Production topology:

- **Frontend:** Vercel, root directory `frontend`, build `npm run build`, env `VITE_API_BASE_URL`, `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY`, `VITE_DEMO_MODE=false`, `VITE_LIVE_DEMO_AUTH=false`.
- **Backend:** Render Docker web service using `render.yaml` or manual Docker settings (`backend/Dockerfile`, health check `/health`).
- **Database:** Supabase PostgreSQL. Run `alembic upgrade head`, seed if needed, then `python -m app.scripts.setup_supabase` to apply `infra/supabase_rls_lockdown.sql`.
- **Auth:** Supabase Auth with JWKS verification. Add the Vercel URL to Supabase Auth redirect URLs.
- **Storage:** Supabase private buckets `ngo-verification` and `distribution-evidence`.
- **Email:** Brevo API key with a verified sender.
- **Maps:** Enable Routes API and Places API (New) for the server key in Google Cloud.

Step-by-step instructions are in [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## Project Status and Next Steps

Completed and verified:

- Donor, recipient, collector, and admin workflows wired to live FastAPI endpoints.
- Supabase Auth password login, profile bootstrap, role checks, and NGO onboarding.
- Brevo OTP request and verify flow with branded HTML email and Supabase session exchange.
- Supabase Storage signed upload/download for private verification and evidence buckets.
- Deterministic matching, split allocation, custody rules, reports, admin safety actions, audit logs.
- Backend test suite, frontend unit tests, Playwright demo and live login specs, full live API smoke.
- Remote Supabase PostgreSQL schema migrated to head and RLS lockdown applied. PostgREST access is denied for `anon` and `authenticated`. Local Docker PostgreSQL remains the development database.

Still required before a public production launch:

- Set `DATABASE_URL` to the remote Supabase PostgreSQL connection string in Render. Keep local `.env` pointed at Docker PostgreSQL so tests do not touch production data.
- Enable Google Routes API and Places API (New) in Google Cloud for the provided key. The backend currently falls back to Haversine ETA when these APIs return 403.
- Configure Supabase Auth SMTP with Brevo SMTP credentials if password signup confirmation emails should also send through Brevo. OTP sign-in already sends through the backend Brevo API.
- Rotate all development keys and addresses for production and set `APP_ENV=production`, `DEMO_MODE=false`, strong HMAC and signing secrets, and exact `CORS_ALLOWED_ORIGINS`.
- Add a production migration job or backup plan before storing real user and donation data.

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Deployment](docs/DEPLOYMENT.md)
- [Security](docs/SECURITY.md)

## License

[MIT](LICENSE)
