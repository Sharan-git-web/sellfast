"""Comprehensive tests for Sell Smart AI expanded platform features & Ghatkesar 500 kg E2E flow."""
from unittest.mock import patch
from fastapi.testclient import TestClient
from app.main import app
from app.db import init_db, db
from app.tools.import_datasets import import_all
from app.services.profit.engine import VehicleSpec, DetailedCostInput, calculate_detailed, rank_detailed
from app.services.assistant.service import extract_entities

client = TestClient(app)


def _mock_route(o_lat, o_lng, market_id, d_lat, d_lng):
    fake = {
        "vanasthalipuram_rbz": {"status": "ok", "distance_km": 22.0, "duration_minutes": 40, "provider": "mock-osrm", "cached": True},
        "kukatpally_rbz": {"status": "ok", "distance_km": 38.0, "duration_minutes": 65, "provider": "mock-osrm", "cached": True},
        "shankarapally_apmc": {"status": "ok", "distance_km": 74.0, "duration_minutes": 105, "provider": "mock-osrm", "cached": True},
        "khammam_pavilion_rbz": {"status": "ok", "distance_km": 182.0, "duration_minutes": 210, "provider": "mock-osrm", "cached": True},
    }
    return fake.get(market_id, {"status": "unavailable", "distance_km": None, "duration_minutes": None, "provider": None})


def _mock_live_feed(commodity="Tomato", state="Telangana", force=False):
    return {
        "mode": "official",
        "source": "AGMARKNET via data.gov.in",
        "updated_date": "2026-12-19T06:00:42Z",
        "retrieved_at": "2026-12-19T06:10:00+05:30",
        "notice": None,
        "count": 4,
        "records": [
            {"market_id": "vanasthalipuram_rbz", "market_name": "Vanasthalipuram,RBZ", "display_name": "Vanasthalipuram Rythu Bazar", "state": "Telangana", "district": "Ranga Reddy", "commodity": "Tomato", "variety": "Other", "grade": "Grade A", "min_price": 1300.0, "max_price": 1300.0, "modal_price": 1300.0, "price_unit": "Rs/Quintal", "reported_date": "2026-12-19", "retrieved_at": "2026-12-19T06:10:00+05:30", "updated_date": "2026-12-19T06:00:42Z", "source": "AGMARKNET via data.gov.in", "is_simulated": False, "freshness": {"label": "fresh", "age_hours": 1.0}},
            {"market_id": "kukatpally_rbz", "market_name": "Kukatpally,RBZ", "display_name": "Kukatpally Rythu Bazar", "state": "Telangana", "district": "Medchal Malkajgiri", "commodity": "Tomato", "variety": "Deshi", "grade": "Local", "min_price": 1300.0, "max_price": 1300.0, "modal_price": 1300.0, "price_unit": "Rs/Quintal", "reported_date": "2026-12-19", "retrieved_at": "2026-12-19T06:10:00+05:30", "updated_date": "2026-12-19T06:00:42Z", "source": "AGMARKNET via data.gov.in", "is_simulated": False, "freshness": {"label": "fresh", "age_hours": 1.0}},
            {"market_id": "shankarapally_apmc", "market_name": "Shankarapally APMC", "display_name": "Shankarapally APMC", "state": "Telangana", "district": "Ranga Reddy", "commodity": "Tomato", "variety": "Local", "grade": "Local", "min_price": 1100.0, "max_price": 1500.0, "modal_price": 1250.0, "price_unit": "Rs/Quintal", "reported_date": "2026-12-19", "retrieved_at": "2026-12-19T06:10:00+05:30", "updated_date": "2026-12-19T06:00:42Z", "source": "AGMARKNET via data.gov.in", "is_simulated": False, "freshness": {"label": "fresh", "age_hours": 1.0}},
            {"market_id": "khammam_pavilion_rbz", "market_name": "Pavilion Ground,Khammam,RBZ", "display_name": "Pavilion Ground Rythu Bazar, Khammam", "state": "Telangana", "district": "Khammam", "commodity": "Tomato", "variety": "Deshi", "grade": "FAQ", "min_price": 2600.0, "max_price": 2600.0, "modal_price": 2600.0, "price_unit": "Rs/Quintal", "reported_date": "2026-12-19", "retrieved_at": "2026-12-19T06:10:00+05:30", "updated_date": "2026-12-19T06:00:42Z", "source": "AGMARKNET via data.gov.in", "is_simulated": False, "freshness": {"label": "fresh", "age_hours": 1.0}},
        ],
    }


