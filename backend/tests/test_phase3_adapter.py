"""Adapter tests. ALL HTTP is mocked: these prove parsing/validation/error handling, NOT a live connection."""
import json
from datetime import datetime, timedelta
import httpx
import pytest
from fastapi.testclient import TestClient
from app import config
from app.db import db, all_markets
from app.main import app
from app.services.market_data import adapter
from app.services.market_data.freshness import IST

client = TestClient(app)
TODAY = datetime.now(IST).date()
fmt = lambda d: d.strftime("%d/%m/%Y")


def rec(market="Gudimalkapur", modal="2000", mn="1500", mx="2500", date=None, **kw):
    r = {"State": "Telangana", "District": "Hyderabad", "Market": market, "Commodity": "Tomato", "Variety": "Local",
         "Grade": "FAQ", "Arrival_Date": fmt(date or TODAY), "Min_Price": mn, "Max_Price": mx, "Modal_Price": modal}
    r.update(kw)
    return r


class Resp:
    def __init__(self, code=200, body=None, text_ok=True):
        self.status_code, self._b, self._ok = code, body, text_ok
    def json(self):
        if not self._ok: raise ValueError("not json")
        return self._b


@pytest.fixture
def live(monkeypatch):
    """Key configured, simulated fallback OFF (the production-like policy)."""
    monkeypatch.setattr(config, "DATA_GOV_IN_API_KEY", "test-key-not-real")
    monkeypatch.setattr(config, "ALLOW_SIMULATED_FALLBACK", False)
    monkeypatch.setattr(adapter.time, "sleep", lambda s: None)
    calls = {"n": 0}
    def install(handler):
        def get(url, params=None, timeout=None, headers=None):
            calls["n"] += 1
            calls["headers"] = headers
            return handler(url, params, timeout)
        monkeypatch.setattr(adapter.httpx, "get", get)
    return install, calls


def body(*recs, total=None):
    return {"records": list(recs), "total": total if total is not None else len(recs), "count": len(recs)}


# ---- success path & normalisation ----
def test_official_success_normalised_and_labelled_live(live):
    install, _ = live
    seen = {}
    def h(url, params, timeout):
        seen.update(url=url, params=params, timeout=timeout)
        return Resp(200, body(rec("Gudimalkapur"), rec("Vantamamidi APMC", modal="2,400", mn="1,700", mx="3,000")))
    install(h)
    out = adapter.get_prices()
    assert out["mode"] == "official" and out["notice"] is None
    assert {r["market_id"] for r in out["records"]} == {"gudimalkapur", "vantimamidi"}
    for r in out["records"]:
        assert r["is_simulated"] is False and r["source"] == "AGMARKNET via data.gov.in"
        assert r["price_unit"] == "Rs/Quintal"
    assert next(r for r in out["records"] if r["market_id"] == "vantimamidi")["modal_price"] == 2400.0  # "2,400" parsed
    assert seen["params"]["api-key"] == "test-key-not-real" and seen["params"]["filters[commodity]"] == "Tomato"
    assert "api.data.gov.in/resource/" in seen["url"] and seen["timeout"] == config.DATA_API_TIMEOUT_S


def test_report_date_and_retrieval_time_are_separate(live):
    install, _ = live
    two_days_ago = TODAY - timedelta(days=2)
    install(lambda *a: Resp(200, body(rec(date=two_days_ago))))
    r = adapter.get_prices()["records"][0]
    assert r["reported_date"] == two_days_ago.isoformat()
    assert r["retrieved_at"][:10] == datetime.now(IST).date().isoformat() and r["retrieved_at"][:10] != r["reported_date"]
    with db() as c:  # both persisted separately, never conflated
        row = c.execute("SELECT reported_date, retrieved_at, is_simulated, source FROM market_prices WHERE source LIKE 'AGMARKNET%' ORDER BY id DESC").fetchone()
    assert row["reported_date"] == two_days_ago.isoformat() and row["retrieved_at"] != row["reported_date"] and row["is_simulated"] == 0


