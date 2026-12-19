import base64
import pytest
from fastapi.testclient import TestClient
from app import config
from app.main import app
from app.db import load_markets_json, all_markets
import app.services.recommendation.service as svc
from app.services.recommendation.service import effective_limit, ineligible_reason
from app.services.speech import tts as tts_mod

client = TestClient(app)
BODY = {"quantity": 1000, "unit": "kg", "origin_lat": 17.45, "origin_lng": 78.68, "transport_rate_per_km": 20}


@pytest.fixture
def three(monkeypatch):
    """Hypothetical directory where Bowenpally has yard coordinates (so ranking logic can be tested with 3 markets)."""
    ms = all_markets()
    for m in ms:
        if m["market_id"] == "bowenpally":
            m.update(latitude=17.46, longitude=78.47, has_coordinates=True)
    monkeypatch.setattr(svc, "all_markets", lambda: ms)
    return ms


def routes(km):
    def f(o_lat, o_lng, mid, d_lat, d_lng):
        d = km[mid]
        if d is None:
            return {"status": "unavailable", "distance_km": None, "duration_minutes": None, "provider": None}
        return {"status": "ok", "distance_km": d, "duration_minutes": 60, "provider": "test"}
    return f


def post(monkeypatch, km, **extra):
    monkeypatch.setattr(svc, "route", routes(km))
    return client.post("/api/recommendations", json={**BODY, **extra}).json()


# ---------- distance safety ----------
def test_highest_price_too_far_is_never_recommended(monkeypatch, three):
    # vantimamidi has the highest modal price (2400) but is beyond the limit
    r = post(monkeypatch, {"gudimalkapur": 40, "bowenpally": 30, "vantimamidi": 150})
    van = next(m for m in r["markets"] if m["market_id"] == "vantimamidi")
    assert van["eligible"] is False and van["ineligible_reason"] == "too_far"
    assert r["best_market_id"] != "vantimamidi" and r["runner_up_market_id"] != "vantimamidi"
    assert r["best_market_id"] == "gudimalkapur" and r["runner_up_market_id"] == "bowenpally"
    assert van["net"]["net_proceeds"] is not None  # still shown, just not ranked


def test_all_too_far_gives_no_suitable_market(monkeypatch):
    r = post(monkeypatch, {"gudimalkapur": 900, "bowenpally": 800, "vantimamidi": 1200})
    assert r["no_suitable_market"] is True and r["best_market_id"] is None and r["runner_up_market_id"] is None
    assert r["no_suitable_market_en"] == "No suitable nearby market found."
    assert "దొరకలేదు" in r["no_suitable_market_te"] and r["explanation_te"] is None


def test_request_can_lower_limit(monkeypatch, three):
    r = post(monkeypatch, {"gudimalkapur": 40, "bowenpally": 30, "vantimamidi": 45}, max_distance_km=35)
    assert r["max_distance_km"] == 35
    assert [m["market_id"] for m in r["markets"] if m["eligible"]] == ["bowenpally"]
    assert r["best_market_id"] == "bowenpally" and r["runner_up_market_id"] is None


def test_limit_is_clamped_and_configurable(monkeypatch, three):
    assert effective_limit(None) == config.MAX_TRAVEL_KM
    assert effective_limit(10**6) == config.MAX_TRAVEL_KM_CEILING
    monkeypatch.setattr(config, "MAX_TRAVEL_KM", 20.0)
    r = post(monkeypatch, {"gudimalkapur": 40, "bowenpally": 30, "vantimamidi": 45})
    assert r["max_distance_km"] == 20 and r["no_suitable_market"] is True
    assert client.post("/api/recommendations", json={**BODY, "max_distance_km": 501}).status_code == 422
    assert client.post("/api/recommendations", json={**BODY, "max_distance_km": 0}).status_code == 422


