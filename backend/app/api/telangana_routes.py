"""REST API routes for the Telangana demonstration dataset.

All synthetic rows are served from isolated `*_demo` tables with their original
IDs and `*_status` fields preserved verbatim. Never mixed with live AGMARKNET rows.
"""
from __future__ import annotations
import json
from typing import Optional, Literal
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from .. import config
from ..db import db
from ..services.profit.engine import VehicleSpec, DetailedCostInput, calculate_detailed, rank_detailed

router = APIRouter(prefix="/api/telangana", tags=["telangana-dataset"])
GEOJSON_DIR = config.BASE / "data" / "telangana_dataset" / "06_GEOJSON"
OFFICIAL_DIR = config.BASE / "data" / "official_telangana"


class DemoCompareIn(BaseModel):
    commodity: str = "Tomato"
    quantity: float = Field(gt=0, le=1_000_000, default=500)
    unit: Literal["kg", "quintal"] = "kg"
    vehicle_type: Optional[str] = None
    origin_label: str = "Ghatkesar"
    district_filter: Optional[str] = None
    spoilage_rate: float = Field(default=0.05, ge=0, lt=1)
    loading_per_quintal: float = Field(default=3.0, ge=0, le=10000)
    unloading_per_quintal: float = Field(default=3.0, ge=0, le=10000)
    market_fee_percent: float = Field(default=1.0, ge=0, le=50)
    storage_per_quintal_day: float = Field(default=0.0, ge=0, le=10000)
    waiting_days: int = Field(default=0, ge=0, le=60)
    other_cost: float = Field(default=0.0, ge=0, le=10_000_000)
    near_tie_pct: float = Field(default=1.0, ge=0, le=20)


@router.get("/status")
def telangana_status():
    with db() as c:
        counts = {
            "states": c.execute("SELECT COUNT(*) FROM states").fetchone()[0],
            "districts": c.execute("SELECT COUNT(*) FROM districts_official").fetchone()[0],
            "mandals": c.execute("SELECT COUNT(*) FROM mandals_official").fetchone()[0],
            "villages": c.execute("SELECT COUNT(*) FROM villages_official").fetchone()[0],
            "official_markets": c.execute("SELECT COUNT(*) FROM official_markets").fetchone()[0],
            "mandals_demo": c.execute("SELECT COUNT(*) FROM mandals_official").fetchone()[0],
            "villages_demo": c.execute("SELECT COUNT(*) FROM villages_official").fetchone()[0],
            "settlements_demo": 0,
            "farm_field_observations_demo": c.execute("SELECT COUNT(*) FROM farm_field_observations_demo").fetchone()[0],
            "agricultural_statistics_demo": c.execute("SELECT COUNT(*) FROM agricultural_statistics_demo").fetchone()[0],
            "markets_demo": c.execute("SELECT COUNT(*) FROM markets_demo").fetchone()[0],
            "market_prices_demo": c.execute("SELECT COUNT(*) FROM market_prices_demo").fetchone()[0],
            "transport_assumptions_demo": c.execute("SELECT COUNT(*) FROM transport_assumptions_demo").fetchone()[0],
            "routes_demo": c.execute("SELECT COUNT(*) FROM routes_demo").fetchone()[0],
        }
    return {
        "counts": counts,
        "data_status": "VERIFIED_GOVERNMENT_GEOGRAPHY",
        "source": "TGRAC Master_Administrative_Boundary MapServer (tgrac.telangana.gov.in)",
        "boundary_polygons_available": True,
        "note": "Geography hierarchy (33 Districts, 621 Mandals, 10,731 Revenue Villages) is 100% official Government of Telangana (TGRAC) data with Telugu & English names and real EPSG:4326 district boundary polygons. Sub-village hamlets/settlements are not published by TGRAC.",
    }


@router.get("/districts")
def list_districts(q: Optional[str] = Query(None)):
    sql = """SELECT id AS district_id, 'Telangana' AS state, district_name, district_telugu,
                    district_lgd_code, census_2011_code, zone, area_sqkm, population,
                    latitude AS latitude_demo, longitude AS longitude_demo,
                    latitude, longitude, coordinate_accuracy AS coordinate_status,
                    verification_status AS name_status, verification_status, source
             FROM districts_official"""
    params: list = []
    if q and q.strip():
        sql += " WHERE LOWER(district_name) LIKE ? OR district_telugu LIKE ? OR LOWER(id) LIKE ? OR district_lgd_code LIKE ?"
        like = f"%{q.strip().lower()}%"
        tlike = f"%{q.strip()}%"
        params.extend([like, tlike, like, tlike])
    sql += " ORDER BY district_name ASC"
    with db() as c:
        rows = [dict(r) for r in c.execute(sql, params)]
    return {"count": len(rows), "state": "Telangana", "source": "TGRAC Layer 2", "verification_status": "VERIFIED_GOVERNMENT", "records": rows}


