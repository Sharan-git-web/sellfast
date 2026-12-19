# Demo deployment checklist (Phase 5)

**Do not deploy until you approve. No services have been created. Free plan only; `autoDeploy: false`.**

## Safe demo configuration (Render, profile A)
| Setting | Value | Why |
|---|---|---|
| `APP_ENV` | `production` | strict CORS, docs disabled |
| `DATA_GOV_IN_API_KEY` | **leave unset** | no key in the demo → simulated data only, labelled DEMO |
| `DEMO_ALLOW_UNVERIFIED` | `true` (now set in `render.yaml`) | lets simulated demo prices show for unverified markets. Live data is *always* blocked for unverified markets regardless (tested) |
| `CORS_ORIGINS` | the exact frontend origin, e.g. `https://<your-app>.vercel.app` | server refuses to start with `*`, http, paths or empty. The real Vercel URL is not known yet — you set it in the dashboard |
| `MAX_TRAVEL_KM` | `100` | distance safety |
| `SARVAM_API_KEY` | unset unless you want server voice | dashboard-only |
| Frontend `VITE_API_BASE` | the Render backend URL | set in Vercel dashboard |

## Pre-deploy checks (all done locally 2026-12-19)
- [x] Backend tests: **123 passed**. Frontend tests: **12 passed**. Production build OK.
- [x] Docker image builds and runs as Render does (earlier, Phase 4); `/health` 200, `/health/ready` 200, `/docs` 404.
- [x] `.env` git-ignored; no key in Git history, in image, or in `frontend/dist`.
- [x] `/health/ready` now also reports `demo_allow_unverified` (boolean only).
- [ ] **Rotate the exposed data.gov.in key** (still in local `.env` and the chat transcript). Live profile only.
- [ ] Decide the final frontend origin and set `CORS_ORIGINS`.

## After deploying (human)
1. `GET <backend>/health` → 200; `/health/ready` → `official_prices_configured: false`.
2. Open the frontend: every price must be visibly **DEMO/SIMULATED**; nothing may read as live.
3. Check the browser network tab: calls go only to the backend; CORS allows only your origin.
4. Free Render instances sleep (first request slow). Warm it before a demo.

## SQLite limitation
Free Render has an **ephemeral filesystem**: the SQLite DB (price cache, sessions, route cache) is lost on restart/redeploy. Demo data is re-seeded so this is acceptable for a demo. A persistent disk is paid and limits you to a single instance; use PostgreSQL before real production or multiple instances (not implemented).

## Live profile (not ready)
Do not enable the key in a public deploy until: key rotated, ≥1 market verified with evidence, and a real comparison is possible (see `PILOT_MARKET_COMPARISON.md`). Until then live mode correctly shows "data unavailable" rather than demo prices.
