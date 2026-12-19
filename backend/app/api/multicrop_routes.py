"""Multi-crop (60 crops), dynamic location resolution, and Nearest Rythu Bazar REST APIs.

Strictly backend-only additions preserving all existing API contracts.
All simulation data is tagged `source='SELLSMART_SIMULATION_V1'` and `is_simulated=True`.
"""
from __future__ import annotations
import json
from typing import Optional, Literal
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from ..db import db
from ..services.multicrop_engine import (
    _get_or_create_dynamic_price,
    ensure_markets_near_origin,
    estimate_road_route,
    find_nearest_rythu_bazar,
    get_crop_record,
    recommend_multicrop,
    resolve_location_dynamic,
)

router = APIRouter(tags=["multicrop"])


class LocationResolveReq(BaseModel):
    query: Optional[str] = None
    district: Optional[str] = None
    mandal: Optional[str] = None
    latitude: Optional[float] = Field(default=None, ge=-90, le=90)
    longitude: Optional[float] = Field(default=None, ge=-180, le=180)
    use_nominatim: bool = True


class NearbyReq(BaseModel):
    origin_lat: Optional[float] = Field(default=None, ge=-90, le=90)
    origin_lng: Optional[float] = Field(default=None, ge=-180, le=180)
    location_query: Optional[str] = None
    district: Optional[str] = None
    mandal: Optional[str] = None
    crop_id: Optional[str] = None
    max_distance_km: float = Field(default=100.0, gt=0, le=600)
    limit: int = Field(default=15, ge=1, le=50)


class LocationObj(BaseModel):
    district: Optional[str] = None
    mandal: Optional[str] = None
    village: Optional[str] = None
    query: Optional[str] = None
    latitude: Optional[float] = Field(default=None, ge=-90, le=90)
    longitude: Optional[float] = Field(default=None, ge=-180, le=180)


class NearestRBZReq(BaseModel):
    origin_lat: Optional[float] = Field(default=None, ge=-90, le=90)
    origin_lng: Optional[float] = Field(default=None, ge=-180, le=180)
    location_query: Optional[str] = None
    district: Optional[str] = None
    mandal: Optional[str] = None
    crop_id: Optional[str] = None
    quantity: float = Field(default=500.0, gt=0, le=1_000_000)
    unit: Literal["kg", "quintal", "tonne"] = "kg"
    vehicle_id: Optional[str] = None


class MultiCropRecReq(BaseModel):
    crop_id: str = Field(min_length=1, max_length=100)
    quantity: float = Field(gt=0, le=1_000_000)
    unit: Literal["kg", "quintal", "tonne"] = "kg"
    origin_lat: Optional[float] = Field(default=None, ge=-90, le=90)
    origin_lng: Optional[float] = Field(default=None, ge=-180, le=180)
    location_query: Optional[str] = None
    district: Optional[str] = None
    mandal: Optional[str] = None
    location: Optional[LocationObj] = None
    vehicle_id: Optional[str] = None
    vehicle_type: Optional[str] = None
    waiting_days: int = Field(default=0, ge=0, le=60)
    max_distance_km: float = Field(default=150.0, gt=0, le=600)
    spoilage_rate: Optional[float] = Field(default=None, ge=0, lt=1)
    other_cost: float = Field(default=0.0, ge=0, le=10_000_000)
    top_n: int = Field(default=10, ge=1, le=50)


@router.get("/api/crops")
def list_crops(
    q: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    active_only: bool = Query(True),
):
    sql = "SELECT * FROM crops_master WHERE 1=1"
    params: list = []
    if active_only:
        sql += " AND is_active=1"
    if category:
        sql += " AND LOWER(category)=LOWER(?)"
        params.append(category)
    if q and q.strip():
        like = f"%{q.strip().lower()}%"
        tlike = f"%{q.strip()}%"
        sql += " AND (LOWER(english_name) LIKE ? OR telugu_name LIKE ? OR LOWER(crop_id) LIKE ? OR LOWER(aliases_json) LIKE ?)"
        params.extend([like, tlike, like, like])
    sql += " ORDER BY category ASC, english_name ASC"
    with db() as c:
        rows = [dict(r) for r in c.execute(sql, params)]
        categories = [r[0] for r in c.execute("SELECT DISTINCT category FROM crops_master ORDER BY category")]
        vmap: dict[str, list[str]] = {}
        for vr in c.execute("SELECT crop_id, variety_name FROM crop_varieties ORDER BY is_default DESC, variety_name ASC"):
            vmap.setdefault(vr["crop_id"], []).append(vr["variety_name"])
    out = []
    for r in rows:
        out.append({
            **r,
            "suitable_vehicles": json.loads(r.pop("suitable_vehicles_json")),
            "quality_grades": json.loads(r.pop("quality_grades_json")),
            "aliases": json.loads(r.pop("aliases_json")),
            "varieties": vmap.get(r["crop_id"], []),
            "is_active": bool(r["is_active"]),
        })
    return {"count": len(out), "categories": categories, "records": out}


