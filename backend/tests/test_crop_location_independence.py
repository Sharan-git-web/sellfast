"""Comprehensive independence & cross-product test suite:
ANY supported crop + ANY supported location + ANY valid quantity = dynamic market recommendation.
"""
import random
from fastapi.testclient import TestClient

from app.main import app
from app.services.assistant.service import extract_entities
from app.services.profit.engine import to_kg

client = TestClient(app)


def test_required_12_explicit_crop_location_combinations():
    cases = [
        ("Ghatkesar", "tomato"),
        ("Ghatkesar", "potato"),
        ("Ghatkesar", "onion"),
        ("Ghatkesar", "paddy"),
        ("Uppal", "tomato"),
        ("Uppal", "potato"),
        ("Uppal", "onion"),
        ("Uppal", "mango"),
        ("Bibinagar", "tomato"),
        ("Bibinagar", "potato"),
        ("Bibinagar", "green_chilli"),
        ("Bibinagar", "paddy"),
    ]
    for loc, crop_id in cases:
        r = client.post(
            "/api/multicrop/recommendations",
            json={"crop_id": crop_id, "quantity": 500, "unit": "kg", "location_query": loc},
        )
        assert r.status_code == 200, f"Failed {loc}+{crop_id}: {r.text}"
        b = r.json()
        assert b["status"] == "ok", f"No rec for {loc}+{crop_id}"
        assert b["crop"]["crop_id"] == crop_id
        assert b["origin"]["name"] == loc
        assert len(b["markets"]) >= 1
        assert b["markets"][0]["price"]["crop_id"] == crop_id


def test_full_cross_product_all_60_crops_x_3_pilot_locations():
    crops = [c["crop_id"] for c in client.get("/api/crops").json()["records"]]
    assert len(crops) == 60
    passed = 0
    for loc in ("Ghatkesar", "Uppal", "Bibinagar"):
        for cid in crops:
            r = client.post(
                "/api/multicrop/recommendations",
                json={"crop_id": cid, "quantity": 400, "unit": "kg", "location_query": loc},
            )
            assert r.status_code == 200, f"{loc}+{cid}: {r.status_code} {r.text}"
            b = r.json()
            assert b["status"] == "ok", f"{loc}+{cid} returned {b['status']}"
            assert b["crop"]["crop_id"] == cid
            assert b["origin"]["name"] == loc
            assert b["markets"][0]["price"]["crop_id"] == cid
            passed += 1
    assert passed == 180


def test_random_crop_location_combinations_across_districts():
    rng = random.Random(2026)
    crops = [c["crop_id"] for c in client.get("/api/crops").json()["records"]]
    locations = ["Warangal", "Khammam", "Nalgonda", "Siddipet", "Karimnagar", "Nizamabad", "Adilabad", "Mahabubnagar", "Bhongir", "Choutuppal", "Keesara", "Medchal"]
    for _ in range(30):
        loc = rng.choice(locations)
        cid = rng.choice(crops)
        qty = rng.choice([50, 250, 500, 1000, 2000])
        r = client.post(
            "/api/multicrop/recommendations",
            json={"crop_id": cid, "quantity": qty, "unit": "kg", "location_query": loc},
        )
        assert r.status_code == 200
        b = r.json()
        assert b["status"] == "ok", f"Random {loc}+{cid} ({qty} kg) failed: {b}"
        assert b["crop"]["crop_id"] == cid
        assert b["quantity_kg"] == float(qty)


def test_crop_catalogue_is_independent_of_location():
    base = [c["crop_id"] for c in client.get("/api/crops").json()["records"]]
    assert len(base) == 60
    # Querying recommendations at different locations must never alter the catalogue
    for loc, cid in (("Ghatkesar", "tomato"), ("Uppal", "potato"), ("Bibinagar", "onion")):
        client.post("/api/multicrop/recommendations", json={"crop_id": cid, "quantity": 500, "unit": "kg", "location_query": loc})
        after = [c["crop_id"] for c in client.get("/api/crops").json()["records"]]
        assert after == base


def test_market_crop_availability_mn_endpoints():
    s = client.get("/api/multicrop/summary").json()
    assert s["market_crop_availability"] >= 2000

    mc = client.get("/api/markets/ghatkesar_rbz_sim/crops")
    assert mc.status_code == 200
    assert mc.json()["count"] == 60  # core market carries all 60 crops

    cm = client.get("/api/crops/onion/markets")
    assert cm.status_code == 200
    assert cm.json()["count"] >= 25

    assert client.get("/api/markets/no_such_market/crops").status_code == 404
    assert client.get("/api/crops/no_such_crop/markets").status_code == 404


