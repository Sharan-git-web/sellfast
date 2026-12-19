"""Autonomous Vehicle Optimization & What-If Scenario Simulation Engine.

All financial arithmetic delegates strictly to `profit/engine.py::calculate_detailed`.
Future price deltas are explicitly labelled `SCENARIO_ASSUMPTION` (never predictions).
"""
from __future__ import annotations
from ...db import db
from ..profit.engine import VehicleSpec, DetailedCostInput, calculate_detailed


def compare_vehicles_for_shipment(
    crop: dict,
    quantity: float,
    unit: str,
    modal_price: float,
    price_unit: str,
    distance_km: float,
    waiting_days: int = 0,
    spoilage_rate: float | None = None,
    other_cost: float = 0.0,
) -> dict:
    """Evaluate every vehicle tier in `sim_transport_vehicles` and identify the profit-optimal one."""
    qty_kg = quantity * 100.0 if unit.lower().startswith("q") else quantity
    with db() as c:
        vehs = [dict(r) for r in c.execute("SELECT * FROM sim_transport_vehicles ORDER BY capacity_kg ASC")]

    spoil = spoilage_rate if spoilage_rate is not None else float(crop.get("default_spoilage_rate", 0.05))
    pkg_flat = float(crop.get("packaging_cost_per_quintal", 0.0)) * (qty_kg / 100.0)
    stor_day = float(crop.get("storage_cost_per_quintal_day", 0.0))

    results = []
    for v in vehs:
        vspec = VehicleSpec(
            v["vehicle_id"], v["vehicle_category"], v["capacity_kg"],
            v["rate_per_km"], v["fixed_trip_charge"], v["min_trip_charge"],
            v["return_trip_factor"] >= 2.0, "SIMULATED_ESTIMATE",
        )
        costs = DetailedCostInput(
            loading_per_quintal=v["loading_cost_per_quintal"],
            unloading_per_quintal=v["unloading_cost_per_quintal"],
            market_fee_percent=1.0,
            handling_flat=pkg_flat,
            storage_per_quintal_day=stor_day,
            waiting_days=waiting_days,
            spoilage_rate=spoil,
            other_cost=other_cost,
            assumption_label="SIMULATED_ESTIMATE",
        )
        calc = calculate_detailed(quantity, unit, modal_price, price_unit, distance_km, vspec, costs, v["vehicle_id"])
        results.append({
            "vehicle_id": v["vehicle_id"],
            "vehicle_category": v["vehicle_category"],
            "capacity_kg": v["capacity_kg"],
            "trips": calc["vehicle"]["trips"],
            "transport_cost": calc["transport_cost"],
            "loading_cost": calc["loading_cost"],
            "unloading_cost": calc["unloading_cost"],
            "net_return": calc["net_return"],
            "is_suitable": v["vehicle_id"] in set(crop.get("suitable_vehicles") or []),
            "calculation": calc,
        })

    results.sort(key=lambda x: -(x["net_return"] if x["net_return"] is not None else -1e12))
    best = results[0] if results else None
    return {
        "quantity_kg": qty_kg,
        "distance_km": distance_km,
        "optimal_vehicle_id": best["vehicle_id"] if best else None,
        "optimal_vehicle_category": best["vehicle_category"] if best else None,
        "optimal_net_return": best["net_return"] if best else None,
        "options": results,
    }