@router.get("/mandals")
def list_mandals(
    district_id: Optional[str] = Query(None),
    q: Optional[str] = Query(None),
):
    sql = """SELECT id AS mandal_id, 'Telangana' AS state, district_id, district_name,
                    mandal_name, mandal_telugu, mandal_type, revenue_division,
                    mandal_code, census_2011_code, population, households,
                    latitude AS latitude_demo, longitude AS longitude_demo,
                    latitude, longitude, coordinate_accuracy AS coordinate_status,
                    verification_status AS name_status, verification_status, source
             FROM mandals_official WHERE 1=1"""
    params: list = []
    if district_id:
        sql += " AND district_id=?"
        params.append(district_id)
    if q and q.strip():
        sql += " AND (LOWER(mandal_name) LIKE ? OR mandal_telugu LIKE ? OR LOWER(id) LIKE ?)"
        like = f"%{q.strip().lower()}%"
        tlike = f"%{q.strip()}%"
        params.extend([like, tlike, like])
    sql += " ORDER BY mandal_name ASC"
    with db() as c:
        rows = [dict(r) for r in c.execute(sql, params)]
    return {"count": len(rows), "district_id": district_id, "source": "TGRAC Layer 4", "verification_status": "VERIFIED_GOVERNMENT", "records": rows}


@router.get("/villages")
def list_villages(
    mandal_id: Optional[str] = Query(None),
    district_id: Optional[str] = Query(None),
    q: Optional[str] = Query(None),
    limit: int = Query(500, ge=1, le=1000),
):
    sql = """SELECT id AS village_id, 'Telangana' AS state, district_id, district_name,
                    mandal_id, mandal_name, village_name, village_telugu, village_code,
                    census_2011_code, village_status, revenue_division, population, households,
                    latitude AS latitude_demo, longitude AS longitude_demo,
                    latitude, longitude, coordinate_accuracy AS coordinate_status,
                    verification_status AS name_status, verification_status, source
             FROM villages_official WHERE 1=1"""
    params: list = []
    if mandal_id:
        sql += " AND mandal_id=?"
        params.append(mandal_id)
    if district_id:
        sql += " AND district_id=?"
        params.append(district_id)
    if q and q.strip():
        sql += " AND (LOWER(village_name) LIKE ? OR village_telugu LIKE ? OR village_code LIKE ?)"
        like = f"%{q.strip().lower()}%"
        tlike = f"%{q.strip()}%"
        params.extend([like, tlike, tlike])
    sql += " ORDER BY village_name ASC LIMIT ?"
    params.append(limit)
    with db() as c:
        rows = [dict(r) for r in c.execute(sql, params)]
    return {"count": len(rows), "mandal_id": mandal_id, "source": "TGRAC Layer 5", "verification_status": "VERIFIED_GOVERNMENT", "records": rows}


@router.get("/settlements")
def list_settlements(
    village_id: Optional[str] = Query(None),
    q: Optional[str] = Query(None),
    limit: int = Query(100, ge=1, le=500),
):
    return {
        "count": 0,
        "village_id": village_id,
        "records": [],
        "status": "NOT_PUBLISHED_BY_SOURCE",
        "note": "Official TGRAC administrative layers end at Revenue Village level (10,731 villages linked). Sub-village hamlets/settlements are not fabricated.",
    }


