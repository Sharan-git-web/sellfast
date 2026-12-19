"""Live REST API routes for Sell Smart AI agricultural market intelligence platform.

Prices come exclusively from the official AGMARKNET feed (api.data.gov.in).
All numerical calculations are performed deterministically in `app.services.profit.engine`.
"""
from __future__ import annotations
import json
from typing import Optional, Literal
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from .. import config
from ..db import db
from ..ratelimit import rate_limit
from ..services.market_data.live_feed import fetch_live_prices, get_live_markets
from ..services.routing.osrm import route as get_route, route_with_geometry
from ..services.profit.engine import calculate_detailed
from ..services.platform_data import (
    get_vehicles_payload,
    resolve_vehicle_spec,
    resolve_detailed_costs,
    compare_markets_detailed,
    list_recommendation_history,
    save_recommendation_record,
)
from ..services.assistant.service import handle_chat
from ..services.speech.tts import get_provider

router = APIRouter()
rl_api = Depends(rate_limit("api", lambda: config.RATE_LIMIT_PER_MIN))


class CompareIn(BaseModel):
    origin_lat: float = Field(ge=-90, le=90)
    origin_lng: float = Field(ge=-180, le=180)
    quantity: float = Field(gt=0, le=1_000_000)
    unit: Literal["kg", "quintal"] = "kg"
    quality: Literal["good", "average", "poor"] = "average"
    waiting_days: int = Field(default=0, ge=0, le=60)
    vehicle_id: Optional[str] = None
    use_sample_assumptions: bool = True
    rate_per_km: Optional[float] = Field(default=None, ge=0, le=1000)
    fixed_trip_charge: Optional[float] = Field(default=None, ge=0, le=100000)
    min_charge: Optional[float] = Field(default=None, ge=0, le=100000)
    return_trip_charged: bool = True
    loading_per_quintal: Optional[float] = Field(default=None, ge=0, le=10000)
    unloading_per_quintal: Optional[float] = Field(default=None, ge=0, le=10000)
    market_fee_percent: Optional[float] = Field(default=None, ge=0, le=50)
    handling_flat: Optional[float] = Field(default=None, ge=0, le=100000)
    storage_per_quintal_day: Optional[float] = Field(default=None, ge=0, le=10000)
    spoilage_rate: Optional[float] = Field(default=None, ge=0, lt=1)
    other_cost: Optional[float] = Field(default=None, ge=0, le=10_000_000)
    market_ids: Optional[list[str]] = None
    max_distance_km: Optional[float] = Field(default=None, gt=0, le=500)
    near_tie_pct: float = Field(default=1.0, ge=0, le=20)
    save_history: bool = False
    village: Optional[str] = None
    session_id: Optional[str] = None


class ProfitCalcIn(BaseModel):
    quantity: float = Field(gt=0, le=1_000_000)
    unit: Literal["kg", "quintal"] = "kg"
    price_value: Optional[float] = Field(default=None, ge=0, le=1_000_000)
    price_unit: Literal["Rs/Quintal", "Rs/kg"] = "Rs/Quintal"
    road_distance_km: Optional[float] = Field(default=None, ge=0, le=2000)
    market_id: Optional[str] = None
    origin_lat: Optional[float] = Field(default=None, ge=-90, le=90)
    origin_lng: Optional[float] = Field(default=None, ge=-180, le=180)
    vehicle_id: str = "VC01"
    use_sample_assumptions: bool = True
    rate_per_km: Optional[float] = Field(default=None, ge=0, le=1000)
    fixed_trip_charge: Optional[float] = Field(default=None, ge=0, le=100000)
    min_charge: Optional[float] = Field(default=None, ge=0, le=100000)
    return_trip_charged: bool = True
    loading_per_quintal: Optional[float] = Field(default=None, ge=0, le=10000)
    unloading_per_quintal: Optional[float] = Field(default=None, ge=0, le=10000)
    market_fee_percent: Optional[float] = Field(default=None, ge=0, le=50)
    handling_flat: Optional[float] = Field(default=None, ge=0, le=100000)
    storage_per_quintal_day: Optional[float] = Field(default=None, ge=0, le=10000)
    waiting_days: int = Field(default=0, ge=0, le=60)
    spoilage_rate: Optional[float] = Field(default=None, ge=0, lt=1)
    other_cost: Optional[float] = Field(default=None, ge=0, le=10_000_000)


class AssistantChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    context: Optional[dict] = None
    use_sample_assumptions: bool = True
    session_id: Optional[str] = None
    conversation_id: Optional[str] = None
    user_message_id: Optional[str] = None
    language: Optional[Literal["te", "en"]] = None


class RouteIn(BaseModel):
    origin_lat: float = Field(ge=-90, le=90)
    origin_lng: float = Field(ge=-180, le=180)
    market_id: Optional[str] = None
    dest_lat: Optional[float] = Field(default=None, ge=-90, le=90)
    dest_lng: Optional[float] = Field(default=None, ge=-180, le=180)


@router.get("/api/datasets/status")
def datasets_status():
    """Honest inventory of live data tables, reference datasets, and missing GIS/statistics layers."""
    with db() as c:
        n_live_mkts = c.execute("SELECT COUNT(*) FROM live_markets").fetchone()[0]
        n_live_prices = c.execute("SELECT COUNT(*) FROM market_prices WHERE is_simulated=0").fetchone()[0]
        n_routes = c.execute("SELECT COUNT(*) FROM route_estimates WHERE status='ok'").fetchone()[0]
        n_vc = c.execute("SELECT COUNT(*) FROM vehicle_categories").fetchone()[0]
        n_sett = c.execute("SELECT COUNT(*) FROM settlements").fetchone()[0]
        n_dist = c.execute("SELECT COUNT(*) FROM districts").fetchone()[0]
        n_mand = c.execute("SELECT COUNT(*) FROM mandals").fetchone()[0]
        n_vill = c.execute("SELECT COUNT(*) FROM villages").fetchone()[0]
        n_road = c.execute("SELECT COUNT(*) FROM road_network").fetchone()[0]
        n_ag = c.execute("SELECT COUNT(*) FROM agricultural_statistics").fetchone()[0]
        n_farm = c.execute("SELECT COUNT(*) FROM farm_field_observations").fetchone()[0]
        n_hist = c.execute("SELECT COUNT(*) FROM recommendations").fetchone()[0]

    rows = [
        {"dataset_key": "live_markets", "category": "markets", "title": "Live Telangana AGMARKNET Markets", "table_name": "live_markets", "row_count": n_live_mkts, "status": "ACTUAL" if n_live_mkts else "UNAVAILABLE", "notes": "Official reporting Telangana APMC & Rythu Bazar markets geocoded via OpenStreetMap Nominatim."},
        {"dataset_key": "live_market_prices", "category": "market_prices", "title": "Official Daily Mandi Prices (AGMARKNET)", "table_name": "market_prices", "row_count": n_live_prices, "status": "ACTUAL" if n_live_prices else "UNAVAILABLE", "notes": f"Live feed via data.gov.in resource {config.AGMARKNET_RESOURCE_ID}."},
        {"dataset_key": "cached_routes", "category": "transportation", "title": "Road Routes (OSRM / ORS)", "table_name": "route_estimates", "row_count": n_routes, "status": "CALCULATED" if n_routes else "EMPTY", "notes": "Real driving distances cached on demand; straight-line distances are never substituted."},
        {"dataset_key": "vehicle_categories", "category": "transportation", "title": "Vehicle Payload Classes (VC01–VC05)", "table_name": "vehicle_categories", "row_count": n_vc, "status": "ESTIMATED", "notes": "5 nominal vehicle classes (500–5,000 kg) with configurable transport rates."},
        {"dataset_key": "recommendations", "category": "history", "title": "Saved Farmer Recommendations", "table_name": "recommendations", "row_count": n_hist, "status": "ACTUAL" if n_hist else "EMPTY", "notes": "Persisted live recommendations for revisit and comparison."},
        {"dataset_key": "settlements", "category": "geography", "title": "Pilot Settlement Reference Points", "table_name": "settlements", "row_count": n_sett, "status": "ESTIMATED" if n_sett else "UNAVAILABLE", "notes": "Ghatkesar origin reference point (EPSG:4326); additional locations resolved live via Nominatim."},
        {"dataset_key": "districts", "category": "geography", "title": "District Boundaries (GeoJSON)", "table_name": "districts", "row_count": n_dist, "status": "ACTUAL" if n_dist else "UNAVAILABLE", "notes": "No district polygon GeoJSON supplied yet; schema ready (EPSG:4326)."},
        {"dataset_key": "mandals", "category": "geography", "title": "Mandal Boundaries (GeoJSON)", "table_name": "mandals", "row_count": n_mand, "status": "ACTUAL" if n_mand else "UNAVAILABLE", "notes": "No mandal polygon GeoJSON supplied yet; schema ready (EPSG:4326)."},
        {"dataset_key": "villages", "category": "geography", "title": "Village Boundaries (GeoJSON)", "table_name": "villages", "row_count": n_vill, "status": "ACTUAL" if n_vill else "UNAVAILABLE", "notes": "No village polygon GeoJSON supplied yet; schema ready (EPSG:4326)."},
        {"dataset_key": "road_network", "category": "geography", "title": "Road Network Layer (GeoJSON)", "table_name": "road_network", "row_count": n_road, "status": "ACTUAL" if n_road else "UNAVAILABLE", "notes": "Routing powered directly by live OSRM/ORS APIs."},
        {"dataset_key": "agricultural_statistics", "category": "agriculture", "title": "Crop Area, Soil & Irrigation Stats", "table_name": "agricultural_statistics", "row_count": n_ag, "status": "ACTUAL" if n_ag else "UNAVAILABLE", "notes": "No district/mandal statistics CSV supplied yet; zero fabricated records."},
        {"dataset_key": "farm_field_observations", "category": "agriculture", "title": "Farm Field Observations", "table_name": "farm_field_observations", "row_count": n_farm, "status": "ACTUAL" if n_farm else "UNAVAILABLE", "notes": "No farm-parcel observation CSV supplied yet; schema ready."},
    ]
    return {
        "inventory": rows,
        "summary": {
            "total_datasets": len(rows),
            "populated": sum(1 for r in rows if r["row_count"] > 0),
            "empty_or_unavailable": sum(1 for r in rows if r["row_count"] == 0),
            "official_api_configured": bool(config.DATA_GOV_IN_API_KEY),
            "limitations": [
                "No district/mandal/village boundary GeoJSON files supplied yet.",
                "No crop-area, soil, irrigation, or farm-field statistics CSVs supplied yet.",
                "Default vehicle transport rates are configurable estimates; confirm quotes with local transporters.",
            ],
        },
    }


