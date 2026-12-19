# Deployment preparation (nothing is deployed; hosting target NOT yet confirmed)

## Pieces
- **Frontend**: static Vite build → Vercel (`frontend/vercel.json` adds security headers). Env: `VITE_API_BASE=https://<backend>` (public URL only).
- **Backend**: FastAPI container (`backend/Dockerfile`) → any container host (Render, Railway, Fly, Cloud Run). `render.yaml` is an *example* blueprint, not a decision.
- Health checks: `GET /health` (liveness, no dependencies) and `GET /health/ready` (DB check + booleans for configured integrations, never secret values).

## Production environment
Set on the backend host (see `.env.example`): `APP_ENV=production`, `CORS_ORIGINS=https://<frontend-origin>` (explicit https list; the server **refuses to start** with `*`, a path, http, or an empty list in production), `DATA_GOV_IN_API_KEY`, `DEMO_ALLOW_UNVERIFIED=false`, optional `SARVAM_API_KEY`, `ORS_API_KEY`. Vercel preview URLs: use anchored `CORS_ORIGIN_REGEX` only if needed. API docs (`/docs`) are disabled in production. No cookies are used; CORS credentials are off. Secrets live only in backend env/host secret store; `VITE_*` values are public by design.

## Database: what actually needs to persist?
Currently stored: sessions, entered crop details, price-record history, route cache, recommendations, cost assumptions. The market directory is re-seeded from `markets.json` on each start. Everything else is cache/log data; losing it breaks nothing functionally (prices are refetched, routes recomputed). So SQLite on an **ephemeral** disk is acceptable for a demo but means history is lost on every redeploy.

| Option | Verdict |
|---|---|
| SQLite on ephemeral container disk | Demo only. Data resets on redeploy/restart on free tiers. Do **not** assume it persists. |
| SQLite on a persistent volume (`/var/data`, Render paid disk / Fly volume) | OK for a single instance. Not safe with >1 instance or zero-downtime deploys. The app logs a warning if production `SQLITE_PATH` isn't under `/data/` or `/var/data/`. |
| Managed Postgres (Neon / Supabase free tiers) | Right choice once history matters or you scale to >1 instance. **Not implemented yet**: needs a DB layer change (the code uses `sqlite3` directly) - recommended Phase 4 task. |

## Rate limits / external services
In-memory per-IP limits (`RATE_LIMIT_PER_MIN`, `RATE_LIMIT_TTS_PER_MIN`) protect Nominatim/OSRM/TTS quota; they are per-process. The public Nominatim/OSRM servers forbid heavy use - for real traffic use a paid/self-hosted geocoder and router (`ORS_API_KEY` is supported for routing).

## Steps once the target is confirmed
1. Backend host: create service from `backend/Dockerfile`, set env, attach persistent disk if using SQLite, confirm `/health/ready`.
2. Vercel: root `frontend`, set `VITE_API_BASE`.
3. Add the Vercel URL to `CORS_ORIGINS`, redeploy backend.
4. Run `python -m app.tools.live_smoke` against production env, then verify markets (docs/MARKET_VERIFICATION.md).
