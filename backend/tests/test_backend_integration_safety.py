"""Safety gates on the merged feat/backend-integration code: locality-centre markets are never 'verified', and the
live comparison keeps strict grade matching, stale-price rejection and the unverified-market exclusion."""
from datetime import datetime, timedelta
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.services import platform_data as pd
from app.services.market_data import live_feed

client = TestClient(app)
TODAY = datetime.now().date().isoformat()


def mk(mid, verified=False):
    return {"market_id": mid, "display_name": mid.title(), "market_name": mid, "market_type": "APMC", "district": "D", "state": "Telangana",
            "address": "a", "latitude": 17.4, "longitude": 78.4, "location_source": "OSM (town centre)", "has_coordinates": True,
            "verified": verified, "verification_status": "verified" if verified else "unverified_locality_centre"}


def rec(mid, variety="Local", grade="Local", date=TODAY, modal=2000):
    return {"market_id": mid, "commodity": "Tomato", "variety": variety, "grade": grade, "min_price": modal, "max_price": modal,
            "modal_price": modal, "price_unit": "Rs/Quintal", "reported_date": date, "retrieved_at": "x", "source": "t", "updated_date": date,
            "freshness": {"label": "recent", "age_hours": 1.0}}


@pytest.fixture
def setup(monkeypatch):
    def apply(markets, records):
        monkeypatch.setattr(pd, "get_live_markets", lambda: markets)
        monkeypatch.setattr(pd, "fetch_live_prices", lambda *a, **k: {"mode": "official", "source": "t", "records": records})
        monkeypatch.setattr(pd, "get_route", lambda *a, **k: {"status": "ok", "distance_km": 40.0, "duration_minutes": 60, "provider": "test"})
    return apply


def body():
    return {"origin_lat": 17.45, "origin_lng": 78.68, "quantity": 20, "unit": "quintal", "use_sample_assumptions": True, "save_history": False}


def test_live_markets_from_locality_centres_are_never_verified():
    ms = live_feed.get_live_markets()
    # whatever the DB holds, none may claim to be verified while coordinates are locality centres
    assert all(m["verified"] is False and m["location_verified"] is False for m in ms)
    assert all(m["verification_status"] == "unverified_locality_centre" for m in ms)


def test_unverified_markets_are_excluded_and_never_routed(setup, monkeypatch):
    setup([mk("a"), mk("b")], [rec("a"), rec("b")])
    routed = []
    monkeypatch.setattr(pd, "get_route", lambda *a, **k: routed.append(a) or {"status": "ok", "distance_km": 10.0, "duration_minutes": 1, "provider": "t"})
    r = client.post("/api/markets/compare", json=body()).json()
    assert r["best_market_id"] is None and r["markets"] == []
    assert {e["reason_code"] for e in r["excluded"]} == {"unverified_market"}
    assert routed == []   # no route is ever computed to an unverified locality centre


def test_verified_comparable_markets_are_ranked(setup):
    setup([mk("a", True), mk("b", True)], [rec("a", modal=2200), rec("b", modal=2000)])
    r = client.post("/api/markets/compare", json=body()).json()
    assert r["best_market_id"] == "a" and r["runner_up_market_id"] == "b"
    assert all(m["verified"] for m in r["markets"])


def test_different_variety_or_grade_is_not_compared(setup):
    setup([mk("a", True), mk("b", True), mk("c", True)], [rec("a"), rec("b"), rec("c", variety="Deshi", grade="FAQ", modal=9000)])
    r = client.post("/api/markets/compare", json=body()).json()
    assert [m["market_id"] for m in r["markets"]] == ["a", "b"] or {m["market_id"] for m in r["markets"]} == {"a", "b"}
    assert any(e["market_id"] == "c" and e["reason_code"] == "not_equivalent" for e in r["excluded"])
    assert r["best_market_id"] != "c"   # the high price on a different grade must not win


def test_stale_price_is_rejected(setup):
    old = (datetime.now() - timedelta(days=5)).date().isoformat()
    setup([mk("a", True), mk("b", True)], [rec("a", date=old, modal=9999), rec("b")])
    r = client.post("/api/markets/compare", json=body()).json()
    assert any(e["market_id"] == "a" and e["reason_code"] == "stale_price" for e in r["excluded"])
    assert all(m["market_id"] != "a" for m in r["markets"])


def test_nearby_labels_locality_distances_and_not_recommendable(setup, monkeypatch):
    from app.api import platform_routes as pr
    monkeypatch.setattr(pr, "get_live_markets", lambda: [mk("a")])
    monkeypatch.setattr(pr, "fetch_live_prices", lambda *a, **k: {"mode": "official", "source": "t", "records": [rec("a")]})
    monkeypatch.setattr(pr, "get_route", lambda *a, **k: {"status": "ok", "distance_km": 40.0, "duration_minutes": 60, "provider": "t"})
    m = client.get("/api/markets/nearby").json()["markets"][0]
    assert m["recommendable"] is False and m["distance_basis"] == "locality_centre_not_verified_yard"