@router.get("/api/vehicles")
def vehicles():
    return get_vehicles_payload()


@router.get("/api/live/markets")
def live_markets_list():
    return get_live_markets()


@router.get("/api/markets/nearby", dependencies=[rl_api])
def markets_nearby(
    lat: float = Query(17.4494, ge=-90, le=90),
    lng: float = Query(78.6853, ge=-180, le=180),
    max_km: float = Query(250.0, gt=0, le=600),
    commodity: str = Query("Tomato"),
    state: str = Query("Telangana"),
):
    mkts = get_live_markets()
    feed = fetch_live_prices(commodity, state)
    by_mid = {r["market_id"]: r for r in feed["records"]}
    out = []
    for m in mkts:
        rt = (
            get_route(lat, lng, m["market_id"], m["latitude"], m["longitude"])
            if m["has_coordinates"]
            else {"status": "unavailable", "distance_km": None, "duration_minutes": None, "provider": None}
        )
        pr = by_mid.get(m["market_id"])
        within = rt["distance_km"] is not None and rt["distance_km"] <= max_km
        out.append({
            **m,
            "market_name": m["display_name"],
            "agmarknet_name": m["market_name"],
            "route": rt,
            "distance_basis": "locality_centre_not_verified_yard" if not m["verified"] else "verified_yard",
            "recommendable": bool(m["verified"]),
            "within_max_km": within,
            "latest_price": pr,
            "freshness": pr["freshness"] if pr else None,
        })
    out.sort(key=lambda x: (0 if x["route"]["distance_km"] is not None else 1, x["route"]["distance_km"] or 1e9))
    return {
        "origin": {"latitude": lat, "longitude": lng},
        "max_km": max_km,
        "data_mode": feed["mode"],
        "data_source": feed["source"],
        "updated_date": feed.get("updated_date"),
        "notice": feed.get("notice"),
        "markets": out,
    }


