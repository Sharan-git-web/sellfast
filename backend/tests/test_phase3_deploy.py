import pytest
from fastapi.testclient import TestClient
from app import config
from app.config import parse_cors, parse_cors_regex
from app.main import app
from app.ratelimit import limiter

client = TestClient(app)


# ---------- CORS ----------
def test_cors_dev_defaults_and_normalisation():
    assert parse_cors("http://localhost:5173/, https://app.example.com", "development") == ["http://localhost:5173", "https://app.example.com"]
    assert parse_cors("", "development") == []


@pytest.mark.parametrize("bad", ["*", "https://a.com/path", "ftp://a.com", "a.com", "http://evil.com", "https://a.com,*"])
def test_cors_production_rejects_unsafe(bad):
    with pytest.raises(RuntimeError):
        parse_cors(bad, "production")


def test_cors_production_requires_explicit_list():
    with pytest.raises(RuntimeError):
        parse_cors("", "production")
    assert parse_cors("https://sell-smart.example.com", "production") == ["https://sell-smart.example.com"]
    assert parse_cors("http://localhost:5173", "production") == ["http://localhost:5173"]


def test_cors_regex_rules():
    assert parse_cors_regex("", "production") is None
    assert parse_cors_regex(r"^https://sell-smart-[a-z0-9-]+\.vercel\.app$", "production")
    for bad in (r".*", r"https://x\.vercel\.app", r"^http://x\.com$", "(unclosed"):
        with pytest.raises(RuntimeError):
            parse_cors_regex(bad, "production")


def test_cors_enforced_by_server():
    ok = client.options("/api/recommendations", headers={"Origin": "http://localhost:5174", "Access-Control-Request-Method": "POST"})
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:5174"
    assert "access-control-allow-credentials" not in ok.headers
    bad = client.options("/api/recommendations", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in bad.headers
    assert "DELETE" not in ok.headers.get("access-control-allow-methods", "")


# ---------- rate limit ----------
def test_rate_limit_returns_429(monkeypatch):
    monkeypatch.setattr(config, "RATE_LIMIT_PER_MIN", 3)
    codes = [client.post("/api/location/resolve", json={"query": ""}).status_code for _ in range(5)]  # 422 counts as a hit
    assert codes[:3] == [422, 422, 422] and codes[3:] == [429, 429]
    limiter.reset()


def test_tts_has_its_own_stricter_limit(monkeypatch):
    monkeypatch.setattr(config, "SARVAM_API_KEY", "")
    monkeypatch.setattr(config, "RATE_LIMIT_TTS_PER_MIN", 2)
    codes = [client.post("/api/tts", json={"text": "a"}).status_code for _ in range(4)]
    assert codes == [501, 501, 429, 429]


# ---------- health ----------
def test_liveness_and_readiness_no_secrets(monkeypatch):
    monkeypatch.setattr(config, "DATA_GOV_IN_API_KEY", "super-secret-value")
    monkeypatch.setattr(config, "SARVAM_API_KEY", "another-secret")
    assert client.get("/health").json() == {"ok": True}
    r = client.get("/health/ready")
    assert r.status_code == 200 and r.json()["db"] is True and r.json()["official_prices_configured"] is True
    assert "super-secret-value" not in r.text and "another-secret" not in r.text


def test_readiness_fails_when_db_unavailable(monkeypatch):
    import app.api.routes as routes
    def broken():
        raise RuntimeError("db down")
    monkeypatch.setattr(routes, "db", broken)
    assert client.get("/health/ready").status_code == 503


def test_health_endpoints_accept_head_for_uptime_monitors():
    assert client.head("/health").status_code == 200 and client.head("/health/ready").status_code == 200