@router.get("/api/crops/{crop_id}")
def get_crop(crop_id: str):
    rec = get_crop_record(crop_id)
    if not rec:
        raise HTTPException(404, f"Crop '{crop_id}' not found")
    return rec


@router.get("/api/crops/{crop_id}/varieties")
def get_crop_varieties(crop_id: str):
    rec = get_crop_record(crop_id)
    if not rec:
        raise HTTPException(404, f"Crop '{crop_id}' not found")
    return {
        "crop_id": rec["crop_id"],
        "english_name": rec["english_name"],
        "telugu_name": rec["telugu_name"],
        "varieties": rec["varieties"],
        "count": len(rec["varieties"]),
    }


@router.get("/api/locations/search")
def search_locations_v2(
    q: str = Query(..., min_length=1),
    district: Optional[str] = Query(None),
    mandal: Optional[str] = Query(None),
    limit: int = Query(20, ge=1, le=100),
):
    like = f"%{q.strip().lower()}%"
    tlike = f"%{q.strip()}%"
    out: list[dict] = []
    with db() as c:
        for r in c.execute(
            "SELECT id, district_name, district_telugu, latitude, longitude FROM districts_official WHERE LOWER(district_name) LIKE ? OR district_telugu LIKE ? LIMIT 10",
            (like, tlike),
        ):
            out.append({"level": "district", "id": r["id"], "name": r["district_name"], "name_telugu": r["district_telugu"], "district": r["district_name"], "mandal": None, "latitude": r["latitude"], "longitude": r["longitude"], "source": "TGRAC_OFFICIAL"})
        msql = "SELECT id, mandal_name, mandal_telugu, district_name, latitude, longitude FROM mandals_official WHERE (LOWER(mandal_name) LIKE ? OR mandal_telugu LIKE ?)"
        mparams: list = [like, tlike]
        if district:
            msql += " AND LOWER(district_name) LIKE ?"
            mparams.append(f"%{district.lower()}%")
        for r in c.execute(msql + " LIMIT 12", mparams):
            out.append({"level": "mandal", "id": r["id"], "name": r["mandal_name"], "name_telugu": r["mandal_telugu"], "district": r["district_name"], "mandal": r["mandal_name"], "latitude": r["latitude"], "longitude": r["longitude"], "source": "TGRAC_OFFICIAL"})
        vsql = "SELECT id, village_name, village_telugu, mandal_name, district_name, latitude, longitude FROM villages_official WHERE (LOWER(village_name) LIKE ? OR village_telugu LIKE ?)"
        vparams: list = [like, tlike]
        if district:
            vsql += " AND LOWER(district_name) LIKE ?"
            vparams.append(f"%{district.lower()}%")
        if mandal:
            vsql += " AND LOWER(mandal_name) LIKE ?"
            vparams.append(f"%{mandal.lower()}%")
        for r in c.execute(vsql + " LIMIT 15", vparams):
            out.append({"level": "village", "id": r["id"], "name": r["village_name"], "name_telugu": r["village_telugu"], "district": r["district_name"], "mandal": r["mandal_name"], "latitude": r["latitude"], "longitude": r["longitude"], "source": "TGRAC_OFFICIAL"})
    return {"query": q, "count": len(out[:limit]), "records": out[:limit]}


@router.post("/api/locations/resolve")
def resolve_location_v2(body: LocationResolveReq):
    res = resolve_location_dynamic(
        query=body.query,
        district=body.district,
        mandal=body.mandal,
        latitude=body.latitude,
        longitude=body.longitude,
        use_nominatim=body.use_nominatim,
    )
    if res["status"] == "invalid":
        raise HTTPException(400, res["error"])
    if res["status"] == "not_found":
        raise HTTPException(404, res["error"])
    return res