@router.get("/location/search")
def search_locations(q: str = Query(..., min_length=1), limit: int = Query(25, ge=1, le=100)):
    like = f"%{q.strip().lower()}%"
    tlike = f"%{q.strip()}%"
    results: list[dict] = []
    with db() as c:
        for r in c.execute(
            """SELECT id, district_name, district_telugu, district_lgd_code, latitude, longitude, coordinate_accuracy
               FROM districts_official
               WHERE LOWER(district_name) LIKE ? OR district_telugu LIKE ? LIMIT 10""",
            (like, tlike),
        ):
            results.append({
                "level": "district", "id": r["id"], "district_id": r["id"],
                "district_name": r["district_name"], "district_telugu": r["district_telugu"],
                "code": r["district_lgd_code"],
                "name": f"{r['district_name']}" + (f" · {r['district_telugu']}" if r["district_telugu"] else ""),
                "lat": r["latitude"], "lng": r["longitude"],
                "status": "VERIFIED_GOVERNMENT", "coordinate_status": r["coordinate_accuracy"],
            })
        for r in c.execute(
            """SELECT id, district_id, district_name, mandal_name, mandal_telugu, mandal_code, latitude, longitude, coordinate_accuracy
               FROM mandals_official
               WHERE LOWER(mandal_name) LIKE ? OR mandal_telugu LIKE ? LIMIT 12""",
            (like, tlike),
        ):
            results.append({
                "level": "mandal", "id": r["id"], "district_id": r["district_id"], "mandal_id": r["id"],
                "district_name": r["district_name"], "mandal_name": r["mandal_name"], "mandal_telugu": r["mandal_telugu"],
                "code": r["mandal_code"],
                "name": f"{r['mandal_name']}" + (f" · {r['mandal_telugu']}" if r["mandal_telugu"] else "") + f" ({r['district_name']})",
                "lat": r["latitude"], "lng": r["longitude"],
                "status": "VERIFIED_GOVERNMENT", "coordinate_status": r["coordinate_accuracy"],
            })
        for r in c.execute(
            """SELECT id, district_id, mandal_id, district_name, mandal_name, village_name, village_telugu, village_code, latitude, longitude, coordinate_accuracy
               FROM villages_official
               WHERE LOWER(village_name) LIKE ? OR village_telugu LIKE ? OR village_code LIKE ? LIMIT 15""",
            (like, tlike, tlike),
        ):
            results.append({
                "level": "village", "id": r["id"], "district_id": r["district_id"], "mandal_id": r["mandal_id"], "village_id": r["id"],
                "district_name": r["district_name"], "mandal_name": r["mandal_name"],
                "village_name": r["village_name"], "village_telugu": r["village_telugu"],
                "code": r["village_code"],
                "name": f"{r['village_name']}" + (f" · {r['village_telugu']}" if r["village_telugu"] else "") + f", {r['mandal_name']} ({r['district_name']})",
                "lat": r["latitude"], "lng": r["longitude"],
                "status": "VERIFIED_GOVERNMENT", "coordinate_status": r["coordinate_accuracy"],
            })
    return {"query": q, "count": len(results[:limit]), "records": results[:limit]}


@router.get("/official-markets")
def list_official_markets(district: Optional[str] = Query(None), q: Optional[str] = Query(None)):
    sql = "SELECT * FROM official_markets WHERE 1=1"
    params: list = []
    if district:
        sql += " AND LOWER(district_name)=LOWER(?)"
        params.append(district)
    if q and q.strip():
        sql += " AND (LOWER(market_name) LIKE ? OR LOWER(district_name) LIKE ? OR LOWER(commodities_observed) LIKE ?)"
        like = f"%{q.strip().lower()}%"
        params.extend([like, like, like])
    sql += " ORDER BY district_name ASC, market_name ASC"
    with db() as c:
        rows = [dict(r) for r in c.execute(sql, params)]
    return {"count": len(rows), "source": "AGMARKNET via data.gov.in", "verification_status": "VERIFIED_PRICE_FEED", "records": rows}


@router.get("/geojson/districts-official")
def get_official_districts_geojson():
    path = OFFICIAL_DIR / "telangana_districts_official.geojson"
    if not path.exists():
        raise HTTPException(404, "Official districts GeoJSON not found")
    data = json.loads(path.read_text(encoding="utf-8"))
    return {
        "layer": "districts_official",
        "crs": "EPSG:4326",
        "geometry_type": "Polygon/MultiPolygon",
        "is_boundary_polygon": True,
        "data_status": "VERIFIED_GOVERNMENT",
        "source": "TGRAC Master_Administrative_Boundary Layer 2",
        "geojson": data,
    }


