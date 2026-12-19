"""Shared data & calculation helpers for the live Sell Smart AI platform.

Prices come exclusively from the official AGMARKNET feed (api.data.gov.in).
No simulated or fake market prices are ever substituted.
"""
from __future__ import annotations
import json
from collections import Counter
from datetime import datetime, timezone
from typing import Optional
from .. import config
from ..db import db
from .market_data.live_feed import fetch_live_prices, get_live_markets
from .market_data.freshness import freshness
from .profit.engine import VehicleSpec, DetailedCostInput, calculate_detailed, rank_detailed
from .routing.osrm import route as get_route
from .recommendation.service import directions_url, effective_limit, REASONS

# Configurable regional planning defaults (clearly labelled ESTIMATED, editable by user)
DEFAULT_VEHICLE_RATES = {
    "VC01": {"rate_per_km": 14.0, "min_charge": 300.0, "fixed_trip_charge": 0.0, "return_trip_charged": True},
    "VC02": {"rate_per_km": 18.0, "min_charge": 400.0, "fixed_trip_charge": 0.0, "return_trip_charged": True},
    "VC03": {"rate_per_km": 24.0, "min_charge": 600.0, "fixed_trip_charge": 0.0, "return_trip_charged": True},
    "VC04": {"rate_per_km": 32.0, "min_charge": 900.0, "fixed_trip_charge": 0.0, "return_trip_charged": True},
    "VC05": {"rate_per_km": 45.0, "min_charge": 1400.0, "fixed_trip_charge": 0.0, "return_trip_charged": True},
}

DEFAULT_SELLING_COSTS = {
    "loading_per_quintal": 3.0,
    "unloading_per_quintal": 3.0,
    "market_fee_percent": 1.0,
    "storage_per_quintal_day": 0.0,
    "other_cost": 0.0,
    "spoilage_rate": 0.05,
}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_vehicles_payload() -> dict:
    with db() as c:
        cats = [dict(r) for r in c.execute("SELECT * FROM vehicle_categories ORDER BY nominal_capacity_kg")]
    out = []
    for cat in cats:
        vid = cat["vehicle_id"]
        defaults = DEFAULT_VEHICLE_RATES.get(vid, DEFAULT_VEHICLE_RATES["VC01"])
        out.append({
            **cat,
            "estimated_defaults": {
                "label": "ESTIMATED",
                **defaults,
            },
        })
    return {
        "vehicles": out,
        "global_estimated_defaults": {
            "label": "ESTIMATED",
            **DEFAULT_SELLING_COSTS,
        },
        "note": "Vehicle capacities and default rates are configurable ESTIMATES. Replace with your local transporter's quote for exact trip costing.",
    }


def resolve_vehicle_spec(
    vehicle_id: str | None = None,
    use_estimated_defaults: bool = True,
    rate_per_km: float | None = None,
    fixed_trip_charge: float | None = None,
    min_charge: float | None = None,
    return_trip_charged: bool = True,
) -> VehicleSpec:
    data = get_vehicles_payload()
    by_id = {v["vehicle_id"]: v for v in data["vehicles"]}
    vrow = by_id.get(vehicle_id or "VC01") or data["vehicles"][0]
    est = vrow["estimated_defaults"]

    if rate_per_km is not None:
        rpk, status = rate_per_km, "MANUAL"
    elif use_estimated_defaults:
        rpk, status = est["rate_per_km"], "ESTIMATED"
    else:
        rpk, status = None, "UNAVAILABLE"

    fixed = fixed_trip_charge if fixed_trip_charge is not None else (est["fixed_trip_charge"] if use_estimated_defaults else 0.0)
    mc = min_charge if min_charge is not None else (est["min_charge"] if use_estimated_defaults else 0.0)

    return VehicleSpec(
        vehicle_id=vrow["vehicle_id"],
        vehicle_category=vrow["vehicle_category"],
        capacity_kg=float(vrow["nominal_capacity_kg"]),
        rate_per_km=rpk,
        fixed_trip_charge=fixed,
        min_charge=mc,
        return_trip_charged=return_trip_charged,
        cost_status=status,
    )


