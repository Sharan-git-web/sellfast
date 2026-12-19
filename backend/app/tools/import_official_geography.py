"""Transaction-safe, repeatable importer for official Telangana (TGRAC + AGMARKNET) geography.

Run standalone:
  cd backend && .venv/Scripts/python.exe -m app.tools.import_official_geography
"""
from __future__ import annotations
import csv
import json
from pathlib import Path
from .. import config
from ..db import db

OFF_DIR = config.BASE / "data" / "official_telangana"

OFFICIAL_SCHEMA = """
CREATE TABLE IF NOT EXISTS states(
  id TEXT PRIMARY KEY, country TEXT NOT NULL, state_code TEXT NOT NULL,
  name TEXT NOT NULL, name_telugu TEXT, source TEXT,
  verification_status TEXT NOT NULL, last_verified_at TEXT);

CREATE TABLE IF NOT EXISTS districts_official(
  id TEXT PRIMARY KEY, state_id TEXT NOT NULL REFERENCES states(id),
  district_lgd_code TEXT, census_2011_code TEXT, dcode TEXT,
  district_name TEXT NOT NULL, district_telugu TEXT, zone TEXT,
  area_sqkm REAL, population INTEGER, latitude REAL, longitude REAL,
  coordinate_crs TEXT DEFAULT 'EPSG:4326', coordinate_accuracy TEXT,
  source TEXT, verification_status TEXT NOT NULL, last_verified_at TEXT);

CREATE TABLE IF NOT EXISTS mandals_official(
  id TEXT PRIMARY KEY, district_id TEXT NOT NULL REFERENCES districts_official(id),
  district_name TEXT NOT NULL, mandal_code TEXT, mandal_name TEXT NOT NULL,
  mandal_telugu TEXT, mandal_type TEXT, revenue_division TEXT,
  census_2011_code TEXT, population INTEGER, households INTEGER,
  latitude REAL, longitude REAL, coordinate_crs TEXT DEFAULT 'EPSG:4326',
  coordinate_accuracy TEXT, source TEXT, verification_status TEXT NOT NULL,
  last_verified_at TEXT);

CREATE TABLE IF NOT EXISTS villages_official(
  id TEXT PRIMARY KEY, district_id TEXT NOT NULL REFERENCES districts_official(id),
  district_name TEXT NOT NULL, mandal_id TEXT NOT NULL REFERENCES mandals_official(id),
  mandal_name TEXT NOT NULL, village_code TEXT, subdistrict_lgd_code TEXT,
  district_lgd_code TEXT, census_2011_code TEXT, village_name TEXT NOT NULL,
  village_telugu TEXT, village_status TEXT, revenue_division TEXT,
  population INTEGER, households INTEGER, latitude REAL, longitude REAL,
  coordinate_crs TEXT DEFAULT 'EPSG:4326', coordinate_accuracy TEXT,
  source TEXT, verification_status TEXT NOT NULL, last_verified_at TEXT);

CREATE TABLE IF NOT EXISTS official_markets(
  id TEXT PRIMARY KEY, market_name TEXT NOT NULL, market_type TEXT,
  state TEXT NOT NULL, district_id TEXT, district_name TEXT,
  commodities_observed TEXT, latest_arrival_date TEXT,
  latitude REAL, longitude REAL, coordinate_source TEXT,
  coordinate_status TEXT, source TEXT, verification_status TEXT NOT NULL,
  last_verified_at TEXT);
"""


def _read(name: str) -> list[dict]:
    p = OFF_DIR / name
    if not p.exists():
        return []
    with p.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _f(v):
    if v in (None, ""):
        return None
    try:
        return float(v)
    except ValueError:
        return None


def _i(v):
    if v in (None, ""):
        return None
    try:
        return int(float(v))
    except ValueError:
        return None


