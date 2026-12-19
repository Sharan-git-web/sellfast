# Data sources & honesty notes

| Item | Source | Status |
|---|---|---|
| Mandi prices (official) | AGMARKNET via data.gov.in resource `9ef84268-d588-465a-a308-a864a43d0070`, needs `DATA_GOV_IN_API_KEY` | Adapter written from the published schema (state, district, market, commodity, variety, grade, arrival_date dd/mm/yyyy, min/max/modal price). **Not verified against the live API** (no key in this build; a web search could not confirm current schema/availability — one secondary source said the API may need to be requested on the dataset page). Parser is covered by a unit test with a mocked record. |
| Mandi prices (demo) | `backend/app/services/market_data/fixtures.py` | **SIMULATED**. Every record has `is_simulated: true`, source `SIMULATED_DEMO_FIXTURE`, and the UI shows "DEMO DATA". Used only when no official records are returned; never mixed with official records. |
| Market coordinates | OpenStreetMap Nominatim lookups (2026-12-19) | Gudimalkapur and Vantimamidi: OSM name match. **Bowenpally: only a locality point (post office), not the yard.** None are marked `location_verified`, and none are matched to AGMARKNET market codes. The UI shows "Location unverified" and the result page warns. A human must verify before real use. |
| Village geocoding | Nominatim (public, 1 req/s policy, light use) | Farmer must confirm the resolved place. |
| Road distance/time | OSRM public demo server, or OpenRouteService if `ORS_API_KEY` set | Cached in `route_estimates`. On failure: distance `null`, market not ranked. Never straight-line. |
| Transport rate | Entered by the farmer | The "₹20/km" button is a clearly-labelled demo sample, not a real rate. |
| Spoilage/handling/storage/other | Farmer input, default 0 | Zero values are listed as "excluded", not as "free". |

Price modal values are indicative; arrival quantity is never used as capacity/demand.
Closeness rule: options within 5% of the best net are called "close" (`CLOSE_THRESHOLD_PCT`).
Comparability: only records with the same variety/grade/unit as the majority and report dates within 2 days are ranked.

## Market model (Phase 2): price records vs physical locations vs the link between them
- `market_prices` = what a source reported (AGMARKNET market *name*, prices, date). No coordinates.
- `markets` = physical place (address, lat/lng, location source, location evidence).
- `market_links` = the claim "this AGMARKNET market name/code == this physical market", with its own evidence fields (`agmarknet_market_code`, `link_evidence_url/note`, `link_verified_by/at`).
- A market is `verified` only when BOTH location and link are verified. A `verified: true` in `markets.json` is **ignored (downgraded to unverified)** unless evidence (url or note), verifier and date are all present.
- Today all three markets are unverified, with reasons shown in the UI. Bowenpally's coordinates are a locality proxy.

## Distance safety
One-way road distance must be ≤ `MAX_TRAVEL_KM` (default 100, env; a request may set `max_distance_km` up to 500). A market is never ranked/recommended if it is too far, has no route, or has net proceeds ≤ 0, regardless of price. If none qualify the API returns `no_suitable_market: true` ("No suitable nearby market found." / సమీపంలో తగిన మార్కెట్ దొరకలేదు.). 100 km is a placeholder, not an agronomic finding.

## Live price integration (Phase 3) - STATUS: prepared, NOT yet run against the live API
Probed 2026-12-19: `GET https://api.data.gov.in/resource/9ef84268-d588-465a-a308-a864a43d0070?format=json&limit=1` with no key returns `{"error": "Authorization field missing"}`, so a key is mandatory. No key is available in this repo, so no live record has ever been fetched or validated. All adapter tests mock HTTP.

**How to configure**
1. Create a free account at https://www.data.gov.in → My Account → generate an API key (if the dataset page asks you to "Request API" for this resource, do that first).
2. Backend env: `DATA_GOV_IN_API_KEY=<key>` (backend only). With a key set, simulated fallback is OFF by default.
3. `cd backend && DATA_GOV_IN_API_KEY=<key> .venv/bin/python -m app.tools.live_smoke` - one real request; prints mode, validation diagnostics (fetched / rejected-by-reason / unmatched market names / truncation) and exits 0 only if official records for our markets arrived.
4. Compare the printed market names with `docs/MARKET_VERIFICATION.md`; update `agmarknet_link` only with evidence.
If the real schema differs from the assumed one (field names, date format, unit), the adapter reports `official_bad_schema` / `official_all_records_rejected` rather than guessing - fix `parse_official` against the real response.

**What the adapter guarantees (tested with mocked HTTP):** per-record validation (commodity, state, date, positive modal price, min ≤ modal ≤ max), unit fixed to Rs/Quintal (the dataset documents it; the response has no unit field, so it is an explicit assumption), `reported_date` (from the source) and `retrieved_at` (ours) stored separately, newest report per market/variety/grade, de-duplicated storage, timeouts + retry, classified errors (auth / rate limit / timeout / network / HTTP / schema / no records), 15-minute cache of successful responses only. Failures with a key configured yield `mode: "unavailable"` - never fixtures.

**Recommendation gates (all produce a visible reason in Telugu and English):** no price record · missing essential data · stale (> `PRICE_MAX_AGE_HOURS`) · not equivalent (commodity/variety/grade/unit) · report date gap > 2 days · mixed sources · no yard coordinates · unverified market (always for live data) · too far · no route · no positive proceeds. Arrival quantity is displayed with a disclaimer and never used in ranking.