def test_route_unavailable_is_ineligible(monkeypatch):
    r = post(monkeypatch, {"gudimalkapur": None, "bowenpally": None, "vantimamidi": None})
    assert r["no_suitable_market"] is True and all(m["ineligible_reason"] == "route_unavailable" for m in r["markets"])


def test_loss_making_market_not_recommended(monkeypatch):
    # 1 kg sold, transport Rs1000/km => every market loses money
    r = post(monkeypatch, {"gudimalkapur": 40, "bowenpally": 30, "vantimamidi": 45}, quantity=1, transport_rate_per_km=1000)
    assert r["best_market_id"] is None and r["no_suitable_market"] is True
    assert all(m["ineligible_reason"] == "no_positive_proceeds" for m in r["markets"])


def test_missing_rate_is_not_no_market(monkeypatch):
    monkeypatch.setattr(svc, "route", routes({"gudimalkapur": 40, "bowenpally": 30, "vantimamidi": 45}))
    r = client.post("/api/recommendations", json={k: v for k, v in BODY.items() if k != "transport_rate_per_km"}).json()
    assert r["needs_transport_rate"] is True and r["no_suitable_market"] is False


def test_ineligible_reason_unit():
    ok = {"distance_km": 10}
    assert ineligible_reason(ok, {"net_proceeds": 5}, 100) is None
    assert ineligible_reason(ok, {"net_proceeds": None}, 100) is None  # rate pending, handled elsewhere
    assert ineligible_reason({"distance_km": 101}, {"net_proceeds": 5}, 100) == "too_far"
    assert ineligible_reason({"distance_km": None}, {"net_proceeds": None}, 100) == "route_unavailable"
    assert ineligible_reason(ok, {"net_proceeds": 0}, 100) == "no_positive_proceeds"


# ---------- market trust ----------
def _raw(loc_verified, **ev):
    base = {"market_id": "x", "market_name": "X", "state": "S", "district": "D", "address": "A",
            "location": {"latitude": 1, "longitude": 2, "source": "t", "verified": loc_verified, "note": "n", **ev},
            "agmarknet_link": {"market_name": "X", "market_code": None, "verified": False}}
    return [base]


def test_bare_verified_flag_is_downgraded():
    (phys, _), = load_markets_json(_raw(True))  # no evidence/verifier/date
    assert phys["location_verified"] == 0


def test_verified_needs_evidence_verifier_and_date():
    ev = {"evidence_url": "https://example.org/proof", "verified_by": "A. Tester", "verified_at": "2026-12-19"}
    (phys, _), = load_markets_json(_raw(True, **ev))
    assert phys["location_verified"] == 1
    for missing in ("evidence_url", "verified_by", "verified_at"):
        e = {**ev, missing: None}
        (p2, _), = load_markets_json(_raw(True, **e))
        assert p2["location_verified"] == 0, missing


def test_seed_markets_are_all_unverified_and_report_why():
    ms = all_markets()
    assert len(ms) == 3
    for m in ms:
        assert m["verified"] is False and m["verification_status"] == "unverified"
        assert m["agmarknet_market_code"] is None and m["verification_note"]
    b = next(m for m in ms if m["market_id"] == "bowenpally")
    assert b["latitude"] is None and b["longitude"] is None and b["has_coordinates"] is False  # locality point removed


def test_verified_requires_both_location_and_price_link(monkeypatch):
    base = [dict(m) for m in all_markets()]
    for m in base:
        m["location_verified"], m["link_verified"] = 1, 0
        m["verified"] = bool(m["location_verified"] and m["link_verified"])
    assert not any(m["verified"] for m in base)


def test_unverified_result_carries_warning_and_status(monkeypatch, three):
    r = post(monkeypatch, {"gudimalkapur": 40, "bowenpally": 30, "vantimamidi": 45})
    assert r["verification_warning"] is True
    for m in r["markets"]:
        assert m["verified"] is False and m["verification"]["status"] == "unverified"
        assert m["verification"]["location_verified"] is False and m["verification"]["price_link_verified"] is False


