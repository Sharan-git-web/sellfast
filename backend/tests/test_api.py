from fastapi.testclient import TestClient
from app import config
from app.main import app
from app.services.routing import osrm
import app.services.recommendation.service as svc

client = TestClient(app)


def fake_route(o_lat, o_lng, mid, d_lat, d_lng):
    km = {"gudimalkapur": 40.0, "bowenpally": 30.0, "vantimamidi": 45.0}[mid]
    return {"status": "ok", "distance_km": km, "duration_minutes": 60, "provider": "test"}


def test_recommendation_flow(monkeypatch):
    monkeypatch.setattr(svc, "route", fake_route)
    body = {"quantity": 1000, "unit": "kg", "origin_lat": 17.45, "origin_lng": 78.68, "transport_rate_per_km": 20}
    r = client.post("/api/recommendations", json=body).json()
    assert r["data_mode"] == "simulated" and len(r["markets"]) == 2
    assert any(e["market_id"] == "bowenpally" and e["reason_code"] == "missing_location" for e in r["excluded"])
    assert all(m["price"]["is_simulated"] for m in r["markets"])
    # vantimamidi: 24*1000 - 45*2*20=1800 => 22200 ; gudimalkapur 20000-1600=18400 ; bowenpally 19000-1200=17800
    assert r["best_market_id"] == "vantimamidi" and r["runner_up_market_id"] == "gudimalkapur"
    assert r["markets"][0]["net"]["net_proceeds"] == 22200
    assert "మిగిలే" in r["explanation_te"] and r["verification_warning"] is True


def test_needs_transport_rate(monkeypatch):
    monkeypatch.setattr(svc, "route", fake_route)
    r = client.post("/api/recommendations", json={"quantity": 5, "unit": "quintal", "origin_lat": 17.4, "origin_lng": 78.6}).json()
    assert r["needs_transport_rate"] and r["best_market_id"] is None and r["markets"][0]["net"]["net_proceeds"] is None


def test_route_unavailable_not_invented(monkeypatch):
    monkeypatch.setattr(svc, "route", lambda *a: {"status": "unavailable", "distance_km": None, "duration_minutes": None, "provider": None})
    r = client.post("/api/recommendations", json={"quantity": 100, "unit": "kg", "origin_lat": 17.4, "origin_lng": 78.6, "transport_rate_per_km": 10}).json()
    assert r["best_market_id"] is None and all(m["route"]["distance_km"] is None for m in r["markets"])


def test_validation():
    assert client.post("/api/recommendations", json={"quantity": -1, "unit": "kg", "origin_lat": 1, "origin_lng": 1}).status_code == 422
    assert client.post("/api/recommendations", json={"quantity": 1, "unit": "ton", "origin_lat": 1, "origin_lng": 1}).status_code == 422


def test_session_roundtrip():
    sid = client.post("/api/session/start", json={}).json()["session_id"]
    d = {"crop": "tomato", "quantity": 10, "unit": "quintal", "quality": "good", "village": "Ghatkesar",
         "origin_lat": 17.45, "origin_lng": 78.68, "waiting_days": 1}
    assert client.put(f"/api/session/{sid}/details", json=d).status_code == 200
    assert client.get(f"/api/session/{sid}").json()["village"] == "Ghatkesar"
    assert client.put("/api/session/nope/details", json=d).status_code == 404