@router.post("/api/markets/nearby")
def markets_nearby_dynamic(body: NearbyReq):
    origin = resolve_location_dynamic(
        query=body.location_query, district=body.district, mandal=body.mandal,
        latitude=body.origin_lat, longitude=body.origin_lng,
    )
    if origin["status"] != "ok":
        raise HTTPException(400, origin.get("error", "Valid origin location is required."))
    o_lat, o_lng = origin["latitude"], origin["longitude"]
    crop = get_crop_record(body.crop_id) if body.crop_id else None

    mkts = ensure_markets_near_origin(origin, max_distance_km=body.max_distance_km, min_markets=5)
    with db() as c:
        prices = {}
        if crop:
            prices = {
                r["market_id"]: dict(r)
                for r in c.execute(
                    """SELECT p.* FROM sim_crop_prices p
                       JOIN (SELECT market_id, MAX(reported_date) AS mx FROM sim_crop_prices WHERE crop_id=? GROUP BY market_id) l
                       ON p.market_id=l.market_id AND p.reported_date=l.mx WHERE p.crop_id=?""",
                    (crop["crop_id"], crop["crop_id"]),
                )
            }

    out = []
    for m in mkts:
        rt = estimate_road_route(o_lat, o_lng, m["latitude"], m["longitude"])
        if rt["distance_km"] > body.max_distance_km:
            continue
        lp = None
        if crop:
            lp = _get_or_create_dynamic_price(m, crop) if m.get("_table") == "dynamic_markets" else prices.get(m["market_id"])
        clean_m = {k: v for k, v in m.items() if not k.startswith("_")}
        out.append({
            **clean_m,
            "is_rythu_bazar": bool(m["is_rythu_bazar"]),
            "route": rt,
            "latest_price": lp,
        })
    out.sort(key=lambda x: x["route"]["distance_km"])
    return {
        "origin": origin,
        "crop": crop["english_name"] if crop else None,
        "max_distance_km": body.max_distance_km,
        "count": len(out[:body.limit]),
        "markets": out[:body.limit],
    }


@router.post("/api/markets/nearest-rythu-bazar")
def nearest_rythu_bazar_endpoint(body: NearestRBZReq):
    origin = resolve_location_dynamic(
        query=body.location_query, district=body.district, mandal=body.mandal,
        latitude=body.origin_lat, longitude=body.origin_lng,
    )
    if origin["status"] != "ok":
        raise HTTPException(400, origin.get("error", "Valid origin location is required."))
    res = find_nearest_rythu_bazar(
        origin_lat=origin["latitude"],
        origin_lng=origin["longitude"],
        crop_id=body.crop_id,
        quantity=body.quantity,
        unit=body.unit,
        vehicle_id=body.vehicle_id,
        origin_name=origin.get("name"),
        state=origin.get("state"),
        district=origin.get("district"),
    )
    res["origin"] = origin
    return res


@router.get("/api/markets/arrivals")
def list_arrivals(
    crop_id: Optional[str] = Query(None),
    market_id: Optional[str] = Query(None),
    limit: int = Query(100, ge=1, le=500),
):
    sql = "SELECT * FROM sim_market_arrivals WHERE 1=1"
    params: list = []
    if crop_id:
        sql += " AND LOWER(crop_id)=LOWER(?)"
        params.append(crop_id)
    if market_id:
        sql += " AND market_id=?"
        params.append(market_id)
    sql += " ORDER BY arrival_quantity DESC LIMIT ?"
    params.append(limit)
    with db() as c:
        rows = [dict(r) for r in c.execute(sql, params)]
    return {"data_mode": "simulation", "source": "SELLSMART_SIMULATION_V1", "count": len(rows), "records": rows}


@router.get("/api/markets/demand")
def list_demand(
    crop_id: Optional[str] = Query(None),
    market_id: Optional[str] = Query(None),
    limit: int = Query(100, ge=1, le=500),
):
    sql = "SELECT * FROM sim_market_demand WHERE 1=1"
    params: list = []
    if crop_id:
        sql += " AND LOWER(crop_id)=LOWER(?)"
        params.append(crop_id)
    if market_id:
        sql += " AND market_id=?"
        params.append(market_id)
    sql += " ORDER BY estimated_demand_qty DESC LIMIT ?"
    params.append(limit)
    with db() as c:
        rows = [dict(r) for r in c.execute(sql, params)]
    return {"data_mode": "simulation", "source": "SELLSMART_SIMULATION_V1", "count": len(rows), "records": rows}


