# Sell Smart AI

Telugu-first, voice-enabled assistant that compares nearby mandis by **estimated net proceeds** (price − transport − other known costs). Hackathon MVP: tomatoes, Ghatkesar (Telangana) pilot.

> **Honest status:** prices run on clearly-labelled **simulated demo data** unless you add a data.gov.in API key. Market coordinates are **unverified** (see [docs/DATA_SOURCES.md](docs/DATA_SOURCES.md)). Prices are indicative, never guaranteed.

## Run
```bash
# backend (Python 3.11+)
cd backend && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
CORS_ORIGINS=http://localhost:5173 .venv/bin/uvicorn app.main:app --port 8000
# frontend
cd frontend && npm install && npm run dev     # http://localhost:5173
```
Copy `.env.example` (backend env vars; `VITE_API_BASE` in `frontend/.env`). If Vite picks another port, add it to `CORS_ORIGINS`.

## Test
`cd backend && .venv/bin/python -m pytest -q` (120 tests: engine, adapter (mocked HTTP + recorded real responses), reliability/verification gates, safety, TTS, CORS/rate-limit/health, secrets hygiene) · `cd frontend && npm test` (state machine + parsers).

## Layout
- `frontend/` React+Vite. `src/lib/conversation.js` = state machine (GREETING…FOLLOW_UP), `parse.js` = Telugu/English parsers, `hooks/useSpeech.js` = te-IN recognition/synthesis (never speaks with a non-Telugu voice).
- `backend/` FastAPI + SQLite. `services/profit/engine.py` is the deterministic calculation (source of truth); `market_data/`, `geocoding/`, `routing/` are separate adapters.
- Telugu explanation is template-based from engine numbers (no LLM; optional later).

## API
`GET /health`, `POST /api/session/start`, `PUT /api/session/{id}/details`, `GET /api/session/{id}`, `GET /api/markets`, `GET /api/prices`, `POST /api/location/resolve`, `POST /api/recommendations`.
(`/api/routes/compare` is folded into `/api/recommendations`.)

## Deploy
Frontend → Vercel (root `frontend`, env `VITE_API_BASE=<backend url>`). Backend → any Python host (Render/Railway/Fly): `uvicorn app.main:app --host 0.0.0.0 --port $PORT`, set `CORS_ORIGINS` to the Vercel URL, `DATA_GOV_IN_API_KEY` optional. SQLite is ephemeral on free hosts. Web Speech needs HTTPS.

## Voice, safety, trust (Phase 2)
- Voice output: `frontend/src/lib/voice.js` providers (browser Telugu voice first, then optional backend `/api/tts` → Sarvam). Falls back to text and says so. See [docs/VOICE_TEST.md](docs/VOICE_TEST.md); speech input is **not yet verified** with a real Telugu utterance.
- Markets farther than `MAX_TRAVEL_KM`, without a route, or with no positive proceeds are never recommended; otherwise the app says "No suitable nearby market found."
- Markets stay "Unverified" until evidence is recorded (see docs/DATA_SOURCES.md).

## Phase 3: real data, verification, deployment prep
- Live prices: set `DATA_GOV_IN_API_KEY`, then `python -m app.tools.live_smoke` (see [docs/DATA_SOURCES.md](docs/DATA_SOURCES.md)). **Run against the real API on 2026-12-19: authentication works; none of our 3 markets had a tomato price that day** (docs/LIVE_API_VALIDATION.md).
- Market verification is human work: [docs/MARKET_VERIFICATION.md](docs/MARKET_VERIFICATION.md), `python -m app.tools.market_status`. No market is verified; live data never recommends unverified markets.
- Deployment prep (nothing deployed): [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md), `backend/Dockerfile` (not build-tested), `render.yaml` (example), `frontend/vercel.json`. Health: `/health`, `/health/ready`.

## Phase 4
- Put your key in `backend/.env` (`DATA_GOV_IN_API_KEY=...`; git-ignored). Never in the frontend. Render: dashboard env var.
- Render deployment: [docs/RENDER_DEPLOYMENT.md](docs/RENDER_DEPLOYMENT.md). Report: [docs/PHASE4_REPORT.md](docs/PHASE4_REPORT.md).
- If port 8000 is taken by another container, run the API with `--host 127.0.0.1 --port 8000` and use `VITE_API_BASE=http://127.0.0.1:8000` in `frontend/.env.local`.

## Known limitations
No live-API verification of AGMARKNET; unverified market coordinates (Bowenpally is a locality proxy); OSRM/Nominatim public servers are for light use; Telugu recognition/voice depend on browser/device (Chrome; TTS voice often missing); transport is a per-km rate only; waiting days only drive optional storage cost (no price forecasting); quality isn't priced separately (AGMARKNET grade shown); FOLLOW_UP state is minimal; BHASHINI/Sarvam adapters not built.
