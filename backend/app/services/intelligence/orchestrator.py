"""Autonomous Agricultural Market Intelligence Orchestrator.

Coordinates specialized deterministic backend agents:
1. RequestUnderstandingAgent (EN/TE/mixed intent & entity extraction)
2. CropIntelligenceAgent
3. LocationIntelligenceAgent (always prioritizes latest explicit input over memory)
4. MarketDiscoveryAgent (5 independent objectives: nearest, highest price, lowest transport, most profitable, best risk-adjusted)
5. PriceIntelligenceAgent
6. DemandIntelligenceAgent
7. TransportOptimizationAgent (multi-vehicle comparison)
8. RiskAnalysisAgent
9. WhatIfSimulationService (follow-up scenarios)
10. ExplanationAgent (bilingual EN/TE, deterministic numbers only)
11. ExecutionTracer (step-by-step observability persisted to `execution_traces`)
"""
from __future__ import annotations
import json
import re
import time
import uuid
from datetime import datetime, timezone
from ...db import db
from ..assistant.service import extract_entities as base_extract_entities
from ..multicrop_engine import get_crop_record, recommend_multicrop, resolve_location_dynamic, is_in_telangana
from .db_schema import init_intelligence_tables
from .analytics import analyze_price_intelligence, analyze_demand_intelligence, evaluate_risk
from .simulation import compare_vehicles_for_shipment, run_what_if_scenario
from .memory_and_jobs import get_preferences, record_farmer_interaction
from .sources import record_source_retrieval


def _inr(v: float | None) -> str:
    return "N/A" if v is None else f"₹{v:,.0f}"


# ---------------------------------------------------------------------------
# 1. Request Understanding Agent (English / Telugu / Mixed)
# ---------------------------------------------------------------------------
_PCT_DELTA_PAT = re.compile(
    r"(increase|up|rise|higher|decrease|down|drop|fall|lower)\s*(?:by)?\s*(\d+(?:\.\d+)?)\s*%|\s*([+-]\d+(?:\.\d+)?)\s*%",
    re.I,
)
_EXPLAIN_MKT_PAT = re.compile(r"why\s+is\s+([A-Za-z][A-Za-z\s]{2,30}?)\s+(?:less|not|lower|ranked)", re.I)
_TRANSPORT_DELTA_PAT = re.compile(r"transport(?:ation)?\s*(?:cost|rate)?\s*(?:increases?|up|rises?)\s*(?:by)?\s*(\d+(?:\.\d+)?)\s*%", re.I)


def understand_request(message: str, context: dict | None = None, owner_id: str | None = None) -> dict:
    """Extract intent, entities, follow-up deltas, and safely blend farmer preferences without overriding explicit input."""
    ext = base_extract_entities(message, context)
    t = (message or "").strip()
    tl = t.lower()

    # Intent detection
    intent = "recommend"
    if re.search(r"what\s+if|suppose|wait\s+\d|hold\s+\d|if\s+i\s+wait|if\s+price|if\s+transport|రోజులు\s*ఆగితే", tl):
        intent = "what_if"
    elif re.search(r"why\s+is\s+.+\s+(?:less|lower|not|worse)", tl):
        intent = "explain_market"
    elif re.search(r"\bnearest\b|closest|సమీప|దగ్గరలో", tl) and not re.search(r"compare|best\s+return|most\s+profit", tl):
        intent = "nearest_market"
    elif re.search(r"compare.*vehicle|which\s+vehicle|mini\s*truck\s+or|auto\s+or", tl):
        intent = "vehicle_compare"
    elif re.search(r"compare\s+all|compare\s+markets|అన్ని\s*మార్కెట్", tl):
        intent = "compare_markets"

    # Price / transport scenario deltas
    price_delta_pct = 0.0
    pm = _PCT_DELTA_PAT.search(t)
    if pm and "transport" not in tl[: pm.start() + 12]:
        if pm.group(3):
            price_delta_pct = float(pm.group(3))
        else:
            mag = float(pm.group(2))
            price_delta_pct = -mag if pm.group(1).lower() in ("decrease", "down", "drop", "fall", "lower") else mag

    transport_delta_pct = 0.0
    tm = _TRANSPORT_DELTA_PAT.search(t)
    if tm:
        transport_delta_pct = float(tm.group(1))

    target_market_query = None
    em = _EXPLAIN_MKT_PAT.search(t)
    if em:
        target_market_query = em.group(1).strip()

    # Apply farmer preferences ONLY for missing fields (explicit user input always wins!)
    used_preferences = []
    if owner_id:
        prefs = get_preferences(owner_id)
        if prefs and prefs.get("consent_granted", True):
            if not ext.get("village") and not ext.get("location_explicit") and prefs.get("frequent_location"):
                ext["village"] = prefs["frequent_location"]
                ext["lat"] = prefs.get("frequent_lat")
                ext["lng"] = prefs.get("frequent_lng")
                used_preferences.append("frequent_location")
            if not ext.get("crop") and prefs.get("frequent_crops"):
                ext["crop"] = prefs["frequent_crops"][0]
                used_preferences.append("frequent_crop")
            if not ext.get("vehicle_id") and prefs.get("preferred_vehicle_id"):
                ext["vehicle_id"] = prefs["preferred_vehicle_id"]
                used_preferences.append("preferred_vehicle_id")

    # Wait-days override detection for what-if ("wait two days" word form)
    if re.search(r"wait\s+two\s+days?|hold\s+two\s+days?|రెండు\s*రోజులు", tl):
        ext["waiting_days"] = 2
    elif re.search(r"wait\s+(?:one|a)\s+day|hold\s+(?:one|a)\s+day|ఒక\s*రోజు", tl):
        ext["waiting_days"] = 1

    return {
        **ext,
        "intent": intent,
        "price_change_pct": price_delta_pct,
        "transport_change_pct": transport_delta_pct,
        "target_market_query": target_market_query,
        "used_preferences": used_preferences,
    }


