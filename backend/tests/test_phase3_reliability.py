"""Recommendation reliability + market-verification gates (live-mode rules). HTTP/routing mocked."""
import json
from datetime import datetime, timedelta
import pytest
from fastapi.testclient import TestClient
from app import config
from app.db import all_markets
from app.main import app
import app.services.recommendation.service as svc
from app.services.market_data import adapter
from app.services.market_data.freshness import IST
from app.services.recommendation.service import REASONS

client = TestClient(app)
TODAY = datetime.now(IST).date()
KM = {"gudimalkapur": 40, "bowenpally": 30, "vantimamidi": 45}
BODY = {"quantity": 1000, "unit": "kg", "origin_lat": 17.45, "origin_lng": 78.68, "transport_rate_per_km": 20}


def fake_route(o_lat, o_lng, mid, d_lat, d_lng):
    return {"status": "ok", "distance_km": KM[mid], "duration_minutes": 60, "provider": "test"}


def record(mid, modal=2000, days_ago=0, variety="Local", grade="FAQ", unit="Rs/Quintal", sim=False, **kw):
    r = {"market_id": mid, "state": "Telangana", "district": "X", "market_name": mid, "commodity": "Tomato",
         "variety": variety, "grade": grade, "min_price": None if modal is None else modal - 500, "max_price": None if modal is None else modal + 500, "modal_price": modal,
         "price_unit": unit, "arrival_quantity": None, "reported_date": (TODAY - timedelta(days=days_ago)).isoformat(),
         "retrieved_at": datetime.now(IST).isoformat(), "source": "SIMULATED_DEMO_FIXTURE" if sim else "AGMARKNET via data.gov.in",
         "is_simulated": sim}
    r.update(kw)
    return r


def directory(verified=True, coords=True):
    ms = all_markets()
    for m in ms:
        m["has_coordinates"] = coords or False
        if coords:
            m["latitude"], m["longitude"] = m["latitude"] or 17.46, m["longitude"] or 78.47
        m["location_verified"] = m["link_verified"] = int(verified)
        m["verified"] = bool(verified and coords)
        m["verification_status"] = "verified" if m["verified"] else "unverified"
        m["verification_note"] = None if verified else "unverified"
    return ms


@pytest.fixture
def setup(monkeypatch):
    def go(records, mode="official", ms=None, notice=None):
        ms = ms or directory()
        monkeypatch.setattr(svc, "all_markets", lambda: ms)
        monkeypatch.setattr(svc, "route", fake_route)
        monkeypatch.setattr(svc, "get_prices", lambda *a: {"records": records, "mode": mode, "notice": notice, "notice_text": None, "diagnostics": {}})
        return client.post("/api/recommendations", json=BODY).json()
    return go


def codes(r):
    return {e["market_id"]: e["reason_code"] for e in r["excluded"]}


ALL3 = lambda **kw: [record("gudimalkapur", 2000, **kw), record("bowenpally", 1900, **kw), record("vantimamidi", 2400, **kw)]


# ---------- verification gates ----------
def test_live_unverified_markets_are_excluded(setup):
    r = setup(ALL3(), ms=directory(verified=False))
    assert r["best_market_id"] is None and r["no_suitable_market"] is True and r["markets"] == []
    assert set(codes(r).values()) == {"unverified_market"} and len(r["excluded"]) == 3
    assert r["policy"]["verified_markets_required"] is True


def test_live_verified_markets_are_recommended(setup):
    r = setup(ALL3())
    assert r["data_mode"] == "official" and r["best_market_id"] == "vantimamidi" and r["runner_up_market_id"] == "gudimalkapur"
    assert r["verification_warning"] is False and all(m["verified"] and not m["price"]["is_simulated"] for m in r["markets"])


def test_demo_flag_never_relaxes_live_mode(setup, monkeypatch):
    monkeypatch.setattr(config, "DEMO_ALLOW_UNVERIFIED", True)
    r = setup(ALL3(), mode="official", ms=directory(verified=False))
    assert r["best_market_id"] is None and "unverified_market" in codes(r).values()


