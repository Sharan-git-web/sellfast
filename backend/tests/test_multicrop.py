"""Comprehensive tests for 60-crop catalogue, dynamic location switching,
Nearest Rythu Bazar discovery, unit conversions, multi-trip math, spoilage,
missing prices, invalid locations, idempotent seeding, and multi-crop assistant chat.
"""
from unittest.mock import patch
from fastapi.testclient import TestClient

from app.main import app
from app.db import db
from app.tools.seed_multicrop import seed_multicrop
from app.services.multicrop_engine import match_crop_in_text, resolve_location_dynamic
from app.services.profit.engine import VehicleSpec, DetailedCostInput, calculate_detailed
from app.services.assistant.service import extract_entities

client = TestClient(app)


def test_all_60_crops_retrievable_and_valid_categories():
    r = client.get("/api/crops")
    assert r.status_code == 200
    body = r.json()
    assert body["count"] == 60
    cats = {}
    for c in body["records"]:
        assert c["crop_id"]
        assert c["english_name"]
        assert c["telugu_name"]
        assert c["category"]
        assert c["kg_per_unit"] > 0
        assert 0 <= c["default_spoilage_rate"] < 1
        assert len(c["varieties"]) >= 1
        assert c["is_active"] is True
        cats[c["category"]] = cats.get(c["category"], 0) + 1
    assert cats == {
        "Vegetables": 30,
        "Fruits": 15,
        "Grains and Cereals": 7,
        "Pulses and Oilseeds": 8,
    }


def test_crop_search_telugu_english_category_and_varieties():
    en = client.get("/api/crops?q=onion").json()
    assert en["count"] >= 1
    assert any(r["crop_id"] == "onion" for r in en["records"])

    te = client.get("/api/crops?q=ఉల్లి").json()
    assert te["count"] >= 1
    assert any(r["crop_id"] == "onion" for r in te["records"])

    veg = client.get("/api/crops?category=Vegetables").json()
    assert veg["count"] == 30

    var = client.get("/api/crops/onion/varieties")
    assert var.status_code == 200
    assert var.json()["count"] >= 2

    missing = client.get("/api/crops/nonexistent_crop_xyz/varieties")
    assert missing.status_code == 404


def test_crop_text_matching_word_boundaries_and_telugu():
    # Must NOT falsely match "rice" inside "price", "til" inside "until", or "vari" inside "variety"
    assert match_crop_in_text("What is the best price today?") is None
    assert match_crop_in_text("Wait until tomorrow for various markets") is None
    # Longest alias wins: "green chilli" over "chilli"
    assert match_crop_in_text("I have 300 kg of green chilli")["crop_id"] == "green_chilli"
    # Telugu matching works with inflected suffixes
    assert match_crop_in_text("నా దగ్గర 500 కిలోల ఉల్లిపాయలు ఉన్నాయి")["crop_id"] == "onion"
    assert match_crop_in_text("20 క్వింటాళ్ల ధాన్యం")["crop_id"] == "paddy"
    assert match_crop_in_text("500 kg mangoes from Warangal")["crop_id"] == "mango"


def test_multiple_crops_return_simulation_recommendations():
    samples = [
        ("onion", 500, "kg", "Ghatkesar"),
        ("potato", 200, "kg", "Uppal"),
        ("paddy", 20, "quintal", "Bibinagar"),
        ("mango", 300, "kg", "Ghatkesar"),
        ("spinach", 150, "kg", "Uppal"),
        ("red_gram", 10, "quintal", "Bibinagar"),
        ("tomato", 500, "kg", "Ghatkesar"),
    ]
    for crop_id, qty, unit, loc in samples:
        r = client.post(
            "/api/multicrop/recommendations",
            json={"crop_id": crop_id, "quantity": qty, "unit": unit, "location_query": loc},
        )
        assert r.status_code == 200, f"Failed for {crop_id}@{loc}: {r.text}"
        body = r.json()
        assert body["status"] == "ok"
        assert body["is_simulated"] is True
        assert body["source"] == "SELLSMART_SIMULATION_V1"
        assert body["crop"]["crop_id"] == crop_id
        assert body["best_market_id"] is not None
        assert len(body["markets"]) >= 1
        assert body["markets"][0]["rank"] == 1


def test_all_60_crops_have_simulation_price_coverage():
    summary = client.get("/api/multicrop/summary").json()
    assert summary["crops_master"] == 60
    assert summary["sim_markets"] >= 30
    assert summary["sim_transport_vehicles"] == 5
    assert summary["sim_storage_spoilage"] == 60
    with db() as c:
        priced_crops = c.execute("SELECT COUNT(DISTINCT crop_id) FROM sim_crop_prices").fetchone()[0]
    assert priced_crops == 60