def test_date_formats_and_newest_duplicate_wins(live):
    install, _ = live
    older = TODAY - timedelta(days=1)
    install(lambda *a: Resp(200, body(rec(modal="1800", date=older), rec(modal="2000", **{"Arrival_Date": TODAY.isoformat()}))))
    recs = adapter.get_prices()["records"]
    assert len(recs) == 1 and recs[0]["modal_price"] == 2000 and recs[0]["reported_date"] == TODAY.isoformat()


def test_storage_is_deduplicated(live):
    install, _ = live
    install(lambda *a: Resp(200, body(rec())))
    adapter.get_prices(); adapter.clear_cache(); adapter.get_prices(); adapter.clear_cache(); adapter.get_prices()
    with db() as c:
        n = c.execute("SELECT COUNT(*) FROM market_prices WHERE source LIKE 'AGMARKNET%' AND reported_date=? AND market_id='gudimalkapur'", (TODAY.isoformat(),)).fetchone()[0]
    assert n == 1


# ---- validation: bad records are rejected, never repaired ----
def test_invalid_records_rejected_with_reasons(live):
    install, _ = live
    bad = [rec(modal="0"), rec(modal="abc"), rec(mn="3000", modal="2000"), rec(mx="1000", modal="2000"),
           rec(**{"Arrival_Date": "not a date"}), rec(Commodity="Onion"), rec(State="Karnataka"), "garbage", {"Market": ""}]
    install(lambda *a: Resp(200, body(rec("Vantamamidi APMC"), *bad)))
    out = adapter.get_prices()
    assert [r["market_id"] for r in out["records"]] == ["vantimamidi"]
    rej = out["diagnostics"]["rejected"]
    for why in ("missing_or_bad_modal_price", "price_range_inconsistent", "missing_or_bad_date", "wrong_commodity",
                "wrong_state", "not_an_object", "missing_market"):
        assert rej.get(why, 0) >= 1, why


def test_untracked_markets_are_reported_not_used(live):
    install, _ = live
    install(lambda *a: Resp(200, body(rec("Gudimalkapur"), rec("Some Other Mandi"))))
    out = adapter.get_prices()
    assert [r["market_id"] for r in out["records"]] == ["gudimalkapur"]
    assert out["diagnostics"]["unmatched_markets"] == ["Some Other Mandi"]


def test_pagination_truncation_is_flagged(live):
    install, _ = live
    install(lambda *a: Resp(200, body(rec(), total=9999)))
    assert adapter.get_prices()["diagnostics"].get("truncated") is True


# ---- errors: classified, retried where sensible, NEVER papered over with fake prices ----
@pytest.mark.parametrize("handler,code", [
    (lambda *a: Resp(401, {}), "official_auth_failed"),
    (lambda *a: Resp(403, {}), "official_auth_failed"),
    (lambda *a: Resp(200, {"error": "Authorization field missing"}), "official_auth_failed"),
    (lambda *a: Resp(429, {}), "official_rate_limited"),
    (lambda *a: Resp(200, None, text_ok=False), "official_bad_schema"),
    (lambda *a: Resp(200, ["x"]), "official_bad_schema"),
    (lambda *a: Resp(200, {"records": "nope"}), "official_bad_schema"),
    (lambda *a: Resp(200, body()), "official_no_matching_records"),
    (lambda *a: Resp(200, body(rec("Unknown Mandi"))), "official_no_matching_records"),
    (lambda *a: Resp(200, body(rec(modal="0"))), "official_all_records_rejected"),
    (lambda *a: Resp(404, {}), "official_http_404"),
])
def test_errors_never_fabricate_prices(live, handler, code):
    install, _ = live
    install(handler)
    out = adapter.get_prices()
    assert out["mode"] == "unavailable" and out["records"] == [] and out["notice"].startswith(code)
    assert out["notice_text"]["en"] and out["notice_text"]["te"]


def test_timeout_and_network_errors_retry_then_report(live, monkeypatch):
    install, calls = live
    def boom(*a): raise httpx.ReadTimeout("slow")
    install(boom)
    out = adapter.get_prices()
    assert out["mode"] == "unavailable" and out["notice"].startswith("official_timeout")
    assert calls["n"] == config.DATA_API_RETRIES
    adapter.clear_cache(); calls["n"] = 0
    def down(*a): raise httpx.ConnectError("no route")
    install(down)
    assert adapter.get_prices()["notice"].startswith("official_network_error")


