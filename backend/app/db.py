import json
import sqlite3
from contextlib import contextmanager
from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS farmer_sessions(
  id TEXT PRIMARY KEY, language TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS farmer_crop_details(
  session_id TEXT PRIMARY KEY, crop TEXT, quantity REAL, unit TEXT, quality TEXT,
  village TEXT, origin_lat REAL, origin_lng REAL, waiting_days INTEGER, updated_at TEXT);
CREATE TABLE IF NOT EXISTS markets(
  market_id TEXT PRIMARY KEY, market_name TEXT, state TEXT, district TEXT, address TEXT,
  latitude REAL, longitude REAL, location_source TEXT, location_verified INTEGER,
  location_evidence_url TEXT, location_evidence_note TEXT, location_verified_by TEXT, location_verified_at TEXT,
  location_note TEXT, location_candidate_url TEXT);
CREATE TABLE IF NOT EXISTS market_links(
  market_id TEXT PRIMARY KEY, agmarknet_market_name TEXT, agmarknet_market_code TEXT, link_verified INTEGER,
  link_evidence_url TEXT, link_evidence_note TEXT, link_verified_by TEXT, link_verified_at TEXT, link_note TEXT);
CREATE TABLE IF NOT EXISTS market_prices(
  id INTEGER PRIMARY KEY AUTOINCREMENT, market_id TEXT, state TEXT, district TEXT, market_name TEXT,
  commodity TEXT, variety TEXT, grade TEXT, min_price REAL, max_price REAL, modal_price REAL,
  price_unit TEXT, arrival_quantity REAL, reported_date TEXT, retrieved_at TEXT, source TEXT,
  is_simulated INTEGER, raw TEXT);
CREATE TABLE IF NOT EXISTS route_estimates(
  id INTEGER PRIMARY KEY AUTOINCREMENT, origin_lat REAL, origin_lng REAL, market_id TEXT,
  distance_km REAL, duration_minutes REAL, provider TEXT, status TEXT, retrieved_at TEXT);
CREATE TABLE IF NOT EXISTS cost_assumptions(
  id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT, transport_rate_per_km REAL, round_trip INTEGER,
  handling_cost_per_quintal REAL, storage_cost_per_quintal_day REAL, spoilage_rate REAL,
  other_known_costs REAL, created_at TEXT);
CREATE TABLE IF NOT EXISTS recommendations(
  id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT, payload TEXT, created_at TEXT);

CREATE TABLE IF NOT EXISTS vehicle_categories(
  vehicle_id TEXT PRIMARY KEY, vehicle_category TEXT NOT NULL, nominal_capacity_kg REAL NOT NULL,
  capacity_status TEXT NOT NULL, capacity_basis TEXT, retrieved_at TEXT, record_status TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS transport_assumptions(
  assumption_id TEXT PRIMARY KEY, vehicle_id TEXT, parameter TEXT NOT NULL, value TEXT,
  unit TEXT, record_status TEXT NOT NULL, source TEXT, retrieved_at_utc TEXT, notes TEXT);
CREATE TABLE IF NOT EXISTS sample_transport_assumptions(
  assumption_id TEXT PRIMARY KEY, vehicle_id TEXT, parameter TEXT NOT NULL, value TEXT,
  unit TEXT, label TEXT NOT NULL CHECK (label = 'SAMPLE - NOT REAL DATA'), notes TEXT);
CREATE TABLE IF NOT EXISTS recorded_price_snapshots(
  id INTEGER PRIMARY KEY AUTOINCREMENT, snapshot_id TEXT NOT NULL, state TEXT, district TEXT,
  market_name TEXT NOT NULL, commodity TEXT NOT NULL, variety TEXT, grade TEXT,
  min_price REAL, max_price REAL, modal_price REAL NOT NULL, price_unit TEXT NOT NULL,
  arrival_date TEXT NOT NULL, source TEXT NOT NULL, captured_at TEXT NOT NULL,
  record_status TEXT NOT NULL, is_historical_snapshot INTEGER NOT NULL DEFAULT 1, notes TEXT);

CREATE TABLE IF NOT EXISTS districts(
  district_id TEXT PRIMARY KEY, state TEXT NOT NULL, district_name TEXT NOT NULL,
  latitude_demo REAL, longitude_demo REAL, name_status TEXT, coordinate_status TEXT, source_note TEXT,
  geometry_geojson TEXT, crs TEXT DEFAULT 'EPSG:4326', source TEXT, record_status TEXT NOT NULL DEFAULT 'ADMIN_NAME_REFERENCE');
CREATE TABLE IF NOT EXISTS mandals_demo(
  mandal_id TEXT PRIMARY KEY, state TEXT NOT NULL, district_id TEXT NOT NULL REFERENCES districts(district_id),
  district_name TEXT NOT NULL, mandal_name TEXT NOT NULL, name_status TEXT,
  latitude_demo REAL, longitude_demo REAL, coordinate_status TEXT);
CREATE TABLE IF NOT EXISTS villages_demo(
  village_id TEXT PRIMARY KEY, state TEXT NOT NULL, district_id TEXT NOT NULL REFERENCES districts(district_id),
  district_name TEXT NOT NULL, mandal_id TEXT NOT NULL REFERENCES mandals_demo(mandal_id),
  mandal_name TEXT NOT NULL, village_name TEXT NOT NULL, name_status TEXT,
  latitude_demo REAL, longitude_demo REAL, coordinate_status TEXT);
CREATE TABLE IF NOT EXISTS settlements_demo(
  settlement_id TEXT PRIMARY KEY, village_id TEXT NOT NULL REFERENCES villages_demo(village_id),
  district_name TEXT NOT NULL, mandal_name TEXT NOT NULL, village_name TEXT NOT NULL,
  settlement_name TEXT NOT NULL, latitude_demo REAL, longitude_demo REAL,
  name_status TEXT, coordinate_status TEXT);
CREATE TABLE IF NOT EXISTS farm_field_observations_demo(
  field_record_id TEXT PRIMARY KEY, farmer_id TEXT, district_name TEXT, mandal_name TEXT,
  village_name TEXT, latitude_demo REAL, longitude_demo REAL, crop TEXT, variety TEXT,
  cultivated_area_acres REAL, expected_quantity_kg REAL, soil_type TEXT, irrigation_source TEXT,
  sowing_date_demo TEXT, expected_harvest_date_demo TEXT, quality_grade TEXT,
  record_status TEXT NOT NULL, source TEXT);
CREATE TABLE IF NOT EXISTS agricultural_statistics_demo(
  stat_id TEXT PRIMARY KEY, district_name TEXT NOT NULL, crop TEXT NOT NULL, season TEXT,
  area_hectares_demo REAL, production_tonnes_demo REAL, yield_tonnes_per_hectare_demo REAL,
  record_status TEXT NOT NULL, source TEXT);
CREATE TABLE IF NOT EXISTS markets_demo(
  market_id TEXT PRIMARY KEY, market_name TEXT NOT NULL, state TEXT NOT NULL, district_name TEXT,
  mandal_name TEXT, latitude_demo REAL, longitude_demo REAL, market_type TEXT,
  verification_status TEXT NOT NULL, source TEXT);
CREATE TABLE IF NOT EXISTS market_prices_demo(
  price_record_id TEXT PRIMARY KEY, market_id TEXT NOT NULL REFERENCES markets_demo(market_id),
  market_name TEXT, state TEXT, district_name TEXT, commodity TEXT NOT NULL, variety TEXT, grade TEXT,
  min_price_rs_per_quintal REAL, max_price_rs_per_quintal REAL, modal_price_rs_per_quintal REAL,
  arrival_quantity_demo_quintals REAL, arrival_date_demo TEXT, retrieved_at_demo TEXT,
  record_status TEXT NOT NULL, source TEXT);
CREATE TABLE IF NOT EXISTS transport_assumptions_demo(
  vehicle_type TEXT PRIMARY KEY, capacity_kg REAL NOT NULL, base_trip_fee_rs_demo REAL,
  per_km_rate_rs_demo REAL, return_trip_factor_demo REAL, record_status TEXT NOT NULL, source TEXT);
CREATE TABLE IF NOT EXISTS routes_demo(
  route_id TEXT PRIMARY KEY, origin TEXT NOT NULL,
  destination_market_id TEXT NOT NULL REFERENCES markets_demo(market_id),
  road_distance_km_demo REAL, estimated_travel_minutes_demo REAL,
  route_status TEXT NOT NULL, source TEXT);
CREATE TABLE IF NOT EXISTS mandals(
  mandal_id TEXT PRIMARY KEY, district_id TEXT REFERENCES districts(district_id),
  state TEXT NOT NULL, district_name TEXT, mandal_name TEXT NOT NULL,
  geometry_geojson TEXT, crs TEXT DEFAULT 'EPSG:4326', source TEXT, record_status TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS villages(
  village_id TEXT PRIMARY KEY, mandal_id TEXT REFERENCES mandals(mandal_id),
  state TEXT NOT NULL, district_name TEXT, mandal_name TEXT, village_name TEXT NOT NULL,
  centroid_lat REAL, centroid_lng REAL, geometry_geojson TEXT, crs TEXT DEFAULT 'EPSG:4326',
  source TEXT, record_status TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS settlements(
  settlement_id TEXT PRIMARY KEY, name TEXT NOT NULL, state TEXT, district TEXT, mandal TEXT,
  latitude REAL, longitude REAL, geometry_geojson TEXT, crs TEXT DEFAULT 'EPSG:4326',
  source TEXT, record_status TEXT NOT NULL, notes TEXT);
CREATE TABLE IF NOT EXISTS road_network(
  segment_id TEXT PRIMARY KEY, name TEXT, road_class TEXT, geometry_geojson TEXT,
  crs TEXT DEFAULT 'EPSG:4326', source TEXT, record_status TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS agricultural_statistics(
  stat_id TEXT PRIMARY KEY, geographic_level TEXT NOT NULL, geography_name TEXT NOT NULL,
  state TEXT, district TEXT, mandal TEXT, crop TEXT, variety TEXT, season TEXT,
  reference_period TEXT, cultivated_area_ha REAL, soil_type TEXT, irrigation_source TEXT,
  production_tonnes REAL, source TEXT, record_status TEXT NOT NULL, notes TEXT);
CREATE TABLE IF NOT EXISTS farm_field_observations(
  observation_id TEXT PRIMARY KEY, settlement_id TEXT, crop TEXT, variety TEXT,
  area_acres REAL, soil_type TEXT, irrigation_source TEXT, observed_date TEXT,
  source TEXT, record_status TEXT NOT NULL, notes TEXT);
CREATE TABLE IF NOT EXISTS dataset_inventory(
  dataset_key TEXT PRIMARY KEY, category TEXT NOT NULL, title TEXT NOT NULL,
  table_name TEXT, row_count INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL,
  source TEXT, reference_period TEXT, geographic_level TEXT, imported_at TEXT, notes TEXT);
CREATE TABLE IF NOT EXISTS live_markets(
  market_id TEXT PRIMARY KEY, market_name TEXT NOT NULL, display_name TEXT NOT NULL,
  state TEXT NOT NULL, district TEXT, market_type TEXT, address TEXT,
  latitude REAL, longitude REAL, location_source TEXT, location_url TEXT,
  price_source TEXT, agmarknet_observed_at TEXT);
CREATE TABLE IF NOT EXISTS conversations(
  id TEXT PRIMARY KEY, title TEXT, original_context_json TEXT,
  active_context_json TEXT, latest_recommendation_json TEXT,
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL, last_message_at TEXT);
CREATE TABLE IF NOT EXISTS conversation_messages(
  id TEXT PRIMARY KEY, conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
  role TEXT NOT NULL, content_en TEXT, content_te TEXT,
  message_type TEXT NOT NULL DEFAULT 'text', metadata_json TEXT,
  created_at TEXT NOT NULL);
"""

def connect():
    c = sqlite3.connect(config.SQLITE_PATH)
    c.row_factory = sqlite3.Row
    return c

@contextmanager
def db():
    c = connect()
    try:
        yield c
        c.commit()
    finally:
        c.close()

def _evidence_ok(url, note, by, at) -> bool:
    return bool((url or note) and by and at)


def load_markets_json(raw: list[dict]) -> list[tuple[dict, dict]]:
    """Flatten markets.json. A 'verified' flag is only honoured when evidence + verifier + date are present;
    otherwise it is downgraded to unverified (never trust a bare boolean)."""
    out = []
    for m in raw:
        loc, link = m["location"], m["agmarknet_link"]
        loc_ok = bool(loc.get("verified")) and _evidence_ok(loc.get("evidence_url"), loc.get("evidence_note"), loc.get("verified_by"), loc.get("verified_at"))
        link_ok = bool(link.get("verified")) and _evidence_ok(link.get("evidence_url"), link.get("evidence_note"), link.get("verified_by"), link.get("verified_at"))
        phys = {"market_id": m["market_id"], "market_name": m["market_name"], "state": m["state"], "district": m["district"],
                "address": m["address"], "latitude": loc.get("latitude"), "longitude": loc.get("longitude"),
                "location_source": loc["source"], "location_verified": int(loc_ok),
                "location_evidence_url": loc.get("evidence_url"), "location_evidence_note": loc.get("evidence_note"),
                "location_verified_by": loc.get("verified_by"), "location_verified_at": loc.get("verified_at"),
                "location_note": loc.get("note"), "location_candidate_url": loc.get("candidate_url")}
        lnk = {"market_id": m["market_id"], "agmarknet_market_name": link["market_name"],
               "agmarknet_market_code": link.get("market_code"), "link_verified": int(link_ok),
               "link_evidence_url": link.get("evidence_url"), "link_evidence_note": link.get("evidence_note"),
               "link_verified_by": link.get("verified_by"), "link_verified_at": link.get("verified_at"),
               "link_note": link.get("note")}
        out.append((phys, lnk))
    return out


def init_db():
    with db() as c:
        # reference tables are re-seeded from markets.json each start (schema changed in phase 2)
        cols = [r["name"] for r in c.execute("PRAGMA table_info(markets)")]
        if cols and "location_candidate_url" not in cols:
            c.execute("DROP TABLE markets")  # reference data: re-seeded from markets.json below
        # one stored row per (market, variety, grade, date, source): remove old duplicates, then enforce
        if c.execute("SELECT 1 FROM sqlite_master WHERE name='market_prices'").fetchone():
            c.execute("""DELETE FROM market_prices WHERE id NOT IN (SELECT MIN(id) FROM market_prices
                         GROUP BY market_id, commodity, IFNULL(variety,''), IFNULL(grade,''), reported_date, source)""")
        # migrate legacy empty districts table if missing Telangana dataset columns
        dcols = [r["name"] for r in c.execute("PRAGMA table_info(districts)")]
        if dcols and "name_status" not in dcols:
            c.execute("DROP TABLE districts")
        c.executescript(SCHEMA)
        c.execute("CREATE INDEX IF NOT EXISTS ix_mandals_demo_dist ON mandals_demo(district_id, mandal_name)")
        c.execute("CREATE INDEX IF NOT EXISTS ix_villages_demo_mand ON villages_demo(mandal_id, village_name)")
        c.execute("CREATE INDEX IF NOT EXISTS ix_villages_demo_dist ON villages_demo(district_id)")
        c.execute("CREATE INDEX IF NOT EXISTS ix_settlements_demo_vill ON settlements_demo(village_id, settlement_name)")
        c.execute("CREATE INDEX IF NOT EXISTS ix_obs_demo_geo ON farm_field_observations_demo(district_name, mandal_name, village_name, crop)")
        c.execute("CREATE INDEX IF NOT EXISTS ix_agstats_demo_dc ON agricultural_statistics_demo(district_name, crop)")
        c.execute("CREATE INDEX IF NOT EXISTS ix_mktprices_demo_mc ON market_prices_demo(market_id, commodity)")
        c.execute("CREATE INDEX IF NOT EXISTS ix_routes_demo_dest ON routes_demo(destination_market_id)")
        c.execute("CREATE INDEX IF NOT EXISTS ix_conv_msgs_cid ON conversation_messages(conversation_id, created_at)")
        c.execute("CREATE INDEX IF NOT EXISTS ix_conv_updated ON conversations(last_message_at)")
        c.execute("""CREATE UNIQUE INDEX IF NOT EXISTS ux_price ON market_prices(market_id, commodity,
                     IFNULL(variety,''), IFNULL(grade,''), reported_date, source)""")
        c.execute("""CREATE UNIQUE INDEX IF NOT EXISTS ux_snapshot ON recorded_price_snapshots(
                     snapshot_id, market_name, commodity, IFNULL(variety,''), IFNULL(grade,''), arrival_date)""")
        c.execute("CREATE INDEX IF NOT EXISTS ix_prices_date ON market_prices(reported_date)")
        c.execute("CREATE INDEX IF NOT EXISTS ix_snapshot_state ON recorded_price_snapshots(state, commodity)")
        c.execute("CREATE INDEX IF NOT EXISTS ix_rec_created ON recommendations(created_at)")
        c.execute("CREATE INDEX IF NOT EXISTS ix_route_lookup ON route_estimates(origin_lat, origin_lng, market_id)")
        path = config.BASE / "data" / "markets.json"
        for phys, lnk in load_markets_json(json.loads(path.read_text())):
            c.execute("""INSERT OR REPLACE INTO markets VALUES(:market_id,:market_name,:state,:district,:address,:latitude,
                :longitude,:location_source,:location_verified,:location_evidence_url,:location_evidence_note,
                :location_verified_by,:location_verified_at,:location_note,:location_candidate_url)""", phys)
            c.execute("""INSERT OR REPLACE INTO market_links VALUES(:market_id,:agmarknet_market_name,:agmarknet_market_code,
                :link_verified,:link_evidence_url,:link_evidence_note,:link_verified_by,:link_verified_at,:link_note)""", lnk)
        live_path = config.BASE / "data" / "live_telangana_markets.json"
        if live_path.exists():
            for lm in json.loads(live_path.read_text(encoding="utf-8")):
                c.execute(
                    """INSERT OR REPLACE INTO live_markets
                       (market_id, market_name, display_name, state, district, market_type, address,
                        latitude, longitude, location_source, location_url, price_source, agmarknet_observed_at)
                       VALUES (:market_id,:market_name,:display_name,:state,:district,:market_type,:address,
                               :latitude,:longitude,:location_source,:location_url,:price_source,:agmarknet_observed_at)""",
                    lm,
                )
    from .tools.import_datasets import import_all
    from .tools.import_telangana_dataset import import_telangana_dataset
    from .tools.import_official_geography import import_official_geography
    from .tools.seed_multicrop import seed_multicrop
    from .services.intelligence.sources import seed_source_registry
    import_all(quiet=True)
    import_telangana_dataset(quiet=True)
    import_official_geography(quiet=True)
    seed_multicrop(quiet=True)
    seed_source_registry()


def all_markets() -> list[dict]:
    """Physical market joined to its AGMARKNET link. `verified` is True only if BOTH location and link are verified."""
    with db() as c:
        rows = [dict(r) for r in c.execute("SELECT * FROM markets m JOIN market_links l USING(market_id)")]
    for r in rows:
        r["has_coordinates"] = r["latitude"] is not None and r["longitude"] is not None
        r["verified"] = bool(r["location_verified"] and r["link_verified"] and r["has_coordinates"])
        r["verification_status"] = "verified" if r["verified"] else "unverified"
        notes = []
        if not r["location_verified"]: notes.append("location: " + (r["location_note"] or "not verified"))
        if not r["link_verified"]: notes.append("price link: " + (r["link_note"] or "not verified"))
        r["verification_note"] = "; ".join(notes) or None
    return rows