def test_dynamic_location_switching_ghatkesar_uppal_bibinagar():
    origins = {}
    distances = {}
    for place in ("Ghatkesar", "Uppal", "Bibinagar"):
        r = client.post(
            "/api/multicrop/recommendations",
            json={"crop_id": "onion", "quantity": 500, "unit": "kg", "location_query": place},
        )
        assert r.status_code == 200
        body = r.json()
        assert body["origin"]["name"] == place
        origins[place] = (round(body["origin"]["latitude"], 4), round(body["origin"]["longitude"], 4))
        # Map distance to each market id for direct comparison
        distances[place] = {m["market_id"]: m["route"]["distance_km"] for m in body["markets"]}

    assert origins["Ghatkesar"] != origins["Uppal"]
    assert origins["Uppal"] != origins["Bibinagar"]
    assert origins["Ghatkesar"] != origins["Bibinagar"]

    # Common markets must have DIFFERENT calculated road distances from each origin
    common = set(distances["Ghatkesar"]) & set(distances["Uppal"]) & set(distances["Bibinagar"])
    assert len(common) >= 2
    diffs = sum(
        1 for mid in common
        if len({distances["Ghatkesar"][mid], distances["Uppal"][mid], distances["Bibinagar"][mid]}) >= 2
    )
    assert diffs >= 2