def test_dataset_import_idempotent_and_honest():
    init_db()
    first = import_all(quiet=True)
    second = import_all(quiet=True)
    assert first["errors"] == []
    assert second["errors"] == []
    assert first["counts"]["vehicle_categories"] == 5
    assert first["counts"]["sample_transport_assumptions"] == 18
    assert first["counts"]["recorded_price_snapshots"] == 10
    assert second["counts"]["recorded_price_snapshots"] == 10
    assert second["skipped_duplicates"] == 10

    with db() as c:
        bad_labels = c.execute("SELECT COUNT(*) FROM sample_transport_assumptions WHERE label != 'SAMPLE - NOT REAL DATA'").fetchone()[0]
        assert bad_labels == 0
        # 33 Telangana district references are populated; polygon/official-stats tables stay honestly empty
        assert c.execute("SELECT COUNT(*) FROM districts").fetchone()[0] == 33
        for tbl in ("mandals", "villages", "road_network", "agricultural_statistics", "farm_field_observations"):
            assert c.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0] == 0


def test_profit_engine_detailed_multi_trip_and_spoilage_once():
    # 1200 kg in 500 kg auto => ceil(1200/500) = 3 trips!
    v = VehicleSpec("VC01", "Three-wheeler cargo", capacity_kg=500, rate_per_km=14, fixed_trip_charge=0, min_charge=300, return_trip_charged=True, cost_status="SAMPLE")
    costs = DetailedCostInput(loading_per_quintal=3, unloading_per_quintal=3, market_fee_percent=1, storage_per_quintal_day=0, waiting_days=0, spoilage_rate=0.05, other_cost=0, assumption_label="SAMPLE")
    res = calculate_detailed(1200, "kg", 2000, "Rs/Quintal", 30, v, costs, market_id="m1")
    # saleable = 1200 * 0.95 = 1140 kg; gross = 1140 * 20 = 22800
    assert res["status"] == "COMPLETE"
    assert res["saleable_quantity_kg"] == 1140.0
    assert res["gross_revenue"] == 22800.0
    assert res["vehicle"]["trips"] == 3
    # per trip = max(300, 14 * 30 * 2) = 840; transport = 840 * 3 = 2520
    assert res["transport_cost"] == 2520.0
    # loading = 12 * 3 = 36, unloading = 36, market fee = 22800 * 1% = 228
    assert res["loading_cost"] == 36.0
    assert res["unloading_cost"] == 36.0
    assert res["market_fee_cost"] == 228.0
    assert res["net_return"] == 22800.0 - 2520.0 - 36.0 - 36.0 - 228.0


def test_profit_engine_incomplete_never_treats_none_as_zero():
    v = VehicleSpec("VC01", "Auto", capacity_kg=500, rate_per_km=None, cost_status="UNAVAILABLE")
    costs = DetailedCostInput()  # all None
    res = calculate_detailed(500, "kg", 2000, "Rs/Quintal", 25, v, costs)
    assert res["status"] == "INCOMPLETE"
    assert res["net_return"] is None
    assert "transport_rate" in res["missing"]
    assert "loading_cost" in res["missing"]
    assert "spoilage_rate" in res["missing"]
    assert res["net_return_upper_bound"] == 10000.0


def test_profit_engine_min_charge_and_near_tie():
    v = VehicleSpec("VC01", "Auto", capacity_kg=500, rate_per_km=10, min_charge=500, return_trip_charged=True, cost_status="MANUAL")
    c = DetailedCostInput(loading_per_quintal=0, unloading_per_quintal=0, market_fee_percent=0, storage_per_quintal_day=0, spoilage_rate=0, other_cost=0)
    r1 = calculate_detailed(500, "kg", 2000, "Rs/Quintal", 5, v, c, market_id="a")  # 10*5*2=100 < 500 => min 500
    r2 = calculate_detailed(500, "kg", 2010, "Rs/Quintal", 5, v, c, market_id="b")  # gross 10050 - 500 = 9550 (diff 50 = 0.52% <= 1%)
    assert r1["transport_cost"] == 500.0
    ranked, unranked = rank_detailed([r1, r2], near_tie_pct=1.0)
    assert unranked == []
    assert ranked[0]["market_id"] == "b"
    assert ranked[1]["near_tie_with_best"] is True