def test_demo_mode_unverified_only_if_configured(setup, monkeypatch):
    sim = ALL3(sim=True)
    monkeypatch.setattr(config, "DEMO_ALLOW_UNVERIFIED", True)
    r = setup(sim, mode="simulated", ms=directory(verified=False))
    assert r["best_market_id"] == "vantimamidi" and r["verification_warning"] is True and r["policy"]["verified_markets_required"] is False
    monkeypatch.setattr(config, "DEMO_ALLOW_UNVERIFIED", False)
    r = setup(sim, mode="simulated", ms=directory(verified=False))
    assert r["best_market_id"] is None and set(codes(r).values()) == {"unverified_market"}


def test_missing_yard_coordinates_always_excluded(setup, monkeypatch):
    monkeypatch.setattr(config, "DEMO_ALLOW_UNVERIFIED", True)
    r = setup(ALL3(sim=True), mode="simulated", ms=directory(verified=False, coords=False))
    assert set(codes(r).values()) == {"missing_location"} and r["no_suitable_market"] is True


def test_seed_data_has_no_locality_coordinates_or_fake_verification():
    ms = {m["market_id"]: m for m in all_markets()}
    assert ms["bowenpally"]["latitude"] is None  # locality proxy removed, not used as a yard
    assert not any(m["verified"] or m["location_verified"] or m["link_verified"] for m in ms.values())
    assert all(m["location_candidate_url"] for m in ms.values() if m["has_coordinates"])  # every coordinate has a stated origin
    assert all(m["agmarknet_market_code"] is None for m in ms.values())  # never guessed


def test_verification_json_cannot_self_certify(tmp_path):
    from app.db import load_markets_json
    raw = json.load(open(config.BASE / "data" / "markets.json"))
    raw[0]["location"]["verified"] = True; raw[0]["agmarknet_link"]["verified"] = True  # a bare flag, no evidence
    (p, l), *_ = load_markets_json(raw)
    assert p["location_verified"] == 0 and l["link_verified"] == 0


# ---------- comparability / stale / missing data ----------
def test_stale_price_excluded_delayed_allowed(setup):
    recs = [record("gudimalkapur", days_ago=5), record("vantimamidi", 2400, days_ago=1), record("bowenpally", 1900)]
    r = setup(recs)
    assert codes(r)["gudimalkapur"] == "stale_price"
    van = next(m for m in r["markets"] if m["market_id"] == "vantimamidi")
    assert van["freshness"]["label"] == "delayed" and van["eligible"]  # delayed is shown with its label, not hidden


@pytest.mark.parametrize("field,value", [("variety", "Hybrid"), ("grade", "Medium"), ("price_unit", "Rs/Kg"), ("commodity", "Onion")])
def test_non_equivalent_records_excluded(setup, field, value):
    recs = [record("gudimalkapur"), record("bowenpally", 1900), record("vantimamidi", 2400, **{field: value})]
    r = setup(recs)
    assert codes(r)["vantimamidi"] == "not_equivalent"
    assert r["best_market_id"] == "gudimalkapur"  # the higher-priced but non-equivalent market never wins


def test_report_dates_too_far_apart_excluded(setup, monkeypatch):
    monkeypatch.setattr(config, "PRICE_MAX_AGE_HOURS", 24 * 10)
    r = setup([record("gudimalkapur", days_ago=0), record("vantimamidi", 2400, days_ago=4), record("bowenpally", 1900, days_ago=1)])
    assert codes(r)["vantimamidi"] == "date_mismatch"


def test_missing_price_record_and_essential_data(setup):
    r = setup([record("gudimalkapur"), record("vantimamidi", modal=None)])
    c = codes(r)
    assert c["bowenpally"] == "no_price_record" and c["vantimamidi"] == "missing_essential_data"
    assert r["best_market_id"] == "gudimalkapur"
    r = setup([record("gudimalkapur", reported_date=None), record("vantimamidi", 2400, price_unit=None)])
    assert {codes(r)["gudimalkapur"], codes(r)["vantimamidi"]} == {"missing_essential_data"}


