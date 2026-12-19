"""Idempotent importer for SELL_SMART_AI_TELANGANA_DEMO_DATASET.zip.

Run standalone:
  cd backend && .venv/Scripts/python.exe -m app.tools.import_telangana_dataset

Safety & provenance rules:
- Loads synthetic demonstration rows strictly into `*_demo` tables (plus `districts` reference list).
- Never modifies or overwrites `live_markets`, `market_prices`, or `route_estimates` production records.
- Preserves original identifiers, foreign keys, and every `*_status` field verbatim.
- Prevents duplicate imports via PRIMARY KEY + INSERT OR IGNORE / deterministic stat_id.
"""
from __future__ import annotations
import csv
import json
from pathlib import Path
from .. import config
from ..db import db

TG_DIR = config.BASE / "data" / "telangana_dataset"


def _read_csv(rel_path: str) -> list[dict]:
    p = TG_DIR / rel_path
    if not p.exists():
        return []
    with p.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _f(val) -> float | None:
    if val is None or str(val).strip() == "":
        return None
    try:
        return float(str(val).strip())
    except ValueError:
        return None


def _valid_coord(lat: float | None, lng: float | None) -> bool:
    return lat is not None and lng is not None and -90 <= lat <= 90 and -180 <= lng <= 180


def import_telangana_dataset(quiet: bool = False) -> dict:
    summary: dict = {"dataset_dir": str(TG_DIR), "inserted": {}, "totals": {}, "errors": []}
    if not TG_DIR.exists():
        summary["errors"].append("telangana_dataset directory not found")
        return summary

    with db() as c:
        c.execute("PRAGMA foreign_keys = ON")

        def run_load(table: str, rel: str, insert_fn):
            rows = _read_csv(rel)
            added = 0
            for r in rows:
                if insert_fn(c, r):
                    added += 1
            summary["inserted"][table] = added
            summary["totals"][table] = c.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]

        # 1. Districts (33 official name references + approximate demo centroids)
        def _dist(conn, r):
            la, lo = _f(r.get("latitude_demo")), _f(r.get("longitude_demo"))
            if not _valid_coord(la, lo):
                summary["errors"].append(f"bad coord district {r.get('district_id')}")
                return False
            cur = conn.execute(
                """INSERT OR IGNORE INTO districts
                   (district_id, state, district_name, latitude_demo, longitude_demo,
                    name_status, coordinate_status, source_note, crs, source, record_status)
                   VALUES (?,?,?,?,?,?,?,?,'EPSG:4326','Telangana Planning Dept / Statistical Abstract',?)""",
                (r["district_id"], r["state"], r["district_name"], la, lo,
                 r.get("name_status"), r.get("coordinate_status"), r.get("source_note"),
                 r.get("name_status") or "ADMIN_NAME_REFERENCE"),
            )
            return cur.rowcount > 0

        run_load("districts", "01_ADMINISTRATIVE/districts.csv", _dist)

        # 2. Mandals (198 demo rows)
        def _mand(conn, r):
            cur = conn.execute(
                """INSERT OR IGNORE INTO mandals_demo
                   (mandal_id, state, district_id, district_name, mandal_name,
                    name_status, latitude_demo, longitude_demo, coordinate_status)
                   VALUES (?,?,?,?,?,?,?,?,?)""",
                (r["mandal_id"], r["state"], r["district_id"], r["district_name"], r["mandal_name"],
                 r.get("name_status"), _f(r.get("latitude_demo")), _f(r.get("longitude_demo")),
                 r.get("coordinate_status")),
            )
            return cur.rowcount > 0

        run_load("mandals_demo", "01_ADMINISTRATIVE/mandals_demo.csv", _mand)

        # 3. Villages (990 demo rows)
        def _vill(conn, r):
            cur = conn.execute(
                """INSERT OR IGNORE INTO villages_demo
                   (village_id, state, district_id, district_name, mandal_id, mandal_name,
                    village_name, name_status, latitude_demo, longitude_demo, coordinate_status)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                (r["village_id"], r["state"], r["district_id"], r["district_name"],
                 r["mandal_id"], r["mandal_name"], r["village_name"],
                 r.get("name_status"), _f(r.get("latitude_demo")), _f(r.get("longitude_demo")),
                 r.get("coordinate_status")),
            )
            return cur.rowcount > 0

        run_load("villages_demo", "02_SETTLEMENTS/villages_demo.csv", _vill)

        # 4. Settlements (990 demo rows)
        def _sett(conn, r):
            cur = conn.execute(
                """INSERT OR IGNORE INTO settlements_demo
                   (settlement_id, village_id, district_name, mandal_name, village_name,
                    settlement_name, latitude_demo, longitude_demo, name_status, coordinate_status)
                   VALUES (?,?,?,?,?,?,?,?,?,?)""",
                (r["settlement_id"], r["village_id"], r["district_name"], r["mandal_name"],
                 r["village_name"], r["settlement_name"], _f(r.get("latitude_demo")),
                 _f(r.get("longitude_demo")), r.get("name_status"), r.get("coordinate_status")),
            )
            return cur.rowcount > 0

        run_load("settlements_demo", "02_SETTLEMENTS/settlements_demo.csv", _sett)

        # 5. Farm field observations (150 synthetic demo rows)
        def _obs(conn, r):
            cur = conn.execute(
                """INSERT OR IGNORE INTO farm_field_observations_demo
                   (field_record_id, farmer_id, district_name, mandal_name, village_name,
                    latitude_demo, longitude_demo, crop, variety, cultivated_area_acres,
                    expected_quantity_kg, soil_type, irrigation_source, sowing_date_demo,
                    expected_harvest_date_demo, quality_grade, record_status, source)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (r["field_record_id"], r.get("farmer_id"), r.get("district_name"), r.get("mandal_name"),
                 r.get("village_name"), _f(r.get("latitude_demo")), _f(r.get("longitude_demo")),
                 r.get("crop"), r.get("variety"), _f(r.get("cultivated_area_acres")),
                 _f(r.get("expected_quantity_kg")), r.get("soil_type"), r.get("irrigation_source"),
                 r.get("sowing_date_demo"), r.get("expected_harvest_date_demo"),
                 r.get("quality_grade"), r.get("record_status") or "SYNTHETIC_DEMO_ONLY", r.get("source")),
            )
            return cur.rowcount > 0

        run_load("farm_field_observations_demo", "03_AGRICULTURE/farm_field_observations_demo.csv", _obs)

        # 6. Agricultural statistics (264 synthetic demo rows)
        def _agstat(conn, r):
            sid = f"{r['district_name']}__{r['crop']}__{r.get('season', '')}".lower().replace(" ", "_")
            cur = conn.execute(
                """INSERT OR IGNORE INTO agricultural_statistics_demo
                   (stat_id, district_name, crop, season, area_hectares_demo,
                    production_tonnes_demo, yield_tonnes_per_hectare_demo, record_status, source)
                   VALUES (?,?,?,?,?,?,?,?,?)""",
                (sid, r["district_name"], r["crop"], r.get("season"),
                 _f(r.get("area_hectares_demo")), _f(r.get("production_tonnes_demo")),
                 _f(r.get("yield_tonnes_per_hectare_demo")),
                 r.get("record_status") or "SYNTHETIC_DEMO_ONLY", r.get("source")),
            )
            return cur.rowcount > 0

        run_load("agricultural_statistics_demo", "03_AGRICULTURE/agricultural_statistics_demo.csv", _agstat)

        # 7. Markets demo (33 synthetic demo markets)
        def _mkt(conn, r):
            cur = conn.execute(
                """INSERT OR IGNORE INTO markets_demo
                   (market_id, market_name, state, district_name, mandal_name,
                    latitude_demo, longitude_demo, market_type, verification_status, source)
                   VALUES (?,?,?,?,?,?,?,?,?,?)""",
                (r["market_id"], r["market_name"], r.get("state") or "Telangana",
                 r.get("district_name"), r.get("mandal_name"),
                 _f(r.get("latitude_demo")), _f(r.get("longitude_demo")),
                 r.get("market_type"), r.get("verification_status") or "SYNTHETIC_DEMO_NOT_VERIFIED",
                 r.get("source")),
            )
            return cur.rowcount > 0

        run_load("markets_demo", "04_MARKETS/markets_demo.csv", _mkt)

        # 8. Market prices demo (132 synthetic demo price records)
        def _mp(conn, r):
            mn, mx, md = _f(r.get("min_price_rs_per_quintal")), _f(r.get("max_price_rs_per_quintal")), _f(r.get("modal_price_rs_per_quintal"))
            if md is None or md <= 0:
                summary["errors"].append(f"bad price {r.get('price_record_id')}")
                return False
            cur = conn.execute(
                """INSERT OR IGNORE INTO market_prices_demo
                   (price_record_id, market_id, market_name, state, district_name, commodity,
                    variety, grade, min_price_rs_per_quintal, max_price_rs_per_quintal,
                    modal_price_rs_per_quintal, arrival_quantity_demo_quintals,
                    arrival_date_demo, retrieved_at_demo, record_status, source)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (r["price_record_id"], r["market_id"], r.get("market_name"), r.get("state"),
                 r.get("district_name"), r["commodity"], r.get("variety"), r.get("grade"),
                 mn, mx, md, _f(r.get("arrival_quantity_demo_quintals")),
                 r.get("arrival_date_demo"), r.get("retrieved_at_demo"),
                 r.get("record_status") or "SYNTHETIC_DEMO_ONLY", r.get("source")),
            )
            return cur.rowcount > 0

        run_load("market_prices_demo", "04_MARKETS/market_prices_demo.csv", _mp)

        # 9. Transport assumptions demo (5 vehicle categories)
        def _ta(conn, r):
            cur = conn.execute(
                """INSERT OR IGNORE INTO transport_assumptions_demo
                   (vehicle_type, capacity_kg, base_trip_fee_rs_demo, per_km_rate_rs_demo,
                    return_trip_factor_demo, record_status, source)
                   VALUES (?,?,?,?,?,?,?)""",
                (r["vehicle_type"], _f(r.get("capacity_kg")), _f(r.get("base_trip_fee_rs_demo")),
                 _f(r.get("per_km_rate_rs_demo")), _f(r.get("return_trip_factor_demo")),
                 r.get("record_status") or "SYNTHETIC_DEMO_ASSUMPTION", r.get("source")),
            )
            return cur.rowcount > 0

        run_load("transport_assumptions_demo", "05_TRANSPORT/transport_assumptions_demo.csv", _ta)

        # 10. Routes demo (33 illustrative routes)
        def _rt(conn, r):
            cur = conn.execute(
                """INSERT OR IGNORE INTO routes_demo
                   (route_id, origin, destination_market_id, road_distance_km_demo,
                    estimated_travel_minutes_demo, route_status, source)
                   VALUES (?,?,?,?,?,?,?)""",
                (r["route_id"], r["origin"], r["destination_market_id"],
                 _f(r.get("road_distance_km_demo")), _f(r.get("estimated_travel_minutes_demo")),
                 r.get("route_status") or "SYNTHETIC_DEMO_NOT_ROUTED", r.get("source")),
            )
            return cur.rowcount > 0

        run_load("routes_demo", "05_TRANSPORT/routes_demo.csv", _rt)

    if not quiet:
        print(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    import_telangana_dataset(quiet=False)