def resolve_detailed_costs(
    use_estimated_defaults: bool = True,
    loading_per_quintal: float | None = None,
    unloading_per_quintal: float | None = None,
    market_fee_percent: float | None = None,
    handling_flat: float | None = None,
    storage_per_quintal_day: float | None = None,
    waiting_days: int = 0,
    spoilage_rate: float | None = None,
    other_cost: float | None = None,
) -> DetailedCostInput:
    used_est = False

    def pick(manual, key):
        nonlocal used_est
        if manual is not None:
            return manual
        if use_estimated_defaults:
            used_est = True
            return DEFAULT_SELLING_COSTS[key]
        return None

    return DetailedCostInput(
        loading_per_quintal=pick(loading_per_quintal, "loading_per_quintal"),
        unloading_per_quintal=pick(unloading_per_quintal, "unloading_per_quintal"),
        market_fee_percent=pick(market_fee_percent, "market_fee_percent"),
        handling_flat=handling_flat,
        storage_per_quintal_day=pick(storage_per_quintal_day, "storage_per_quintal_day"),
        waiting_days=waiting_days,
        spoilage_rate=pick(spoilage_rate, "spoilage_rate"),
        other_cost=pick(other_cost, "other_cost"),
        assumption_label="ESTIMATED" if used_est else "MANUAL",
    )


def pick_best_vehicle_for_quantity(quantity_kg: float) -> str:
    cats = get_vehicles_payload()["vehicles"]
    for v in cats:
        if float(v["nominal_capacity_kg"]) >= quantity_kg:
            return v["vehicle_id"]
    return cats[-1]["vehicle_id"] if cats else "VC01"