def test_transient_5xx_then_success(live):
    install, calls = live
    seq = [Resp(503, {}), Resp(200, body(rec()))]
    install(lambda *a: seq.pop(0))
    out = adapter.get_prices()
    assert out["mode"] == "official" and calls["n"] == 2


def test_persistent_5xx_reports_http_code(live):
    install, _ = live
    install(lambda *a: Resp(502, {}))
    assert adapter.get_prices()["notice"].startswith("official_http_502")


def test_adapter_bug_cannot_crash_api(live, monkeypatch):
    install, _ = live
    monkeypatch.setattr(adapter, "fetch_official", lambda *a, **k: (_ for _ in ()).throw(KeyError("x")))
    out = adapter.get_prices()
    assert out["mode"] == "unavailable" and out["records"] == []


# ---- simulated vs live separation ----
def test_no_key_means_labelled_simulated(monkeypatch):
    monkeypatch.setattr(config, "DATA_GOV_IN_API_KEY", "")
    monkeypatch.setattr(config, "ALLOW_SIMULATED_FALLBACK", True)
    out = adapter.get_prices()
    assert out["mode"] == "simulated" and out["notice"] == "no_api_key"
    assert out["records"] and all(r["is_simulated"] and r["source"] == "SIMULATED_DEMO_FIXTURE" for r in out["records"])


def test_fallback_when_explicitly_allowed_is_flagged_not_mixed(live, monkeypatch):
    install, _ = live
    monkeypatch.setattr(config, "ALLOW_SIMULATED_FALLBACK", True)
    install(lambda *a: Resp(500, {}))
    out = adapter.get_prices()
    assert out["mode"] == "simulated" and out["notice"].startswith("official_http_500")
    assert all(r["is_simulated"] for r in out["records"])


def test_key_configured_disables_fallback_by_default(monkeypatch):
    import importlib
    from pathlib import Path
    orig_read = Path.read_text
    monkeypatch.setattr(Path, "read_text", lambda self, *a, **kw: "" if self.name == ".env" else orig_read(self, *a, **kw))
    monkeypatch.setenv("DATA_GOV_IN_API_KEY", "k"); monkeypatch.delenv("ALLOW_SIMULATED_FALLBACK", raising=False)
    assert importlib.reload(config).ALLOW_SIMULATED_FALLBACK is False
    monkeypatch.setenv("DATA_GOV_IN_API_KEY", ""); monkeypatch.delenv("ALLOW_SIMULATED_FALLBACK", raising=False)
    assert importlib.reload(config).ALLOW_SIMULATED_FALLBACK is True
    monkeypatch.setenv("DATA_GOV_IN_API_KEY", "k"); monkeypatch.setenv("ALLOW_SIMULATED_FALLBACK", "true")
    assert importlib.reload(config).ALLOW_SIMULATED_FALLBACK is True
    monkeypatch.undo(); importlib.reload(config)


def test_official_results_cached(live):
    install, calls = live
    install(lambda *a: Resp(200, body(rec())))
    adapter.get_prices(); adapter.get_prices(); adapter.get_prices()
    assert calls["n"] == 1


def test_failures_are_not_cached(live):
    install, calls = live
    install(lambda *a: Resp(500, {}))
    adapter.get_prices(); adapter.get_prices()
    assert calls["n"] == 2 * config.DATA_API_RETRIES


def test_api_prices_endpoint_exposes_mode_and_notice(live):
    install, _ = live
    install(lambda *a: Resp(401, {}))
    j = client.get("/api/prices").json()
    assert j["mode"] == "unavailable" and j["records"] == [] and "official_auth_failed" in j["notice"]
    assert "test-key-not-real" not in json.dumps(j)


def test_descriptive_user_agent_is_sent(live):
    """data.gov.in tarpits the default python-httpx UA; every request must carry our descriptive one."""
    install, calls = live
    install(lambda *a: Resp(200, body(rec())))
    adapter.get_prices()
    ua = calls["headers"]["User-Agent"]
    assert ua == config.DATA_API_USER_AGENT and "httpx" not in ua.lower() and "python" not in ua.lower()
    assert "test-key-not-real" not in ua
