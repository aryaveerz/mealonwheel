# Architecture

MealOnWheel is a monorepo with a FastAPI backend, a React frontend, and a thin infrastructure folder.

```mermaid
flowchart TB
    Browser["Browser UI (React + Vite)"]
    API["FastAPI Application"]
    DB[("PostgreSQL 16")]
    SupaAuth["Supabase Auth"]
    SupaStorage["Supabase Storage"]
    Brevo["Brevo Email API"]
    Maps["Google Routes + Places"]
    LLM["Gemini (optional)"]

    Browser -->|Bearer JWT / public collector token| API
    API --> DB
    API --> SupaAuth
    API --> SupaStorage
    API --> Brevo
    API --> Maps
    API --> LLM
```

## Backend Modules

| Module | Responsibility |
| --- | --- |
| `app/main.py` | App factory, CORS, request context, routers, exception handlers |
| `app/core` | Settings, DB session, JWT auth, rate limiting, idempotency, logging, errors |
| `app/models` | SQLAlchemy tables and enums |
| `app/schemas` | Pydantic contracts for HTTP requests and responses |
| `app/api/v1` | Route handlers grouped by domain |
| `app/services/eligibility.py` | Food-safety and time-feasibility rules |
| `app/services/matching.py` | Candidate scoring, exclusions, deterministic split suggestions |
| `app/services/allocation.py` | Offer creation, acceptance, rejection, amendments, recall helpers |
| `app/services/custody.py` | Five-stage custody checkpoints and distribution reports |
| `app/services/groups.py` | Grouped offer DTOs, stage-gated privacy, public collector view |
| `app/services/otp_auth.py` | Brevo OTP issue and verify, Supabase session exchange |
| `app/services/ngo_verification.py` | Verification scorecard, documents, advisory AI extraction |
| `app/integrations` | Brevo/console email, Google/OSRM/Haversine routing, LLM, storage providers |
| `app/scripts` | Database seed, Supabase setup, auth seeding, OpenAPI export |

## Data Model Highlights

- **Profile**: one row per authenticated user, with role `DONOR`, `NGO_MEMBER`, or `ADMIN`, and `account_status`.
- **DonorProfile**: donor subtype and business details.
- **Ngo**: shelter or community fridge, verification status, capabilities, and accepted food categories.
- **NgoMembership**: links an NGO member profile to an NGO and controls active membership.
- **NgoCapacityWindow**: unit-specific intake capacity and availability window.
- **Donation / DonationItem**: donation header and food items with thermal regime, quantity, eligibility, and safe consumption deadline.
- **AllocationGroup / Allocation**: one group per donor-to-NGO offer, containing one or more item allocations with shared PIN and collector token.
- **CustodyCheckpoint**: five stages per allocation with temperature, reading source, and recorder.
- **DistributionReport**: final per-item distribution, fridge stock-in, or disposal report.
- **OperationalException**: triaged operational events with severity and resolution notes.
- **AuditLog**: append-only action history for operational and security events.
- **Notification**: user-scoped in-app notification records.
- **AuthOtpChallenge**: hashed, expiring, single-use email OTP challenges.
- **AiRun**: metadata record for each advisory AI invocation, without raw PII payloads.

## Deterministic Concurrency

Split allocation and offer acceptance lock rows in a fixed order:

1. `donation_items` sorted by `id` ascending.
2. `ngo_capacity_windows` sorted by `ngo_id` ascending, then `id` ascending.

This prevents PostgreSQL deadlocks (`40P01`) and cross-donation capacity oversell. Idempotency keys are stored per actor and route; a reused key with a different body returns `409 Conflict`.

## Food Safety and Time Feasibility

`T_total` is computed before scoring:

```text
T_total = t_dispatch_min + t_pickup_min + t_travel_min + t_handover_min
```

A candidate is eligible only when:

```text
now + T_total + safety_buffer_min <= last_suitable_consumption_time
```

Temperature thresholds:

| Regime | Transport | Serve / storage |
| --- | --- | --- |
| Hot holding | `>= 65 C` | `> 60 C`, 4 hour window |
| Chilled | `<= 5 C` | `< 7 C` fridge storage |
| Frozen | `<= -18 C` | Frozen storage flag required |
| Ambient | Dry shelf-stable only | No temperature control required |

Custody stages are `DONOR_PREP`, `PICKUP`, `TRANSPORT`, `HANDOVER`, and `DISTRIBUTION`. Each reading has a source of `MANUAL_PROBE`, `LOGGER`, or `UNAVAILABLE`.

## Authentication and Authorization

- Protected endpoints require `Authorization: Bearer <supabase_access_token>`.
- JWTs are verified through Supabase JWKS (or HMAC secret for local tests).
- Active account and active NGO membership are checked on every protected request.
- Fresh NGO accounts may submit an application before membership becomes active.
- Admin routes require `ADMIN` role.
- Demo headers work only when `DEMO_MODE=true` and `APP_ENV` is not `production`.
- `APP_ENV=production` fails fast when `DEMO_MODE=true` or dev default secrets are used.

## Passwordless OTP Flow

1. Client calls `POST /api/v1/auth/otp/request`.
2. Backend validates email, enforces resend cooldown, creates a hashed 6-digit challenge, and sends a branded HTML email through Brevo.
3. Client shows the six-digit input page at `/verify-otp`.
4. Client calls `POST /api/v1/auth/otp/verify`.
5. Backend verifies hash, expiry, attempts, and single use, then creates or finds the Supabase Auth user and exchanges an admin magic link for a real session.
6. Client stores the access token. New users call `POST /api/v1/auth/bootstrap` to create a profile.

## AI Boundary

Four advisory assistants are allowed:

1. Donor intake extraction.
2. NGO document review.
3. Matching explanation.
4. Operations summary.

Each assistant is single-turn, zero-tool, temperature `0`, timeout 8 seconds, one retry. Output is validated against strict Pydantic schemas. Failures fall back to deterministic output. AI never certifies food safety, verifies documents, or invents availability.
