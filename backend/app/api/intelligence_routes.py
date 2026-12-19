"""REST API endpoints for the Autonomous Agricultural Market Intelligence Engine.

Strictly additive backend routes preserving all existing frontend API contracts.
"""
from __future__ import annotations
from typing import Literal, Optional
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from ..services.multicrop_engine import get_crop_record, recommend_multicrop
from ..services.intelligence.analytics import (
    analyze_demand_intelligence,
    analyze_price_intelligence,
    evaluate_risk,
    latest_data_quality_report,
    run_data_quality_audit,
)
from ..services.intelligence.simulation import compare_vehicles_for_shipment, run_what_if_scenario
from ..services.intelligence.memory_and_jobs import (
    clear_preferences,
    get_preferences,
    list_job_runs,
    run_job,
    upsert_preferences,
)
from ..services.intelligence.sources import list_sources
from ..services.intelligence.orchestrator import (
    get_trace,
    handle_autonomous_query,
    list_traces,
    run_autonomous_analysis,
)

router = APIRouter(prefix="/api/intelligence", tags=["autonomous-intelligence"])


class LocationObj(BaseModel):
    district: Optional[str] = None
    mandal: Optional[str] = None
    village: Optional[str] = None
    query: Optional[str] = None
    latitude: Optional[float] = Field(default=None, ge=-90, le=90)
    longitude: Optional[float] = Field(default=None, ge=-180, le=180)


class AnalyzeReq(BaseModel):
    crop_id: str = Field(min_length=1, max_length=100)
    quantity: float = Field(gt=0, le=1_000_000)
    unit: Literal["kg", "quintal", "tonne"] = "kg"
    location_query: Optional[str] = None
    origin_lat: Optional[float] = Field(default=None, ge=-90, le=90)
    origin_lng: Optional[float] = Field(default=None, ge=-180, le=180)
    district: Optional[str] = None
    mandal: Optional[str] = None
    location: Optional[LocationObj] = None
    vehicle_id: Optional[str] = None
    vehicle_type: Optional[str] = None
    waiting_days: int = Field(default=0, ge=0, le=60)
    max_distance_km: float = Field(default=150.0, gt=0, le=600)
    price_change_pct: float = Field(default=0.0, ge=-80, le=200)
    transport_change_pct: float = Field(default=0.0, ge=-80, le=300)
    target_market_query: Optional[str] = None
    session_id: Optional[str] = None
    owner_id: Optional[str] = None
    language: Literal["en", "te"] = "en"