def compare_markets_detailed(
    origin_lat: float,
    origin_lng: float,
    quantity: float,
    unit: str = "kg",
    quality: str = "average",
    waiting_days: int = 0,
    vehicle_id: str | None = None,
    use_sample_assumptions: bool = True,
    rate_per_km: float | None = None,
    fixed_trip_charge: float | None = None,
    min_charge: float | None = None,
    return_trip_charged: bool = True,
    loading_per_quintal: float | None = None,
    unloading_per_quintal: float | None = None,
    market_fee_percent: float | None = None,
    handling_flat: float | None = None,
    storage_per_quintal_day: float | None = None,
    spoilage_rate: float | None = None,
    other_cost: float | None = None,
    market_ids: list[str] | None = None,
    max_distance_km: float | None = None,
    near_tie_pct: float = 1.0,
) -> dict:
    feed = fetch_live_prices("Tomato", "Telangana")
    mode = feed["mode"]
    limit_km = effective_limit(max_distance_km) if max_distance_km else 150.0
    directory = {m["market_id"]: m for m in get_live_markets()}
    by_market_price = {r["market_id"]: r for r in feed["records"]}

    qty_kg = quantity * 100 if unit.lower().startswith("q") else quantity
    chosen_vid = vehicle_id or pick_best_vehicle_for_quantity(qty_kg)
    vehicle = resolve_vehicle_spec(
        vehicle_id=chosen_vid,
        use_estimated_defaults=use_sample_assumptions,
        rate_per_km=rate_per_km,
        fixed_trip_charge=fixed_trip_charge,
        min_charge=min_charge,
        return_trip_charged=return_trip_charged,
    )
    costs = resolve_detailed_costs(
        use_estimated_defaults=use_sample_assumptions,
        loading_per_quintal=loading_per_quintal,
        unloading_per_quintal=unloading_per_quintal,
        market_fee_percent=market_fee_percent,
        handling_flat=handling_flat,
        storage_per_quintal_day=storage_per_quintal_day,
        waiting_days=waiting_days,
        spoilage_rate=spoilage_rate,
        other_cost=other_cost,
    )

    targets = [m for mid, m in directory.items() if not market_ids or mid in market_ids]

    # --- SAFETY GATES (same rules as services/recommendation/service.py; never weakened) ---
    # Strict comparability: only the majority (commodity, variety, grade, unit) group among FRESH records is ranked.
    def _key(r):
        return ((r.get("commodity") or "").lower(), r.get("variety"), r.get("grade"), r.get("price_unit"))
    fresh_keys = Counter(_key(by_market_price[m["market_id"]]) for m in targets
                         if m["market_id"] in by_market_price
                         and freshness(by_market_price[m["market_id"]]["reported_date"])["age_hours"] <= config.PRICE_MAX_AGE_HOURS)
    ref_key = fresh_keys.most_common(1)[0][0] if fresh_keys else None

    def _gate_ex(m, code):
        te, en = REASONS[code]
        return {"market_id": m["market_id"], "market_name": m["display_name"], "reason_code": code, "reason_en": en, "reason_te": te}
    calc_rows = []
    full_items = []
    excluded = []
    distinct_grades: set[tuple[str, str]] = set()

    for m in targets:
        mid = m["market_id"]
        pr = by_market_price.get(mid)
        if not pr:
            excluded.append({
                "market_id": mid,
                "market_name": m["display_name"],
                "reason_code": "no_price_record",
                "reason_en": "No live Tomato price reported by this market today",
                "reason_te": "ఈరోజు ఈ మార్కెట్‌కు టమాటా ధర రిపోర్ట్ కాలేదు",
            })
            continue
        if freshness(pr["reported_date"])["age_hours"] > config.PRICE_MAX_AGE_HOURS:
            excluded.append(_gate_ex(m, "stale_price")); continue
        if _key(pr) != ref_key:
            excluded.append(_gate_ex(m, "not_equivalent")); continue
        if m["has_coordinates"] and not m["verified"]:
            # live (official) prices are NEVER recommended for unverified markets; no route is computed to a locality centre
            excluded.append(_gate_ex(m, "unverified_market")); continue
        if not m["has_coordinates"]:
            excluded.append({
                "market_id": mid,
                "market_name": m["display_name"],
                "reason_code": "missing_location",
                "reason_en": "Market coordinates not available",
                "reason_te": "మార్కెట్ స్థానం అందుబాటులో లేదు",
            })
            continue

        rt = get_route(origin_lat, origin_lng, mid, m["latitude"], m["longitude"])
        if rt["distance_km"] is not None and rt["distance_km"] > limit_km:
            excluded.append({
                "market_id": mid,
                "market_name": m["display_name"],
                "reason_code": "too_far",
                "reason_en": f"Road distance ({rt['distance_km']} km) exceeds max limit ({limit_km:g} km)",
                "reason_te": f"రోడ్డు దూరం ({rt['distance_km']} కి.మీ) పరిమితి ({limit_km:g} కి.మీ) కంటే ఎక్కువ",
            })
            continue

        calc = calculate_detailed(
            quantity=quantity,
            unit=unit,
            price_value=pr.get("modal_price"),
            price_unit=pr.get("price_unit", "Rs/Quintal"),
            road_distance_km=rt["distance_km"],
            vehicle=vehicle,
            costs=costs,
            market_id=mid,
        )
        fr = freshness(pr["reported_date"])
        eligible = True
        ineligible_reason = None
        if rt["distance_km"] is None:
            eligible, ineligible_reason = False, "route_unavailable"
        elif calc["status"] == "COMPLETE" and (calc["net_return"] or 0) <= 0:
            eligible, ineligible_reason = False, "no_positive_proceeds"

        distinct_grades.add((pr.get("variety", ""), pr.get("grade", "")))
        calc_for_rank = dict(calc)
        if not eligible:
            calc_for_rank["status"] = "INELIGIBLE"
            calc_for_rank["net_return"] = None
        calc_rows.append(calc_for_rank)
        full_items.append({
            "market_id": mid,
            "market_name": m["display_name"],
            "agmarknet_name": m["market_name"],
            "market_type": m["market_type"],
            "district": m["district"],
            "state": m["state"],
            "address": m["address"],
            "latitude": m["latitude"],
            "longitude": m["longitude"],
            "location_source": m["location_source"],
            "verified": m["verified"],
            "verification_status": m["verification_status"],
            "price": {
                "commodity": pr["commodity"],
                "variety": pr["variety"],
                "grade": pr["grade"],
                "min_price": pr["min_price"],
                "max_price": pr["max_price"],
                "modal_price": pr["modal_price"],
                "price_unit": pr["price_unit"],
                "reported_date": pr["reported_date"],
                "retrieved_at": pr["retrieved_at"],
                "updated_date": pr.get("updated_date"),
                "source": pr["source"],
                "is_simulated": False,
            },
            "freshness": fr,
            "route": rt,
            "eligible": eligible,
            "ineligible_reason": ineligible_reason,
            "calculation": calc,
            "directions_url": directions_url(origin_lat, origin_lng, m["latitude"], m["longitude"]),
        })

    ranked, unranked = rank_detailed(calc_rows, near_tie_pct=near_tie_pct)
    rank_map = {r["market_id"]: r for r in ranked + unranked}
    for item in full_items:
        rm = rank_map[item["market_id"]]
        item["rank"] = rm.get("rank")
        item["gap_to_best"] = rm.get("gap_to_best")
        item["near_tie_with_best"] = rm.get("near_tie_with_best", False)

    full_items.sort(key=lambda x: (0, x["rank"]) if x["rank"] is not None else (1, x["route"]["distance_km"] or 1e9))
    best = next((x for x in full_items if x["rank"] == 1), None)
    runner = next((x for x in full_items if x["rank"] == 2), None)
    near_tie = bool(runner and runner["near_tie_with_best"])

    return {
        "data_mode": mode,
        "data_source": feed["source"],
        "updated_date": feed.get("updated_date"),
        "data_notice": feed.get("notice"),
        "assumption_set": "ESTIMATED" if costs.assumption_label == "ESTIMATED" else "MANUAL",
        "policy": {
            "max_distance_km": limit_km,
            "near_tie_threshold_pct": near_tie_pct,
            "mixed_grades_present": len(distinct_grades) > 1,
        },
        "vehicle": {
            "vehicle_id": vehicle.vehicle_id,
            "vehicle_category": vehicle.vehicle_category,
            "capacity_kg": vehicle.capacity_kg,
            "rate_per_km": vehicle.rate_per_km,
            "min_charge": vehicle.min_charge,
            "fixed_trip_charge": vehicle.fixed_trip_charge,
            "return_trip_charged": vehicle.return_trip_charged,
            "cost_status": vehicle.cost_status,
        },
        "best_market_id": best["market_id"] if best else None,
        "runner_up_market_id": runner["market_id"] if runner else None,
        "near_tie": near_tie,
        "difference": runner["gap_to_best"] if runner else None,
        "markets": full_items,
        "excluded": excluded,
        "grade_notice": (
            "Reported markets list different varieties/grades (shown per row). Verify comparable grade rates at the mandi."
            if len(distinct_grades) > 1 else None
        ),
        "cost_notice": (
            "Transport & selling costs use configurable estimated defaults. Replace with actual transporter quotes for exact figures."
            if (vehicle.cost_status == "ESTIMATED" or costs.assumption_label == "ESTIMATED") else None
        ),
        "generated_at": now_iso(),
    }


