"""Regression tests using RECORDED real data.gov.in responses (captured 2026-12-19). Recorded != live."""
import json
from datetime import datetime
import pytest
from fastapi.testclient import TestClient
from app import config
from app.main import app
import app.services.recommendation.service as svc
from app.services.market_data import adapter
from app.services.market_data.freshness import IST

client = TestClient(app)
FX = json.load(open(config.BASE.parent / "tests" / "fixtures" / "real_agmarknet_2026-12-19.json"))
TEL, TN = FX["telangana_tomato"], FX["tamil_nadu_deshi_local_sample"]


def pseudo_dir(rows, verified=True):
    """TEST-ONLY directory built from real feed names; coordinates are dummy values (never used for real)."""
    out = []
    for i, n in enumerate(sorted({r["market"] for r in rows})):
        out.append({"market_id": f"t{i}", "market_name": n, "agmarknet_market_name": n, "district": "X", "address": "test",
                    "latitude": 17.0 + i * 0.01, "longitude": 78.0, "has_coordinates": True, "location_verified": int(verified),
                    "link_verified": int(verified), "verified": verified, "verification_status": "verified" if verified else "unverified",
                    "verification_note": None, "location_source": "test", "agmarknet_market_code": None})
    return out


def test_fixture_is_labelled_as_recorded():
    assert "RECORDED" in FX["_provenance"] and "NOT a live call" in FX["_provenance"]
    assert not __import__("re").search(r"[0-9a-f]{32,}", json.dumps(FX))  # no key-like material in the recorded fixture


def test_real_schema_fields_and_types_parse():
    ms = pseudo_dir(TEL)
    diag = {}
    out = adapter.parse_official(TEL, ms, "Tomato", "Telangana", diag=diag)
    assert len(out) == len(TEL) == 4 and diag["rejected"] == {}
    r = next(x for x in out if x["market_name"] == "Shankarapally APMC")
    assert (r["variety"], r["grade"], r["modal_price"], r["min_price"], r["max_price"]) == ("Local", "Local", 1250.0, 1100.0, 1500.0)
    assert r["reported_date"] == "2026-12-19"            # dd/mm/yyyy from the real feed -> ISO
    assert r["retrieved_at"][:4].isdigit() and r["retrieved_at"] != r["reported_date"]
    assert r["price_unit"] == "Rs/Quintal" and r["is_simulated"] is False and r["source"] == "AGMARKNET via data.gov.in"


def test_real_feed_has_no_unit_field_so_unit_is_an_explicit_assumption():
    ids = {f["id"] for f in FX["metadata_fields"]}
    assert not ({"unit", "price_unit", "unit_of_price"} & ids)       # the feed itself never states the unit
    assert adapter.DATASET_PRICE_UNIT == "Rs/Quintal"                # so it is a named constant, documented in docs/LIVE_API_VALIDATION.md


def test_real_telangana_rows_are_not_mutually_equivalent(monkeypatch):
    """The real Telangana tomato rows have four different variety/grade pairs: nothing can be ranked against anything."""
    assert len({(r["variety"], r["grade"]) for r in TEL}) == 4
    ms = pseudo_dir(TEL)
    recs = adapter.parse_official(TEL, ms, "Tomato", "Telangana")
    for r in recs:  # the recorded rows are dated 2026-12-19; neutralise age so the test is date-independent
        r["reported_date"] = datetime.now(IST).date().isoformat()
    monkeypatch.setattr(svc, "all_markets", lambda: ms)
    monkeypatch.setattr(svc, "get_prices", lambda *a: {"records": recs, "mode": "official", "notice": None, "notice_text": None, "diagnostics": {}})
    monkeypatch.setattr(svc, "route", lambda *a: {"status": "ok", "distance_km": 20, "duration_minutes": 30, "provider": "test"})
    r = client.post("/api/recommendations", json={"quantity": 1000, "unit": "kg", "origin_lat": 17, "origin_lng": 78, "transport_rate_per_km": 10}).json()
    assert len(r["markets"]) == 1 and r["runner_up_market_id"] is None
    assert sum(1 for e in r["excluded"] if e["reason_code"] == "not_equivalent") == 3


def test_real_equivalent_group_is_ranked(monkeypatch):
    assert len({(r["variety"], r["grade"]) for r in TN}) == 1 and len(TN) == 6
    ms = pseudo_dir(TN)
    recs = adapter.parse_official(TN, ms, "Tomato", None)
    for r in recs:
        r["reported_date"] = datetime.now(IST).date().isoformat()
    monkeypatch.setattr(svc, "all_markets", lambda: ms)
    monkeypatch.setattr(svc, "get_prices", lambda *a: {"records": recs, "mode": "official", "notice": None, "notice_text": None, "diagnostics": {}})
    monkeypatch.setattr(svc, "route", lambda o1, o2, mid, *a: {"status": "ok", "distance_km": 10 + int(mid[1:]), "duration_minutes": 20, "provider": "test"})
    r = client.post("/api/recommendations", json={"quantity": 1000, "unit": "kg", "origin_lat": 17, "origin_lng": 78, "transport_rate_per_km": 10}).json()
    assert r["best_market_id"] and r["runner_up_market_id"] and len(r["markets"]) == 3
    nets = [m["net"]["net_proceeds"] for m in r["markets"] if m["eligible"]]
    assert nets == sorted(nets, reverse=True)
    assert all(m["price"]["is_simulated"] is False for m in r["markets"])


