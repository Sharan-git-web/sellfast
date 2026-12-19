# Phase 4 report - live data validation + Render preparation (2026-12-19)

## 1. Implemented and tested (local, real code paths)
- Secure key handling: `backend/.env` loader (never overrides host env), `.gitignore`/`.dockerignore` cover `.env`, `.env.*`, `*.env`; example files hold placeholders only; frontend reads only `VITE_API_BASE`; key absent from `dist/`, Docker image, API responses and logs; log filter + httpx logger level. (tests: loader, ignore rules, placeholders, no key material in tracked files, frontend env use)
- **Bug found by the real API and fixed:** default Python User-Agent is silently dropped by data.gov.in (ReadTimeout). Descriptive UA now sent (regression test).
- **Bug found by the real API and fixed:** missing/empty key returns HTTP 400 "Authorization field missing", which was reported as a generic `official_http_400`; now `official_auth_failed`.
- `HEAD /health` and `/health/ready` return 200 (uptime monitors).
- Docker image builds, runs on `PORT=10000` in production mode, healthy, non-root, no secrets baked in.
- `render.yaml` rewritten: free plan, `autoDeploy: false`, secrets `sync: false`, disk only as a commented paid option.
- Market records updated from real-feed evidence (Vantimamidi → "Vantamamidi APMC"; notes that Gudimalkapur/Bowenpally are absent from the feed). Nothing marked verified.

## 2. Tested using mocked data
- All adapter error/validation paths (timeouts, retries, 5xx, 429, bad schema, rejected records, cache, dedup, fallback policy), recommendation gates (stale, non-equivalent, date gap, missing data, mixed sources, unverified, distance, arrivals), CORS rules, rate limits, health.
- Recorded real responses (`tests/fixtures/real_agmarknet_2026-12-19.json`): parsing of real rows, real error bodies, real equivalence behaviour. These are **recordings**, not live calls.

## 3. Tested against the real API (data.gov.in, 2026-12-19)
Authentication ✔ · real schema confirmed ✔ · 166 real tomato rows parsed, 0 rejected ✔ · invalid key (403) ✔ · missing key (400, bug fixed) ✔ · empty result ✔ · oversized limit ✔ · real connect timeout ✔ · running app end-to-end with the live key (no demo data shown, honest exclusions) ✔.
**Not possible against the real API today:** a stale record (feed is a one-day snapshot), a recommendation from our markets (none report tomato today). Details: docs/LIVE_API_VALIDATION.md.

## 4. Still requiring human verification
1. All three markets: yard gate coordinates, AGMARKNET names/codes, evidence, verifier, date (docs/MARKET_VERIFICATION.md). Gudimalkapur and Bowenpally do not appear in the feed at all.
2. The Rs/Quintal unit, against official dataset documentation (currently secondary-source + magnitude).
3. Product decision: which markets to track (the four Telangana markets that did report tomato are Khammam/Ranga Reddy ones, two are Rythu Bazars), and whether FAQ/Local/Grade-A labels may be treated as comparable (not changed).
4. Telugu speech input and voice output on a real device (unchanged since Phase 2).
5. Rotate the data.gov.in key (it was pasted into a chat).

## 5. Ready for deployment
- Backend container (profile A, demo), health checks, production CORS guard, secrets handling, Render blueprint on the free plan.
- Frontend build (0 npm vulnerabilities), `vercel.json`.

## 6. NOT ready for deployment
- **Profile B (live) is not usable yet**: no verified market and none of our markets report tomato today → every live request ends "unavailable / no suitable market".
- Not deployed anywhere; Render/Vercel steps not run (docs/RENDER_DEPLOYMENT.md).
- Durable storage: free-tier SQLite is ephemeral; PostgreSQL needed before real production.
- Telugu voice paths unproven on a real device.

## Test results (exact)
| Suite | Result |
|---|---|
| Backend (pytest) | **120 passed, 0 failed** (api 5, engine 10, safety 19, phase3 adapter 29, phase3 deploy 15, phase3 reliability 20, phase4 real-data 14, phase4 secrets/deploy 8) |
| Frontend (vitest) | **12 passed, 0 failed** |
| Production build | passed |
| `npm audit` | 0 vulnerabilities |
| Production config checks | no CORS → refuses; `*` → refuses; http origin → refuses; valid https → starts, docs disabled |
| Health | `/health` ✔ `/health/ready` ✔ (also in the container) |
| Live smoke test | **exit 1 - `official_no_matching_records`** (authenticated; real data returned; none for our markets) |
| Docker | build ✔, run-as-Render ✔ |