# ---------------------------------------------------------------------------
# Trace Persistence
# ---------------------------------------------------------------------------
def _save_trace(trace: dict) -> str:
    init_intelligence_tables()
    with db() as c:
        c.execute(
            "INSERT OR REPLACE INTO execution_traces VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                trace["trace_id"], trace.get("session_id"), trace.get("owner_id"),
                trace.get("query_text"), trace.get("intent"), trace.get("crop_id"),
                trace.get("origin_name"), trace["status"], trace["duration_ms"],
                json.dumps(trace["steps"]), json.dumps(trace["missing_info"]),
                json.dumps(trace["failed_integrations"]), json.dumps(trace["data_sources"]),
                json.dumps(trace["output_summary"]), trace["created_at"],
            ),
        )
    return trace["trace_id"]


def list_traces(limit: int = 30, session_id: str | None = None) -> list[dict]:
    init_intelligence_tables()
    with db() as c:
        if session_id:
            rows = [dict(r) for r in c.execute("SELECT * FROM execution_traces WHERE session_id=? ORDER BY created_at DESC LIMIT ?", (session_id, limit))]
        else:
            rows = [dict(r) for r in c.execute("SELECT * FROM execution_traces ORDER BY created_at DESC LIMIT ?", (limit,))]
    for r in rows:
        for k in ("steps", "missing_info", "failed_integrations", "data_sources", "output_summary"):
            r[k] = json.loads(r.pop(f"{k}_json"))
    return rows


def get_trace(trace_id: str) -> dict | None:
    init_intelligence_tables()
    with db() as c:
        row = c.execute("SELECT * FROM execution_traces WHERE trace_id=?", (trace_id,)).fetchone()
    if not row:
        return None
    d = dict(row)
    for k in ("steps", "missing_info", "failed_integrations", "data_sources", "output_summary"):
        d[k] = json.loads(d.pop(f"{k}_json"))
    return d


# ---------------------------------------------------------------------------
# Core Autonomous Orchestration
# ---------------------------------------------------------------------------
_RISK_RANK_WEIGHT = {"Low": 0.0, "Moderate": 0.04, "High": 0.12, "Insufficient Information": 0.25}


