# Live data.gov.in API validation - 2026-12-19

Resource `9ef84268-d588-465a-a308-a864a43d0070` ("Current Daily Price of Various Commodities from Various Markets (Mandi)", Ministry of Agriculture & Farmers Welfare, version 2.2.0, updated 2026-12-19T05:00:38Z). API key supplied by the owner, stored only in `backend/.env` (git/docker-ignored, mode 600), never printed.

## What was tested against the REAL API
| # | Test | Result |
|---|---|---|
| 1 | `python -m app.tools.live_smoke` (first run) | **FAILED: `official_timeout: ReadTimeout`** (2 × 15 s) |
| 2 | Diagnosis (no key, same URL) | curl: HTTP 400 in 0.5 s; httpx/urllib with their **default User-Agent**: hang until timeout. A descriptive UA (project name) is answered in 0.4 s. Server edge drops default Python UAs. |
| 3 | Fix: always send an honest descriptive `User-Agent` (`DATA_API_USER_AGENT`), regression test added | smoke test re-run → **authenticated, 200 OK** |
| 4 | Authentication | OK (key accepted) |
| 5 | Telangana tomato | 4 real rows (`total: 4`) - **0 match our 3 tracked markets** → `official_no_matching_records`, mode `unavailable`, no demo data substituted |
| 6 | All Telangana, every commodity | 68 rows, 19 markets, all dated 19/12/2026; **none in Hyderabad district**; `Vantamamidi APMC` (Siddipet) present with 13 non-tomato rows |
| 7 | Tomato, all states | 166 rows / 166 markets, all dated 19/12/2026 (Tamil Nadu 131, Haryana 7, Punjab 5, Telangana 4, ...), modal ₹400-5,700 |
| 8 | Parser on all 166 real rows | 166 accepted, 0 rejected; 0 rows with min > modal or max < modal |
| 9 | Invalid key (real) | **HTTP 403** `{"error":"Key not authorised"}` → classified `official_auth_failed` ✔ |
| 10 | Missing / empty key (real) | **HTTP 400** `{"error":"Authorization field missing"}` → was misclassified as `official_http_400`; **bug found by this test and fixed** → `official_auth_failed` |
| 11 | Unknown commodity / state with no data (real) | HTTP 200, `total: 0`, empty `records` → `official_no_matching_records` ✔ |
| 12 | `limit=100000` (real) | HTTP 200 with an Elasticsearch error in `message`, no `records` → `official_bad_schema` ✔ |
| 13 | Real network timeout (1 ms) | `ConnectTimeout` → `official_timeout` ✔ |
| 14 | Running app + live key: `/api/prices`, `/api/recommendations` | `mode: unavailable`, 3 markets excluded `no_price_record`, `verified_markets_required: true`, **no simulated record anywhere**, key absent from logs and every response |

## Verified real schema
Top-level keys include `records`, `total`, `count`, `limit`, `offset`, `status`, `field`, `updated_date`. Record keys: `state, district, market, commodity, variety, grade, arrival_date, min_price, max_price, modal_price`. `arrival_date` is `dd/mm/yyyy`; prices are JSON numbers (int). **The feed has no arrival-quantity field and no unit field.** The adapter's assumed schema matched the real one.

## Unit assumption (Rs/Quintal): NOT confirmed by the feed itself
- Field metadata lists `Min_x0020_Price` etc. as `double` with **no unit and no description**; the dataset `desc` is just the title.
- Supporting evidence (secondary): a web search summary of the Ashoka CEDA AGMARKNET README states min/max/modal prices are in Rs. per quintal (I could not re-fetch that page directly); real tomato modal prices ₹400-5,700 are plausible per quintal (₹4-57/kg) and absurd per kg.
- Status: **documented-by-secondary-source + magnitude-consistent, not verified from an official data.gov.in statement.** The adapter keeps it as the named constant `DATASET_PRICE_UNIT` and the engine divides by 100 accordingly. Action for a human: confirm on the official AGMARKNET/data.gov.in dataset documentation page.

## Real-data findings that change the product plan
1. **The three tracked markets are not usable with today's tomato feed**: Gudimalkapur and Bowenpally are absent from Telangana's feed altogether; Vantimamidi's real feed name is "Vantamamidi APMC" and it had no tomato row.
2. **Variety/grade labelling is inconsistent across markets.** The 4 Telangana tomato rows have 4 different (variety, grade) pairs: Deshi/FAQ, Local/Local, Tomato/FAQ, Other/Grade A. Under the equivalence rule none can be ranked against another. Nationwide, the largest equivalent group is Deshi/Local (72 rows, mostly Tamil Nadu).
3. **The feed is a one-day snapshot** (every row dated the same day); it provides no history. Stale-price handling is therefore only exercised by mocked data.
4. Some "markets" are Rythu Bazars (`...,RBZ`), not wholesale yards.
Decision needed from the owner: which markets to track, and whether to relax the equivalence rule (e.g. treat FAQ/Local/Grade A as comparable). This was **not** changed: relaxing it would weaken a safety rule.

## Recorded fixtures
`backend/tests/fixtures/real_agmarknet_2026-12-19.json` holds recorded real responses (4 Telangana rows, 6 Tamil Nadu rows, real error bodies). It is a **recording, not a live call**; tests built on it are labelled as such.

## Reproduce
```bash
cd backend
.venv/bin/python -m app.tools.live_smoke      # one real request; exit 0 only with official records for OUR markets
```
Exit 1 with `official_no_matching_records` is the current, honest, expected result.