@router.get("/api/markets/prices")
def markets_prices(
    commodity: str = Query("Tomato"),
    state: Optional[str] = Query("Telangana"),
    district: Optional[str] = Query(None),
    variety: Optional[str] = Query(None),
    force: bool = Query(False),
):
    """Returns live official AGMARKNET prices from data.gov.in (no simulated fallback)."""
    feed = fetch_live_prices(commodity, state or "Telangana", force=force)
    recs = feed["records"]
    if district:
        recs = [r for r in recs if (r.get("district") or "").lower() == district.lower()]
    if variety:
        recs = [r for r in recs if (r.get("variety") or "").lower() == variety.lower()]
    return {
        "mode": feed["mode"],
        "source": feed["source"],
        "updated_date": feed.get("updated_date"),
        "retrieved_at": feed.get("retrieved_at"),
        "notice": feed.get("notice"),
        "count": len(recs),
        "records": recs,
    }


@router.post("/api/markets/compare", dependencies=[rl_api])
def markets_compare(body: CompareIn):
    res = compare_markets_detailed(
        origin_lat=body.origin_lat,
        origin_lng=body.origin_lng,
        quantity=body.quantity,
        unit=body.unit,
        quality=body.quality,
        waiting_days=body.waiting_days,
        vehicle_id=body.vehicle_id,
        use_sample_assumptions=body.use_sample_assumptions,
        rate_per_km=body.rate_per_km,
        fixed_trip_charge=body.fixed_trip_charge,
        min_charge=body.min_charge,
        return_trip_charged=body.return_trip_charged,
        loading_per_quintal=body.loading_per_quintal,
        unloading_per_quintal=body.unloading_per_quintal,
        market_fee_percent=body.market_fee_percent,
        handling_flat=body.handling_flat,
        storage_per_quintal_day=body.storage_per_quintal_day,
        spoilage_rate=body.spoilage_rate,
        other_cost=body.other_cost,
        market_ids=body.market_ids,
        max_distance_km=body.max_distance_km,
        near_tie_pct=body.near_tie_pct,
    )
    if body.save_history:
        rec_id = save_recommendation_record(
            session_id=body.session_id,
            payload=res,
            meta={
                "crop": "tomato",
                "quantity": body.quantity,
                "unit": body.unit,
                "village": body.village or f"{body.origin_lat:.3f}, {body.origin_lng:.3f}",
                "quality": body.quality,
                "vehicle_id": res["vehicle"]["vehicle_id"],
                "source": "markets_compare",
            },
        )
        res["history_id"] = rec_id
    return res


@router.post("/api/recommendations/generate", dependencies=[rl_api])
def recommendations_generate(body: CompareIn):
    body.save_history = True
    return markets_compare(body)


@router.post("/api/profit/calculate", dependencies=[rl_api])
def profit_calculate(body: ProfitCalcIn):
    road_km = body.road_distance_km
    route_info = None
    market_name = None
    if body.market_id:
        mkts = {m["market_id"]: m for m in get_live_markets()}
        m = mkts.get(body.market_id)
        if m:
            market_name = m["display_name"]
            if road_km is None and body.origin_lat is not None and body.origin_lng is not None and m["has_coordinates"]:
                route_info = get_route(body.origin_lat, body.origin_lng, m["market_id"], m["latitude"], m["longitude"])
                road_km = route_info["distance_km"]
    vehicle = resolve_vehicle_spec(
        vehicle_id=body.vehicle_id,
        use_estimated_defaults=body.use_sample_assumptions,
        rate_per_km=body.rate_per_km,
        fixed_trip_charge=body.fixed_trip_charge,
        min_charge=body.min_charge,
        return_trip_charged=body.return_trip_charged,
    )
    costs = resolve_detailed_costs(
        use_estimated_defaults=body.use_sample_assumptions,
        loading_per_quintal=body.loading_per_quintal,
        unloading_per_quintal=body.unloading_per_quintal,
        market_fee_percent=body.market_fee_percent,
        handling_flat=body.handling_flat,
        storage_per_quintal_day=body.storage_per_quintal_day,
        waiting_days=body.waiting_days,
        spoilage_rate=body.spoilage_rate,
        other_cost=body.other_cost,
    )
    res = calculate_detailed(
        quantity=body.quantity,
        unit=body.unit,
        price_value=body.price_value,
        price_unit=body.price_unit,
        road_distance_km=road_km,
        vehicle=vehicle,
        costs=costs,
        market_id=body.market_id or "custom",
    )
    res["market_name"] = market_name
    res["route"] = route_info
    res["road_distance_km"] = road_km
    res["cost_notice"] = (
        "Blank expense fields use configurable estimated defaults. Replace with actual quotes for exact costing."
        if (vehicle.cost_status == "ESTIMATED" or costs.assumption_label == "ESTIMATED") else None
    )
    return res