def save_recommendation_record(
    session_id: Optional[str],
    payload: dict,
    meta: dict | None = None,
) -> int:
    stored = dict(payload)
    if meta:
        stored["_meta"] = meta
    with db() as c:
        cur = c.execute(
            "INSERT INTO recommendations(session_id, payload, created_at) VALUES(?,?,?)",
            (session_id, json.dumps(stored), now_iso()),
        )
        return int(cur.lastrowid)


def list_recommendation_history(session_id: str, limit: int = 30) -> list[dict]:
    """Only the records of ONE session (the caller must know the unguessable session id). Never a global list."""
    with db() as c:
        rows = c.execute(
            """SELECT r.id, r.session_id, r.payload, r.created_at,
                      d.crop, d.quantity, d.unit, d.village, d.quality
               FROM recommendations r
               LEFT JOIN farmer_crop_details d ON d.session_id = r.session_id
               WHERE r.session_id = ?
               ORDER BY r.id DESC LIMIT ?""",
            (session_id, max(1, min(limit, 100))),
        ).fetchall()
    out = []
    for r in rows:
        try:
            p = json.loads(r["payload"])
        except Exception:
            p = {}
        meta = p.get("_meta") or {}
        best_id = p.get("best_market_id")
        markets = p.get("markets") or []
        best = next((m for m in markets if m.get("market_id") == best_id), None)
        net_val = None
        if best:
            if "calculation" in best:
                net_val = best["calculation"].get("net_return")
            elif "net" in best:
                net_val = best["net"].get("net_proceeds")
        fr_label = best.get("freshness", {}).get("label") if best else None
        out.append({
            "id": r["id"],
            "session_id": r["session_id"],
            "created_at": r["created_at"],
            "crop": r["crop"] or meta.get("crop") or "tomato",
            "quantity": r["quantity"] if r["quantity"] is not None else meta.get("quantity"),
            "unit": r["unit"] or meta.get("unit") or "kg",
            "village": r["village"] or meta.get("village") or "Unknown",
            "quality": r["quality"] or meta.get("quality") or "average",
            "data_mode": p.get("data_mode"),
            "assumption_set": p.get("assumption_set"),
            "best_market_id": best_id,
            "best_market_name": best.get("market_name") if best else None,
            "estimated_net_return": net_val,
            "alternatives_count": max(0, len(markets) - (1 if best else 0)),
            "freshness_label": fr_label,
            "near_tie": bool(p.get("near_tie") or p.get("is_close")),
        })
    return out