def test_mixed_sources_never_compared(setup):
    recs = [record("gudimalkapur"), record("vantimamidi", 2400, sim=True)]
    r = setup(recs)
    assert codes(r)["vantimamidi"] == "mixed_sources" and all(not m["price"]["is_simulated"] for m in r["markets"])


def test_every_exclusion_has_telugu_and_english_reason(setup):
    r = setup([record("gudimalkapur", days_ago=9), record("vantimamidi", 2400, variety="X")])
    assert r["excluded"] and all(e["reason_te"] and e["reason_en"] and e["reason_code"] in REASONS for e in r["excluded"])
    assert all(te and en for te, en in REASONS.values())


def test_arrivals_never_affect_ranking_or_claim_capacity(setup):
    base = setup(ALL3())
    recs = ALL3(); recs[0]["arrival_quantity"] = 99999.0  # huge arrivals at the runner-up
    heavy = setup(recs)
    assert (heavy["best_market_id"], heavy["runner_up_market_id"]) == (base["best_market_id"], base["runner_up_market_id"])
    assert [m["net"]["net_proceeds"] for m in heavy["markets"]] == [m["net"]["net_proceeds"] for m in base["markets"]]
    note = next(m for m in heavy["markets"] if m["market_id"] == "gudimalkapur")["price"]["arrival_note"]
    assert "NOT buying capacity" in note
    assert "arrival_note" not in next(m for m in base["markets"])["price"]


# ---------- preserved Phase-2 rules under live policy ----------
def test_distance_rule_and_no_market_preserved_live(setup, monkeypatch):
    monkeypatch.setitem(KM, "vantimamidi", 900)
    r = setup(ALL3())
    van = next(m for m in r["markets"] if m["market_id"] == "vantimamidi")
    assert van["ineligible_reason"] == "too_far" and r["best_market_id"] != "vantimamidi"
    for k in KM: monkeypatch.setitem(KM, k, 900)
    r = setup(ALL3())
    assert r["no_suitable_market"] is True and r["no_suitable_market_en"] == "No suitable nearby market found."
    monkeypatch.undo()


def test_data_unavailable_is_distinct_from_no_market(setup):
    r = setup([], mode="unavailable", notice="official_timeout: ReadTimeout")
    assert r["data_unavailable"] is True and r["no_suitable_market"] is False and r["best_market_id"] is None
    assert r["data_unavailable_en"] and r["data_unavailable_te"] and r["data_notice"].startswith("official_timeout")


# ---------- end to end: mocked official API -> recommendation ----------
def test_end_to_end_official_mock(monkeypatch):
    monkeypatch.setattr(config, "DATA_GOV_IN_API_KEY", "test-key-not-real")
    monkeypatch.setattr(config, "ALLOW_SIMULATED_FALLBACK", False)
    ms = directory()
    monkeypatch.setattr(svc, "all_markets", lambda: ms); monkeypatch.setattr(adapter, "all_markets", lambda: ms)
    monkeypatch.setattr(svc, "route", fake_route)
    d = TODAY.strftime("%d/%m/%Y")
    api = {"records": [{"State": "Telangana", "District": "H", "Market": n, "Commodity": "Tomato", "Variety": "Local", "Grade": "FAQ",
                        "Arrival_Date": d, "Min_Price": "1500", "Max_Price": "3000", "Modal_Price": p}
                       for n, p in (("Gudimalkapur", "2000"), ("Bowenpally", "1900"), ("Vantamamidi APMC", "2400"))], "total": 3}
    class R:
        status_code = 200
        def json(self): return api
    monkeypatch.setattr(adapter.httpx, "get", lambda *a, **k: R())
    r = client.post("/api/recommendations", json=BODY).json()
    assert r["data_mode"] == "official" and r["best_market_id"] == "vantimamidi"
    assert r["markets"][0]["net"]["net_proceeds"] == 24000 - 45 * 2 * 20
    assert not any(m["price"]["is_simulated"] for m in r["markets"])
