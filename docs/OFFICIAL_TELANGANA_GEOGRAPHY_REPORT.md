# Official Telangana Geographical Directory — Integration Report

Collected & validated: `2026-12-19`

## 1. Sources Used

| Source | Endpoint / Resource | Status | What Was Collected |
|---|---|---|---|
| **Telangana State Remote Sensing Applications Centre (TGRAC)** | `https://tgrac.telangana.gov.in/arcgis/rest/services/Master_Administrative_Folder/Master_Administrative_Boundary/MapServer` | `VERIFIED_GOVERNMENT` | Layer 2: 33 District polygons + LGD codes + Telugu names; Layer 4: 621 Mandal polygons/centroids + Telugu names; Layer 5: 10,923 Revenue Village records + LGD/Census codes + Telugu names |
| **AGMARKNET via data.gov.in** | `https://api.data.gov.in/resource/9ef84268-d588-465a-a308-a864a43d0070` | `VERIFIED_PRICE_FEED` | 112 daily Telangana price rows across **35 unique official AGMARKNET markets** (APMC & Rythu Bazar) |
| **OpenStreetMap Nominatim** | `https://nominatim.openstreetmap.org` | `SECONDARY_APPROXIMATE` | Locality/town reference coordinates for the 9 active Tomato-reporting Telangana markets |

## 2. Verified Record Counts (Never Inflated)

| Entity | Table | Verified Count | With Telugu Name | Coordinates Status |
|---|---|---|---|---|
| State | `states` | **1** (`IN-TG`, code `36`) | **1** (`తెలంగాణ`) | N/A |
| Districts | `districts_official` | **33** | **33** | **33** real `EPSG:4326` polygon boundaries + bbox centroids |
| Mandals | `mandals_official` | **621** (`0` orphans) | **621** | **621** real `EPSG:4326` polygon bbox centroids |
| Revenue Villages | `villages_official` | **10,731** linked (`0` duplicate codes) | **10,416** | `APPROX_MANDAL_CENTROID` (parent mandal polygon centroid) |
| Sub-village Settlements | — | **0** | **0** | Not published in TGRAC Layer 5 (zero names fabricated) |
| Official AGMARKNET Markets | `official_markets` | **35** | — | **9** geocoded (`OSM_LOCALITY_POINT`), **26** `AWAITING_GEOCODING` (`null`) |

## 3. Data Validation & Missing Data Report

- Raw files: `data/raw/` (`tgrac_districts_raw.json`, `tgrac_mandals_raw.json`, `tgrac_villages_raw.json`, `agmarknet_telangana_markets_raw.json`).
- Validated CSVs: `data/validated/` (`states.csv`, `districts.csv`, `mandals.csv`, `villages.csv`, `official_markets.csv`).
- Reports: `data/validated/validation_report.json`, `data/validated/missing_data_report.json`.
- GeoJSON export: `data/exports/telangana_districts_official.geojson` (33 real `EPSG:4326` Polygon/MultiPolygon district boundaries).
- **192 village rows** (of 10,923 total in Layer 5) could not be auto-matched to Layer 4 mandal names due to spelling/reorganization differences; they are logged honestly in `missing_data_report.json` instead of being guessed.

## 4. Repeatable Pipeline Scripts

- `scripts/collect_tgrac_geography.py` — Districts & Mandals from TGRAC
- `scripts/collect_tgrac_villages.py` — Exact unique `OBJECTID`-chunked Revenue Villages from TGRAC
- `scripts/collect_markets.py` — All active Telangana AGMARKNET markets from `data.gov.in`
- `scripts/validate_geography.py` — Cleaning, FK matching, Telugu preservation, duplicate checks, reports
- `backend/app/tools/import_official_geography.py` — Transaction-safe upsert into SQLite (`states`, `districts_official`, `mandals_official`, `villages_official`, `official_markets`)
