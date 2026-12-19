"""Estimated ranking: official prices only, road distance, deterministic net; the verified recommendation stays empty."""
from datetime import datetime
from app.services.recommendation import estimate
from app.services.market_data.freshness import IST, freshness


def rec(mid, modal, sim=False):
    d = datetime.now(IST).date().isoformat()
    return {"market_id": mid, "display_name": mid, "district": "x", "variety": "Local", "grade": "FAQ", "modal_price": modal,
            "price_unit": "Rs/Quintal", "reported_date": d, "freshness": freshness(d), "is_simulated": sim}


def setup(monkeypatch, records, points, km):
    monkeypatch.setattr(estimate, "fetch_live_prices", lambda *a, **k: {"mode": "official", "records": records, "source": "t"})
    monkeypatch.setattr(estimate, "get_live_markets", lambda: [{"market_id": i, "latitude": 17.4, "longitude": 78.6, "has_coordinates": True} for i in points])
    monkeypatch.setattr(estimate, "route", lambda a, b, mid, c, d: {"status": "ok", "distance_km": km[mid], "duration_minutes": 10})


REQ = {"quantity": 5, "unit": "quintal", "origin_lat": 17.45, "origin_lng": 78.68, "transport_rate_per_km": 20, "round_trip": True}


def test_ranked_by_net_not_price(monkeypatch):
    setup(monkeypatch, [rec("near", 1300), rec("far", 1500), rec("nowhere", 9000)], ["near", "far"], {"near": 5, "far": 60})
    out = estimate.estimate_ranking(dict(REQ))
    assert [m["market_id"] for m in out["ranked"]] == ["near", "far"]          # 6500-200 beats 7500-2400
    assert out["ranked"][0]["net_proceeds"] == 6300 and out["ranked"][1]["net_proceeds"] == 5100
    assert out["unranked"][0]["why"] == "no_location" and "unverified_locations" in out["flags"]


def test_lowest_variety_price_is_used_and_simulated_ignored(monkeypatch):
    setup(monkeypatch, [rec("a", 2000), rec("a", 1200), rec("b", 9999, sim=True)], ["a", "b"], {"a": 1, "b": 1})
    out = estimate.estimate_ranking(dict(REQ))
    assert [(m["market_id"], m["modal_price"]) for m in out["ranked"]] == [("a", 1200)]


def test_no_rate_means_no_ranking():
    assert estimate.estimate_ranking({**REQ, "transport_rate_per_km": None})["status"] == "needs_rate"