@router.post("/api/multicrop/recommendations")
def multicrop_recommendations(body: MultiCropRecReq):
    loc = body.location
    o_lat = body.origin_lat if body.origin_lat is not None else (loc.latitude if loc else None)
    o_lng = body.origin_lng if body.origin_lng is not None else (loc.longitude if loc else None)
    l_query = body.location_query or (loc.village or loc.query or loc.mandal or loc.district if loc else None)
    dist = body.district or (loc.district if loc else None)
    mand = body.mandal or (loc.mandal if loc else None)
    veh = body.vehicle_id or body.vehicle_type
    res = recommend_multicrop(
        crop_id=body.crop_id,
        quantity=body.quantity,
        unit=body.unit,
        origin_lat=o_lat,
        origin_lng=o_lng,
        location_query=l_query,
        district=dist,
        mandal=mand,
        vehicle_id=veh,
        waiting_days=body.waiting_days,
        max_distance_km=body.max_distance_km,
        spoilage_override=body.spoilage_rate,
        other_cost=body.other_cost,
        top_n=body.top_n,
    )
    if res["status"] == "unsupported_crop":
        raise HTTPException(404, res["error"])
    if res["status"] in ("location_error", "invalid_quantity"):
        raise HTTPException(400, res["error"])
    return res


@router.get("/api/markets/{market_id}/crops")
def market_crops_endpoint(market_id: str):
    with db() as c:
        mkt = c.execute("SELECT * FROM sim_markets WHERE market_id=?", (market_id,)).fetchone()
        if not mkt:
            raise HTTPException(404, f"Market '{market_id}' not found")
        rows = [
            dict(r)
            for r in c.execute(
                """SELECT a.crop_id, cm.english_name, cm.telugu_name, cm.category,
                          a.variety_id, a.availability_status, a.last_updated_at
                   FROM market_crop_availability a
                   JOIN crops_master cm ON cm.crop_id = a.crop_id
                   WHERE a.market_id=? ORDER BY cm.category, cm.english_name""",
                (market_id,),
            )
        ]
    return {"market_id": market_id, "market_name": mkt["market_name"], "count": len(rows), "crops": rows}


@router.get("/api/crops/{crop_id}/markets")
def crop_markets_endpoint(crop_id: str):
    rec = get_crop_record(crop_id)
    if not rec:
        raise HTTPException(404, f"Crop '{crop_id}' not found")
    with db() as c:
        rows = [
            dict(r)
            for r in c.execute(
                """SELECT a.market_id, m.market_name, m.market_type, m.district_name,
                          m.latitude, m.longitude, a.availability_status, a.last_updated_at
                   FROM market_crop_availability a
                   JOIN sim_markets m ON m.market_id = a.market_id
                   WHERE a.crop_id=? ORDER BY m.district_name, m.market_name""",
                (rec["crop_id"],),
            )
        ]
    return {"crop_id": rec["crop_id"], "english_name": rec["english_name"], "count": len(rows), "markets": rows}


@router.get("/api/multicrop/summary")
def multicrop_summary():
    with db() as c:
        mca = c.execute("SELECT COUNT(*) FROM market_crop_availability").fetchone()[0] if c.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='market_crop_availability'"
        ).fetchone() else 0
        return {
            "crops_master": c.execute("SELECT COUNT(*) FROM crops_master").fetchone()[0],
            "crop_varieties": c.execute("SELECT COUNT(*) FROM crop_varieties").fetchone()[0],
            "sim_markets": c.execute("SELECT COUNT(*) FROM sim_markets").fetchone()[0],
            "market_crop_availability": mca,
            "rythu_bazars": c.execute("SELECT COUNT(*) FROM sim_markets WHERE is_rythu_bazar=1").fetchone()[0],
            "sim_transport_vehicles": c.execute("SELECT COUNT(*) FROM sim_transport_vehicles").fetchone()[0],
            "sim_storage_spoilage": c.execute("SELECT COUNT(*) FROM sim_storage_spoilage").fetchone()[0],
            "sim_crop_prices": c.execute("SELECT COUNT(*) FROM sim_crop_prices").fetchone()[0],
            "sim_market_arrivals": c.execute("SELECT COUNT(*) FROM sim_market_arrivals").fetchone()[0],
            "sim_market_demand": c.execute("SELECT COUNT(*) FROM sim_market_demand").fetchone()[0],
            "source": "SELLSMART_SIMULATION_V1",
            "note": "Simulation tables are strictly segregated from live AGMARKNET rows in market_prices.",
        }
