"""Comprehensive tests for Sell Smart AI Autonomous Agricultural Market Intelligence Engine."""
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_autonomous_analyze_five_objectives_and_trace():
    r = client.post(
        "/api/intelligence/analyze",
        json={"crop_id": "tomato", "quantity": 500, "unit": "kg", "location_query": "Ghatkesar"},
    )
    assert r.status_code == 200, r.text
    b = r.json()
    assert b["status"] == "recommended"
    for key in (
        "crop", "farmer_location", "quantity", "recommendations",
        "nearest_market", "nearest_rythu_bazar", "highest_price_market",
        "lowest_transport_market", "most_profitable_market", "best_risk_adjusted_market",
        "profit_breakdown", "vehicle_comparison", "price_intelligence",
        "demand_intelligence", "risk_assessment", "data_sources",
        "data_freshness", "assumptions", "warnings", "explanation_en", "explanation_te", "trace_id",
    ):
        assert key in b, f"Missing key: {key}"

    assert b["farmer_location"]["name"] == "Ghatkesar"
    assert b["demand_intelligence"]["buyer_availability"] == "unknown"
    assert b["risk_assessment"]["level"] in ("Low", "Moderate", "High", "Insufficient Information")

    # Execution trace persisted with all modular steps
    tr = client.get(f"/api/intelligence/traces/{b['trace_id']}")
    assert tr.status_code == 200
    tb = tr.json()
    step_names = [s["step"] for s in tb["steps"]]
    assert "crop_intelligence" in step_names
    assert "location_intelligence" in step_names
    assert "market_discovery_and_profit" in step_names
    assert "risk_and_objectives" in step_names
    assert "transport_optimization" in step_names
    assert "explanation" in step_names


def test_autonomous_query_english_telugu_and_followups():
    # Telugu request with ZWJ Ghatkesar spelling
    te = client.post(
        "/api/intelligence/query",
        json={"message": "నా దగ్గర 500 కిలోల టమాటాలు ఉన్నాయి. నేను ఘట్‌కేసర్‌లో ఉన్నాను. ఎక్కడ అమ్మితే ఎక్కువ లాభం వస్తుంది?"},
    )
    assert te.status_code == 200
    tb = te.json()
    assert tb["status"] == "recommended"
    assert tb["crop"]["crop_id"] == "tomato"
    assert tb["farmer_location"]["name"] == "Ghatkesar"
    assert tb["quantity"]["quantity_kg"] == 500.0

    # Follow-up 1: What if I wait two days?
    ctx = {"crop": "tomato", "quantity": 500, "unit": "kg", "village": "Ghatkesar", "lat": 17.4494, "lng": 78.6853}
    w2 = client.post("/api/intelligence/query", json={"message": "What if I wait two days?", "context": ctx})
    assert w2.status_code == 200
    assert w2.json()["intent"] == "what_if"
    assert w2.json()["what_if"]["inputs"]["effective_waiting_days"] == 2
    assert w2.json()["what_if"]["scenario_label"] == "SCENARIO_ASSUMPTION"

    # Follow-up 2: What if I use a mini truck?
    mt = client.post("/api/intelligence/query", json={"message": "What if I use a mini truck?", "context": ctx})
    assert mt.status_code == 200
    assert mt.json()["what_if"]["inputs"]["vehicle_id"] == "VC02"

    # Follow-up 3: Explain why Kukatpally is less profitable (or mention it clearly)
    why = client.post("/api/intelligence/query", json={"message": "Why is Kukatpally less profitable?", "context": ctx})
    assert why.status_code == 200
    assert why.json()["intent"] == "explain_market"

    # Follow-up 4: Change location to Uppal -> must recalculate origin & results
    up = client.post("/api/intelligence/query", json={"message": "Compare all markets again if I change my location to Uppal.", "context": ctx})
    assert up.status_code == 200
    assert up.json()["farmer_location"]["name"] == "Uppal"


def test_price_and_demand_intelligence_strictly_segregated():
    pi_sim = client.get("/api/intelligence/price-trends/onion?mode=simulation")
    assert pi_sim.status_code == 200
    pb = pi_sim.json()
    assert pb["mode"] == "simulation"
    assert pb["is_simulated"] is True
    assert pb["observation_count"] > 0
    assert pb["avg_7d"] is not None

    # Official mode must NEVER pull rows from sim_crop_prices
    pi_off = client.get("/api/intelligence/price-trends/cardamom_nonexistent?mode=official")
    assert pi_off.status_code == 200
    assert pi_off.json()["mode"] == "official"
    assert pi_off.json()["status"] == "insufficient_data"

    dem = client.get("/api/intelligence/demand/onion")
    assert dem.status_code == 200
    assert dem.json()["buyer_availability"] == "unknown"
    assert dem.json()["guaranteed_purchase_qty"] == "unknown"


