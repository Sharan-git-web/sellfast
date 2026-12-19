"""Integration tests for SELL_SMART_AI_TELANGANA_DEMO_DATASET.zip."""
from fastapi.testclient import TestClient
from app.main import app
from app.db import db
from app.tools.import_telangana_dataset import import_telangana_dataset

client = TestClient(app)


def test_telangana_import_counts_and_idempotency():
    r1 = import_telangana_dataset(quiet=True)
    r2 = import_telangana_dataset(quiet=True)
    assert r1["errors"] == []
    assert r2["errors"] == []
    # Idempotency: second run inserts 0 duplicate rows
    for tbl, cnt in r2["inserted"].items():
        assert cnt == 0, f"Duplicate insert detected in {tbl}: {cnt}"

    expected = {
        "districts": 33,
        "mandals_demo": 198,
        "villages_demo": 990,
        "settlements_demo": 990,
        "farm_field_observations_demo": 150,
        "agricultural_statistics_demo": 264,
        "markets_demo": 33,
        "market_prices_demo": 132,
        "transport_assumptions_demo": 5,
        "routes_demo": 33,
    }
    for tbl, exp in expected.items():
        assert r2["totals"][tbl] == exp, f"{tbl}: expected {exp}, got {r2['totals'][tbl]}"

    # Production live_markets table must stay untouched (9 live official markets)
    with db() as c:
        assert c.execute("SELECT COUNT(*) FROM live_markets").fetchone()[0] == 9


def test_telangana_hierarchical_location_flow_ghatkesar():
    rd = client.get("/api/telangana/districts")
    assert rd.status_code == 200
    assert rd.json()["count"] == 33
    assert rd.json()["verification_status"] == "VERIFIED_GOVERNMENT"
    mm = next(d for d in rd.json()["records"] if "Medchal" in d["district_name"])
    assert mm["district_telugu"]  # real Telugu script from TGRAC

    rm = client.get(f"/api/telangana/mandals?district_id={mm['district_id']}")
    assert rm.status_code == 200
    assert rm.json()["count"] >= 10
    assert all("Demo Mandal" not in m["mandal_name"] for m in rm.json()["records"])
    gh = next(m for m in rm.json()["records"] if m["mandal_name"].lower() == "ghatkesar")
    assert gh["mandal_telugu"]

    rv = client.get(f"/api/telangana/villages?mandal_id={gh['mandal_id']}")
    assert rv.status_code == 200
    assert rv.json()["count"] >= 10
    assert all("Demo Village" not in v["village_name"] for v in rv.json()["records"])
    assert any(v["village_name"].lower() == "ghatkesar" for v in rv.json()["records"])

    # Sub-village hamlets honestly not fabricated
    rs = client.get("/api/telangana/settlements")
    assert rs.status_code == 200
    assert rs.json()["count"] == 0

    # Cross-level search works in BOTH English and Telugu!
    sq = client.get("/api/telangana/location/search?q=Ghatkesar")
    assert sq.status_code == 200
    assert sq.json()["count"] >= 2

    # Official TGRAC district polygon boundaries
    gj = client.get("/api/telangana/geojson/districts-official")
    assert gj.status_code == 200
    assert gj.json()["is_boundary_polygon"] is True
    assert len(gj.json()["geojson"]["features"]) == 33

    # Official AGMARKNET markets directory (35 real markets)
    om = client.get("/api/telangana/official-markets")
    assert om.status_code == 200
    assert om.json()["count"] == 35


def test_telangana_agriculture_markets_transport_geojson_and_compare():
    ro = client.get("/api/telangana/agriculture/observations?crop=Tomato")
    assert ro.status_code == 200
    assert ro.json()["data_status"] == "SYNTHETIC_DEMO_ONLY"
    assert ro.json()["count"] > 0

    rst = client.get("/api/telangana/agriculture/statistics?crop=Tomato")
    assert rst.status_code == 200
    assert rst.json()["data_status"] == "SYNTHETIC_DEMO_ONLY"
    assert rst.json()["count"] == 33

    rm = client.get("/api/telangana/markets")
    assert rm.status_code == 200
    assert rm.json()["count"] == 33
    assert rm.json()["data_status"] == "SYNTHETIC_DEMO_NOT_VERIFIED"

    rp = client.get("/api/telangana/prices?commodity=Tomato")
    assert rp.status_code == 200
    assert rp.json()["count"] == 33
    assert rp.json()["data_status"] == "SYNTHETIC_DEMO_ONLY"

    rt = client.get("/api/telangana/transport")
    assert rt.status_code == 200
    assert len(rt.json()["vehicles"]) == 5
    assert len(rt.json()["routes"]) == 33

    gm = client.get("/api/telangana/geojson/markets")
    assert gm.status_code == 200
    assert gm.json()["is_boundary_polygon"] is False
    assert gm.json()["geometry_type"] == "Point"
    assert len(gm.json()["geojson"]["features"]) == 33

    gv = client.get("/api/telangana/geojson/villages")
    assert gv.status_code == 200
    assert gv.json()["is_boundary_polygon"] is False
    assert len(gv.json()["geojson"]["features"]) == 990

    cmp = client.post(
        "/api/telangana/markets/compare",
        json={"commodity": "Tomato", "quantity": 500, "unit": "kg", "origin_label": "Ghatkesar"},
    )
    assert cmp.status_code == 200
    cb = cmp.json()
    assert cb["data_status"] == "SYNTHETIC_DEMO_ONLY"
    assert cb["count"] == 33
    assert cb["best_market_id"] is not None
    assert cb["markets"][0]["calculation"]["net_return"] is not None
