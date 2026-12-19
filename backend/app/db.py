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
        c.executescript(SCHEMA)
        c.execute("""CREATE UNIQUE INDEX IF NOT EXISTS ux_price ON market_prices(market_id, commodity,
                     IFNULL(variety,''), IFNULL(grade,''), reported_date, source)""")
        path = config.BASE / "data" / "markets.json"
        for phys, lnk in load_markets_json(json.loads(path.read_text())):
            c.execute("""INSERT OR REPLACE INTO markets VALUES(:market_id,:market_name,:state,:district,:address,:latitude,
                :longitude,:location_source,:location_verified,:location_evidence_url,:location_evidence_note,
                :location_verified_by,:location_verified_at,:location_note,:location_candidate_url)""", phys)
            c.execute("""INSERT OR REPLACE INTO market_links VALUES(:market_id,:agmarknet_market_name,:agmarknet_market_code,
                :link_verified,:link_evidence_url,:link_evidence_note,:link_verified_by,:link_verified_at,:link_note)""", lnk)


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