def test_what_if_and_vehicle_optimization_endpoints():
    wi = client.post(
        "/api/intelligence/what-if",
        json={
            "crop_id": "onion", "quantity": 500, "unit": "kg",
            "location_query": "Ghatkesar", "waiting_days_delta": 2,
            "price_change_pct": -5.0, "transport_change_pct": 10.0,
        },
    )
    assert wi.status_code == 200
    wb = wi.json()
    assert wb["scenario_label"] == "SCENARIO_ASSUMPTION"
    assert wb["scenario"]["net_return"] < wb["baseline"]["net_return"]

    vo = client.post(
        "/api/intelligence/vehicles/optimize",
        json={"crop_id": "paddy", "quantity": 20, "unit": "quintal", "modal_price": 2400, "distance_km": 35},
    )
    assert vo.status_code == 200
    vb = vo.json()
    assert len(vb["options"]) == 5
    assert vb["optimal_vehicle_id"] is not None
    assert vb["options"][0]["net_return"] >= vb["options"][-1]["net_return"]


def test_risk_analysis_and_insufficient_info():
    low = client.post("/api/intelligence/risk", json={"crop_id": "paddy", "distance_km": 12, "price_volatility_pct": 3, "trips": 1}).json()
    assert low["level"] == "Low"

    high = client.post("/api/intelligence/risk", json={"crop_id": "spinach", "distance_km": 95, "price_volatility_pct": 22, "trips": 3, "data_age_hours": 100}).json()
    assert high["level"] == "High"

    ins = client.post("/api/intelligence/risk", json={"crop_id": "tomato", "distance_km": None, "missing_fields": ["route", "price"]}).json()
    assert ins["level"] == "Insufficient Information"


def test_source_registry_data_quality_and_background_jobs():
    src = client.get("/api/intelligence/sources")
    assert src.status_code == 200
    ids = {s["source_id"] for s in src.json()["sources"]}
    assert "agmarknet_datagovin" in ids
    assert "tgrac_official" in ids
    assert "sellsmart_simulation_v1" in ids

    dq = client.post("/api/intelligence/data-quality/run?scope=all")
    assert dq.status_code == 200
    db_rep = dq.json()
    assert db_rep["total_checked"] > 1000
    assert db_rep["rejected_count"] == 0
    assert db_rep["mutated_source_records"] is False

    latest = client.get("/api/intelligence/data-quality")
    assert latest.status_code == 200
    assert latest.json()["report_id"] == db_rep["report_id"]

    for job_name in ("check_source_availability", "refresh_intelligence_summaries", "validate_market_data", "detect_unusual_price_movements"):
        jr = client.post(f"/api/intelligence/jobs/{job_name}/run")
        assert jr.status_code == 200
        assert jr.json()["status"] == "success"

    jlist = client.get("/api/intelligence/jobs")
    assert jlist.status_code == 200
    assert jlist.json()["count"] >= 4

    assert client.post("/api/intelligence/jobs/does_not_exist/run").status_code == 404


def test_farmer_preferences_memory_and_explicit_override():
    oid = "farmer-test-pref-001"
    # Save Ghatkesar as frequent location
    put = client.put(
        f"/api/intelligence/preferences/{oid}",
        json={"preferred_language": "te", "frequent_location": "Ghatkesar", "frequent_lat": 17.4494, "frequent_lng": 78.6853, "frequent_crops": ["tomato"]},
    )
    assert put.status_code == 200
    assert put.json()["frequent_location"] == "Ghatkesar"

    # Explicit new location (Uppal) MUST override stored preference (Ghatkesar)
    res = client.post(
        "/api/intelligence/query",
        json={"message": "I have 500 kg of onions from Uppal", "owner_id": oid},
    )
    assert res.status_code == 200
    assert res.json()["farmer_location"]["name"] == "Uppal"

    # Clear preferences
    dele = client.delete(f"/api/intelligence/preferences/{oid}")
    assert dele.status_code == 200
    assert dele.json()["deleted"] is True
    assert client.get(f"/api/intelligence/preferences/{oid}").status_code == 404
