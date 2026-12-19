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
    u = unit.lower()
    if u in ("kg", "kgs", "kilogram"):
        return D(quantity)
    if u in ("quintal", "quintals", "q"):
        return D(quantity) * KG_PER_QUINTAL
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