@router.get("/api/recommendations/history")
def recommendations_history(session_id: str = Query(..., min_length=8, max_length=64), limit: int = Query(30, ge=1, le=100)):
    # PRIVACY: history is scoped to ONE session id (a random, unguessable token). There is no "list everyone's records".
    items = list_recommendation_history(session_id=session_id, limit=limit)
    return {"count": len(items), "items": items}


@router.get("/api/recommendations/history/{rec_id}")
def recommendations_history_detail(rec_id: int, session_id: str = Query(..., min_length=8, max_length=64)):
    with db() as c:
        row = c.execute(
            """SELECT r.id, r.session_id, r.payload, r.created_at,
                      d.crop, d.quantity, d.unit, d.village, d.quality
               FROM recommendations r
               LEFT JOIN farmer_crop_details d ON d.session_id = r.session_id
               WHERE r.id=? AND r.session_id=?""",
            (rec_id, session_id),
        ).fetchone()
    if not row:  # also returned when the record belongs to another session: do not reveal that it exists
        raise HTTPException(404, "Recommendation record not found")
    return {
        "id": row["id"],
        "session_id": row["session_id"],
        "created_at": row["created_at"],
        "crop": row["crop"],
        "quantity": row["quantity"],
        "unit": row["unit"],
        "village": row["village"],
        "quality": row["quality"],
        "payload": json.loads(row["payload"]),
    }


@router.get("/api/agriculture/statistics")
def agriculture_statistics():
    """Returns live Telangana AGMARKNET market summary + DB agricultural statistics (zero fabricated rows)."""
    feed = fetch_live_prices("Tomato", "Telangana")
    with db() as c:
        stats_rows = [dict(r) for r in c.execute("SELECT * FROM agricultural_statistics")]
        field_rows = [dict(r) for r in c.execute("SELECT * FROM farm_field_observations")]
        vehicles_rows = [dict(r) for r in c.execute("SELECT * FROM vehicle_categories ORDER BY nominal_capacity_kg")]

    by_district: dict[str, list[float]] = {}
    by_variety: dict[str, int] = {}
    for rec in feed["records"]:
        d = rec.get("district") or "Unknown"
        by_district.setdefault(d, []).append(rec["modal_price"])
        v = f"{rec.get('variety') or 'Unknown'} / {rec.get('grade') or 'Unknown'}"
        by_variety[v] = by_variety.get(v, 0) + 1

    return {
        "agricultural_statistics": {
            "status": "ACTUAL" if stats_rows else "UNAVAILABLE",
            "count": len(stats_rows),
            "records": stats_rows,
            "note": (
                "Verified agricultural statistics loaded."
                if stats_rows
                else "No crop-area, soil, or irrigation statistics CSVs have been uploaded yet. Zero records fabricated."
            ),
        },
        "farm_field_observations": {
            "status": "ACTUAL" if field_rows else "UNAVAILABLE",
            "count": len(field_rows),
            "records": field_rows,
            "note": (
                "Verified farm observations loaded."
                if field_rows
                else "No farm-parcel or field-level observations have been uploaded yet."
            ),
        },
        "live_market_summary": {
            "status": "ACTUAL" if feed["records"] else "UNAVAILABLE",
            "source": feed["source"],
            "updated_date": feed.get("updated_date"),
            "total_records": len(feed["records"]),
            "districts": [
                {"district": k, "count": len(v), "avg_modal": round(sum(v) / len(v), 2), "min_modal": min(v), "max_modal": max(v)}
                for k, v in sorted(by_district.items(), key=lambda x: -sum(x[1]) / len(x[1]))
            ],
            "varieties": [{"label": k, "count": v} for k, v in sorted(by_variety.items(), key=lambda x: -x[1])],
            "records": sorted(feed["records"], key=lambda x: -x["modal_price"]),
        },
        "vehicle_capacity_reference": vehicles_rows,
    }