def run_autonomous_analysis(
    crop_id: str,
    quantity: float,
    unit: str = "kg",
    location_query: str | None = None,
    origin_lat: float | None = None,
    origin_lng: float | None = None,
    district: str | None = None,
    mandal: str | None = None,
    vehicle_id: str | None = None,
    waiting_days: int = 0,
    max_distance_km: float = 150.0,
    price_change_pct: float = 0.0,
    transport_change_pct: float = 0.0,
    target_market_query: str | None = None,
    query_text: str | None = None,
    intent: str = "recommend",
    session_id: str | None = None,
    owner_id: str | None = None,
    language: str = "en",
) -> dict:
    """Execute the full modular autonomous intelligence pipeline and return structured recommendation + trace_id."""
    t_start = time.perf_counter()
    trace_id = f"tr_{uuid.uuid4().hex[:12]}"
    steps: list[dict] = []
    missing_info: list[str] = []
    failed_integrations: list[str] = []
    data_sources: list[dict] = []

    def _step(name: str, status: str, detail: str | None = None, ms: float = 0.0):
        steps.append({"step": name, "status": status, "duration_ms": round(ms, 2), "detail": detail})

    # Step 1: Crop Intelligence Agent
    s0 = time.perf_counter()
    crop = get_crop_record(crop_id)
    if not crop:
        _step("crop_intelligence", "failed", f"Unknown crop: {crop_id}", (time.perf_counter() - s0) * 1000)
        _save_trace({
            "trace_id": trace_id, "session_id": session_id, "owner_id": owner_id, "query_text": query_text,
            "intent": intent, "crop_id": crop_id, "origin_name": location_query, "status": "unsupported_crop",
            "duration_ms": round((time.perf_counter() - t_start) * 1000, 2), "steps": steps,
            "missing_info": ["valid_crop"], "failed_integrations": [], "data_sources": [],
            "output_summary": {"error": "unsupported_crop"}, "created_at": datetime.now(timezone.utc).isoformat(),
        })
        return {"status": "unsupported_crop", "error": f"Crop '{crop_id}' not found.", "trace_id": trace_id}
    _step("crop_intelligence", "ok", crop["english_name"], (time.perf_counter() - s0) * 1000)

    # Step 2: Location Intelligence Agent
    s0 = time.perf_counter()
    origin = resolve_location_dynamic(
        query=location_query, district=district, mandal=mandal,
        latitude=origin_lat, longitude=origin_lng,
    )
    if origin["status"] != "ok":
        _step("location_intelligence", "failed", origin.get("error"), (time.perf_counter() - s0) * 1000)
        _save_trace({
            "trace_id": trace_id, "session_id": session_id, "owner_id": owner_id, "query_text": query_text,
            "intent": intent, "crop_id": crop["crop_id"], "origin_name": location_query, "status": "location_error",
            "duration_ms": round((time.perf_counter() - t_start) * 1000, 2), "steps": steps,
            "missing_info": ["location"], "failed_integrations": ["location_resolution"], "data_sources": [],
            "output_summary": {"error": origin.get("error")}, "created_at": datetime.now(timezone.utc).isoformat(),
        })
        return {"status": "location_error", "error": origin.get("error"), "trace_id": trace_id}
    in_ts = is_in_telangana(origin["latitude"], origin["longitude"])
    _step("location_intelligence", "ok", f"{origin['name']} ({origin['source']})", (time.perf_counter() - s0) * 1000)
    data_sources.append({"source": origin["source"], "type": "geographic"})

    # Step 3: Market Discovery + Deterministic Profit Calculation
    s0 = time.perf_counter()
    mc = recommend_multicrop(
        crop_id=crop["crop_id"],
        quantity=quantity,
        unit=unit,
        origin_lat=origin["latitude"],
        origin_lng=origin["longitude"],
        location_query=origin["name"],
        district=origin.get("district"),
        mandal=origin.get("mandal"),
        vehicle_id=vehicle_id,
        waiting_days=waiting_days,
        max_distance_km=max_distance_km,
    )
    if mc["status"] != "ok" or not mc.get("markets"):
        _step("market_discovery", "empty", mc.get("status"), (time.perf_counter() - s0) * 1000)
        _save_trace({
            "trace_id": trace_id, "session_id": session_id, "owner_id": owner_id, "query_text": query_text,
            "intent": intent, "crop_id": crop["crop_id"], "origin_name": origin["name"], "status": "no_suitable_market",
            "duration_ms": round((time.perf_counter() - t_start) * 1000, 2), "steps": steps,
            "missing_info": ["eligible_markets"], "failed_integrations": [], "data_sources": data_sources,
            "output_summary": {"excluded_count": mc.get("excluded_count", 0)}, "created_at": datetime.now(timezone.utc).isoformat(),
        })
        return {"status": "no_suitable_market", "crop": mc.get("crop"), "farmer_location": origin, "recommendations": [], "trace_id": trace_id}

    markets = mc["markets"]
    _step("market_discovery_and_profit", "ok", f"{len(markets)} eligible markets ranked", (time.perf_counter() - s0) * 1000)
    data_sources.append({"source": mc["source"], "type": "synthetic_simulation", "is_simulated": True})
    record_source_retrieval("sellsmart_simulation_v1" if in_ts else "sellsmart_dynamic_simulation_v1", "active_simulation")

    # Step 4: Price & Demand Intelligence
    s0 = time.perf_counter()
    price_intel = analyze_price_intelligence(crop["crop_id"], mode="simulation")
    demand_intel = analyze_demand_intelligence(crop["crop_id"])
    _step("price_and_demand_intelligence", "ok", f"trend={price_intel.get('trend')}, demand={demand_intel.get('demand_indicator')}", (time.perf_counter() - s0) * 1000)
    if demand_intel.get("buyer_availability") == "unknown":
        missing_info.append("buyer_availability")

    # Step 5: Risk Analysis for EVERY market + Independent 5 Objectives
    s0 = time.perf_counter()
    for m in markets:
        m["risk_assessment"] = evaluate_risk(
            crop=crop,
            distance_km=m["route"]["distance_km"],
            price_volatility_pct=price_intel.get("volatility_pct"),
            trips=m["calculation"]["vehicle"]["trips"],
            is_simulated=True,
        )
        # Risk-adjusted net score (penalizes higher risk conservatively without changing real net_return)
        pen = _RISK_RANK_WEIGHT.get(m["risk_assessment"]["level"], 0.1)
        m["risk_adjusted_score"] = round((m["calculation"]["net_return"] or 0.0) * (1.0 - pen), 2)

    most_profitable = markets[0]
    nearest_market = min(markets, key=lambda m: m["route"]["distance_km"])
    highest_price = max(markets, key=lambda m: m["price"]["modal_price"])
    lowest_transport = min(markets, key=lambda m: m["calculation"]["transport_cost"])
    best_risk_adjusted = max(markets, key=lambda m: m["risk_adjusted_score"])
    nearest_rbz = mc.get("nearest_rythu_bazar")
    _step("risk_and_objectives", "ok", f"top_risk={most_profitable['risk_assessment']['level']}", (time.perf_counter() - s0) * 1000)

    # Step 6: Vehicle Optimization Agent
    s0 = time.perf_counter()
    vehicle_comp = compare_vehicles_for_shipment(
        crop=crop,
        quantity=quantity,
        unit=unit,
        modal_price=most_profitable["price"]["modal_price"],
        price_unit=most_profitable["price"]["price_unit"],
        distance_km=most_profitable["route"]["distance_km"],
        waiting_days=waiting_days,
    )
    _step("transport_optimization", "ok", f"optimal={vehicle_comp['optimal_vehicle_category']}", (time.perf_counter() - s0) * 1000)

    # Step 7: Optional What-If Scenario
    what_if_result = None
    if intent == "what_if" or price_change_pct != 0.0 or transport_change_pct != 0.0:
        s0 = time.perf_counter()
        what_if_result = run_what_if_scenario(
            crop=crop,
            baseline_market=most_profitable,
            quantity=quantity,
            unit=unit,
            vehicle_id=vehicle_id,
            waiting_days_delta=waiting_days,
            price_change_pct=price_change_pct,
            transport_change_pct=transport_change_pct,
            new_vehicle_id=vehicle_id,
            base_waiting_days=0,
        )
        _step("what_if_simulation", "ok", f"delta={what_if_result['net_return_delta']}", (time.perf_counter() - s0) * 1000)

    # Step 8: Explanation Agent (handles "Why is Kukatpally less profitable?" too!)
    s0 = time.perf_counter()
    best_calc = most_profitable["calculation"]
    best_veh = best_calc["vehicle"]
    qty_kg = mc["quantity_kg"]
    nearest_label_en = "Nearest Rythu Bazar" if in_ts else "Nearest farmers market"
    nearest_label_te = "సమీప రైతు బజార్" if in_ts else "సమీప రైతు మార్కెట్"

    en_parts = [
        f"For {quantity:g} {unit} of {crop['english_name']} from {origin['name']} ({best_veh['vehicle_category']}, {best_veh['trips']} trip{'s' if best_veh['trips'] != 1 else ''}), "
        f"{most_profitable['market_name']} delivers the highest estimated net return of {_inr(best_calc['net_return'])}.",
        f"Modal price: {_inr(most_profitable['price']['modal_price'])}/quintal ({most_profitable['price']['reported_date']}). "
        f"Est. road distance: {most_profitable['route']['distance_km']} km. Transport: {_inr(best_calc['transport_cost'])}. "
        f"Risk: {most_profitable['risk_assessment']['level']}.",
    ]
    te_parts = [
        f"{origin['name']} నుండి {quantity:g} {unit} {crop['telugu_name']} కోసం ({best_veh['trips']} ట్రిప్), "
        f"{most_profitable['market_name']}లో అత్యధిక అంచనా నికర ఆదాయం {_inr(best_calc['net_return'])}.",
        f"మోడల్ ధర: {_inr(most_profitable['price']['modal_price'])}/క్వింటాల్. అంచనా రోడ్డు దూరం: {most_profitable['route']['distance_km']} కి.మీ. రవాణా: {_inr(best_calc['transport_cost'])}.",
    ]

    if nearest_rbz and nearest_rbz.get("status") == "ok":
        if mc.get("nearest_is_most_profitable"):
            en_parts.append(f"{nearest_label_en}: {nearest_rbz['market_name']} ({nearest_rbz['route']['distance_km']} km) — also the highest-return option.")
            te_parts.append(f"{nearest_label_te}: {nearest_rbz['market_name']} ({nearest_rbz['route']['distance_km']} కి.మీ) — ఇదే అత్యధిక లాభదాయక మార్కెట్.")
        else:
            nr_net = _inr(nearest_rbz["calculation"]["net_return"]) if nearest_rbz.get("calculation") else "price unavailable"
            en_parts.append(f"{nearest_label_en}: {nearest_rbz['market_name']} ({nearest_rbz['route']['distance_km']} km, est. net {nr_net}).")
            te_parts.append(f"{nearest_label_te}: {nearest_rbz['market_name']} ({nearest_rbz['route']['distance_km']} కి.మీ, అంచనా నికర ఆదాయం {nr_net}).")

    if target_market_query:
        tm_low = target_market_query.lower()
        target = next((m for m in markets if tm_low in m["market_name"].lower() or tm_low in m["market_id"].lower()), None)
        if target and target["market_id"] != most_profitable["market_id"]:
            t_net = target["calculation"]["net_return"]
            diff = round((best_calc["net_return"] or 0) - (t_net or 0), 2)
            p_diff = round(most_profitable["price"]["modal_price"] - target["price"]["modal_price"], 2)
            d_diff = round(target["route"]["distance_km"] - most_profitable["route"]["distance_km"], 1)
            en_parts.append(
                f"{target['market_name']} returns {_inr(diff)} less than {most_profitable['market_name']} "
                f"(price diff: {_inr(p_diff)}/quintal, distance diff: {d_diff:+.1f} km, transport: {_inr(target['calculation']['transport_cost'])} vs {_inr(best_calc['transport_cost'])})."
            )
            te_parts.append(f"{target['market_name']} లో {most_profitable['market_name']} కంటే {_inr(diff)} తక్కువ అంచనా ఆదాయం వస్తుంది.")
        elif not target:
            en_parts.append(f"'{target_market_query}' was not found among the eligible markets within {max_distance_km:g} km of {origin['name']}.")

    if what_if_result:
        en_parts.append(
            f"Scenario ({what_if_result['inputs']['effective_waiting_days']}d wait, {price_change_pct:+.1f}% price, {transport_change_pct:+.1f}% transport): "
            f"est. net {_inr(what_if_result['scenario']['net_return'])} ({what_if_result['net_return_delta']:+,.0f} vs baseline — scenario assumption, not a prediction)."
        )
    if vehicle_comp["optimal_vehicle_id"] and vehicle_comp["optimal_vehicle_id"] != best_veh["vehicle_id"]:
        en_parts.append(
            f"Vehicle tip: {vehicle_comp['optimal_vehicle_category']} could yield {_inr(vehicle_comp['optimal_net_return'])} net return."
        )
    _step("explanation", "ok", "bilingual EN/TE generated", (time.perf_counter() - s0) * 1000)

    # Save farmer memory safely (never overrides future explicit requests)
    if owner_id:
        record_farmer_interaction(
            owner_id=owner_id, crop_id=crop["crop_id"], location=origin["name"],
            lat=origin["latitude"], lng=origin["longitude"], qty_kg=qty_kg,
            vehicle_id=best_veh["vehicle_id"], language=language,
        )

    total_ms = round((time.perf_counter() - t_start) * 1000, 2)
    output_summary = {
        "best_market_id": most_profitable["market_id"],
        "best_net_return": best_calc["net_return"],
        "nearest_market_id": nearest_market["market_id"],
        "risk_level": most_profitable["risk_assessment"]["level"],
        "markets_compared": len(markets),
    }
    _save_trace({
        "trace_id": trace_id,
        "session_id": session_id,
        "owner_id": owner_id,
        "query_text": query_text,
        "intent": intent,
        "crop_id": crop["crop_id"],
        "origin_name": origin["name"],
        "status": "recommended",
        "duration_ms": total_ms,
        "steps": steps,
        "missing_info": missing_info,
        "failed_integrations": failed_integrations,
        "data_sources": data_sources,
        "output_summary": output_summary,
        "created_at": datetime.now(timezone.utc).isoformat(),
    })

    return {
        "status": "recommended",
        "intent": intent,
        "crop": mc["crop"],
        "farmer_location": origin,
        "quantity": {"value": quantity, "unit": unit, "quantity_kg": qty_kg},
        "recommendations": markets,
        "nearest_market": nearest_market,
        "nearest_rythu_bazar": nearest_rbz,
        "highest_price_market": highest_price,
        "lowest_transport_market": lowest_transport,
        "most_profitable_market": most_profitable,
        "best_risk_adjusted_market": best_risk_adjusted,
        "profit_breakdown": best_calc,
        "vehicle_comparison": vehicle_comp,
        "price_intelligence": price_intel,
        "demand_intelligence": demand_intel,
        "risk_assessment": most_profitable["risk_assessment"],
        "what_if": what_if_result,
        "data_sources": data_sources,
        "data_freshness": {
            "latest_date": price_intel.get("latest_date"),
            "data_mode": "simulation",
            "is_simulated": True,
        },
        "assumptions": [
            "Road distances use deterministic road-factor estimates (is_estimated_route=true) when live OSRM is unavailable.",
            "Spoilage reduces saleable quantity once (never double-counted as an expense).",
            "Transport, loading, unloading, packaging, and market fees use deterministic vehicle/crop simulation assumptions.",
        ],
        "warnings": [
            "Market prices shown here are deterministic simulation estimates for planning; confirm current mandi rates before travelling.",
            "Buyer availability and guaranteed purchase quantities are unknown from price data alone.",
        ],
        "explanation_en": " ".join(en_parts),
        "explanation_te": " ".join(te_parts),
        "trace_id": trace_id,
    }


