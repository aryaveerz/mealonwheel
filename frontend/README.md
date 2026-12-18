# MealOnWheel Frontend

React 18 + TypeScript + Vite client for MealOnWheel.

## Run Locally

```bash
cp .env.example .env.local
npm install
npm run dev
```

Set `VITE_API_BASE_URL` to the FastAPI backend. Keep `VITE_DEMO_MODE=false` for live API mode. For an offline UI demo, set `VITE_DEMO_MODE=true`.

## Scripts

| Command | Purpose |
| --- | --- |
| `npm run dev` | Start Vite dev server |
| `npm run build` | Type-check and build production bundle |
| `npm run preview` | Preview production build |
| `npm run typecheck` | Run `tsc --noEmit` |
| `npm run lint` | Run ESLint |
| `npm test -- --run` | Run Vitest unit tests |
| `npm run gen:types` | Generate TypeScript types from `../backend/openapi.json` |

## Auth

The client supports Supabase email/password auth and MealOnWheel email OTP auth through `/api/v1/auth/otp/request` and `/api/v1/auth/otp/verify`. The verification page lives at `/verify-otp`.

## Deployment

Deploy to Vercel with root directory `frontend`. `vercel.json` includes the SPA rewrite for client-side routes. See the root [README](../README.md) and [deployment guide](../docs/DEPLOYMENT.md) for the full environment variable list.