@router.get("/api/geography/overview")
def geography_overview():
    mkts = get_live_markets()
    with db() as c:
        settlements = [dict(r) for r in c.execute("SELECT * FROM settlements")]
        routes = [dict(r) for r in c.execute("SELECT * FROM route_estimates WHERE status='ok' ORDER BY id DESC LIMIT 50")]
        counts = {
            "districts": c.execute("SELECT COUNT(*) FROM districts").fetchone()[0],
            "mandals": c.execute("SELECT COUNT(*) FROM mandals").fetchone()[0],
            "villages": c.execute("SELECT COUNT(*) FROM villages").fetchone()[0],
            "settlements": len(settlements),
            "road_network": c.execute("SELECT COUNT(*) FROM road_network").fetchone()[0],
        }
    return {
        "crs": "EPSG:4326",
        "pilot_origin": settlements[0] if settlements else None,
        "markets": [{**m, "market_name": m["display_name"], "agmarknet_name": m["market_name"]} for m in mkts],
        "settlements": settlements,
        "cached_routes": routes,
        "layers": [
            {"key": "markets", "label": "Live AGMARKNET markets (Telangana)", "count": len(mkts), "status": "ACTUAL", "note": "9 official reporting APMC / Rythu Bazar locations geocoded via OpenStreetMap."},
            {"key": "settlements", "label": "Origin reference points", "count": counts["settlements"], "status": "ESTIMATED" if counts["settlements"] else "UNAVAILABLE", "note": "Ghatkesar reference point (EPSG:4326)."},
            {"key": "districts", "label": "District boundaries (GeoJSON)", "count": counts["districts"], "status": "ACTUAL" if counts["districts"] else "UNAVAILABLE", "note": "33 official Telangana district boundary polygons from TGRAC (EPSG:4326)." if counts["districts"] else "No district boundary GeoJSON supplied yet."},
            {"key": "mandals", "label": "Mandal boundaries (GeoJSON)", "count": counts["mandals"], "status": "ACTUAL" if counts["mandals"] else "UNAVAILABLE", "note": "No mandal boundary GeoJSON supplied yet."},
            {"key": "villages", "label": "Village boundaries (GeoJSON)", "count": counts["villages"], "status": "ACTUAL" if counts["villages"] else "UNAVAILABLE", "note": "No village boundary GeoJSON supplied yet."},
            {"key": "road_network", "label": "Road network (GeoJSON)", "count": counts["road_network"], "status": "ACTUAL" if counts["road_network"] else "UNAVAILABLE", "note": "Live driving routes fetched via OSRM / OpenRouteService."},
        ],
    }


@router.get("/api/geography/districts")
def geo_districts():
    with db() as c:
        rows = [dict(r) for r in c.execute("SELECT * FROM districts")]
    return {"crs": "EPSG:4326", "status": "ACTUAL" if rows else "UNAVAILABLE", "count": len(rows), "records": rows}


@router.get("/api/geography/mandals")
def geo_mandals():
    with db() as c:
        rows = [dict(r) for r in c.execute("SELECT * FROM mandals")]
    return {"crs": "EPSG:4326", "status": "ACTUAL" if rows else "UNAVAILABLE", "count": len(rows), "records": rows}


@router.get("/api/geography/villages")
def geo_villages():
    with db() as c:
        rows = [dict(r) for r in c.execute("SELECT * FROM villages")]
    return {"crs": "EPSG:4326", "status": "ACTUAL" if rows else "UNAVAILABLE", "count": len(rows), "records": rows}


@router.get("/api/geography/settlements")
def geo_settlements():
    with db() as c:
        rows = [dict(r) for r in c.execute("SELECT * FROM settlements")]
    return {"crs": "EPSG:4326", "status": "ESTIMATED" if rows else "UNAVAILABLE", "count": len(rows), "records": rows}


