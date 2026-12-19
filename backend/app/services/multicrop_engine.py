"""Dynamic location resolution, Nearest Rythu Bazar discovery, and 60-crop profit ranking engine.

Guarantees:
- Never silently substitutes Ghatkesar (or any default origin) when location is missing or invalid.
- Supports all 60 crops from `crops_master` (zero hardcoded crop lists).
- Strictly separates `nearest_rythu_bazar` from the most profitable ranked market.
- Uses Decimal deterministic profit math with crop-specific spoilage applied ONCE to saleable quantity.
- Every simulation record preserves `source='SELLSMART_SIMULATION_V1'` & `is_simulated=True`.
"""
from __future__ import annotations
import json
import math
import re
from decimal import Decimal
from typing import Optional
from ..db import db
from .geocoding.nominatim import resolve as nominatim_resolve
from .profit.engine import VehicleSpec, DetailedCostInput, calculate_detailed, rank_detailed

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

    # 4. Optional Nominatim fallback
    if use_nominatim:
        hint = ", ".join(x for x in (q, mandal, district, "Telangana, India") if x)
        geo = nominatim_resolve(hint, limit=1)
        if geo["status"] == "ok" and geo["candidates"]:
            cand = geo["candidates"][0]
            return {
                "status": "ok",
                "name": cand["display_name"].split(",")[0].strip(),
                "district": district,
                "mandal": mandal,
                "latitude": cand["latitude"],
                "longitude": cand["longitude"],
                "level": "geocoded",
                "source": "osm_nominatim",
                "ambiguous": False,
            }

    return {"status": "not_found", "error": f"Could not resolve location '{q}'. Provide district/mandal or coordinates."}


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
        match = next((v for v in vehs if v["vehicle_id"].lower() == vehicle_id.lower() or v["vehicle_category"].lower() == vehicle_id.lower()), None)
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
) -> dict:
    """Return the strictly NEAREST Rythu Bazar to (origin_lat, origin_lng), with crop price & net return if available."""
    with db() as c:
        rbzs = [dict(r) for r in c.execute("SELECT * FROM sim_markets WHERE is_rythu_bazar=1")]
    if not rbzs:
        return {"status": "unavailable", "market": None}

    scored = []
    for m in rbzs:
        rt = estimate_road_route(origin_lat, origin_lng, m["latitude"], m["longitude"])
        scored.append((rt["distance_km"], m, rt))
    scored.sort(key=lambda x: x[0])
    _, nearest, rt = scored[0]

    out = {
        "status": "ok",
        "origin": {"latitude": origin_lat, "longitude": origin_lng},
        "market_id": nearest["market_id"],
        "market_name": nearest["market_name"],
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
            with db() as c:
                pr = c.execute(
                    "SELECT * FROM sim_crop_prices WHERE crop_id=? AND market_id=? ORDER BY reported_date DESC LIMIT 1",
                    (crop["crop_id"], nearest["market_id"]),
                ).fetchone()
            if pr:
                qty_kg = quantity * 100.0 if unit.lower().startswith("q") else quantity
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
                calc = calculate_detailed(quantity, unit, pr["modal_price"], pr["price_unit"], rt["distance_km"], vspec, costs, nearest["market_id"])
                out["price_available"] = True
                out["price"] = dict(pr)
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
    qty_kg = quantity * 100.0 if unit.lower().startswith("q") else quantity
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

    with db() as c:
        mkts = [dict(r) for r in c.execute("SELECT * FROM sim_markets")]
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

    calc_rows = []
    items = []
    excluded = []
    for m in mkts:
        mid = m["market_id"]
        rt = estimate_road_route(o_lat, o_lng, m["latitude"], m["longitude"])
        if rt["distance_km"] > max_distance_km:
            excluded.append({"market_id": mid, "market_name": m["market_name"], "reason_code": "too_far", "distance_km": rt["distance_km"]})
            continue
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
    nearest_rbz = find_nearest_rythu_bazar(o_lat, o_lng, crop["crop_id"], quantity, unit, veh["vehicle_id"])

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
