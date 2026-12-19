"""Idempotent loader for supplied Sell Smart AI dataset files & recorded snapshots.

Run standalone:
  cd backend && .venv/Scripts/python.exe -m app.tools.import_datasets

Honesty rules:
- Empty CSVs in SELL_SMART_AI_HACKATHON_DEMO.zip are NOT fabricated or filled with dummy rows.
- Sample transport assumptions keep their exact 'SAMPLE - NOT REAL DATA' label.
- Recorded 2026-12-19 AGMARKNET rows live in `recorded_price_snapshots` (never mixed with live `market_prices`).
- Missing GeoJSON boundaries & agricultural statistics are recorded explicitly as UNAVAILABLE in `dataset_inventory`.
"""
import csv
import json
from datetime import datetime, timezone
from pathlib import Path
from .. import config
from ..db import db

DEMO_DIR = config.BASE / "data" / "demo_package"
SNAPSHOT_FILE = config.BASE / "data" / "recorded_agmarknet_2026-12-19.json"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _valid_coord(lat, lng) -> bool:
    try:
        la, lo = float(lat), float(lng)
        return -90.0 <= la <= 90.0 and -180.0 <= lo <= 180.0
    except (TypeError, ValueError):
        return False


def _norm_date(s: str | None) -> str | None:
    if not s:
        return None
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(s.strip(), fmt).date().isoformat()
        except ValueError:
            continue
    return None