@router.post("/api/geography/route", dependencies=[rl_api])
def geo_route(body: RouteIn):
    d_lat, d_lng = body.dest_lat, body.dest_lng
    market_name = None
    if body.market_id:
        m = next((x for x in get_live_markets() if x["market_id"] == body.market_id), None)
        if not m:
            raise HTTPException(404, "Market not found")
        d_lat, d_lng = m["latitude"], m["longitude"]
        market_name = m["display_name"]
    if d_lat is None or d_lng is None:
        raise HTTPException(400, "Provide market_id or dest_lat + dest_lng")
    res = route_with_geometry(body.origin_lat, body.origin_lng, d_lat, d_lng)
    res["market_id"] = body.market_id
    res["market_name"] = market_name
    return res


@router.get("/api/prices/trends")
def price_trends(
    commodity: str = Query("Tomato"),
    market_id: Optional[str] = Query(None),
):
    """Returns strictly real stored official AGMARKNET observations — never invents missing dates."""
    sql = """SELECT market_id, market_name, district, state, commodity, variety, grade,
                    min_price, max_price, modal_price, price_unit, reported_date, source, is_simulated
             FROM market_prices
             WHERE LOWER(commodity)=LOWER(?) AND is_simulated=0"""
    params: list = [commodity]
    if market_id:
        sql += " AND market_id=?"
        params.append(market_id)
    sql += " ORDER BY reported_date ASC, modal_price DESC"
    with db() as c:
        stored = [dict(r) for r in c.execute(sql, params)]
    distinct_dates = sorted({r["reported_date"] for r in stored})
    return {
        "commodity": commodity,
        "stored_records_count": len(stored),
        "distinct_dates": distinct_dates,
        "has_multi_day_history": len(distinct_dates) >= 2,
        "stored_records": stored,
        "note": (
            "Multi-day official AGMARKNET price history accumulated automatically as daily records are fetched."
            if len(distinct_dates) >= 2
            else "Official AGMARKNET API provides today's snapshot. Multi-day trends accumulate automatically as daily data is collected — no synthetic history is ever generated."
        ),
    }


@router.post("/api/assistant/chat", dependencies=[rl_api])
def assistant_chat(body: AssistantChatIn):
    from .conversation_routes import ensure_conversation, append_message_db
    cid = body.conversation_id
    if cid:
        ensure_conversation(cid, title=body.message[:60])
        append_message_db(cid, "user", content_en=body.message, content_te=body.message, message_type="text", msg_id=body.user_message_id)
    res = handle_chat(
        message=body.message,
        context=body.context,
        use_sample_assumptions=body.use_sample_assumptions,
        session_id=body.session_id or cid,
        language_override=body.language,
    )
    if cid:
        ai_msg = append_message_db(
            cid,
            "ai",
            content_en=res.get("reply_en"),
            content_te=res.get("reply_te"),
            message_type="recommendation" if res.get("recommendation") else "text",
            metadata={
                "status": res.get("status"),
                "extracted": res.get("extracted"),
                "missing_fields": res.get("missing_fields"),
                "suggestions": res.get("suggestions"),
                "recommendation": res.get("recommendation"),
            },
        )
        ts = ai_msg["created_at"]
        with db() as c:
            row = c.execute("SELECT original_context_json FROM conversations WHERE id=?", (cid,)).fetchone()
            if row and not row["original_context_json"] and res.get("extracted"):
                c.execute("UPDATE conversations SET original_context_json=? WHERE id=?", (json.dumps(res["extracted"]), cid))
            if res.get("extracted"):
                c.execute("UPDATE conversations SET active_context_json=?, updated_at=? WHERE id=?", (json.dumps(res["extracted"]), ts, cid))
            if res.get("recommendation"):
                c.execute("UPDATE conversations SET latest_recommendation_json=?, updated_at=? WHERE id=?", (json.dumps(res["recommendation"]), ts, cid))
        res["conversation_id"] = cid
        res["ai_message_id"] = ai_msg["id"]
    return res


@router.post("/api/assistant/voice", dependencies=[rl_api])
def assistant_voice():
    p = get_provider()
    return {
        "speech_recognition": "client_web_speech_te_IN",
        "server_tts_available": p.available(),
        "server_tts_provider": p.name if p.available() else None,
        "note": "Use browser Web Speech API (te-IN / en-IN) for voice input. Audio synthesis uses browser Telugu voice or optional Sarvam /api/tts.",
    }