def import_official_geography(quiet: bool = False) -> dict:
    out: dict = {"totals": {}, "errors": []}
    if not OFF_DIR.exists():
        out["errors"].append("official_telangana directory missing")
        return out

    with db() as c:
        c.executescript(OFFICIAL_SCHEMA)
        c.execute("CREATE INDEX IF NOT EXISTS ix_mand_off_dist ON mandals_official(district_id, mandal_name)")
        c.execute("CREATE INDEX IF NOT EXISTS ix_vill_off_mand ON villages_official(mandal_id, village_name)")
        c.execute("CREATE INDEX IF NOT EXISTS ix_vill_off_dist ON villages_official(district_id)")
        c.execute("CREATE INDEX IF NOT EXISTS ix_vill_off_name ON villages_official(village_name)")
        c.execute("CREATE INDEX IF NOT EXISTS ix_mand_off_name ON mandals_official(mandal_name)")
        c.execute("CREATE INDEX IF NOT EXISTS ix_off_mkt_dist ON official_markets(district_id, market_name)")

        c.executemany(
            """INSERT OR REPLACE INTO states
               (id, country, state_code, name, name_telugu, source, verification_status, last_verified_at)
               VALUES (:id,:country,:state_code,:name,:name_telugu,:source,:verification_status,:last_verified_at)""",
            _read("states.csv"),
        )

        d_rows = [
            {**r, "area_sqkm": _f(r["area_sqkm"]), "population": _i(r["population"]),
             "latitude": _f(r["latitude"]), "longitude": _f(r["longitude"])}
            for r in _read("districts.csv")
        ]
        c.executemany(
            """INSERT OR REPLACE INTO districts_official
               (id, state_id, district_lgd_code, census_2011_code, dcode, district_name, district_telugu,
                zone, area_sqkm, population, latitude, longitude, coordinate_crs, coordinate_accuracy,
                source, verification_status, last_verified_at)
               VALUES (:id,:state_id,:district_lgd_code,:census_2011_code,:dcode,:district_name,:district_telugu,
                       :zone,:area_sqkm,:population,:latitude,:longitude,:coordinate_crs,:coordinate_accuracy,
                       :source,:verification_status,:last_verified_at)""",
            d_rows,
        )

        m_rows = [
            {**r, "population": _i(r["population"]), "households": _i(r["households"]),
             "latitude": _f(r["latitude"]), "longitude": _f(r["longitude"])}
            for r in _read("mandals.csv")
        ]
        c.executemany(
            """INSERT OR REPLACE INTO mandals_official
               (id, district_id, district_name, mandal_code, mandal_name, mandal_telugu, mandal_type,
                revenue_division, census_2011_code, population, households, latitude, longitude,
                coordinate_crs, coordinate_accuracy, source, verification_status, last_verified_at)
               VALUES (:id,:district_id,:district_name,:mandal_code,:mandal_name,:mandal_telugu,:mandal_type,
                       :revenue_division,:census_2011_code,:population,:households,:latitude,:longitude,
                       :coordinate_crs,:coordinate_accuracy,:source,:verification_status,:last_verified_at)""",
            m_rows,
        )

        v_rows = [
            {**r, "population": _i(r["population"]), "households": _i(r["households"]),
             "latitude": _f(r["latitude"]), "longitude": _f(r["longitude"])}
            for r in _read("villages.csv")
        ]
        c.executemany(
            """INSERT OR REPLACE INTO villages_official
               (id, district_id, district_name, mandal_id, mandal_name, village_code, subdistrict_lgd_code,
                district_lgd_code, census_2011_code, village_name, village_telugu, village_status,
                revenue_division, population, households, latitude, longitude, coordinate_crs,
                coordinate_accuracy, source, verification_status, last_verified_at)
               VALUES (:id,:district_id,:district_name,:mandal_id,:mandal_name,:village_code,:subdistrict_lgd_code,
                       :district_lgd_code,:census_2011_code,:village_name,:village_telugu,:village_status,
                       :revenue_division,:population,:households,:latitude,:longitude,:coordinate_crs,
                       :coordinate_accuracy,:source,:verification_status,:last_verified_at)""",
            v_rows,
        )

        om_rows = [
            {**r, "latitude": _f(r["latitude"]), "longitude": _f(r["longitude"])}
            for r in _read("official_markets.csv")
        ]
        c.executemany(
            """INSERT OR REPLACE INTO official_markets
               (id, market_name, market_type, state, district_id, district_name, commodities_observed,
                latest_arrival_date, latitude, longitude, coordinate_source, coordinate_status,
                source, verification_status, last_verified_at)
               VALUES (:id,:market_name,:market_type,:state,:district_id,:district_name,:commodities_observed,
                       :latest_arrival_date,:latitude,:longitude,:coordinate_source,:coordinate_status,
                       :source,:verification_status,:last_verified_at)""",
            om_rows,
        )

        for t in ("states", "districts_official", "mandals_official", "villages_official", "official_markets"):
            out["totals"][t] = c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]

    if not quiet:
        print(json.dumps(out, indent=2))
    return out


if __name__ == "__main__":
    import_official_geography(quiet=False)