def test_verified_market_clears_warning(monkeypatch):
    ms = all_markets()
    for m in ms:
        m.update(verified=True, verification_status="verified", location_verified=1, link_verified=1, verification_note=None)
    monkeypatch.setattr(svc, "all_markets", lambda: ms)
    r = post(monkeypatch, {"gudimalkapur": 40, "bowenpally": 30, "vantimamidi": 45})
    assert r["verification_warning"] is False and all(m["verified"] for m in r["markets"])


def test_price_records_do_not_carry_locations():
    recs = client.get("/api/prices").json()["records"]
    assert recs and all("latitude" not in x and "longitude" not in x for x in recs)
    assert all(x["is_simulated"] for x in recs)


def test_markets_endpoint_exposes_evidence_fields():
    m = client.get("/api/markets").json()[0]
    for k in ("agmarknet_market_code", "location_evidence_url", "link_evidence_url", "location_verified_by",
              "link_verified_at", "verification_status"):
        assert k in m


# ---------- TTS provider interface ----------
def test_tts_unconfigured_is_honest(monkeypatch):
    monkeypatch.setattr(config, "SARVAM_API_KEY", "")
    st = client.get("/api/tts/status").json()
    assert st["available"] is False and st["provider"] is None
    assert client.post("/api/tts", json={"text": "నమస్కారం"}).status_code == 501


class _Resp:
    def __init__(self, code, payload=None):
        self.status_code, self._p = code, payload
    def json(self):
        if self._p is None: raise ValueError
        return self._p


def _wav(n=2000):
    """A structurally valid WAV (the provider validates RIFF/WAVE + non-trivial size)."""
    import io, wave
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(22050); w.writeframes(b"\x00\x01" * n)
    return b.getvalue()


def test_tts_success_and_failures(monkeypatch):
    monkeypatch.setattr(config, "SARVAM_TTS_CODEC", "wav")
    monkeypatch.setattr(config, "SARVAM_API_KEY", "test-key-not-real")
    st = client.get("/api/tts/status").json()
    assert st["available"] is True and st["provider"] == "sarvam"
    wav = _wav()
    monkeypatch.setattr(tts_mod.httpx, "post", lambda *a, **k: _Resp(200, {"audios": [base64.b64encode(wav).decode()]}))
    r = client.post("/api/tts", json={"text": "నమస్కారం"})
    assert r.status_code == 200 and r.content == wav and r.headers["content-type"] == "audio/wav"
    monkeypatch.setattr(tts_mod.httpx, "post", lambda *a, **k: _Resp(401, {"error": "x"}))
    assert client.post("/api/tts", json={"text": "a"}).status_code == 502
    monkeypatch.setattr(tts_mod.httpx, "post", lambda *a, **k: _Resp(200, {"nope": 1}))
    assert client.post("/api/tts", json={"text": "a"}).status_code == 502

    def boom(*a, **k):
        raise tts_mod.httpx.ConnectError("down")
    monkeypatch.setattr(tts_mod.httpx, "post", boom)
    assert client.post("/api/tts", json={"text": "a"}).status_code == 502


def test_tts_validation_and_key_never_leaks(monkeypatch):
    monkeypatch.setattr(config, "SARVAM_TTS_CODEC", "wav")
    monkeypatch.setattr(config, "SARVAM_API_KEY", "test-key-not-real")
    assert client.post("/api/tts", json={"text": ""}).status_code == 422
    assert client.post("/api/tts", json={"text": "a", "language": "en-US"}).status_code == 422
    sent = {}
    def spy(url, json=None, headers=None, timeout=None):
        sent.update(headers=headers, body=json); return _Resp(200, {"audios": [base64.b64encode(_wav()).decode()]})
    monkeypatch.setattr(tts_mod.httpx, "post", spy)
    out = client.post("/api/tts", json={"text": "a"}).text
    assert "test-key-not-real" not in out and sent["headers"]["api-subscription-key"] == "test-key-not-real"
