"""ESTIMATED ranking of markets reporting official tomato prices, by net proceeds (owner's decision: show ranks).

This is NOT the verified recommendation (service.py keeps its gates and `best_market_id` stays empty). Honest limits, carried in
the response as `flags` so the UI must show them: market points are town/locality centres (not surveyed yards), Rythu Bazar
prices are committee-set consumer prices, and varieties/grades differ between markets. Only official (never simulated) records
no older than PRICE_MAX_AGE_HOURS, real road distances (OSRM) and the deterministic engine are used.
"""
import math
from ... import config
from ..market_data.live_feed import fetch_live_prices, get_live_markets
from ..profit.engine import Costs, net_for_market
from ..routing.osrm import route

MAX_ROUTED = 12   # bound the routing calls per request


def _straight_km(a, b, c, d):
    p1, p2 = math.radians(a), math.radians(c)
    h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(d - b) / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))


def estimate_ranking(req: dict) -> dict:
    if req.get("transport_rate_per_km") is None:
        return {"status": "needs_rate", "ranked": [], "unranked": []}
    live = fetch_live_prices("Tomato", "Telangana")
    if live.get("mode") != "official":
        return {"status": "no_prices", "ranked": [], "unranked": []}

    # one record per market: the freshest, and among same-day varieties the LOWEST modal price (conservative)
    pick: dict = {}
    for r in live["records"]:
        if r.get("is_simulated") or r["freshness"]["age_hours"] > config.PRICE_MAX_AGE_HOURS:
            continue
        cur = pick.get(r["market_id"])
        if cur is None or (r["reported_date"], -r["modal_price"]) > (cur["reported_date"], -cur["modal_price"]):
            pick[r["market_id"]] = r

    points = {m["market_id"]: m for m in get_live_markets() if m["has_coordinates"]}
    o_lat, o_lng = req["origin_lat"], req["origin_lng"]
    limit = req.get("max_distance_km") or config.MAX_TRAVEL_KM
    costs = Costs(req["transport_rate_per_km"], req.get("round_trip", True), req.get("handling_cost_per_quintal", 0),
                  req.get("storage_cost_per_quintal_day", 0), req.get("waiting_days", 0),
                  req.get("spoilage_rate_percent", 0) / 100, req.get("other_known_costs", 0))

    ranked, unranked, near = [], [], []

    def skip(r, why):
        unranked.append({"market_id": r["market_id"], "name": r["display_name"], "district": r["district"],
                         "modal_price": r["modal_price"], "why": why})

    for mid, r in pick.items():
        m = points.get(mid)
        if not m:
            skip(r, "no_location")
            continue
        straight = _straight_km(o_lat, o_lng, m["latitude"], m["longitude"])
        if straight > limit:                       # road distance can only be longer, so no route call is needed
            skip(r, "too_far")
        else:
            near.append((straight, r, m))

    for n, (_, r, m) in enumerate(sorted(near, key=lambda x: x[0])):
        if n >= MAX_ROUTED:
            skip(r, "not_checked")
            continue
        way = route(o_lat, o_lng, r["market_id"], m["latitude"], m["longitude"])
        if way["status"] != "ok":
            skip(r, "no_route")
            continue
        if way["distance_km"] > limit:
            skip(r, "too_far")
            continue
        net = net_for_market(req["quantity"], req["unit"], r["modal_price"], r["price_unit"], way["distance_km"], costs)
        ranked.append({"market_id": r["market_id"], "name": r["display_name"], "district": r["district"],
                       "variety": r["variety"], "grade": r["grade"], "modal_price": r["modal_price"],
                       "reported_date": r["reported_date"], "distance_km": way["distance_km"],
                       "duration_minutes": way["duration_minutes"], "gross_revenue": net["gross_revenue"],
                       "transport_cost": net["transport_cost"], "net_proceeds": net["net_proceeds"]})

    ranked.sort(key=lambda x: (-x["net_proceeds"], x["distance_km"]))
    for i, x in enumerate(ranked, 1):
        x["rank"] = i
    return {"status": "ok" if ranked else "none_in_range", "ranked": ranked, "unranked": unranked, "max_distance_km": limit,
            "flags": ["unverified_locations", "consumer_prices", "mixed_varieties"], "source": live["source"]}
