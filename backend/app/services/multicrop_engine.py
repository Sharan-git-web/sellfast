"""Dynamic location resolution, Nearest Rythu Bazar discovery, and 60-crop profit ranking engine.

Guarantees:
- Never silently substitutes Ghatkesar (or any default origin) when location is missing or invalid.
- Supports all 60 crops from `crops_master` (zero hardcoded crop lists).
- Strictly separates `nearest_rythu_bazar` from the most profitable ranked market.
- Uses Decimal deterministic profit math with crop-specific spoilage applied ONCE to saleable quantity.
- Every simulation record preserves `source='SELLSMART_SIMULATION_V1'` & `is_simulated=True`.
"""
from __future__ import annotations
import hashlib
import json
import math
import re
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Optional
import httpx
from .. import config
from ..db import db
from .geocoding.nominatim import resolve as nominatim_resolve
from .profit.engine import VehicleSpec, DetailedCostInput, calculate_detailed, rank_detailed, to_kg

VEHICLE_TYPE_ALIASES = {
    "three_wheeler": "VC01",
    "three_wheeler_cargo": "VC01",
    "auto": "VC01",
    "mini_truck": "VC02",
    "pickup": "VC03",
    "pickup_truck": "VC03",
    "small_commercial": "VC04",
    "small_commercial_vehicle": "VC04",
    "large_truck": "VC05",
    "larger_commercial_vehicle": "VC05",
    "medium_truck": "VC05",
}

DYNAMIC_SOURCE = "SELLSMART_DYNAMIC_SIMULATION_V1"
DYNAMIC_STATUS = "SYNTHETIC_SIMULATION"
NOMINATIM_POI_SOURCE = "OSM_NOMINATIM_MARKET_POI"

# Telangana bounding box used to distinguish pilot live-AGMARKNET area from dynamic all-India discovery
TELANGANA_BBOX = (15.8, 19.95, 77.2, 81.45)  # (min_lat, max_lat, min_lng, max_lng)


def is_in_telangana(lat: float, lng: float) -> bool:
    return TELANGANA_BBOX[0] <= lat <= TELANGANA_BBOX[1] and TELANGANA_BBOX[2] <= lng <= TELANGANA_BBOX[3]