def import_all(quiet: bool = False) -> dict:
    ts = _now()
    stats: dict = {"imported_at": ts, "counts": {}, "errors": [], "skipped_duplicates": 0}

    with db() as c:
        # 1. Vehicle categories (5 ESTIMATED nominal payload classes)
        vc_rows = _read_csv(DEMO_DIR / "inputs" / "vehicle_categories.csv")
        vc_n = 0
        for r in vc_rows:
            cap = float(r["nominal_capacity_kg"])
            if cap <= 0:
                stats["errors"].append(f"invalid capacity for {r.get('vehicle_id')}")
                continue
            c.execute(
                """INSERT OR REPLACE INTO vehicle_categories
                   (vehicle_id, vehicle_category, nominal_capacity_kg, capacity_status, capacity_basis, retrieved_at, record_status)
                   VALUES (?,?,?,?,?,?,?)""",
                (r["vehicle_id"], r["vehicle_category"], cap, r["capacity_status"],
                 r["capacity_basis"], r["retrieved_at"], r["record_status"]),
            )
            vc_n += 1
        stats["counts"]["vehicle_categories"] = vc_n

        # 2. Transport assumptions (real/UNAVAILABLE/ESTIMATED from demo_transport_assumptions.csv)
        ta_rows = _read_csv(DEMO_DIR / "demo_transport_assumptions.csv")
        ta_n = 0
        for r in ta_rows:
            c.execute(
                """INSERT OR REPLACE INTO transport_assumptions
                   (assumption_id, vehicle_id, parameter, value, unit, record_status, source, retrieved_at_utc, notes)
                   VALUES (?,?,?,?,?,?,?,?,?)""",
                (r["assumption_id"], r.get("vehicle_id") or None, r["parameter"],
                 r.get("value") if r.get("value") != "" else None, r.get("unit"),
                 r["record_status"], r.get("source"), r.get("retrieved_at_utc"), r.get("notes")),
            )
            ta_n += 1
        stats["counts"]["transport_assumptions"] = ta_n

        # 3. Sample transport assumptions (STRICTLY labelled 'SAMPLE - NOT REAL DATA')
        sa_rows = _read_csv(DEMO_DIR / "DEMO_ASSUMPTIONS_SAMPLE.csv")
        sa_n = 0
        for r in sa_rows:
            if r.get("label") != "SAMPLE - NOT REAL DATA":
                stats["errors"].append(f"refused unlabelled sample row {r.get('assumption_id')}")
                continue
            c.execute(
                """INSERT OR REPLACE INTO sample_transport_assumptions
                   (assumption_id, vehicle_id, parameter, value, unit, label, notes)
                   VALUES (?,?,?,?,?,?,?)""",
                (r["assumption_id"], r.get("vehicle_id") or None, r["parameter"],
                 r.get("value"), r.get("unit"), r["label"], r.get("notes")),
            )
            sa_n += 1
        stats["counts"]["sample_transport_assumptions"] = sa_n

        # 4. Pilot origin settlement (Ghatkesar from DATA_STATUS.md — explicitly UNVERIFIED)
        if _valid_coord(17.4494, 78.6853):
            c.execute(
                """INSERT OR REPLACE INTO settlements
                   (settlement_id, name, state, district, mandal, latitude, longitude, geometry_geojson, crs, source, record_status, notes)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    "ghatkesar_pilot", "Ghatkesar", "Telangana", "Medchal-Malkajgiri", "Ghatkesar",
                    17.4494, 78.6853, None, "EPSG:4326",
                    "SELL_SMART_AI_HACKATHON_DEMO/DATA_STATUS.md (default pilot reference point)",
                    "UNVERIFIED",
                    "Default reference point from hackathon demo package. Needs 2nd independent source verification (Nominatim / official gazetteer).",
                ),
            )
            stats["counts"]["settlements"] = 1

        # 5. Recorded real AGMARKNET snapshot (2026-12-19) -> segregated historical snapshot table
        snap_n = 0
        if SNAPSHOT_FILE.exists():
            blob = json.loads(SNAPSHOT_FILE.read_text(encoding="utf-8"))
            snap_groups = [
                ("agmarknet_2026-12-19_telangana", blob.get("telangana_tomato", []),
                 "Recorded Telangana Tomato snapshot from live data.gov.in API on 2026-12-19 (NOT current live prices)."),
                ("agmarknet_2026-12-19_tn_sample", blob.get("tamil_nadu_deshi_local_sample", []),
                 "Recorded Tamil Nadu Deshi/Local Tomato sample from live data.gov.in API on 2026-12-19 (NOT current live prices)."),
            ]
            for sid, rows, note in snap_groups:
                for raw in rows:
                    mn, mx, modal = raw.get("min_price"), raw.get("max_price"), raw.get("modal_price")
                    if modal is None or modal <= 0:
                        stats["errors"].append(f"invalid modal price in snapshot {sid}")
                        continue
                    if (mn is not None and mn > modal) or (mx is not None and mx < modal):
                        stats["errors"].append(f"inconsistent range in snapshot {raw.get('market')}")
                        continue
                    dt = _norm_date(raw.get("arrival_date"))
                    if not dt:
                        stats["errors"].append(f"bad date in snapshot {raw.get('market')}")
                        continue
                    cur = c.execute(
                        """INSERT OR IGNORE INTO recorded_price_snapshots
                           (snapshot_id, state, district, market_name, commodity, variety, grade,
                            min_price, max_price, modal_price, price_unit, arrival_date, source,
                            captured_at, record_status, is_historical_snapshot, notes)
                           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1,?)""",
                        (sid, raw.get("state"), raw.get("district"), raw.get("market"),
                         raw.get("commodity", "Tomato"), raw.get("variety"), raw.get("grade"),
                         mn, mx, modal, "Rs/Quintal", dt,
                         "AGMARKNET via data.gov.in (recorded 2026-12-19)",
                         "2026-12-19T05:00:38Z", "HISTORICAL_SNAPSHOT", note),
                    )
                    if cur.rowcount == 0:
                        stats["skipped_duplicates"] += 1
                    snap_n += 1
        total_snap = c.execute("SELECT COUNT(*) FROM recorded_price_snapshots").fetchone()[0]
        stats["counts"]["recorded_price_snapshots"] = total_snap

        # 6. Check supplied ZIP's empty real-data CSVs honestly (record 0 rows, never fabricate)
        zip_markets = len(_read_csv(DEMO_DIR / "demo_markets.csv"))
        zip_prices = len(_read_csv(DEMO_DIR / "demo_prices.csv"))
        zip_routes = len(_read_csv(DEMO_DIR / "demo_routes.csv"))

        # 7. Populate honest dataset inventory
        n_markets = c.execute("SELECT COUNT(*) FROM markets").fetchone()[0]
        n_live_prices = c.execute("SELECT COUNT(*) FROM market_prices WHERE is_simulated=0").fetchone()[0]
        n_sim_prices = c.execute("SELECT COUNT(*) FROM market_prices WHERE is_simulated=1").fetchone()[0]
        n_routes = c.execute("SELECT COUNT(*) FROM route_estimates WHERE status='ok'").fetchone()[0]
        n_dist = c.execute("SELECT COUNT(*) FROM districts").fetchone()[0]
        n_mand = c.execute("SELECT COUNT(*) FROM mandals").fetchone()[0]
        n_vill = c.execute("SELECT COUNT(*) FROM villages").fetchone()[0]
        n_sett = c.execute("SELECT COUNT(*) FROM settlements").fetchone()[0]
        n_road = c.execute("SELECT COUNT(*) FROM road_network").fetchone()[0]
        n_ag = c.execute("SELECT COUNT(*) FROM agricultural_statistics").fetchone()[0]
        n_farm = c.execute("SELECT COUNT(*) FROM farm_field_observations").fetchone()[0]

        inventory = [
            ("tracked_markets", "markets", "Tracked Pilot Markets (markets.json)", "markets", n_markets,
             "UNVERIFIED", "OpenStreetMap candidates + manual metadata", "2026-12-19", "market_yard",
             "3 pilot markets (Gudimalkapur, Bowenpally, Vantimamidi). Bowenpally has no verified yard coords; all 3 awaiting human verification + AGMARKNET link evidence."),
            ("zip_demo_markets", "markets", "Supplied ZIP demo_markets.csv", "markets", zip_markets,
             "EMPTY" if zip_markets == 0 else "IMPORTED", "SELL_SMART_AI_HACKATHON_DEMO.zip", "2026-12-19", "market_yard",
             "Empty in supplied ZIP (built offline without DATA_GOV_API_KEY)."),
            ("zip_demo_prices", "market_prices", "Supplied ZIP demo_prices.csv", "market_prices", zip_prices,
             "EMPTY" if zip_prices == 0 else "IMPORTED", "SELL_SMART_AI_HACKATHON_DEMO.zip", "2026-12-19", "market",
             "Empty in supplied ZIP (built offline without DATA_GOV_API_KEY)."),
            ("zip_demo_routes", "transportation", "Supplied ZIP demo_routes.csv", "route_estimates", zip_routes,
             "EMPTY" if zip_routes == 0 else "IMPORTED", "SELL_SMART_AI_HACKATHON_DEMO.zip", "2026-12-19", "route",
             "Empty in supplied ZIP (built offline without OSRM access)."),
            ("live_market_prices", "market_prices", "Official AGMARKNET Stored Prices", "market_prices", n_live_prices,
             "ACTUAL" if n_live_prices > 0 else "UNAVAILABLE", "data.gov.in resource 9ef84268-d588-465a-a308-a864a43d0070", "live", "market",
             "Set DATA_GOV_IN_API_KEY in backend/.env to pull official daily records. Never mixed with demo data."),
            ("simulated_prices", "market_prices", "Simulated Demo Fixtures", "market_prices", n_sim_prices,
             "SIMULATED", "backend/app/services/market_data/fixtures.py", "dynamic", "market",
             "Clearly labelled DEMO records shown only when no official API key is configured and fallback is allowed."),
            ("recorded_agmarknet_snapshot", "market_prices", "Recorded AGMARKNET Snapshot (2026-12-19)", "recorded_price_snapshots", total_snap,
             "HISTORICAL_SNAPSHOT", "data.gov.in live capture recorded 2026-12-19", "2026-12-19", "market",
             "4 real Telangana Tomato rows + 6 Tamil Nadu Deshi/Local rows captured on 2026-12-19. Strictly separated from live prices; single-day snapshot (no multi-day series)."),
            ("vehicle_categories", "transportation", "Vehicle Capacity Classes (VC01–VC05)", "vehicle_categories", vc_n,
             "ESTIMATED", "SELL_SMART_AI_HACKATHON_DEMO/inputs/vehicle_categories.csv", "2026-12-19", "fleet_class",
             "5 nominal payload classes (500–5000 kg). Configurable estimates, not transporter quotations."),
            ("transport_assumptions", "transportation", "Verified Transport & Cost Tariffs", "transport_assumptions", ta_n,
             "UNAVAILABLE", "SELL_SMART_AI_HACKATHON_DEMO/demo_transport_assumptions.csv", "2026-12-19", "regional",
             "24 parameters explicitly marked UNAVAILABLE (no verified quote obtained), 6 marked ESTIMATED (return trip default + capacities)."),
            ("sample_transport_assumptions", "transportation", "Sample Demo Cost Assumptions", "sample_transport_assumptions", sa_n,
             "SAMPLE", "SELL_SMART_AI_HACKATHON_DEMO/DEMO_ASSUMPTIONS_SAMPLE.csv", "2026-12-19", "demo_only",
             "18 placeholder rows strictly labelled 'SAMPLE - NOT REAL DATA' for UI demonstration only."),
            ("cached_osrm_routes", "transportation", "Cached Road Routes (OSRM / ORS)", "route_estimates", n_routes,
             "CALCULATED" if n_routes > 0 else "EMPTY", "OSRM / OpenRouteService", "on-demand", "origin_to_market",
             "Populated dynamically when road distances are requested. Straight-line distances are never substituted."),
            ("districts_geojson", "geography", "District Boundaries (GeoJSON)", "districts", n_dist,
             "UNAVAILABLE" if n_dist == 0 else "ACTUAL", "Not included in supplied ZIP", None, "district",
             "No district GeoJSON boundary file was present in SELL_SMART_AI_HACKATHON_DEMO.zip. Schema ready (EPSG:4326)."),
            ("mandals_geojson", "geography", "Mandal Boundaries (GeoJSON)", "mandals", n_mand,
             "UNAVAILABLE" if n_mand == 0 else "ACTUAL", "Not included in supplied ZIP", None, "mandal",
             "No mandal GeoJSON boundary file was present in SELL_SMART_AI_HACKATHON_DEMO.zip. Schema ready (EPSG:4326)."),
            ("villages_geojson", "geography", "Village Boundaries (GeoJSON)", "villages", n_vill,
             "UNAVAILABLE" if n_vill == 0 else "ACTUAL", "Not included in supplied ZIP", None, "village",
             "No village GeoJSON boundary file was present in SELL_SMART_AI_HACKATHON_DEMO.zip. Schema ready (EPSG:4326)."),
            ("settlements_points", "geography", "Settlement Reference Points", "settlements", n_sett,
             "UNVERIFIED" if n_sett > 0 else "UNAVAILABLE", "SELL_SMART_AI_HACKATHON_DEMO/DATA_STATUS.md", "2026-12-19", "settlement",
             "Contains Ghatkesar pilot reference point (17.4494, 78.6853) — UNVERIFIED. Additional villages resolved live via Nominatim."),
            ("road_network_geojson", "geography", "Road & Highway Network (GeoJSON)", "road_network", n_road,
             "UNAVAILABLE" if n_road == 0 else "ACTUAL", "Not included in supplied ZIP", None, "road_segment",
             "No road/highway GeoJSON file was present in supplied ZIP. Road routing uses live OSRM/ORS APIs."),
            ("agricultural_statistics", "agriculture", "Agricultural & Horticultural Statistics", "agricultural_statistics", n_ag,
             "UNAVAILABLE" if n_ag == 0 else "ACTUAL", "Not included in supplied ZIP", None, "district/mandal",
             "No crop area, soil, irrigation, or historical agricultural statistics CSV was present in supplied ZIP. Zero fabricated records."),
            ("farm_field_observations", "agriculture", "Farm Field Observations", "farm_field_observations", n_farm,
             "UNAVAILABLE" if n_farm == 0 else "ACTUAL", "Not included in supplied ZIP", None, "farm_parcel",
             "No verified farm-parcel or field observation dataset was supplied. Schema ready."),
        ]
        for row in inventory:
            c.execute(
                """INSERT OR REPLACE INTO dataset_inventory
                   (dataset_key, category, title, table_name, row_count, status, source, reference_period, geographic_level, imported_at, notes)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                (*row[:9], ts, row[9]),
            )

    if not quiet:
        print(json.dumps(stats, indent=2))
    return stats


if __name__ == "__main__":
    import_all(quiet=False)