def test_nearest_rythu_bazar_is_distinct_from_most_profitable_logic():
    r = client.post(
        "/api/markets/nearest-rythu-bazar",
        json={"location_query": "Uppal", "crop_id": "onion", "quantity": 500, "unit": "kg"},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["origin"]["name"] == "Uppal"
    assert body["market_id"]
    assert body["route"]["distance_km"] is not None

    rec = client.post(
        "/api/multicrop/recommendations",
        json={"crop_id": "onion", "quantity": 500, "unit": "kg", "location_query": "Uppal"},
    ).json()
    assert "nearest_rythu_bazar" in rec
    assert "nearest_is_most_profitable" in rec
    assert rec["nearest_rythu_bazar"]["market_id"] == body["market_id"]
    # Verify boolean reflects exact equality (never assumed true)
    assert rec["nearest_is_most_profitable"] == (rec["best_market_id"] == body["market_id"])


def test_transport_cost_distance_capacity_and_multi_trip():
    v_small = VehicleSpec("VC01", "Three-wheeler cargo", 500, 14, 0, 300, True, "SIMULATED_ESTIMATE")
    costs = DetailedCostInput(loading_per_quintal=5, unloading_per_quintal=5, market_fee_percent=1, storage_per_quintal_day=0, waiting_days=0, spoilage_rate=0.05, other_cost=0)

    near = calculate_detailed(500, "kg", 2000, "Rs/Quintal", 15, v_small, costs, "near")
    far = calculate_detailed(500, "kg", 2000, "Rs/Quintal", 60, v_small, costs, "far")
    assert near["vehicle"]["trips"] == 1
    assert far["vehicle"]["trips"] == 1
    assert far["transport_cost"] > near["transport_cost"]

    # 1200 kg in 500 kg vehicle => 3 trips
    multi = calculate_detailed(1200, "kg", 2000, "Rs/Quintal", 25, v_small, costs, "multi")
    assert multi["vehicle"]["trips"] == 3
    assert multi["transport_cost"] == 3 * max(300.0, 14.0 * 25.0 * 2.0)


def test_unit_conversion_and_no_double_spoilage():
    v = VehicleSpec("VC02", "Mini truck", 1000, 16, 0, 400, True, "SIMULATED_ESTIMATE")
    costs = DetailedCostInput(loading_per_quintal=0, unloading_per_quintal=0, market_fee_percent=0, storage_per_quintal_day=0, waiting_days=0, spoilage_rate=0.10, other_cost=0)

    by_kg = calculate_detailed(1000, "kg", 2000, "Rs/Quintal", 20, v, costs, "k")
    by_qtl = calculate_detailed(10, "quintal", 2000, "Rs/Quintal", 20, v, costs, "q")
    assert by_kg["quantity_kg"] == 1000.0
    assert by_qtl["quantity_kg"] == 1000.0
    assert by_kg["gross_revenue"] == by_qtl["gross_revenue"] == 18000.0  # 900 kg * Rs 20/kg (spoilage applied once)
    assert by_kg["net_return"] == by_qtl["net_return"] == 18000.0 - 640.0  # 16*20*2 = 640


def test_missing_price_handled_honestly_no_fabrication():
    # Insert a temporary Rythu Bazar with NO price rows, verify honest note, then delete it
    with db() as c:
        c.execute(
            "INSERT OR REPLACE INTO sim_markets VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            ("temp_noprice_rbz", "Temp NoPrice Rythu Bazar", "Rythu Bazar", "Telangana", "Adilabad", "Adilabad", 19.6641, 78.5320, 1, 0, "SELLSMART_SIMULATION_V1", "SYNTHETIC_SIMULATION"),
        )
    try:
        r = client.post(
            "/api/markets/nearest-rythu-bazar",
            json={"origin_lat": 19.6641, "origin_lng": 78.5320, "crop_id": "jackfruit", "quantity": 200, "unit": "kg"},
        )
        assert r.status_code == 200
        body = r.json()
        assert body["market_id"] == "temp_noprice_rbz"
        assert body["price_available"] is False
        assert body["price"] is None
        assert body["calculation"] is None
        assert "No price record available" in (body["note"] or "")
    finally:
        with db() as c:
            c.execute("DELETE FROM sim_markets WHERE market_id='temp_noprice_rbz'")


def test_invalid_or_missing_location_never_defaults_to_ghatkesar():
    with patch("app.services.multicrop_engine._nominatim_resolve_india", return_value={"status": "not_found", "candidates": []}):
        r_bad = client.post("/api/locations/resolve", json={"query": "AtlantisNonexistentVillage999"})
        assert r_bad.status_code == 404
        assert "ghatkesar" not in r_bad.text.lower()

        r_empty = client.post("/api/multicrop/recommendations", json={"crop_id": "onion", "quantity": 500, "unit": "kg"})
        assert r_empty.status_code == 400

        res = resolve_location_dynamic(query="AtlantisNonexistentVillage999", use_nominatim=False)
        assert res["status"] == "not_found"


def test_assistant_dynamic_origin_override_and_multicrop_chat():
    # Start with Ghatkesar in context, then ask from Uppal -> must override Ghatkesar!
    stale_ctx = {"crop": "tomato", "village": "Ghatkesar", "lat": 17.4494, "lng": 78.6853, "quantity": 500, "unit": "kg"}
    ext = extract_entities("I have 200 kg of potatoes. I am from Uppal. Which nearby market gives me the best estimated return?", stale_ctx)
    assert ext["crop"] == "potato"
    assert ext["quantity"] == 200.0
    assert ext["village"] == "Uppal"
    assert round(ext["lat"], 4) == 17.4058

    # End-to-end chat calls for the 3 prompt scenarios
    prompts = [
        ("I have 500 kg of onions. I am from Ghatkesar. Where should I sell them?", "onion", "Ghatkesar"),
        ("I have 200 kg of potatoes. I am from Uppal. Which nearby market gives me the best estimated return?", "potato", "Uppal"),
        ("I have 20 quintals of paddy. I am from Bibinagar. Find the nearest market and compare my options.", "paddy", "Bibinagar"),
    ]
    for msg, exp_crop, exp_loc in prompts:
        resp = client.post("/api/assistant/chat", json={"message": msg})
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "recommended", f"Failed for {msg}: {body}"
        assert body["extracted"]["crop"] == exp_crop
        assert body["extracted"]["village"] == exp_loc
        assert body["recommendation"]["nearest_rythu_bazar"]["status"] == "ok"
        assert "Nearest Rythu Bazar" in body["reply_en"]
        assert "demo" not in body["reply_en"].lower()


def test_seed_multicrop_idempotent():
    first = seed_multicrop(quiet=True)
    second = seed_multicrop(quiet=True)
    assert first == second
    assert first["crops_master"] == 60
    assert first["sim_transport_vehicles"] == 5
    assert first["sim_storage_spoilage"] == 60


def test_arrivals_demand_and_location_search_apis():
    arr = client.get("/api/markets/arrivals?crop_id=onion&limit=10")
    assert arr.status_code == 200
    assert arr.json()["count"] >= 1
    assert arr.json()["source"] == "SELLSMART_SIMULATION_V1"

    dem = client.get("/api/markets/demand?crop_id=paddy&limit=10")
    assert dem.status_code == 200
    assert dem.json()["count"] >= 1

    ls = client.get("/api/locations/search?q=Ghatkesar")
    assert ls.status_code == 200
    assert ls.json()["count"] >= 1

    nb = client.post("/api/markets/nearby", json={"location_query": "Bibinagar", "crop_id": "paddy", "max_distance_km": 100})
    assert nb.status_code == 200
    assert nb.json()["origin"]["name"] == "Bibinagar"
    assert nb.json()["count"] >= 1


def _fake_nominatim_india(query, limit=3):
    ql = query.lower()
    if "kolkata" in ql:
        return {
            "status": "ok",
            "candidates": [{
                "display_name": "Kolkata, West Bengal, India",
                "name": "Kolkata",
                "state": "West Bengal",
                "district": "Kolkata",
                "latitude": 22.5726,
                "longitude": 88.3639,
                "type": "city",
            }],
        }
    if "bengaluru" in ql or "bangalore" in ql:
        return {
            "status": "ok",
            "candidates": [{
                "display_name": "Bengaluru, Karnataka, India",
                "name": "Bengaluru",
                "state": "Karnataka",
                "district": "Bengaluru Urban",
                "latitude": 12.9716,
                "longitude": 77.5946,
                "type": "city",
            }],
        }
    return {"status": "not_found", "candidates": []}


def _fake_pois(lat, lng, radius_deg=0.25):
    if abs(lat - 22.5726) < 0.5:
        return [{
            "market_name": "Burrabazar Wholesale Market",
            "market_type": "Wholesale Market",
            "state": "West Bengal",
            "district_name": "Kolkata",
            "mandal_name": "Kolkata",
            "latitude": 22.5820,
            "longitude": 88.3542,
            "is_rythu_bazar": 0,
            "is_real_reference": 1,
            "source": "OSM_NOMINATIM_MARKET_POI",
            "record_status": "OSM_REFERENCE",
        }]
    return []


def test_dynamic_all_india_kolkata_all_60_crops():
    with (
        patch("app.services.multicrop_engine._nominatim_resolve_india", side_effect=_fake_nominatim_india),
        patch("app.services.multicrop_engine._discover_nominatim_markets", side_effect=_fake_pois),
    ):
        crops = client.get("/api/crops").json()["records"]
        assert len(crops) == 60
        for cp in crops:
            r = client.post(
                "/api/multicrop/recommendations",
                json={"crop_id": cp["crop_id"], "quantity": 500, "unit": "kg", "location_query": "Kolkata"},
            )
            assert r.status_code == 200, f"Kolkata failed for {cp['crop_id']}: {r.text}"
            body = r.json()
            assert body["status"] == "ok"
            assert body["origin"]["name"] == "Kolkata"
            assert body["origin"]["state"] == "West Bengal"
            assert len(body["markets"]) >= 5
            assert all(m["route"]["distance_km"] < 60 for m in body["markets"])
            assert body["nearest_rythu_bazar"]["status"] == "ok"

        # Verify repeatability (same market & net return on repeat query)
        r1 = client.post("/api/multicrop/recommendations", json={"crop_id": "onion", "quantity": 500, "unit": "kg", "location_query": "Kolkata"}).json()
        r2 = client.post("/api/multicrop/recommendations", json={"crop_id": "onion", "quantity": 500, "unit": "kg", "location_query": "Kolkata"}).json()
        assert r1["best_market_id"] == r2["best_market_id"]
        assert r1["markets"][0]["calculation"]["net_return"] == r2["markets"][0]["calculation"]["net_return"]


def test_assistant_chat_kolkata_tomato_and_onion_and_clean_prompt():
    with (
        patch("app.services.multicrop_engine._nominatim_resolve_india", side_effect=_fake_nominatim_india),
        patch("app.services.multicrop_engine._discover_nominatim_markets", side_effect=_fake_pois),
    ):
        # Missing crop prompt must NOT awkwardly announce "60 crops supported"
        ask = client.post("/api/assistant/chat", json={"message": "I have 500 kg from Kolkata"}).json()
        assert ask["status"] == "needs_info"
        assert "60 crops" not in ask["reply_en"].lower()

        for msg, exp_crop in (
            ("I have 500 kg of tomatoes. I am from Kolkata. Which market should I sell them in?", "tomato"),
            ("I have 500 kg of onions. I am from Kolkata. Where should I sell them?", "onion"),
        ):
            r = client.post("/api/assistant/chat", json={"message": msg})
            assert r.status_code == 200
            body = r.json()
            assert body["status"] == "recommended", body
            assert body["extracted"]["crop"] == exp_crop
            assert body["extracted"]["village"] == "Kolkata"
            assert body["recommendation"]["origin"]["name"] == "Kolkata"
            assert all(m["route"]["distance_km"] < 60 for m in body["recommendation"]["markets"])


def test_dynamic_city_switching_kolkata_to_bengaluru():
    with (
        patch("app.services.multicrop_engine._nominatim_resolve_india", side_effect=_fake_nominatim_india),
        patch("app.services.multicrop_engine._discover_nominatim_markets", side_effect=_fake_pois),
    ):
        kol = client.post("/api/multicrop/recommendations", json={"crop_id": "mango", "quantity": 300, "unit": "kg", "location_query": "Kolkata"}).json()
        blr = client.post("/api/multicrop/recommendations", json={"crop_id": "mango", "quantity": 300, "unit": "kg", "location_query": "Bengaluru"}).json()
        assert kol["origin"]["name"] == "Kolkata"
        assert blr["origin"]["name"] == "Bengaluru"
        kol_ids = {m["market_id"] for m in kol["markets"]}
        blr_ids = {m["market_id"] for m in blr["markets"]}
        assert kol_ids.isdisjoint(blr_ids)