@router.get("/agriculture/observations")
def list_observations(
    district: Optional[str] = Query(None),
    mandal: Optional[str] = Query(None),
    village: Optional[str] = Query(None),
    crop: Optional[str] = Query(None),
    soil_type: Optional[str] = Query(None),
    irrigation: Optional[str] = Query(None),
    limit: int = Query(200, ge=1, le=500),
):
    sql = "SELECT * FROM farm_field_observations_demo WHERE 1=1"
    params: list = []
    for col, val in (
        ("district_name", district),
        ("mandal_name", mandal),
        ("village_name", village),
        ("crop", crop),
        ("soil_type", soil_type),
        ("irrigation_source", irrigation),
    ):
        if val:
            sql += f" AND LOWER({col})=LOWER(?)"
            params.append(val)
    sql += " ORDER BY field_record_id ASC LIMIT ?"
    params.append(limit)
    with db() as c:
        rows = [dict(r) for r in c.execute(sql, params)]
        crops = [r[0] for r in c.execute("SELECT DISTINCT crop FROM farm_field_observations_demo WHERE crop IS NOT NULL ORDER BY crop")]
        soils = [r[0] for r in c.execute("SELECT DISTINCT soil_type FROM farm_field_observations_demo WHERE soil_type IS NOT NULL ORDER BY soil_type")]
        irrigations = [r[0] for r in c.execute("SELECT DISTINCT irrigation_source FROM farm_field_observations_demo WHERE irrigation_source IS NOT NULL ORDER BY irrigation_source")]
    return {
        "data_status": "SYNTHETIC_DEMO_ONLY",
        "count": len(rows),
        "filters": {"crops": crops, "soil_types": soils, "irrigation_sources": irrigations},
        "records": rows,
    }


@router.get("/agriculture/statistics")
def list_statistics(
    district: Optional[str] = Query(None),
    crop: Optional[str] = Query(None),
):
    sql = "SELECT * FROM agricultural_statistics_demo WHERE 1=1"
    params: list = []
    if district:
        sql += " AND LOWER(district_name)=LOWER(?)"
        params.append(district)
    if crop:
        sql += " AND LOWER(crop)=LOWER(?)"
        params.append(crop)
    sql += " ORDER BY district_name ASC, crop ASC"
    with db() as c:
        rows = [dict(r) for r in c.execute(sql, params)]
        crops = [r[0] for r in c.execute("SELECT DISTINCT crop FROM agricultural_statistics_demo ORDER BY crop")]
        soil_dist = [dict(r) for r in c.execute("SELECT soil_type AS label, COUNT(*) AS count FROM farm_field_observations_demo GROUP BY soil_type ORDER BY count DESC")]
        irr_dist = [dict(r) for r in c.execute("SELECT irrigation_source AS label, COUNT(*) AS count FROM farm_field_observations_demo GROUP BY irrigation_source ORDER BY count DESC")]

    by_crop: dict[str, dict] = {}
    for r in rows:
        cp = r["crop"]
        b = by_crop.setdefault(cp, {"crop": cp, "area_hectares_demo": 0.0, "production_tonnes_demo": 0.0, "count": 0})
        b["area_hectares_demo"] += r["area_hectares_demo"] or 0.0
        b["production_tonnes_demo"] += r["production_tonnes_demo"] or 0.0
        b["count"] += 1
    crop_summary = sorted(
        [{**v, "area_hectares_demo": round(v["area_hectares_demo"], 1), "production_tonnes_demo": round(v["production_tonnes_demo"], 1)} for v in by_crop.values()],
        key=lambda x: -x["production_tonnes_demo"],
    )
    return {
        "data_status": "SYNTHETIC_DEMO_ONLY",
        "count": len(rows),
        "available_crops": crops,
        "crop_summary": crop_summary,
        "soil_distribution": soil_dist,
        "irrigation_distribution": irr_dist,
        "records": rows,
        "warning": "SYNTHETIC DEMO DATA — generated for interface demonstration; not official Telangana agricultural statistics.",
    }


@router.get("/markets")
def list_demo_markets(district: Optional[str] = Query(None), q: Optional[str] = Query(None)):
    sql = """SELECT m.*, r.road_distance_km_demo, r.estimated_travel_minutes_demo, r.route_status
             FROM markets_demo m
             LEFT JOIN routes_demo r ON r.destination_market_id = m.market_id
             WHERE 1=1"""
    params: list = []
    if district:
        sql += " AND LOWER(m.district_name)=LOWER(?)"
        params.append(district)
    if q and q.strip():
        sql += " AND (LOWER(m.market_name) LIKE ? OR LOWER(m.district_name) LIKE ?)"
        like = f"%{q.strip().lower()}%"
        params.extend([like, like])
    sql += " ORDER BY m.market_id ASC"
    with db() as c:
        rows = [dict(r) for r in c.execute(sql, params)]
    return {"data_status": "SYNTHETIC_DEMO_NOT_VERIFIED", "count": len(rows), "records": rows}