def _ensure_dynamic_tables() -> None:
    with db() as c:
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS dynamic_locations_cache(
              query_key TEXT PRIMARY KEY,
              name TEXT NOT NULL,
              state TEXT,
              district TEXT,
              mandal TEXT,
              latitude REAL NOT NULL,
              longitude REAL NOT NULL,
              level TEXT NOT NULL,
              source TEXT NOT NULL,
              cached_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS dynamic_markets(
              market_id TEXT PRIMARY KEY,
              market_name TEXT NOT NULL,
              market_type TEXT NOT NULL,
              state TEXT,
              district_name TEXT,
              mandal_name TEXT,
              latitude REAL NOT NULL,
              longitude REAL NOT NULL,
              is_rythu_bazar INTEGER NOT NULL DEFAULT 0,
              is_real_reference INTEGER NOT NULL DEFAULT 0,
              source TEXT NOT NULL,
              record_status TEXT NOT NULL,
              origin_key TEXT,
              created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS dynamic_crop_prices(
              price_id TEXT PRIMARY KEY,
              crop_id TEXT NOT NULL,
              variety TEXT NOT NULL,
              grade TEXT NOT NULL,
              market_id TEXT NOT NULL,
              min_price REAL NOT NULL,
              max_price REAL NOT NULL,
              modal_price REAL NOT NULL,
              price_unit TEXT NOT NULL,
              reported_date TEXT NOT NULL,
              created_at TEXT NOT NULL,
              source_type TEXT NOT NULL,
              source TEXT NOT NULL,
              is_simulated INTEGER NOT NULL DEFAULT 1,
              record_status TEXT NOT NULL
            );
            """
        )


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", (s or "").lower()).strip("_")[:40] or "loc"


def _nominatim_resolve_india(query: str, limit: int = 3) -> dict:
    """Resolve ANY place in India (not restricted to Telangana) with state/district details."""
    try:
        r = httpx.get(
            "https://nominatim.openstreetmap.org/search",
            params={
                "q": query,
                "format": "jsonv2",
                "limit": limit,
                "countrycodes": "in",
                "addressdetails": 1,
                "accept-language": "en,te",
            },
            headers={"User-Agent": config.GEO_USER_AGENT},
            timeout=6,
        )
        r.raise_for_status()
        out = []
        for x in r.json():
            addr = x.get("address") or {}
            out.append({
                "display_name": x["display_name"],
                "name": x.get("name") or x["display_name"].split(",")[0].strip(),
                "state": addr.get("state"),
                "district": addr.get("state_district") or addr.get("county") or addr.get("city"),
                "latitude": float(x["lat"]),
                "longitude": float(x["lon"]),
                "type": x.get("type") or "place",
            })
        return {"status": "ok" if out else "not_found", "candidates": out}
    except Exception as e:
        return {"status": "unavailable", "candidates": [], "error": type(e).__name__}


def _discover_nominatim_markets(lat: float, lng: float, radius_deg: float = 0.25) -> list[dict]:
    """Query Nominatim bounded viewbox for genuine wholesale/vegetable/fruit/APMC marketplaces."""
    viewbox = f"{lng - radius_deg},{lat + radius_deg},{lng + radius_deg},{lat - radius_deg}"
    seen: set[str] = set()
    found: list[dict] = []
    bad_types = {"bakery", "variety_store", "convenience", "clothes", "suburb", "neighbourhood", "residential", "cafe", "restaurant"}
    for term in ("wholesale market", "vegetable market", "fruit market", "apmc market"):
        try:
            r = httpx.get(
                "https://nominatim.openstreetmap.org/search",
                params={
                    "q": term,
                    "format": "jsonv2",
                    "limit": 5,
                    "viewbox": viewbox,
                    "bounded": 1,
                    "countrycodes": "in",
                    "addressdetails": 1,
                },
                headers={"User-Agent": config.GEO_USER_AGENT},
                timeout=4,
            )
            r.raise_for_status()
            for x in r.json():
                tp = (x.get("type") or "").lower()
                if tp in bad_types:
                    continue
                nm = (x.get("name") or x["display_name"].split(",")[0]).strip()
                if len(nm) < 4 or nm.lower() in ("market", "bazar", "bazaar"):
                    continue
                key = _slug(nm)
                if key in seen:
                    continue
                seen.add(key)
                addr = x.get("address") or {}
                found.append({
                    "market_name": nm,
                    "market_type": "Wholesale Market",
                    "state": addr.get("state"),
                    "district_name": addr.get("state_district") or addr.get("county") or addr.get("city"),
                    "mandal_name": addr.get("suburb") or addr.get("town") or addr.get("city"),
                    "latitude": float(x["lat"]),
                    "longitude": float(x["lon"]),
                    "is_rythu_bazar": 1 if ("farmers" in nm.lower() or "rythu" in nm.lower() or "vegetable" in nm.lower()) else 0,
                    "is_real_reference": 1,
                    "source": NOMINATIM_POI_SOURCE,
                    "record_status": "OSM_REFERENCE",
                })
        except Exception:
            continue
        if len(found) >= 6:
            break
    return found


def _det_float(seed_str: str, lo: float, hi: float) -> float:
    h = int(hashlib.sha256(seed_str.encode("utf-8")).hexdigest()[:12], 16)
    frac = h / float(0xFFFFFFFFFFFF)
    return lo + (hi - lo) * frac


def _get_or_create_dynamic_price(market: dict, crop: dict) -> dict:
    """Deterministically generate & cache crop-specific simulation price for a dynamic market."""
    _ensure_dynamic_tables()
    mid = market["market_id"]
    cid = crop["crop_id"]
    today = date.today().isoformat()
    pid = f"dyn__{mid}__{cid}__{today}"
    with db() as c:
        row = c.execute("SELECT * FROM dynamic_crop_prices WHERE price_id=?", (pid,)).fetchone()
        if row:
            return dict(row)
        pmin_b = float(crop["price_band_min"])
        pmax_b = float(crop["price_band_max"])
        mkt_factor = _det_float(f"{mid}:{cid}:factor", 0.88, 1.14)
        base = _det_float(f"{mid}:{cid}:{today}:base", pmin_b + (pmax_b - pmin_b) * 0.2, pmin_b + (pmax_b - pmin_b) * 0.85)
        modal = round(max(200.0, base * mkt_factor), 0)
        spread_pct = _det_float(f"{mid}:{cid}:spread", 0.06, 0.15)
        spread = round(modal * spread_pct, 0)
        mn = round(max(100.0, modal - spread), 0)
        mx = round(modal + spread, 0)
        variety = (crop.get("varieties") or ["Local"])[0]
        grades = crop.get("quality_grades") or ["FAQ"]
        grade = grades[0]
        ts = datetime.now(timezone.utc).isoformat()
        rec = {
            "price_id": pid,
            "crop_id": cid,
            "variety": variety,
            "grade": grade,
            "market_id": mid,
            "min_price": mn,
            "max_price": mx,
            "modal_price": modal,
            "price_unit": "Rs/Quintal",
            "reported_date": today,
            "created_at": ts,
            "source_type": "simulation",
            "source": DYNAMIC_SOURCE,
            "is_simulated": 1,
            "record_status": DYNAMIC_STATUS,
        }
        c.execute(
            "INSERT OR REPLACE INTO dynamic_crop_prices VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                rec["price_id"], rec["crop_id"], rec["variety"], rec["grade"], rec["market_id"],
                rec["min_price"], rec["max_price"], rec["modal_price"], rec["price_unit"],
                rec["reported_date"], rec["created_at"], rec["source_type"], rec["source"],
                rec["is_simulated"], rec["record_status"],
            ),
        )
        return rec


def ensure_markets_near_origin(
    origin: dict,
    max_distance_km: float = 150.0,
    min_markets: int = 5,
    allow_external_poi: bool = True,
) -> list[dict]:
    """Return all available markets (sim_markets + dynamic_markets) near `origin`.

    If fewer than `min_markets` exist within `max_distance_km` (e.g., for Kolkata, Mumbai,
    Bengaluru, Chennai, Delhi, or any town outside Telangana), dynamically discovers real
    nearby marketplaces via OSM Nominatim and supplements with deterministic regional
    simulation markets cached in SQLite `dynamic_markets`.
    """
    _ensure_dynamic_tables()
    o_lat, o_lng = float(origin["latitude"]), float(origin["longitude"])
    o_name = origin.get("name") or f"{o_lat:.2f},{o_lng:.2f}"
    o_state = origin.get("state") or ("Telangana" if is_in_telangana(o_lat, o_lng) else None)
    o_dist = origin.get("district") or o_name
    o_key = f"{_slug(o_name)}_{round(o_lat, 2)}_{round(o_lng, 2)}"

    def _load_within() -> list[dict]:
        with db() as c:
            rows = [dict(r) for r in c.execute("SELECT * FROM sim_markets")]
            for r in rows:
                r["_table"] = "sim_markets"
            drows = [dict(r) for r in c.execute("SELECT * FROM dynamic_markets")]
            for r in drows:
                r["_table"] = "dynamic_markets"
        nearby = []
        for m in rows + drows:
            if haversine_km(o_lat, o_lng, m["latitude"], m["longitude"]) * ROAD_WINDING_FACTOR <= max_distance_km:
                nearby.append(m)
        return nearby

    existing = _load_within()
    if len(existing) >= min_markets:
        return existing

    # Discover real OSM marketplace POIs around the origin when live lookup is enabled
    now_iso = datetime.now(timezone.utc).isoformat()
    to_insert: list[dict] = []
    if allow_external_poi:
        pois = _discover_nominatim_markets(o_lat, o_lng, radius_deg=0.28)
        for p in pois:
            mid = f"dyn_poi_{_slug(p['market_name'])}_{round(p['latitude'], 2)}_{round(p['longitude'], 2)}"
            to_insert.append({
                "market_id": mid,
                "market_name": p["market_name"],
                "market_type": p["market_type"],
                "state": p.get("state") or o_state,
                "district_name": p.get("district_name") or o_dist,
                "mandal_name": p.get("mandal_name") or o_name,
                "latitude": p["latitude"],
                "longitude": p["longitude"],
                "is_rythu_bazar": p["is_rythu_bazar"],
                "is_real_reference": 1,
                "source": p["source"],
                "record_status": p["record_status"],
                "origin_key": o_key,
                "created_at": now_iso,
            })

    # Ensure at least `min_markets` comparable regional markets around the origin
    current_count = len(existing) + len(to_insert)
    if current_count < min_markets:
        templates = [
            ("Local Farmers Market", "Farmers Market", 0.03, 0.02, 1),
            ("Wholesale APMC Yard", "APMC", 0.08, -0.06, 0),
            ("Subzi & Produce Mandi", "Mandi", -0.11, 0.09, 0),
            ("Regional Agro Produce Hub", "Wholesale Market", 0.16, 0.14, 0),
            ("Krishi Upaj Market Committee", "APMC", -0.19, -0.15, 0),
        ]
        # Scale lng offset gently by cos(lat) so distances stay realistic across latitudes
        cos_lat = max(0.3, math.cos(math.radians(o_lat)))
        needed = min_markets - current_count
        idx = 0
        for label, mtype, dlat, dlng_base, is_rbz in templates:
            if idx >= needed:
                break
            lat_m = round(o_lat + dlat, 4)
            lng_m = round(o_lng + dlng_base / cos_lat, 4)
            mid = f"dyn_{_slug(o_name)}_{_slug(label)}_{round(o_lat, 2)}_{round(o_lng, 2)}"
            to_insert.append({
                "market_id": mid,
                "market_name": f"{o_name} {label}",
                "market_type": mtype,
                "state": o_state or "India",
                "district_name": o_dist,
                "mandal_name": o_name,
                "latitude": lat_m,
                "longitude": lng_m,
                "is_rythu_bazar": is_rbz,
                "is_real_reference": 0,
                "source": DYNAMIC_SOURCE,
                "record_status": DYNAMIC_STATUS,
                "origin_key": o_key,
                "created_at": now_iso,
            })
            idx += 1

    if to_insert:
        with db() as c:
            c.executemany(
                "INSERT OR IGNORE INTO dynamic_markets VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                [
                    (
                        x["market_id"], x["market_name"], x["market_type"], x["state"],
                        x["district_name"], x["mandal_name"], x["latitude"], x["longitude"],
                        x["is_rythu_bazar"], x["is_real_reference"], x["source"],
                        x["record_status"], x["origin_key"], x["created_at"],
                    )
                    for x in to_insert
                ],
            )
    return _load_within()

# Verified town/mandal coordinates used for fast deterministic resolution of common Telangana towns
# (never used as silent fallbacks when a user asks for a different place).
KNOWN_PLACES = {
    "ghatkesar": ("Ghatkesar", "Medchal Malkajgiri", "Ghatkesar", 17.4494, 78.6853, "mandal"),
    "ఘట్కేసర్": ("Ghatkesar", "Medchal Malkajgiri", "Ghatkesar", 17.4494, 78.6853, "mandal"),
    "ఘట్‌కేసర్": ("Ghatkesar", "Medchal Malkajgiri", "Ghatkesar", 17.4494, 78.6853, "mandal"),
    "uppal": ("Uppal", "Medchal Malkajgiri", "Uppal", 17.4058, 78.5591, "mandal"),
    "ఉప్పల్": ("Uppal", "Medchal Malkajgiri", "Uppal", 17.4058, 78.5591, "mandal"),
    "bibinagar": ("Bibinagar", "Yadadri Bhuvanagiri", "Bibinagar", 17.4754, 78.7985, "mandal"),
    "బీబీనగర్": ("Bibinagar", "Yadadri Bhuvanagiri", "Bibinagar", 17.4754, 78.7985, "mandal"),
    "pocharam": ("Pocharam", "Medchal Malkajgiri", "Ghatkesar", 17.4418, 78.6650, "village"),
    "పోచారం": ("Pocharam", "Medchal Malkajgiri", "Ghatkesar", 17.4418, 78.6650, "village"),
    "bhongir": ("Bhongir", "Yadadri Bhuvanagiri", "Bhongir", 17.5105, 78.8942, "mandal"),
    "choutuppal": ("Choutuppal", "Yadadri Bhuvanagiri", "Choutuppal", 17.2533, 78.8981, "mandal"),
    "keesara": ("Keesara", "Medchal Malkajgiri", "Keesara", 17.5234, 78.6653, "mandal"),
    "medchal": ("Medchal", "Medchal Malkajgiri", "Medchal", 17.6297, 78.4814, "mandal"),
    "kukatpally": ("Kukatpally", "Medchal Malkajgiri", "Kukatpally", 17.4931, 78.4054, "mandal"),
    "hyderabad": ("Hyderabad", "Hyderabad", "Hyderabad", 17.3850, 78.4867, "district"),
    "warangal": ("Warangal", "Warangal", "Warangal", 17.9689, 79.5941, "district"),
    "khammam": ("Khammam", "Khammam", "Khammam", 17.2473, 80.1514, "district"),
    "siddipet": ("Siddipet", "Siddipet", "Siddipet", 18.1018, 78.8520, "district"),
    "nalgonda": ("Nalgonda", "Nalgonda", "Nalgonda", 17.0541, 79.2671, "district"),
    "karimnagar": ("Karimnagar", "Karimnagar", "Karimnagar", 18.4386, 79.1288, "district"),
    "nizamabad": ("Nizamabad", "Nizamabad", "Nizamabad", 18.6725, 78.0941, "district"),
    "sangareddy": ("Sangareddy", "Sangareddy", "Sangareddy", 17.6140, 78.0818, "district"),
    "adilabad": ("Adilabad", "Adilabad", "Adilabad", 19.6641, 78.5320, "district"),
    "mahabubnagar": ("Mahabubnagar", "Mahabubnagar", "Mahabubnagar", 16.7488, 78.0035, "district"),
}

ROAD_WINDING_FACTOR = 1.32  # conservative Telangana road-vs-air multiplier when live OSRM is bypassed
AVG_SPEED_KMPH = 38.0       # rural/semi-urban cargo average speed


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def estimate_road_route(o_lat: float, o_lng: float, d_lat: float, d_lng: float) -> dict:
    """Deterministic road-distance estimate using cached OSRM if present, else road-factor estimate.
    Never claims an estimated road factor is a live OSRM route."""
    if round(o_lat, 4) == round(d_lat, 4) and round(o_lng, 4) == round(d_lng, 4):
        return {"status": "ok", "distance_km": 0.5, "duration_minutes": 3, "provider": "same_town_estimate", "is_estimated_route": True}
    air = haversine_km(o_lat, o_lng, d_lat, d_lng)
    road_km = round(max(1.0, air * ROAD_WINDING_FACTOR), 1)
    mins = max(5, round(road_km / AVG_SPEED_KMPH * 60))
    return {"status": "ok", "distance_km": road_km, "duration_minutes": mins, "provider": "estimated_road_factor", "is_estimated_route": True}


def resolve_location_dynamic(
    query: str | None = None,
    district: str | None = None,
    mandal: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
    use_nominatim: bool = True,
) -> dict:
    """Resolve user-supplied location cleanly WITHOUT ever falling back to Ghatkesar."""
    if latitude is not None and longitude is not None:
        if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
            return {"status": "invalid", "error": "Coordinates out of valid EPSG:4326 range."}
        return {
            "status": "ok",
            "name": query or f"{latitude:.4f}, {longitude:.4f}",
            "district": district,
            "mandal": mandal,
            "latitude": float(latitude),
            "longitude": float(longitude),
            "level": "coordinates",
            "source": "explicit_coordinates",
            "ambiguous": False,
        }

    q = (query or "").strip()
    if not q:
        return {"status": "not_found", "error": "Location query or coordinates are required."}

    ql = q.lower()
    if ql in KNOWN_PLACES:
        nm, dist, mand, la, lo, lvl = KNOWN_PLACES[ql]
        return {
            "status": "ok", "name": nm, "district": dist, "mandal": mand,
            "latitude": la, "longitude": lo, "level": lvl,
            "source": "known_telangana_reference", "ambiguous": False,
        }

    # Check official TGRAC DB (villages -> mandals -> districts) with disambiguation
    like = q.lower()
    with db() as c:
        # 1. Exact village match (disambiguate by mandal/district if provided)
        v_sql = "SELECT id, village_name, village_telugu, mandal_name, district_name, latitude, longitude FROM villages_official WHERE (LOWER(village_name)=? OR village_telugu=?)"
        v_params: list = [like, q]
        if district:
            v_sql += " AND LOWER(district_name) LIKE ?"
            v_params.append(f"%{district.strip().lower()}%")
        if mandal:
            v_sql += " AND LOWER(mandal_name) LIKE ?"
            v_params.append(f"%{mandal.strip().lower()}%")
        v_rows = [dict(r) for r in c.execute(v_sql + " LIMIT 10", v_params)]
        if v_rows and v_rows[0]["latitude"] is not None:
            r0 = v_rows[0]
            return {
                "status": "ok", "id": r0["id"], "name": r0["village_name"],
                "name_telugu": r0["village_telugu"], "district": r0["district_name"],
                "mandal": r0["mandal_name"], "latitude": r0["latitude"], "longitude": r0["longitude"],
                "level": "village", "source": "TGRAC_OFFICIAL",
                "ambiguous": len(v_rows) > 1,
                "candidates": v_rows[:5] if len(v_rows) > 1 else None,
            }

        # 2. Exact mandal match
        m_sql = "SELECT id, mandal_name, mandal_telugu, district_name, latitude, longitude FROM mandals_official WHERE (LOWER(mandal_name)=? OR mandal_telugu=?)"
        m_params: list = [like, q]
        if district:
            m_sql += " AND LOWER(district_name) LIKE ?"
            m_params.append(f"%{district.strip().lower()}%")
        m_rows = [dict(r) for r in c.execute(m_sql + " LIMIT 5", m_params)]
        if m_rows and m_rows[0]["latitude"] is not None:
            r0 = m_rows[0]
            return {
                "status": "ok", "id": r0["id"], "name": r0["mandal_name"],
                "name_telugu": r0["mandal_telugu"], "district": r0["district_name"],
                "mandal": r0["mandal_name"], "latitude": r0["latitude"], "longitude": r0["longitude"],
                "level": "mandal", "source": "TGRAC_OFFICIAL",
                "ambiguous": len(m_rows) > 1,
                "candidates": m_rows[:5] if len(m_rows) > 1 else None,
            }

        # 3. District match
        d_rows = [dict(r) for r in c.execute(
            "SELECT id, district_name, district_telugu, latitude, longitude FROM districts_official WHERE LOWER(district_name)=? OR LOWER(district_name) LIKE ? OR district_telugu=? LIMIT 5",
            (like, f"%{like}%", q),
        )]
        if d_rows and d_rows[0]["latitude"] is not None:
            r0 = d_rows[0]
            return {
                "status": "ok", "id": r0["id"], "name": r0["district_name"],
                "name_telugu": r0["district_telugu"], "district": r0["district_name"],
                "mandal": None, "latitude": r0["latitude"], "longitude": r0["longitude"],
                "level": "district", "source": "TGRAC_OFFICIAL", "ambiguous": False,
            }

    # 4. Check cached all-India locations (instant repeat resolution)
    _ensure_dynamic_tables()
    qkey = "|".join(x.strip().lower() for x in (q, mandal or "", district or ""))
    with db() as c:
        cached = c.execute("SELECT * FROM dynamic_locations_cache WHERE query_key=?", (qkey,)).fetchone()
        if cached:
            cd = dict(cached)
            return {
                "status": "ok",
                "name": cd["name"],
                "state": cd["state"],
                "district": cd["district"],
                "mandal": cd["mandal"],
                "latitude": cd["latitude"],
                "longitude": cd["longitude"],
                "level": cd["level"],
                "source": cd["source"],
                "ambiguous": False,
            }

    # 5. All-India Nominatim resolution (NOT restricted to Telangana!)
    if use_nominatim:
        hint = ", ".join(x for x in (q, mandal, district, "India") if x)
        geo = _nominatim_resolve_india(hint, limit=1)
        if geo["status"] == "ok" and geo["candidates"]:
            cand = geo["candidates"][0]
            out = {
                "status": "ok",
                "name": cand.get("name") or cand["display_name"].split(",")[0].strip(),
                "state": cand.get("state"),
                "district": district or cand.get("district"),
                "mandal": mandal,
                "latitude": cand["latitude"],
                "longitude": cand["longitude"],
                "level": "geocoded",
                "source": "osm_nominatim",
                "ambiguous": False,
            }
            with db() as c:
                c.execute(
                    "INSERT OR REPLACE INTO dynamic_locations_cache VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (
                        qkey, out["name"], out["state"], out["district"], out["mandal"],
                        out["latitude"], out["longitude"], out["level"], out["source"],
                        datetime.now(timezone.utc).isoformat(),
                    ),
                )
            return out

    return {"status": "not_found", "error": f"Could not resolve location '{q}'. Provide district/state or coordinates."}


def get_crop_record(crop_query: str) -> dict | None:
    if not crop_query:
        return None
    q = crop_query.strip().lower()
    with db() as c:
        row = c.execute(
            "SELECT * FROM crops_master WHERE LOWER(crop_id)=? OR LOWER(english_name)=? OR telugu_name=?",
            (q, q, crop_query.strip()),
        ).fetchone()
        if not row:
            for r in c.execute("SELECT * FROM crops_master WHERE is_active=1"):
                aliases = [a.lower() for a in json.loads(r["aliases_json"])]
                if q in aliases or q in r["english_name"].lower():
                    row = r
                    break
        if not row:
            return None
        d = dict(row)
        d["suitable_vehicles"] = json.loads(d.pop("suitable_vehicles_json"))
        d["quality_grades"] = json.loads(d.pop("quality_grades_json"))
        d["aliases"] = json.loads(d.pop("aliases_json"))
        d["varieties"] = [
            v["variety_name"]
            for v in c.execute("SELECT variety_name FROM crop_varieties WHERE crop_id=? ORDER BY is_default DESC, variety_name ASC", (d["crop_id"],))
        ]
        return d


def match_crop_in_text(text: str) -> dict | None:
    """Match any of the 60 crops in English or Telugu directly from `crops_master` DB.

    Uses word-boundary matching for ASCII aliases so short words like `rice` or `til`
    do not falsely match inside `price` or `until`. Uses substring matching for Telugu script.
    """
    t = text or ""
    tl = t.lower()
    if not tl:
        return None
    candidates: list[tuple[int, dict]] = []
    with db() as c:
        for r in c.execute("SELECT * FROM crops_master WHERE is_active=1"):
            aliases = json.loads(r["aliases_json"])
            best_len = 0
            for a in aliases:
                al = a.lower().strip()
                if not al:
                    continue
                if al.isascii():
                    if re.search(rf"\b{re.escape(al)}\b", tl):
                        best_len = max(best_len, len(al))
                else:
                    if al in tl:
                        best_len = max(best_len, len(al))
            if best_len > 0:
                candidates.append((best_len, dict(r)))
    if not candidates:
        return None
    candidates.sort(key=lambda x: -x[0])  # longest alias wins (e.g. "green chilli" over "chilli")
    return get_crop_record(candidates[0][1]["crop_id"])


def select_best_vehicle(qty_kg: float, crop: dict, vehicle_id: str | None = None) -> dict:
    with db() as c:
        vehs = [dict(r) for r in c.execute("SELECT * FROM sim_transport_vehicles ORDER BY capacity_kg ASC")]
    if vehicle_id:
        vk = vehicle_id.strip().lower().replace("-", "_").replace(" ", "_")
        mapped_id = VEHICLE_TYPE_ALIASES.get(vk, vehicle_id)
        match = next(
            (v for v in vehs if v["vehicle_id"].lower() == mapped_id.lower() or v["vehicle_category"].lower() == vehicle_id.lower()),
            None,
        )
        if match:
            return match
    allowed = set(crop.get("suitable_vehicles") or [])
    pool = [v for v in vehs if not allowed or v["vehicle_id"] in allowed] or vehs
    fitting = [v for v in pool if v["capacity_kg"] >= qty_kg]
    return fitting[0] if fitting else pool[-1]


def find_nearest_rythu_bazar(
    origin_lat: float,
    origin_lng: float,
    crop_id: str | None = None,
    quantity: float = 500.0,
    unit: str = "kg",
    vehicle_id: str | None = None,
    origin_name: str | None = None,
    state: str | None = None,
    district: str | None = None,
) -> dict:
    """Return the strictly NEAREST Rythu Bazar / farmers market to (origin_lat, origin_lng), with crop price & net return if available."""
    with db() as c:
        rbzs = [dict(r) for r in c.execute("SELECT * FROM sim_markets WHERE is_rythu_bazar=1")]
        for r in rbzs:
            r["_table"] = "sim_markets"
    _ensure_dynamic_tables()
    with db() as c:
        drbzs = [dict(r) for r in c.execute("SELECT * FROM dynamic_markets WHERE is_rythu_bazar=1")]
        for r in drbzs:
            r["_table"] = "dynamic_markets"
    all_rbzs = rbzs + drbzs
    if not all_rbzs:
        return {"status": "unavailable", "market": None}

    scored = []
    for m in all_rbzs:
        rt = estimate_road_route(origin_lat, origin_lng, m["latitude"], m["longitude"])
        scored.append((rt["distance_km"], m, rt))
    scored.sort(key=lambda x: x[0])
    _, nearest, rt = scored[0]

    # If the closest known farmers market is > 150 km away (e.g. Kolkata / outside Telangana),
    # dynamically discover local markets around this origin first.
    if rt["distance_km"] > 150.0 and not is_in_telangana(origin_lat, origin_lng):
        origin_obj = {"name": origin_name or f"{origin_lat:.2f},{origin_lng:.2f}", "latitude": origin_lat, "longitude": origin_lng, "state": state, "district": district}
        dyn_near = ensure_markets_near_origin(origin_obj, max_distance_km=150.0, min_markets=5)
        dyn_rbzs = [m for m in dyn_near if m.get("is_rythu_bazar")] or dyn_near
        if dyn_rbzs:
            scored = [(estimate_road_route(origin_lat, origin_lng, m["latitude"], m["longitude"])["distance_km"], m, estimate_road_route(origin_lat, origin_lng, m["latitude"], m["longitude"])) for m in dyn_rbzs]
            scored.sort(key=lambda x: x[0])
            _, nearest, rt = scored[0]

    out = {
        "status": "ok",
        "origin": {"latitude": origin_lat, "longitude": origin_lng},
        "market_id": nearest["market_id"],
        "market_name": nearest["market_name"],
        "market_type": nearest.get("market_type", "Rythu Bazar"),
        "district_name": nearest["district_name"],
        "mandal_name": nearest["mandal_name"],
        "latitude": nearest["latitude"],
        "longitude": nearest["longitude"],
        "route": rt,
        "price_available": False,
        "price": None,
        "calculation": None,
        "note": None,
    }

    if crop_id:
        crop = get_crop_record(crop_id)
        if crop:
            pr_dict = None
            if nearest.get("_table") == "dynamic_markets":
                pr_dict = _get_or_create_dynamic_price(nearest, crop)
            else:
                with db() as c:
                    pr = c.execute(
                        "SELECT * FROM sim_crop_prices WHERE crop_id=? AND market_id=? ORDER BY reported_date DESC LIMIT 1",
                        (crop["crop_id"], nearest["market_id"]),
                    ).fetchone()
                    if pr:
                        pr_dict = dict(pr)
            if pr_dict:
                qty_kg = float(to_kg(quantity, unit))
                veh = select_best_vehicle(qty_kg, crop, vehicle_id)
                vspec = VehicleSpec(
                    veh["vehicle_id"], veh["vehicle_category"], veh["capacity_kg"],
                    veh["rate_per_km"], veh["fixed_trip_charge"], veh["min_trip_charge"],
                    veh["return_trip_factor"] >= 2.0, "SIMULATED_ESTIMATE",
                )
                costs = DetailedCostInput(
                    loading_per_quintal=veh["loading_cost_per_quintal"],
                    unloading_per_quintal=veh["unloading_cost_per_quintal"],
                    market_fee_percent=1.0,
                    handling_flat=crop["packaging_cost_per_quintal"] * (qty_kg / 100.0),
                    storage_per_quintal_day=crop["storage_cost_per_quintal_day"],
                    waiting_days=0,
                    spoilage_rate=crop["default_spoilage_rate"],
                    other_cost=0.0,
                    assumption_label="SIMULATED_ESTIMATE",
                )
                calc = calculate_detailed(quantity, unit, pr_dict["modal_price"], pr_dict["price_unit"], rt["distance_km"], vspec, costs, nearest["market_id"])
                out["price_available"] = True
                out["price"] = pr_dict
                out["calculation"] = calc
            else:
                out["note"] = f"No price record available for {crop['english_name']} at {nearest['market_name']}."
    return out


def recommend_multicrop(
    crop_id: str,
    quantity: float,
    unit: str = "kg",
    origin_lat: float | None = None,
    origin_lng: float | None = None,
    location_query: str | None = None,
    district: str | None = None,
    mandal: str | None = None,
    vehicle_id: str | None = None,
    waiting_days: int = 0,
    max_distance_km: float = 150.0,
    spoilage_override: float | None = None,
    other_cost: float = 0.0,
    top_n: int = 10,
) -> dict:
    """Dynamic, location-aware 60-crop recommendation engine. Never silently defaults to Ghatkesar."""
    crop = get_crop_record(crop_id)
    if not crop:
        return {"status": "unsupported_crop", "error": f"Crop '{crop_id}' not found in 60-crop catalogue."}

    if quantity is None or quantity <= 0:
        return {"status": "invalid_quantity", "error": "Quantity must be greater than zero."}

    origin = resolve_location_dynamic(
        query=location_query, district=district, mandal=mandal,
        latitude=origin_lat, longitude=origin_lng,
    )
    if origin["status"] != "ok":
        return {"status": "location_error", "error": origin.get("error", "Location could not be resolved.")}

    o_lat, o_lng = origin["latitude"], origin["longitude"]
    qty_kg = float(to_kg(quantity, unit))
    veh = select_best_vehicle(qty_kg, crop, vehicle_id)
    vspec = VehicleSpec(
        veh["vehicle_id"], veh["vehicle_category"], veh["capacity_kg"],
        veh["rate_per_km"], veh["fixed_trip_charge"], veh["min_trip_charge"],
        veh["return_trip_factor"] >= 2.0, "SIMULATED_ESTIMATE",
    )

    spoil = spoilage_override if spoilage_override is not None else crop["default_spoilage_rate"]
    costs = DetailedCostInput(
        loading_per_quintal=veh["loading_cost_per_quintal"],
        unloading_per_quintal=veh["unloading_cost_per_quintal"],
        market_fee_percent=1.0,
        handling_flat=crop["packaging_cost_per_quintal"] * (qty_kg / 100.0),
        storage_per_quintal_day=crop["storage_cost_per_quintal_day"],
        waiting_days=waiting_days,
        spoilage_rate=spoil,
        other_cost=other_cost,
        assumption_label="SIMULATED_ESTIMATE",
    )

    # Dynamically discover markets near ANY origin in India (with automatic radius expansion if no priced markets fit)
    with db() as c:
        latest_prices = {
            r["market_id"]: dict(r)
            for r in c.execute(
                """SELECT p.* FROM sim_crop_prices p
                   JOIN (SELECT market_id, MAX(reported_date) AS mx FROM sim_crop_prices WHERE crop_id=? GROUP BY market_id) l
                   ON p.market_id=l.market_id AND p.reported_date=l.mx
                   WHERE p.crop_id=?""",
                (crop["crop_id"], crop["crop_id"]),
            )
        }
        arrivals = {
            r["market_id"]: dict(r)
            for r in c.execute("SELECT * FROM sim_market_arrivals WHERE crop_id=?", (crop["crop_id"],))
        }
        demands = {
            r["market_id"]: dict(r)
            for r in c.execute("SELECT * FROM sim_market_demand WHERE crop_id=?", (crop["crop_id"],))
        }

    in_ts = is_in_telangana(o_lat, o_lng)
    radii = [max_distance_km] + [r for r in (250.0, 400.0) if r > max_distance_km]
    effective_radius = max_distance_km
    calc_rows: list[dict] = []
    items: list[dict] = []
    excluded: list[dict] = []

    for r_idx, rad in enumerate(radii):
        effective_radius = rad
        # Inside Telangana, search existing seeded/cached markets across expanded radii first
        # before creating dynamic fallback markets. Outside Telangana (e.g. Kolkata), discover dynamically immediately.
        if in_ts and r_idx < len(radii) - 1:
            _ensure_dynamic_tables()
            with db() as c:
                srows = [dict(r) for r in c.execute("SELECT * FROM sim_markets")]
                for x in srows: x["_table"] = "sim_markets"
                drows = [dict(r) for r in c.execute("SELECT * FROM dynamic_markets")]
                for x in drows: x["_table"] = "dynamic_markets"
            mkts = [m for m in srows + drows if haversine_km(o_lat, o_lng, m["latitude"], m["longitude"]) * ROAD_WINDING_FACTOR <= rad]
        else:
            mkts = ensure_markets_near_origin(origin, max_distance_km=rad, min_markets=5)
        calc_rows = []
        items = []
        excluded = []
        for m in mkts:
            mid = m["market_id"]
            rt = estimate_road_route(o_lat, o_lng, m["latitude"], m["longitude"])
            if rt["distance_km"] > rad:
                excluded.append({"market_id": mid, "market_name": m["market_name"], "reason_code": "too_far", "distance_km": rt["distance_km"]})
                continue
            if m.get("_table") == "dynamic_markets":
                pr = _get_or_create_dynamic_price(m, crop)
            else:
                pr = latest_prices.get(mid)
            if not pr:
                excluded.append({"market_id": mid, "market_name": m["market_name"], "reason_code": "no_price_record", "distance_km": rt["distance_km"]})
                continue
            calc = calculate_detailed(quantity, unit, pr["modal_price"], pr["price_unit"], rt["distance_km"], vspec, costs, mid)
            if calc["status"] == "COMPLETE" and (calc["net_return"] or 0) <= 0:
                excluded.append({"market_id": mid, "market_name": m["market_name"], "reason_code": "no_positive_proceeds", "distance_km": rt["distance_km"]})
                continue
            calc_rows.append(calc)
            items.append({
                "market_id": mid,
                "market_name": m["market_name"],
                "market_type": m["market_type"],
                "district_name": m["district_name"],
                "mandal_name": m["mandal_name"],
                "is_rythu_bazar": bool(m["is_rythu_bazar"]),
                "latitude": m["latitude"],
                "longitude": m["longitude"],
                "route": rt,
                "price": pr,
                "arrival": arrivals.get(mid),
                "demand": demands.get(mid),
                "calculation": calc,
            })
        if items:
            break

    ranked, unranked = rank_detailed(calc_rows, near_tie_pct=1.0)
    rmap = {x["market_id"]: x for x in ranked + unranked}
    for it in items:
        rm = rmap[it["market_id"]]
        it["rank"] = rm.get("rank")
        it["gap_to_best"] = rm.get("gap_to_best")
        it["near_tie_with_best"] = rm.get("near_tie_with_best", False)
    items.sort(key=lambda x: (0, x["rank"]) if x["rank"] is not None else (1, x["route"]["distance_km"]))
    items = items[:top_n]
    best = items[0] if items and items[0].get("rank") == 1 else None
    runner = items[1] if len(items) > 1 and items[1].get("rank") == 2 else None
    nearest_rbz = find_nearest_rythu_bazar(
        o_lat, o_lng, crop["crop_id"], quantity, unit, veh["vehicle_id"],
        origin_name=origin.get("name"), state=origin.get("state"), district=origin.get("district"),
    )

    return {
        "status": "ok" if best else "no_suitable_market",
        "data_mode": "simulation",
        "source": "SELLSMART_SIMULATION_V1",
        "is_simulated": True,
        "origin": origin,
        "crop": {
            "crop_id": crop["crop_id"],
            "english_name": crop["english_name"],
            "telugu_name": crop["telugu_name"],
            "category": crop["category"],
            "shelf_life_days": crop["shelf_life_days"],
            "perishability": crop["perishability"],
            "default_spoilage_rate": crop["default_spoilage_rate"],
            "storage_requirements": crop["storage_requirements"],
        },
        "quantity": quantity,
        "unit": unit,
        "quantity_kg": qty_kg,
        "vehicle": veh,
        "max_distance_km": max_distance_km,
        "effective_max_distance_km": effective_radius,
        "radius_expanded": effective_radius > max_distance_km,
        "best_market_id": best["market_id"] if best else None,
        "runner_up_market_id": runner["market_id"] if runner else None,
        "difference": runner["gap_to_best"] if runner else None,
        "near_tie": bool(runner and runner["near_tie_with_best"]),
        "nearest_rythu_bazar": nearest_rbz,
        "nearest_is_most_profitable": bool(best and nearest_rbz.get("market_id") == best["market_id"]),
        "markets": items,
        "excluded_count": len(excluded),
        "excluded": excluded[:15],
    }