def test_dynamic_quantities_kg_quintal_tonne_and_trips():
    assert float(to_kg(1, "tonne")) == 1000.0
    assert float(to_kg(2, "tonnes")) == 2000.0
    assert float(to_kg(10, "quintal")) == 1000.0
    assert float(to_kg(1000, "kg")) == 1000.0

    r_kg = client.post("/api/multicrop/recommendations", json={"crop_id": "maize", "quantity": 2000, "unit": "kg", "location_query": "Ghatkesar", "vehicle_type": "mini_truck"}).json()
    r_qtl = client.post("/api/multicrop/recommendations", json={"crop_id": "maize", "quantity": 20, "unit": "quintal", "location_query": "Ghatkesar", "vehicle_type": "mini_truck"}).json()
    r_ton = client.post("/api/multicrop/recommendations", json={"crop_id": "maize", "quantity": 2, "unit": "tonne", "location_query": "Ghatkesar", "vehicle_type": "mini_truck"}).json()

    assert r_kg["quantity_kg"] == r_qtl["quantity_kg"] == r_ton["quantity_kg"] == 2000.0
    assert r_kg["markets"][0]["calculation"]["net_return"] == r_qtl["markets"][0]["calculation"]["net_return"] == r_ton["markets"][0]["calculation"]["net_return"]
    assert r_ton["markets"][0]["calculation"]["vehicle"]["trips"] == 2  # 2000 kg / 1000 kg mini truck = 2 trips

    # 50 kg vs 2 tonnes must produce different net returns & quantities
    r_small = client.post("/api/multicrop/recommendations", json={"crop_id": "tomato", "quantity": 50, "unit": "kg", "location_query": "Ghatkesar"}).json()
    assert r_small["quantity_kg"] == 50.0
    assert r_small["markets"][0]["calculation"]["gross_revenue"] < r_ton["markets"][0]["calculation"]["gross_revenue"]


def test_nested_location_object_and_vehicle_type_contract():
    r = client.post(
        "/api/multicrop/recommendations",
        json={
            "crop_id": "onion",
            "quantity": 1000,
            "unit": "kg",
            "location": {"district": "Medchal-Malkajgiri", "mandal": "Ghatkesar", "village": "Ghatkesar"},
            "vehicle_type": "mini_truck",
        },
    )
    assert r.status_code == 200
    b = r.json()
    assert b["origin"]["name"] == "Ghatkesar"
    assert b["crop"]["crop_id"] == "onion"
    assert b["vehicle"]["vehicle_id"] == "VC02"

    ra = client.post(
        "/api/intelligence/analyze",
        json={
            "crop_id": "potato",
            "quantity": 2,
            "unit": "tonne",
            "location": {"district": "Yadadri Bhuvanagiri", "mandal": "Bibinagar", "village": "Bibinagar"},
            "vehicle_type": "pickup_truck",
        },
    )
    assert ra.status_code == 200
    ab = ra.json()
    assert ab["farmer_location"]["name"] == "Bibinagar"
    assert ab["quantity"]["quantity_kg"] == 2000.0
    assert ab["profit_breakdown"]["vehicle"]["vehicle_id"] == "VC03"


def test_switching_crop_clears_stale_variety_and_parses_tonnes():
    stale_ctx = {"crop": "tomato", "variety": "Hybrid", "village": "Ghatkesar", "lat": 17.4494, "lng": 78.6853, "quantity": 500, "unit": "kg"}
    ext = extract_entities("I have 2 tonnes of maize from Uppal", stale_ctx)
    assert ext["crop"] == "maize"
    assert ext["variety"] is None  # must NOT carry stale tomato variety!
    assert ext["quantity"] == 2.0
    assert ext["unit"] == "tonne"
    assert ext["village"] == "Uppal"

    # Telugu tonne parsing
    ext_te = extract_entities("నా దగ్గర 2 టన్నుల మొక్కజొన్న ఉంది ఘట్కేసర్ నుండి")
    assert ext_te["unit"] == "tonne"
    assert ext_te["quantity"] == 2.0
    assert ext_te["village"] == "Ghatkesar"


def test_automatic_radius_expansion_reported_honestly():
    # Rural Telangana coordinate with NO seeded market inside 1 km must expand cleanly
    r = client.post(
        "/api/multicrop/recommendations",
        json={"crop_id": "onion", "quantity": 500, "unit": "kg", "origin_lat": 17.3500, "origin_lng": 78.8200, "max_distance_km": 1.0},
    )
    assert r.status_code == 200
    b = r.json()
    assert b["status"] == "ok"
    assert b["radius_expanded"] is True
    assert b["effective_max_distance_km"] > 1.0