@router.get("/prices")
def list_demo_prices(
    market_id: Optional[str] = Query(None),
    district: Optional[str] = Query(None),
    commodity: Optional[str] = Query(None),
    q: Optional[str] = Query(None),
):
    sql = """SELECT p.*, m.latitude_demo, m.longitude_demo, m.market_type,
                    r.road_distance_km_demo, r.estimated_travel_minutes_demo, r.route_status
             FROM market_prices_demo p
             JOIN markets_demo m ON m.market_id = p.market_id
             LEFT JOIN routes_demo r ON r.destination_market_id = p.market_id
             WHERE 1=1"""
    params: list = []
    if market_id:
        sql += " AND p.market_id=?"
        params.append(market_id)
    if district:
        sql += " AND LOWER(p.district_name)=LOWER(?)"
        params.append(district)
    if commodity:
        sql += " AND LOWER(p.commodity)=LOWER(?)"
        params.append(commodity)
    if q and q.strip():
        sql += " AND (LOWER(p.market_name) LIKE ? OR LOWER(p.district_name) LIKE ? OR LOWER(p.commodity) LIKE ?)"
        like = f"%{q.strip().lower()}%"
        params.extend([like, like, like])
    sql += " ORDER BY p.modal_price_rs_per_quintal DESC"
    with db() as c:
        rows = [dict(r) for r in c.execute(sql, params)]
        commodities = [r[0] for r in c.execute("SELECT DISTINCT commodity FROM market_prices_demo ORDER BY commodity")]
    return {
        "data_status": "SYNTHETIC_DEMO_ONLY",
        "warning": "DEMO DATA — synthetic mandi prices and routes; NOT AGMARKNET or verified market records.",
        "count": len(rows),
        "available_commodities": commodities,
        "records": rows,
    }


@router.get("/transport")
def list_demo_transport():
    with db() as c:
        vehicles = [dict(r) for r in c.execute("SELECT * FROM transport_assumptions_demo ORDER BY capacity_kg ASC")]
        routes = [dict(r) for r in c.execute(
            """SELECT r.*, m.market_name, m.district_name
               FROM routes_demo r
               JOIN markets_demo m ON m.market_id = r.destination_market_id
               ORDER BY r.road_distance_km_demo ASC"""
        )]
    return {
        "data_status": "SYNTHETIC_DEMO_ASSUMPTION",
        "warning": "DEMO ESTIMATES — synthetic route distances, travel times, and illustrative vehicle rates; NOT actual routing or transporter quotes.",
        "vehicles": vehicles,
        "routes": routes,
    }


@router.get("/geojson/{layer}")
def get_demo_geojson(layer: Literal["markets", "villages"]):
    fn = "markets_demo_points.geojson" if layer == "markets" else "villages_demo_points.geojson"
    path = GEOJSON_DIR / fn
    if not path.exists():
        raise HTTPException(404, f"GeoJSON layer not found: {fn}")
    data = json.loads(path.read_text(encoding="utf-8"))
    return {
        "layer": layer,
        "crs": "EPSG:4326",
        "geometry_type": "Point",
        "is_boundary_polygon": False,
        "data_status": "SYNTHETIC_DEMO_POINT",
        "note": "Synthetic point GeoJSON for UI demonstration ONLY — NOT official district/village boundary polygons.",
        "geojson": data,
    }


