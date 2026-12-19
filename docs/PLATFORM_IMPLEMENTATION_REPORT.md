# Sell Smart AI — Platform Implementation Report

Generated: 2026-12-19

## 1. Architecture Summary

Preserved the existing **FastAPI + SQLite** backend (`backend/`) and **React 18 + Vite 8** frontend (`frontend/`), keeping **all 120 original backend tests + 12 original frontend tests passing** untouched, and extended the platform into a complete 8-section agricultural market intelligence application.

- **Database:** SQLite (`backend/sellsmart.db`) with idempotent startup migration and standalone importer (`python -m app.tools.import_datasets`).
- **Deterministic Profit Engine:** `backend/app/services/profit/engine.py` — Decimal arithmetic, 1 quintal = 100 kg, spoilage applied **once** to saleable quantity, multi-trip vehicle capacity (`ceil(quantity_kg / capacity_kg)`), round-trip legs, fixed trip charges, minimum charges, loading/unloading, market fee %, storage, other costs, `COMPLETE` vs `INCOMPLETE` (with upper bound; unknown values never silently treated as zero), and configurable near-tie detection.
- **Map & Routing:** Leaflet (`EPSG:4326`) frontend + live OSRM / OpenRouteService backend routing with GeoJSON polylines (`POST /api/geography/route`). Straight-line distance is never substituted for road distance.
- **Bilingual Assistant:** `backend/app/services/assistant/service.py` extracts crop, variety, quantity, unit, quality, location, waiting days, and vehicle class from free-form English & Telugu prompts and calls the deterministic calculation engine. Preserves the existing guided Telugu voice wizard (`Chat`/`Compare`/`Result`) inside Ask AI.

## 2. Dataset Integration Report (`SELL_SMART_AI_HACKATHON_DEMO.zip`)

All supplied files were staged under `backend/app/data/demo_package/` and imported idempotently via `backend/app/tools/import_datasets.py`:

| Dataset / Table | Row Count | Status | Notes |
|---|---|---|---|
| `vehicle_categories` | 5 | `ESTIMATED` | Nominal payload classes `VC01`–`VC05` (500–5,000 kg) from `inputs/vehicle_categories.csv`. |
| `transport_assumptions` | 30 | `UNAVAILABLE` / `ESTIMATED` | 5 capacities + 25 assumption rows (`return_trip_charged = true` estimated; all tariffs honestly unavailable). |
| `sample_transport_assumptions` | 18 | `SAMPLE` | Constrained by `CHECK (label = 'SAMPLE - NOT REAL DATA')` from `DEMO_ASSUMPTIONS_SAMPLE.csv`. |
| `recorded_price_snapshots` | 10 | `HISTORICAL_SNAPSHOT` | 4 Telangana + 6 Tamil Nadu recorded AGMARKNET rows captured `2026-12-19` — strictly segregated from live `market_prices`. |
| `settlements` | 1 | `UNVERIFIED` | Ghatkesar pilot reference point (`17.4494, 78.6853`) from `DATA_STATUS.md`. |
| `markets` / `market_links` | 3 | `UNVERIFIED` | Gudimalkapur & Vantimamidi have OSM polygon-centre candidates; Bowenpally has `null` coordinates (locality proxy removed). |
| `route_estimates` | 2+ | `CALCULATED` | Populated dynamically via live OSRM (`Ghatkesar → Vantimamidi 41.0 km`, `Ghatkesar → Gudimalkapur 32.3 km`). |
| `districts`, `mandals`, `villages`, `road_network` | 0 | `UNAVAILABLE` | No GeoJSON boundary/road files were included in the uploaded ZIP. Schema ready (`EPSG:4326`). |
| `agricultural_statistics`, `farm_field_observations` | 0 | `UNAVAILABLE` | No crop-area, soil, irrigation, or farm-parcel CSVs were included in the uploaded ZIP. Zero fabricated records. |
| ZIP `demo_markets/prices/routes.csv` | 0 | `EMPTY` | Empty in supplied ZIP (built offline without `DATA_GOV_API_KEY` or network egress). |

## 3. API Endpoints

Existing endpoints preserved: `/health`, `/health/ready`, `/api/session/*`, `/api/markets`, `/api/prices`, `/api/location/resolve`, `/api/recommendations`, `/api/tts*`.

New platform endpoints (`backend/app/api/platform_routes.py`):
- `GET /api/datasets/status`
- `GET /api/vehicles`
- `GET /api/markets/nearby`
- `GET /api/markets/prices` (`source_type=active|recorded_snapshot`)
- `POST /api/markets/compare`
- `POST /api/profit/calculate`
- `POST /api/recommendations/generate`
- `GET /api/recommendations/history` & `GET /api/recommendations/history/{id}`
- `GET /api/agriculture/statistics`
- `GET /api/geography/overview`, `/districts`, `/mandals`, `/villages`, `/settlements`
- `POST /api/geography/route` (road route + GeoJSON geometry)
- `GET /api/prices/trends`
- `POST /api/assistant/chat`
- `POST /api/assistant/voice`

## 4. Verification & Testing Results

- **Backend (`pytest -q`):** `127 passed, 1 warning` (120 existing + 7 new platform/E2E tests in `backend/tests/test_platform_e2e.py`).
- **Frontend (`npm test`):** `12 passed` (Vitest).
- **Frontend build (`npm run build`):** Built cleanly in `550ms` (`dist/assets/index-Nxn0yuT2.js` 411.66 kB / 122.95 kB gzip).
- **Live E2E Scenario:** `"I have 500 kg of tomatoes. I am from Ghatkesar. Which market should I sell them in?"` against `http://127.0.0.1:8001`:
  - Extracted: `crop=tomato`, `quantity=500.0`, `unit=kg`, `village=Ghatkesar`, `vehicle_id=VC01`.
  - **Vantimamidi Vegetable Market:** `41.0 km` road (`osrm-demo`, ~35 min), modal `₹2,400/q`, transport `₹1,148`, net **`₹10,108.00`** (labelled DEMO simulated prices + `SAMPLE - NOT REAL DATA` assumptions).
  - **Gudimalkapur Vegetable Market:** `32.3 km` road (`osrm-demo`), modal `₹2,000/q`, transport `₹904.40`, net **`₹8,470.60`**.
  - **Bowenpally Market:** excluded (`missing_location`).

## 5. Remaining Limitations

1. **No `DATA_GOV_IN_API_KEY` set** in this environment; active prices run on clearly labelled simulated fixtures.
2. **All 3 pilot markets are unverified** (require human coordinate + AGMARKNET link evidence before live recommendations can include them).
3. **No GeoJSON boundary/road files** or **agricultural/field statistics CSVs** were present in the uploaded ZIP (schemas ready, tables honestly empty).
4. **No verified local transport quotes** (only nominal payload capacities `ESTIMATED` and demo placeholders strictly labelled `SAMPLE - NOT REAL DATA`).
5. **Single-day AGMARKNET snapshot** (no multi-day historical price series until fetched repeatedly over time).
6. **Pilot scope:** Tomato only; extensible schema/architecture for additional crops and districts.