class QueryReq(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    context: Optional[dict] = None
    session_id: Optional[str] = None
    owner_id: Optional[str] = None
    language: Optional[Literal["en", "te"]] = None


class WhatIfReq(BaseModel):
    crop_id: str
    quantity: float = Field(gt=0, le=1_000_000)
    unit: Literal["kg", "quintal", "tonne"] = "kg"
    location_query: Optional[str] = None
    origin_lat: Optional[float] = Field(default=None, ge=-90, le=90)
    origin_lng: Optional[float] = Field(default=None, ge=-180, le=180)
    market_id: Optional[str] = None
    vehicle_id: Optional[str] = None
    waiting_days_delta: int = Field(default=0, ge=0, le=60)
    price_change_pct: float = Field(default=0.0, ge=-80, le=200)
    transport_change_pct: float = Field(default=0.0, ge=-80, le=300)
    new_quantity: Optional[float] = Field(default=None, gt=0, le=1_000_000)
    new_unit: Optional[Literal["kg", "quintal", "tonne"]] = None
    new_vehicle_id: Optional[str] = None
    other_cost: float = Field(default=0.0, ge=0, le=10_000_000)


class VehicleOptReq(BaseModel):
    crop_id: str
    quantity: float = Field(gt=0, le=1_000_000)
    unit: Literal["kg", "quintal", "tonne"] = "kg"
    modal_price: float = Field(gt=0)
    price_unit: str = "Rs/Quintal"
    distance_km: float = Field(gt=0, le=1000)
    waiting_days: int = Field(default=0, ge=0, le=60)
    spoilage_rate: Optional[float] = Field(default=None, ge=0, lt=1)
    other_cost: float = Field(default=0.0, ge=0, le=10_000_000)


class RiskReq(BaseModel):
    crop_id: str
    distance_km: Optional[float] = Field(default=None, ge=0)
    price_volatility_pct: Optional[float] = Field(default=None, ge=0)
    data_age_hours: Optional[float] = Field(default=None, ge=0)
    trips: int = Field(default=1, ge=1)
    missing_fields: list[str] = Field(default_factory=list)
    is_simulated: bool = False


class PrefsReq(BaseModel):
    preferred_language: Optional[Literal["en", "te"]] = None
    frequent_location: Optional[str] = None
    frequent_lat: Optional[float] = Field(default=None, ge=-90, le=90)
    frequent_lng: Optional[float] = Field(default=None, ge=-180, le=180)
    frequent_crops: Optional[list[str]] = None
    typical_quantity_kg: Optional[float] = Field(default=None, gt=0)
    preferred_vehicle_id: Optional[str] = None
    saved_markets: Optional[list[str]] = None
    consent_granted: Optional[bool] = None


@router.post("/analyze")
def analyze_endpoint(body: AnalyzeReq):
    d = body.model_dump()
    loc = d.pop("location", None)
    vt = d.pop("vehicle_type", None)
    if loc:
        if d["origin_lat"] is None: d["origin_lat"] = loc.get("latitude")
        if d["origin_lng"] is None: d["origin_lng"] = loc.get("longitude")
        if not d["location_query"]: d["location_query"] = loc.get("village") or loc.get("query") or loc.get("mandal") or loc.get("district")
        if not d["district"]: d["district"] = loc.get("district")
        if not d["mandal"]: d["mandal"] = loc.get("mandal")
    if not d["vehicle_id"] and vt:
        d["vehicle_id"] = vt
    res = run_autonomous_analysis(**d)
    if res["status"] == "unsupported_crop":
        raise HTTPException(404, res["error"])
    if res["status"] == "location_error":
        raise HTTPException(400, res["error"])
    return res


@router.post("/query")
def query_endpoint(body: QueryReq):
    return handle_autonomous_query(
        message=body.message,
        context=body.context,
        session_id=body.session_id,
        owner_id=body.owner_id,
        language_override=body.language,
    )


@router.get("/price-trends/{crop_id}")
def price_trends_endpoint(
    crop_id: str,
    mode: Literal["simulation", "official"] = Query("simulation"),
    market_id: Optional[str] = Query(None),
):
    return analyze_price_intelligence(crop_id=crop_id, mode=mode, market_id=market_id)


@router.get("/demand/{crop_id}")
def demand_endpoint(crop_id: str, market_id: Optional[str] = Query(None)):
    return analyze_demand_intelligence(crop_id=crop_id, market_id=market_id)


@router.post("/what-if")
def what_if_endpoint(body: WhatIfReq):
    crop = get_crop_record(body.crop_id)
    if not crop:
        raise HTTPException(404, f"Crop '{body.crop_id}' not found")
    rec = recommend_multicrop(
        crop_id=crop["crop_id"],
        quantity=body.quantity,
        unit=body.unit,
        origin_lat=body.origin_lat,
        origin_lng=body.origin_lng,
        location_query=body.location_query,
        vehicle_id=body.vehicle_id,
    )
    if rec["status"] != "ok" or not rec.get("markets"):
        raise HTTPException(400, rec.get("error", "No eligible baseline market found for scenario."))
    base_mkt = next(
        (m for m in rec["markets"] if body.market_id and m["market_id"] == body.market_id),
        rec["markets"][0],
    )
    try:
        return run_what_if_scenario(
            crop=crop,
            baseline_market=base_mkt,
            quantity=body.quantity,
            unit=body.unit,
            vehicle_id=body.vehicle_id,
            waiting_days_delta=body.waiting_days_delta,
            price_change_pct=body.price_change_pct,
            transport_change_pct=body.transport_change_pct,
            new_quantity=body.new_quantity,
            new_unit=body.new_unit,
            new_vehicle_id=body.new_vehicle_id,
            other_cost=body.other_cost,
        )
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.post("/vehicles/optimize")
def optimize_vehicles_endpoint(body: VehicleOptReq):
    crop = get_crop_record(body.crop_id)
    if not crop:
        raise HTTPException(404, f"Crop '{body.crop_id}' not found")
    return compare_vehicles_for_shipment(
        crop=crop,
        quantity=body.quantity,
        unit=body.unit,
        modal_price=body.modal_price,
        price_unit=body.price_unit,
        distance_km=body.distance_km,
        waiting_days=body.waiting_days,
        spoilage_rate=body.spoilage_rate,
        other_cost=body.other_cost,
    )


@router.post("/risk")
def risk_endpoint(body: RiskReq):
    crop = get_crop_record(body.crop_id)
    if not crop:
        raise HTTPException(404, f"Crop '{body.crop_id}' not found")
    return evaluate_risk(
        crop=crop,
        distance_km=body.distance_km,
        price_volatility_pct=body.price_volatility_pct,
        data_age_hours=body.data_age_hours,
        trips=body.trips,
        missing_fields=body.missing_fields,
        is_simulated=body.is_simulated,
    )


@router.get("/sources")
def sources_endpoint():
    rows = list_sources()
    return {"count": len(rows), "sources": rows}


@router.get("/data-quality")
def data_quality_latest():
    rep = latest_data_quality_report()
    return rep or {"status": "no_audit_run_yet"}


@router.post("/data-quality/run")
def data_quality_run(scope: Literal["all", "simulation", "official"] = Query("all")):
    return run_data_quality_audit(scope=scope)


@router.get("/preferences/{owner_id}")
def get_prefs_endpoint(owner_id: str):
    prefs = get_preferences(owner_id)
    if not prefs:
        raise HTTPException(404, f"No saved preferences for '{owner_id}'.")
    return prefs


@router.put("/preferences/{owner_id}")
def put_prefs_endpoint(owner_id: str, body: PrefsReq):
    return upsert_preferences(owner_id, body.model_dump(exclude_none=True))


@router.delete("/preferences/{owner_id}")
@router.post("/preferences/{owner_id}/clear")
def delete_prefs_endpoint(owner_id: str):
    deleted = clear_preferences(owner_id)
    return {"owner_id": owner_id, "deleted": deleted}


@router.get("/jobs")
def list_jobs_endpoint(limit: int = Query(25, ge=1, le=100)):
    return list_job_runs(limit=limit)


@router.post("/jobs/{job_name}/run")
def run_job_endpoint(job_name: str):
    try:
        return run_job(job_name)
    except KeyError as e:
        raise HTTPException(404, str(e))


@router.get("/traces")
def list_traces_endpoint(limit: int = Query(30, ge=1, le=100), session_id: Optional[str] = Query(None)):
    rows = list_traces(limit=limit, session_id=session_id)
    return {"count": len(rows), "traces": rows}


@router.get("/traces/{trace_id}")
def get_trace_endpoint(trace_id: str):
    tr = get_trace(trace_id)
    if not tr:
        raise HTTPException(404, f"Trace '{trace_id}' not found.")
    return tr