# ---- recorded real error bodies ----
class Resp:
    def __init__(self, code, body): self.status_code, self._b = code, body
    def json(self): return self._b


@pytest.fixture
def live(monkeypatch):
    monkeypatch.setattr(config, "DATA_GOV_IN_API_KEY", "test-key-not-real")
    monkeypatch.setattr(config, "ALLOW_SIMULATED_FALLBACK", False)
    monkeypatch.setattr(adapter.time, "sleep", lambda s: None)
    def install(code, body):
        monkeypatch.setattr(adapter.httpx, "get", lambda *a, **k: Resp(code, body))
    return install


@pytest.mark.parametrize("name,expect", [("invalid_key", "official_auth_failed"), ("missing_key", "official_auth_failed"),
                                         ("bad_limit", "official_bad_schema")])
def test_recorded_real_error_bodies_are_classified(live, name, expect):
    e = FX["error_bodies"][name]
    live(e["http"], e["body"])
    out = adapter.get_prices()
    assert out["mode"] == "unavailable" and out["records"] == [] and out["notice"].startswith(expect), out["notice"]


def test_recorded_empty_result_is_no_matching_records(live):
    live(FX["empty_result"]["http"], FX["empty_result"]["body"])
    assert adapter.get_prices()["notice"].startswith("official_no_matching_records")


def test_blank_key_on_host_is_reported_as_auth_problem_not_generic_http(monkeypatch):
    """A blank DATA_GOV_IN_API_KEY means 'no key' (-> labelled demo or unavailable); a rejected key must say auth."""
    monkeypatch.setattr(config, "DATA_GOV_IN_API_KEY", "")
    monkeypatch.setattr(config, "ALLOW_SIMULATED_FALLBACK", False)
    out = adapter.get_prices()
    assert out["notice"] == "no_api_key" and out["mode"] == "unavailable" and out["records"] == []


# ---- market-name facts learned from the real feed ----
def test_directory_uses_real_feed_spelling_for_vantimamidi_and_stays_unverified():
    from app.db import all_markets
    v = next(m for m in all_markets() if m["market_id"] == "vantimamidi")
    assert v["agmarknet_market_name"] == "Vantamamidi APMC"      # observed in the live feed; 'Vantimamidi' never existed there
    assert v["verified"] is False and v["link_verified"] == 0 and v["agmarknet_market_code"] is None
    assert "OBSERVED" in v["link_note"] and "NOT verified" in v["link_note"]
    # a record under the old, assumed spelling must NOT be attached to our market
    ms = all_markets()
    out = adapter.parse_official([{"state": "Telangana", "market": "Vantimamidi", "commodity": "Tomato", "arrival_date": "19/12/2026",
                                   "min_price": 1, "max_price": 3, "modal_price": 2}], ms, "Tomato", "Telangana", diag={})
    assert out == []


def test_gudimalkapur_and_bowenpally_are_documented_as_absent_from_the_feed():
    from app.db import all_markets
    for mid in ("gudimalkapur", "bowenpally"):
        m = next(x for x in all_markets() if x["market_id"] == mid)
        assert "NOT found in the live data.gov.in" in m["link_note"] and m["verified"] is False


# ---- secrets never reach logs ----
def test_http_client_loggers_cannot_leak_the_key_url():
    import logging
    import app.main  # noqa: F401  (applies logger configuration)
    assert logging.getLogger("httpx").level >= logging.WARNING and logging.getLogger("httpcore").level >= logging.WARNING


def test_redaction_filter_scrubs_key_values():
    import logging
    from app.main import _RedactKeys
    rec = logging.LogRecord("x", logging.INFO, "f", 1, 'HTTP Request: GET https://api.data.gov.in/r?api-key=SECRETVALUE123&format=json', (), None)
    _RedactKeys().filter(rec)
    assert "SECRETVALUE123" not in rec.getMessage() and "api-key=***" in rec.getMessage()
    rec = logging.LogRecord("x", logging.INFO, "f", 1, "%s", ({"api-subscription-key": "SECRETVALUE123"},), None)
    rec2 = logging.LogRecord("x", logging.INFO, "f", 1, "header api-subscription-key: SECRETVALUE123", (), None)
    _RedactKeys().filter(rec2)
    assert "SECRETVALUE123" not in rec2.getMessage()