def run_what_if_scenario(
    crop: dict,
    baseline_market: dict,
    quantity: float,
    unit: str,
    vehicle_id: str | None = None,
    waiting_days_delta: int = 0,
    price_change_pct: float = 0.0,
    transport_change_pct: float = 0.0,
    new_quantity: float | None = None,
    new_unit: str | None = None,
    new_vehicle_id: str | None = None,
    base_waiting_days: int = 0,
    other_cost: float = 0.0,
) -> dict:
    """Compare a deterministic what-if scenario against the baseline recommendation."""
    with db() as c:
        vehs = {r["vehicle_id"]: dict(r) for r in c.execute("SELECT * FROM sim_transport_vehicles")}

    base_veh_id = vehicle_id or baseline_market["calculation"]["vehicle"]["vehicle_id"]
    if base_veh_id not in vehs:
        base_veh_id = next(iter(vehs))
    scen_veh_id = new_vehicle_id or base_veh_id
    if scen_veh_id not in vehs:
        raise ValueError(f"Unknown vehicle_id: {scen_veh_id}")

    base_price = float(baseline_market["price"]["modal_price"])
    base_price_unit = baseline_market["price"]["price_unit"]
    dist_km = float(baseline_market["route"]["distance_km"])
    base_spoil = float(crop.get("default_spoilage_rate", 0.05))
    shelf_days = max(1, int(crop.get("shelf_life_days", 7)))

    def _calc(q, u, price_v, v_row, wait_d, transport_mult):
        qkg = q * 100.0 if u.lower().startswith("q") else q
        # Extra waiting days add incremental perishability spoilage capped strictly below 0.90
        extra_spoil = (wait_d / float(shelf_days)) * 0.25 if wait_d > 0 else 0.0
        eff_spoil = min(0.90, base_spoil + extra_spoil)
        vspec = VehicleSpec(
            v_row["vehicle_id"], v_row["vehicle_category"], v_row["capacity_kg"],
            v_row["rate_per_km"] * transport_mult,
            v_row["fixed_trip_charge"] * transport_mult,
            v_row["min_trip_charge"] * transport_mult,
            v_row["return_trip_factor"] >= 2.0,
            "SCENARIO_ASSUMPTION",
        )
        costs = DetailedCostInput(
            loading_per_quintal=v_row["loading_cost_per_quintal"],
            unloading_per_quintal=v_row["unloading_cost_per_quintal"],
            market_fee_percent=1.0,
            handling_flat=float(crop.get("packaging_cost_per_quintal", 0.0)) * (qkg / 100.0),
            storage_per_quintal_day=float(crop.get("storage_cost_per_quintal_day", 0.0)),
            waiting_days=wait_d,
            spoilage_rate=eff_spoil,
            other_cost=other_cost,
            assumption_label="SCENARIO_ASSUMPTION",
        )
        return calculate_detailed(q, u, price_v, base_price_unit, dist_km, vspec, costs, baseline_market["market_id"])

    scen_q = new_quantity if new_quantity is not None else quantity
    scen_u = new_unit or unit
    scen_wait = max(0, base_waiting_days + waiting_days_delta)
    scen_price = round(base_price * (1.0 + price_change_pct / 100.0), 2)
    transport_mult = max(0.1, 1.0 + transport_change_pct / 100.0)

    baseline_calc = _calc(quantity, unit, base_price, vehs[base_veh_id], base_waiting_days, 1.0)
    scenario_calc = _calc(scen_q, scen_u, scen_price, vehs[scen_veh_id], scen_wait, transport_mult)

    delta_net = round((scenario_calc["net_return"] or 0.0) - (baseline_calc["net_return"] or 0.0), 2)
    return {
        "scenario_label": "SCENARIO_ASSUMPTION",
        "disclaimer": "Scenario outputs illustrate hypothetical changes — they are NOT predictions of future mandi prices.",
        "market_id": baseline_market["market_id"],
        "market_name": baseline_market["market_name"],
        "inputs": {
            "waiting_days_delta": waiting_days_delta,
            "effective_waiting_days": scen_wait,
            "price_change_pct": price_change_pct,
            "scenario_modal_price": scen_price,
            "transport_change_pct": transport_change_pct,
            "quantity": scen_q,
            "unit": scen_u,
            "vehicle_id": scen_veh_id,
            "vehicle_category": vehs[scen_veh_id]["vehicle_category"],
        },
        "baseline": baseline_calc,
        "scenario": scenario_calc,
        "net_return_delta": delta_net,
        "direction": "better" if delta_net > 0 else ("worse" if delta_net < 0 else "unchanged"),
    }