def handle_autonomous_query(
    message: str,
    context: dict | None = None,
    session_id: str | None = None,
    owner_id: str | None = None,
    language_override: str | None = None,
) -> dict:
    """Natural-language autonomous entry point supporting follow-ups in EN/TE/mixed text."""
    parsed = understand_request(message, context, owner_id=owner_id)
    lang = language_override or parsed["language"]

    missing = []
    if not parsed.get("crop"):
        missing.append("crop")
    if not parsed.get("quantity") or not parsed.get("unit"):
        missing.append("quantity")
    if not parsed.get("village") and parsed.get("lat") is None:
        missing.append("location")

    if missing:
        asks_en = []
        if "crop" in missing: asks_en.append("which crop you want to sell")
        if "quantity" in missing: asks_en.append("quantity (kg or quintals)")
        if "location" in missing: asks_en.append("your village, city, mandal, or district")
        return {
            "status": "needs_info",
            "intent": parsed["intent"],
            "language": lang,
            "extracted": parsed,
            "missing_fields": missing,
            "explanation_en": f"Please share {', '.join(asks_en)} so I can analyze nearby markets and profitability.",
            "explanation_te": "దగ్గరలోని మార్కెట్లను మరియు లాభదాయకతను విశ్లేషించడానికి పంట, పరిమాణం మరియు మీ ప్రాంతం పేరు చెప్పండి.",
        }

    return run_autonomous_analysis(
        crop_id=parsed["crop"],
        quantity=parsed["quantity"],
        unit=parsed["unit"],
        location_query=parsed.get("village"),
        origin_lat=parsed.get("lat"),
        origin_lng=parsed.get("lng"),
        vehicle_id=parsed.get("vehicle_id"),
        waiting_days=parsed.get("waiting_days", 0),
        price_change_pct=parsed.get("price_change_pct", 0.0),
        transport_change_pct=parsed.get("transport_change_pct", 0.0),
        target_market_query=parsed.get("target_market_query"),
        query_text=message,
        intent=parsed["intent"],
        session_id=session_id,
        owner_id=owner_id,
        language=lang,
    )
