# Deploying the backend on Render (prepared, NOT deployed)

Nothing here has been run on Render. No Render account, service, disk or paid plan has been created. Every step below that changes Render is yours to do (or approve).

## What was verified locally
- `docker build` of `backend/Dockerfile` **succeeded** (Docker Desktop 29.3.0, 2026-12-19).
- The built image, run as Render runs it (`PORT=10000`, `APP_ENV=production`): `/health` 200, `/health/ready` 200, `/docs` and `/openapi.json` 404, CORS allowed only for the configured origin, container health `healthy`, runs as non-root user `app`, **no `.env` or key inside the image**, logs clean.
- Not verified: anything on Render itself (build on Render, TLS, cold starts, free-tier sleep, real Vercel origin).

## Two deployment profiles
| | A. Demo (simulated data) | B. Live |
|---|---|---|
| `DATA_GOV_IN_API_KEY` | **leave unset** | set (secret) |
| `DEMO_ALLOW_UNVERIFIED` | `true` | `false` |
| What users see | labelled DEMO prices, 2 markets (Bowenpally has no yard coordinates), "DEMO MODE" banner | real prices; **no market can currently be recommended** (unverified + not in today's feed) → honest "unavailable / no suitable market" |
| Use for | hackathon demo | only after markets are verified (docs/MARKET_VERIFICATION.md) |
Setting the key automatically switches simulated fallback off; demo prices never appear next to live data.

## Environment variables (Render dashboard → Environment; secrets are never committed)
| Variable | Value | Secret |
|---|---|---|
| `APP_ENV` | `production` (in render.yaml) | no |
| `CORS_ORIGINS` | your exact Vercel origin, e.g. `https://your-app.vercel.app` - https, no path, no `*`, no trailing slash. **The server refuses to start otherwise.** | no |
| `DATA_GOV_IN_API_KEY` | profile B only | **yes** |
| `DEMO_ALLOW_UNVERIFIED` | A: `true` / B: `false` | no |
| `MAX_TRAVEL_KM` | `100` | no |
| `SARVAM_API_KEY` | optional | **yes** |
| `PORT` | injected by Render; the container binds to it (`--port ${PORT:-8000}`) | - |
Production defaults already in code: API docs disabled, `uvicorn --no-server-header`, httpx request logging kept at WARNING plus a log filter that scrubs `api-key=` values, health endpoints return booleans only.

## Steps (manual)
1. Push the repo to GitHub (never commit `backend/.env`; `.gitignore` covers it - verify with `git status` before pushing).
2. Render → New → **Blueprint** → select the repo (uses `render.yaml`, plan `free`, `autoDeploy: false`). Review the plan screen: it must show **Free**.
3. In the service Environment tab set `CORS_ORIGINS` (use a placeholder like `https://placeholder.example.com` until Vercel gives you the real URL), and `DATA_GOV_IN_API_KEY` for profile B.
4. Deploy. Open `https://<service>.onrender.com/health` → `{"ok":true}` and `/health/ready` → `db: true`.
5. Vercel: import repo, **Root Directory `frontend`**, env `VITE_API_BASE=https://<service>.onrender.com`. Deploy.
6. Back in Render, set `CORS_ORIGINS` to the exact Vercel URL; redeploy (manual deploy). Re-test from the Vercel site.
7. Rotate the data.gov.in key if it has ever been pasted anywhere other than the Render dashboard (it was pasted into a chat session during development).

## Limitations you must know
- **Free plan = ephemeral filesystem and idle sleep.** SQLite resets on every deploy/restart; the first request after idle takes tens of seconds. Stored data is only sessions, caches and history (nothing the app needs to function), so the demo works, but nothing is durable.
- A **persistent disk requires a paid plan** (commented block in render.yaml) and still supports one instance only. SQLite is not safe with several instances or zero-downtime deploys (file locking, separate files per instance). **Use PostgreSQL before real production or any multi-instance setup** (not implemented; needs a DB-layer change).
- `--forwarded-allow-ips='*'` is acceptable on Render (all traffic arrives via its proxy); do not expose the container directly to the internet with this flag.
- In-memory rate limits are per process.
- Public Nominatim/OSRM servers are for light use; heavy traffic needs a proper provider.

> Phase 5: see `docs/DEMO_DEPLOYMENT_CHECKLIST.md` for the demo-profile checklist and `docs/PHASE5_MARKET_SELECTION.md` for pilot market findings.
