"""Tests for persistent conversations, structured recommendation cards, and dashboard context sync."""
from unittest.mock import patch
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def _mock_route(o_lat, o_lng, market_id, d_lat, d_lng):
    fake = {
        "vanasthalipuram_rbz": {"status": "ok", "distance_km": 30.5, "duration_minutes": 31, "provider": "mock-osrm", "cached": True},
        "kukatpally_rbz": {"status": "ok", "distance_km": 58.8, "duration_minutes": 65, "provider": "mock-osrm", "cached": True},
    }
    return fake.get(market_id, {"status": "unavailable", "distance_km": None, "duration_minutes": None, "provider": None})


def _mock_feed(commodity="Tomato", state="Telangana", force=False):
    return {
        "mode": "official",
        "source": "AGMARKNET via data.gov.in",
        "updated_date": "2026-12-19T06:00:42Z",
        "retrieved_at": "2026-12-19T06:10:00+05:30",
        "notice": None,
        "count": 2,
        "records": [
            {"market_id": "vanasthalipuram_rbz", "market_name": "Vanasthalipuram,RBZ", "display_name": "Vanasthalipuram Rythu Bazar", "state": "Telangana", "district": "Ranga Reddy", "commodity": "Tomato", "variety": "Other", "grade": "Grade A", "min_price": 1300.0, "max_price": 1300.0, "modal_price": 1300.0, "price_unit": "Rs/Quintal", "reported_date": "2026-12-19", "retrieved_at": "2026-12-19T06:10:00+05:30", "updated_date": "2026-12-19T06:00:42Z", "source": "AGMARKNET via data.gov.in", "is_simulated": False, "freshness": {"label": "fresh", "age_hours": 1.0}},
            {"market_id": "kukatpally_rbz", "market_name": "Kukatpally,RBZ", "display_name": "Kukatpally Rythu Bazar", "state": "Telangana", "district": "Medchal Malkajgiri", "commodity": "Tomato", "variety": "Deshi", "grade": "Local", "min_price": 1300.0, "max_price": 1300.0, "modal_price": 1300.0, "price_unit": "Rs/Quintal", "reported_date": "2026-12-19", "retrieved_at": "2026-12-19T06:10:00+05:30", "updated_date": "2026-12-19T06:00:42Z", "source": "AGMARKNET via data.gov.in", "is_simulated": False, "freshness": {"label": "fresh", "age_hours": 1.0}},
        ],
    }


def test_conversation_persistence_and_idempotency():
    with (
        patch("app.services.platform_data.get_route", side_effect=_mock_route),
        patch("app.services.platform_data.fetch_live_prices", side_effect=_mock_feed),
    ):
        cid = "conv-test-001"
        r1 = client.post(
            "/api/assistant/chat",
            json={
                "conversation_id": cid,
                "user_message_id": "umsg-1",
                "message": "I have 500 kg of tomatoes. I am from Ghatkesar. Which market should I sell them in?",
            },
        )
        assert r1.status_code == 200
        assert r1.json()["conversation_id"] == cid

        # Duplicate user_message_id must not duplicate the stored row
        dup = client.post(
            f"/api/conversations/{cid}/messages",
            json={"id": "umsg-1", "role": "user", "content_en": "duplicate attempt"},
        )
        assert dup.status_code == 200

        # Retrieve conversation and verify structured recommendation card metadata persisted
        got = client.get(f"/api/conversations/{cid}")
        assert got.status_code == 200
        body = got.json()
        assert body["id"] == cid
        assert len(body["messages"]) == 2  # 1 user + 1 ai
        assert body["messages"][0]["role"] == "user"
        assert body["messages"][1]["message_type"] == "recommendation"
        # SAFETY GATE: unverified locality-centre markets are never recommended from live data
        assert body["messages"][1]["metadata"]["recommendation"]["best_market_id"] is None
        assert body["original_context"]["quantity"] == 500.0

        # Dashboard updates quantity to 600 kg WITHOUT overwriting original_context!
        patched = client.patch(
            f"/api/conversations/{cid}/context",
            json={"active_context": {**body["active_context"], "quantity": 600.0}},
        )
        assert patched.status_code == 200
        pb = patched.json()
        assert pb["original_context"]["quantity"] == 500.0
        assert pb["active_context"]["quantity"] == 600.0

        # Follow-up question uses updated context cleanly
        r2 = client.post(
            "/api/assistant/chat",
            json={
                "conversation_id": cid,
                "message": "What about 600 kg instead?",
                "context": pb["active_context"],
            },
        )
        assert r2.status_code == 200
        after = client.get(f"/api/conversations/{cid}").json()
        assert len(after["messages"]) == 4
        assert after["original_context"]["quantity"] == 500.0