@router.post("/markets/compare")
def compare_demo_markets(body: DemoCompareIn):
    """Deterministic net-return comparison across the 33 demo markets for any supplied crop."""
    with db() as c:
        vehicles = [dict(r) for r in c.execute("SELECT * FROM transport_assumptions_demo ORDER BY capacity_kg ASC")]
        qty_kg = body.quantity * 100 if body.unit == "quintal" else body.quantity
        chosen = None
        if body.vehicle_type:
            chosen = next((v for v in vehicles if v["vehicle_type"].lower() == body.vehicle_type.lower()), None)
        if not chosen:
            chosen = next((v for v in vehicles if v["capacity_kg"] >= qty_kg), vehicles[-1])

        sql = """SELECT p.*, m.latitude_demo, m.longitude_demo, m.market_type, m.verification_status,
                        r.road_distance_km_demo, r.estimated_travel_minutes_demo, r.route_status
                 FROM market_prices_demo p
                 JOIN markets_demo m ON m.market_id = p.market_id
                 LEFT JOIN routes_demo r ON r.destination_market_id = p.market_id
                 WHERE LOWER(p.commodity)=LOWER(?)"""
        params: list = [body.commodity]
        if body.district_filter:
            sql += " AND LOWER(p.district_name)=LOWER(?)"
            params.append(body.district_filter)
        rows = [dict(r) for r in c.execute(sql, params)]

    vspec = VehicleSpec(
        vehicle_id=chosen["vehicle_type"],
        vehicle_category=chosen["vehicle_type"],
        capacity_kg=float(chosen["capacity_kg"]),
        rate_per_km=float(chosen["per_km_rate_rs_demo"]),
        fixed_trip_charge=float(chosen["base_trip_fee_rs_demo"]),
        min_charge=0.0,
        return_trip_charged=(float(chosen["return_trip_factor_demo"] or 2) >= 2),
        cost_status="DEMO_ESTIMATE",
    )
    costs = DetailedCostInput(
        loading_per_quintal=body.loading_per_quintal,
        unloading_per_quintal=body.unloading_per_quintal,
        market_fee_percent=body.market_fee_percent,
        storage_per_quintal_day=body.storage_per_quintal_day,
        waiting_days=body.waiting_days,
        spoilage_rate=body.spoilage_rate,
        other_cost=body.other_cost,
        assumption_label="DEMO_ESTIMATE",
    )

    calc_rows = []
    items = []
    for r in rows:
        calc = calculate_detailed(
            quantity=body.quantity,
            unit=body.unit,
            price_value=r["modal_price_rs_per_quintal"],
            price_unit="Rs/Quintal",
            road_distance_km=r["road_distance_km_demo"],
            vehicle=vspec,
            costs=costs,
            market_id=r["market_id"],
        )
        calc_rows.append(calc)
        items.append({
            "market_id": r["market_id"],
            "market_name": r["market_name"],
            "district_name": r["district_name"],
            "market_type": r["market_type"],
            "verification_status": r["verification_status"],
            "commodity": r["commodity"],
            "variety": r["variety"],
            "grade": r["grade"],
            "min_price": r["min_price_rs_per_quintal"],
            "max_price": r["max_price_rs_per_quintal"],
            "modal_price": r["modal_price_rs_per_quintal"],
            "arrival_quantity_demo_quintals": r["arrival_quantity_demo_quintals"],
            "arrival_date_demo": r["arrival_date_demo"],
            "road_distance_km_demo": r["road_distance_km_demo"],
            "estimated_travel_minutes_demo": r["estimated_travel_minutes_demo"],
            "route_status": r["route_status"],
            "record_status": r["record_status"],
            "calculation": calc,
        })

    ranked, unranked = rank_detailed(calc_rows, near_tie_pct=body.near_tie_pct)
    rmap = {x["market_id"]: x for x in ranked + unranked}
    for it in items:
        rm = rmap[it["market_id"]]
        it["rank"] = rm.get("rank")
        it["gap_to_best"] = rm.get("gap_to_best")
        it["near_tie_with_best"] = rm.get("near_tie_with_best", False)
    items.sort(key=lambda x: (0, x["rank"]) if x["rank"] is not None else (1, 1e9))
    best = next((x for x in items if x["rank"] == 1), None)
    runner = next((x for x in items if x["rank"] == 2), None)

    return {
        "data_status": "SYNTHETIC_DEMO_ONLY",
        "warning": "DEMO DATA — prices, distances, and transport rates are synthetic demonstration estimates, NOT live AGMARKNET or routed results.",
        "commodity": body.commodity,
        "origin_label": body.origin_label,
        "vehicle": chosen,
        "best_market_id": best["market_id"] if best else None,
        "runner_up_market_id": runner["market_id"] if runner else None,
        "near_tie": bool(runner and runner["near_tie_with_best"]),
        "difference": runner["gap_to_best"] if runner else None,
        "count": len(items),
        "markets": items,
    }