def test_api_datasets_vehicles_geography_agriculture_trends():
    r = client.get("/api/datasets/status")
    assert r.status_code == 200
    body = r.json()
    assert body["summary"]["populated"] >= 3
    assert body["summary"]["empty_or_unavailable"] >= 5

    rv = client.get("/api/vehicles")
    assert rv.status_code == 200
    assert len(rv.json()["vehicles"]) == 5

    with patch("app.api.platform_routes.fetch_live_prices", side_effect=_mock_live_feed):
        ra = client.get("/api/agriculture/statistics")
        assert ra.status_code == 200
        assert ra.json()["agricultural_statistics"]["status"] == "UNAVAILABLE"
        assert ra.json()["live_market_summary"]["total_records"] == 4

        r_live = client.get("/api/markets/prices?commodity=Tomato&state=Telangana")
        assert r_live.status_code == 200
        assert r_live.json()["count"] == 4
        assert r_live.json()["mode"] == "official"

    rg = client.get("/api/geography/overview")
    assert rg.status_code == 200
    assert rg.json()["crs"] == "EPSG:4326"
    assert rg.json()["pilot_origin"]["name"] == "Ghatkesar"
    assert len(rg.json()["markets"]) == 9

    assert client.get("/api/geography/districts").json()["count"] == 33
    for layer in ("mandals", "villages"):
        rl = client.get(f"/api/geography/{layer}")
        assert rl.status_code == 200
        assert rl.json()["count"] == 0
        assert rl.json()["status"] == "UNAVAILABLE"

    rs = client.get("/api/geography/settlements")
    assert rs.status_code == 200
    assert rs.json()["count"] == 1

    rt = client.get("/api/prices/trends")
    assert rt.status_code == 200
    assert "stored_records" in rt.json()


def test_assistant_entity_extraction_english_and_telugu():
    e1 = extract_entities("I have 500 kg of tomatoes. I am from Ghatkesar. Which market should I sell them in?")
    assert e1["crop"] == "tomato"
    assert e1["quantity"] == 500.0
    assert e1["unit"] == "kg"
    assert e1["village"] == "Ghatkesar"
    assert e1["lat"] is not None

    e2 = extract_entities("నా దగ్గర 500 కిలోల టమాటాలు ఉన్నాయి. ఘట్కేసర్ నుండి ఏ మార్కెట్‌లో అమ్మాలి?")
    assert e2["language"] == "te"
    assert e2["crop"] == "tomato"
    assert e2["quantity"] == 500.0
    assert e2["unit"] == "kg"
    assert e2["village"] == "Ghatkesar"


def test_e2e_ghatkesar_500kg_tomato_flow():
    with (
        patch("app.services.platform_data.get_route", side_effect=_mock_route),
        patch("app.services.platform_data.fetch_live_prices", side_effect=_mock_live_feed),
    ):
        # 1. Farmer asks naturally via AI chat
        chat = client.post(
            "/api/assistant/chat",
            json={
                "message": "I have 500 kg of tomatoes. I am from Ghatkesar. Which market should I sell them in?",
                "session_id": "e2e-session-0001",
                "use_sample_assumptions": True,
            },
        )
        assert chat.status_code == 200
        cb = chat.json()
        # SAFETY GATE (merge of feat/backend-integration): these markets use OSM locality-centre coordinates and are
        # UNVERIFIED, and the four records are four different variety/grade groups -> no live recommendation is allowed.
        assert cb["status"] == "no_recommendation"
        assert cb["extracted"]["crop"] == "tomato"
        assert cb["extracted"]["quantity"] == 500.0
        assert cb["extracted"]["village"] == "Ghatkesar"
        rec = cb["recommendation"]
        assert rec["best_market_id"] is None and rec["markets"] == []
        assert rec["data_mode"] == "official"
        assert "demo" not in cb["reply_en"].lower()
        priced = {"vanasthalipuram_rbz", "kukatpally_rbz", "shankarapally_apmc", "khammam_pavilion_rbz"}
        by_id = {e["market_id"]: e["reason_code"] for e in rec["excluded"]}
        assert priced <= set(by_id)                      # every priced market is explicitly excluded, with a reason
        assert {by_id[m] for m in priced} <= {"unverified_market", "not_equivalent", "stale_price"}

        # 2. Verify saved in recommendation history
        hist = client.get("/api/recommendations/history?limit=5&session_id=e2e-session-0001")
        assert hist.status_code == 200
        assert hist.json()["count"] >= 1
        latest = hist.json()["items"][0]
        assert latest["id"] == rec["history_id"]
        assert latest["village"] == "Ghatkesar"

        detail = client.get(f"/api/recommendations/history/{latest['id']}?session_id=e2e-session-0001")
        assert detail.status_code == 200
        assert detail.json()["payload"]["best_market_id"] == rec["best_market_id"]

        # 3. Direct calculator endpoint check
        calc = client.post(
            "/api/profit/calculate",
            json={"quantity": 500, "unit": "kg", "price_value": 2000, "road_distance_km": 32, "vehicle_id": "VC01", "use_sample_assumptions": True},
        )
        assert calc.status_code == 200
        assert calc.json()["status"] == "COMPLETE"
        assert calc.json()["net_return"] is not None

        # 4. Telugu voice endpoint metadata
        v = client.post("/api/assistant/voice")
        assert v.status_code == 200
        assert "speech_recognition" in v.json()
