"""Deterministic net-proceeds engine. The single source of truth for money figures."""
from dataclasses import dataclass, asdict
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional

KG_PER_QUINTAL = Decimal(100)
CLOSE_THRESHOLD_PCT = Decimal(5)  # options within 5% of the best net are called "close"


def D(x) -> Decimal:
    return Decimal(str(x))


def money(x: Decimal) -> float:
    return float(x.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def to_kg(quantity, unit: str) -> Decimal:
    u = unit.lower().strip()
    if u in ("kg", "kgs", "kilogram", "kilograms"):
        return D(quantity)
    if u in ("quintal", "quintals", "q", "qtl"):
        return D(quantity) * KG_PER_QUINTAL
    if u in ("tonne", "tonnes", "ton", "tons", "metric_ton", "mt"):
        return D(quantity) * Decimal(1000)
    raise ValueError(f"unsupported unit: {unit}")


def price_per_kg(price: float, price_unit: str) -> Decimal:
    pu = price_unit.lower()
    if "quintal" in pu:
        return D(price) / KG_PER_QUINTAL
    if "kg" in pu:
        return D(price)
    raise ValueError(f"unsupported price unit: {price_unit}")


@dataclass
class Costs:
    transport_rate_per_km: Optional[float] = None
    round_trip: bool = True
    handling_cost_per_quintal: float = 0
    storage_cost_per_quintal_day: float = 0
    waiting_days: int = 0
    spoilage_rate: float = 0  # fraction 0..1
    other_known_costs: float = 0


def net_for_market(quantity, unit, modal_price, price_unit, distance_km, c: Costs) -> dict:
    """Spoilage reduces saleable quantity ONLY (never subtracted again as a cost)."""
    qkg = to_kg(quantity, unit)
    quintals = qkg / KG_PER_QUINTAL
    saleable = qkg * (1 - D(c.spoilage_rate))
    gross = saleable * price_per_kg(modal_price, price_unit)
    if distance_km is None or c.transport_rate_per_km is None:
        transport = None
    else:
        legs = 2 if c.round_trip else 1
        transport = D(distance_km) * legs * D(c.transport_rate_per_km)
    handling = quintals * D(c.handling_cost_per_quintal)
    storage = quintals * D(c.storage_cost_per_quintal_day) * D(c.waiting_days)
    other = D(c.other_known_costs)
    net = None if transport is None else gross - transport - handling - storage - other
    excluded = []
    if c.handling_cost_per_quintal == 0: excluded.append("handling")
    if c.storage_cost_per_quintal_day == 0: excluded.append("storage")
    if c.spoilage_rate == 0: excluded.append("spoilage")
    if c.other_known_costs == 0: excluded.append("other")
    return {
        "quantity_kg": money(qkg), "saleable_quantity_kg": money(saleable),
        "price_per_kg": float(price_per_kg(modal_price, price_unit).quantize(Decimal("0.0001"))),
        "gross_revenue": money(gross),
        "transport_cost": None if transport is None else money(transport),
        "handling_cost": money(handling), "storage_cost": money(storage), "other_known_costs": money(other),
        "net_proceeds": None if net is None else money(net),
        "costs_excluded_as_zero": excluded,
    }


def rank(results: list[dict]) -> dict:
    """results: dicts with 'net_proceeds' (may be None). Returns order + closeness verdict."""
    ok = sorted([r for r in results if r["net_proceeds"] is not None],
                key=lambda r: (-r["net_proceeds"], r["market_id"]))
    out = {"ranked_ids": [r["market_id"] for r in ok], "difference": None, "is_close": None}
    if len(ok) >= 2:
        diff = D(ok[0]["net_proceeds"]) - D(ok[1]["net_proceeds"])
        out["difference"] = money(diff)
        base = abs(D(ok[0]["net_proceeds"]))
        out["is_close"] = bool(base == 0 or diff / base * 100 < CLOSE_THRESHOLD_PCT)
    return out


# ---------------------------------------------------------------------------
# Extended vehicle-capacity-aware deterministic engine (from supplied ZIP)
# ---------------------------------------------------------------------------
from decimal import ROUND_CEILING


@dataclass
class VehicleSpec:
    vehicle_id: str
    vehicle_category: str
    capacity_kg: float
    rate_per_km: Optional[float] = None
    fixed_trip_charge: float = 0.0
    min_charge: float = 0.0
    return_trip_charged: bool = True
    cost_status: str = "UNAVAILABLE"  # ACTUAL | ESTIMATED | SAMPLE | MANUAL | UNAVAILABLE


@dataclass
class DetailedCostInput:
    loading_per_quintal: Optional[float] = None
    unloading_per_quintal: Optional[float] = None
    market_fee_percent: Optional[float] = None
    handling_flat: Optional[float] = None
    storage_per_quintal_day: Optional[float] = None
    waiting_days: int = 0
    spoilage_rate: Optional[float] = None  # fraction 0..1; applied ONCE to saleable quantity
    other_cost: Optional[float] = None
    assumption_label: str = "MANUAL"  # ACTUAL | ESTIMATED | SAMPLE | MANUAL | UNAVAILABLE


def calculate_detailed(
    quantity: float,
    unit: str,
    price_value: Optional[float],
    price_unit: str,
    road_distance_km: Optional[float],
    vehicle: VehicleSpec,
    costs: DetailedCostInput,
    market_id: str = "custom",
) -> dict:
    """Vehicle-capacity-aware deterministic net-return engine.

    Rules:
    - 1 quintal = 100 kg.
    - Spoilage reduces saleable quantity ONLY (never double-counted as a cost).
    - trips = ceil(quantity_kg / vehicle.capacity_kg).
    - transport_per_trip = max(min_charge, fixed_trip_charge + rate_per_km * road_distance_km * legs).
    - Unknown (None) cost fields are NEVER silently treated as zero; status becomes INCOMPLETE
      and an upper bound is reported alongside the explicit `missing` list.
    """
    qkg = to_kg(quantity, unit)
    if qkg <= 0:
        raise ValueError("quantity must be > 0")
    quintals = qkg / KG_PER_QUINTAL
    missing: list[str] = []

    if costs.spoilage_rate is None:
        spoil_frac = Decimal(0)
        missing.append("spoilage_rate")
    else:
        spoil_frac = D(costs.spoilage_rate)
        if not (Decimal(0) <= spoil_frac < Decimal(1)):
            raise ValueError("spoilage_rate must be in [0, 1)")

    saleable_kg = qkg * (Decimal(1) - spoil_frac)

    gross_revenue: Optional[Decimal] = None
    ppk: Optional[Decimal] = None
    if price_value is None or price_value <= 0:
        missing.append("price")
    else:
        ppk = price_per_kg(price_value, price_unit)
        gross_revenue = saleable_kg * ppk

    if road_distance_km is None:
        missing.append("road_distance")
    if vehicle.rate_per_km is None:
        missing.append("transport_rate")

    trips: Optional[int] = None
    per_trip: Optional[Decimal] = None
    transport_cost: Optional[Decimal] = None
    legs = 2 if vehicle.return_trip_charged else 1
    if road_distance_km is not None and vehicle.rate_per_km is not None:
        cap = D(vehicle.capacity_kg)
        if cap <= 0:
            raise ValueError("vehicle capacity_kg must be > 0")
        trips = int((qkg / cap).to_integral_value(rounding=ROUND_CEILING))
        raw_trip = D(vehicle.fixed_trip_charge) + D(vehicle.rate_per_km) * D(road_distance_km) * legs
        per_trip = max(D(vehicle.min_charge), raw_trip)
        transport_cost = per_trip * trips

    def _opt(val, field, calc):
        if val is None:
            missing.append(field)
            return None
        return calc(D(val))

    loading_cost = _opt(costs.loading_per_quintal, "loading_cost", lambda v: v * quintals)
    unloading_cost = _opt(costs.unloading_per_quintal, "unloading_cost", lambda v: v * quintals)
    if costs.market_fee_percent is None:
        missing.append("market_fee")
        market_fee_cost = None
    elif gross_revenue is not None:
        market_fee_cost = gross_revenue * (D(costs.market_fee_percent) / Decimal(100))
    else:
        market_fee_cost = None
    handling_flat_cost = D(costs.handling_flat) if costs.handling_flat is not None else Decimal(0)
    storage_cost = _opt(
        costs.storage_per_quintal_day,
        "storage_cost",
        lambda v: v * quintals * D(costs.waiting_days),
    )
    other_cost = _opt(costs.other_cost, "other_cost", lambda v: v)

    known_expenses = Decimal(0)
    for part in (transport_cost, loading_cost, unloading_cost, market_fee_cost, handling_flat_cost, storage_cost, other_cost):
        if part is not None:
            known_expenses += part

    is_complete = len(missing) == 0
    net_return: Optional[Decimal] = (gross_revenue - known_expenses) if (is_complete and gross_revenue is not None) else None
    upper_bound: Optional[Decimal] = (gross_revenue - known_expenses) if (not is_complete and gross_revenue is not None) else None

    breakdown = [
        {"key": "original_quantity_kg", "label_en": "Original quantity", "value": money(qkg), "unit": "kg", "status": "INPUT"},
        {"key": "spoilage_loss_kg", "label_en": "Estimated spoilage loss (applied once)", "value": money(qkg - saleable_kg), "unit": "kg",
         "status": "UNAVAILABLE" if "spoilage_rate" in missing else costs.assumption_label},
        {"key": "saleable_quantity_kg", "label_en": "Saleable quantity", "value": money(saleable_kg), "unit": "kg", "status": "CALCULATED"},
        {"key": "gross_revenue", "label_en": "Expected gross sale value", "value": None if gross_revenue is None else money(gross_revenue), "unit": "INR", "status": "CALCULATED"},
        {"key": "transport_cost", "label_en": f"Transport ({trips or '?'} trip{'s' if trips != 1 else ''}, {'round trip' if vehicle.return_trip_charged else 'one way'})",
         "value": None if transport_cost is None else money(transport_cost), "unit": "INR", "status": vehicle.cost_status},
        {"key": "loading_cost", "label_en": "Loading expense", "value": None if loading_cost is None else money(loading_cost), "unit": "INR",
         "status": "UNAVAILABLE" if loading_cost is None else costs.assumption_label},
        {"key": "unloading_cost", "label_en": "Unloading expense", "value": None if unloading_cost is None else money(unloading_cost), "unit": "INR",
         "status": "UNAVAILABLE" if unloading_cost is None else costs.assumption_label},
        {"key": "market_fee_cost", "label_en": f"Market fee / commission ({costs.market_fee_percent if costs.market_fee_percent is not None else '?'}%)",
         "value": None if market_fee_cost is None else money(market_fee_cost), "unit": "INR",
         "status": "UNAVAILABLE" if market_fee_cost is None else costs.assumption_label},
        {"key": "storage_cost", "label_en": f"Storage ({costs.waiting_days} day(s))", "value": None if storage_cost is None else money(storage_cost), "unit": "INR",
         "status": "UNAVAILABLE" if storage_cost is None else costs.assumption_label},
        {"key": "other_cost", "label_en": "Other expenses", "value": None if other_cost is None else money(other_cost), "unit": "INR",
         "status": "UNAVAILABLE" if other_cost is None else costs.assumption_label},
    ]
    if handling_flat_cost > 0:
        breakdown.append({"key": "handling_flat", "label_en": "Additional handling charge", "value": money(handling_flat_cost), "unit": "INR", "status": costs.assumption_label})

    return {
        "market_id": market_id,
        "status": "COMPLETE" if is_complete else "INCOMPLETE",
        "missing": missing,
        "quantity_kg": money(qkg),
        "quintals": float(quintals.quantize(Decimal("0.001"))),
        "spoilage_rate": None if costs.spoilage_rate is None else float(spoil_frac),
        "saleable_quantity_kg": money(saleable_kg),
        "price_per_kg": None if ppk is None else float(ppk.quantize(Decimal("0.0001"))),
        "price_per_quintal": None if ppk is None else money(ppk * KG_PER_QUINTAL),
        "gross_revenue": None if gross_revenue is None else money(gross_revenue),
        "vehicle": {
            "vehicle_id": vehicle.vehicle_id,
            "vehicle_category": vehicle.vehicle_category,
            "capacity_kg": vehicle.capacity_kg,
            "rate_per_km": vehicle.rate_per_km,
            "fixed_trip_charge": vehicle.fixed_trip_charge,
            "min_charge": vehicle.min_charge,
            "return_trip_charged": vehicle.return_trip_charged,
            "legs": legs,
            "trips": trips,
            "cost_per_trip": None if per_trip is None else money(per_trip),
            "cost_status": vehicle.cost_status,
        },
        "transport_cost": None if transport_cost is None else money(transport_cost),
        "loading_cost": None if loading_cost is None else money(loading_cost),
        "unloading_cost": None if unloading_cost is None else money(unloading_cost),
        "market_fee_cost": None if market_fee_cost is None else money(market_fee_cost),
        "handling_flat_cost": money(handling_flat_cost),
        "storage_cost": None if storage_cost is None else money(storage_cost),
        "other_cost": None if other_cost is None else money(other_cost),
        "total_known_expenses": money(known_expenses),
        "net_return": None if net_return is None else money(net_return),
        "net_return_upper_bound": None if upper_bound is None else money(upper_bound),
        "assumption_label": costs.assumption_label,
        "breakdown": breakdown,
    }


def rank_detailed(results: list[dict], near_tie_pct: float = 1.0) -> tuple[list[dict], list[dict]]:
    """Rank COMPLETE results by net_return desc and flag near-ties."""
    pct = D(near_tie_pct)
    ranked = sorted([r for r in results if r["status"] == "COMPLETE" and r["net_return"] is not None],
                    key=lambda r: (-r["net_return"], r["market_id"]))
    unranked = [r for r in results if r["status"] != "COMPLETE" or r["net_return"] is None]
    if ranked:
        best = D(ranked[0]["net_return"])
        for idx, r in enumerate(ranked):
            gap = best - D(r["net_return"])
            r["rank"] = idx + 1
            r["gap_to_best"] = money(gap)
            r["near_tie_with_best"] = bool(idx > 0 and (best == 0 or (gap / abs(best) * Decimal(100)) <= pct))
    for r in unranked:
        r["rank"] = None
        r["gap_to_best"] = None
        r["near_tie_with_best"] = False
    return ranked, unranked
