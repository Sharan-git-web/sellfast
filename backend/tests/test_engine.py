from datetime import datetime
from app.services.profit.engine import Costs, net_for_market, rank, to_kg, price_per_kg
from app.services.market_data.freshness import freshness, IST
from app.services.market_data.adapter import parse_official


def test_units():
    assert float(to_kg(10, "quintal")) == 1000
    assert float(price_per_kg(2000, "Rs/Quintal")) == 20


def test_basic_net():
    # 1000kg @ Rs2000/q = Rs20/kg => 20000; transport 10km*2*25 = 500
    n = net_for_market(1000, "kg", 2000, "Rs/Quintal", 10, Costs(25, True))
    assert n["gross_revenue"] == 20000 and n["transport_cost"] == 500 and n["net_proceeds"] == 19500


def test_spoilage_not_double_counted():
    n = net_for_market(1000, "kg", 2000, "Rs/Quintal", 0, Costs(25, True, spoilage_rate=0.1))
    assert n["saleable_quantity_kg"] == 900 and n["gross_revenue"] == 18000 and n["net_proceeds"] == 18000


def test_handling_storage():
    n = net_for_market(10, "quintal", 2000, "Rs/Quintal", 0, Costs(0, False, 10, 2, 3))
    assert n["handling_cost"] == 100 and n["storage_cost"] == 60 and n["net_proceeds"] == 20000 - 160


def test_one_way():
    n = net_for_market(100, "kg", 2000, "Rs/Quintal", 10, Costs(10, False))
    assert n["transport_cost"] == 100


def test_distance_unavailable_no_net():
    n = net_for_market(100, "kg", 2000, "Rs/Quintal", None, Costs(10))
    assert n["net_proceeds"] is None and n["transport_cost"] is None


def test_rank_and_close():
    r = rank([{"market_id": "a", "net_proceeds": 1000}, {"market_id": "b", "net_proceeds": 1030},
              {"market_id": "c", "net_proceeds": None}])
    assert r["ranked_ids"] == ["b", "a"] and r["is_close"] is True and r["difference"] == 30
    r = rank([{"market_id": "a", "net_proceeds": 1000}, {"market_id": "b", "net_proceeds": 2000}])
    assert r["is_close"] is False


def test_high_price_not_always_best():
    far = net_for_market(1000, "kg", 2400, "Rs/Quintal", 80, Costs(30, True))
    near = net_for_market(1000, "kg", 2000, "Rs/Quintal", 10, Costs(30, True))
    assert near["net_proceeds"] > far["net_proceeds"]


def test_freshness():
    now = datetime(2026, 12, 19, 12, tzinfo=IST)
    assert freshness("2026-12-19", now)["label"] == "recent"
    assert freshness("2026-12-18", now)["label"] == "delayed"
    assert freshness("2026-12-16", now)["label"] == "stale"


def test_parse_official_maps_fields():
    markets = [{"market_id": "g", "agmarknet_market_name": "Gudimalkapur"}]
    rec = [{"State": "Telangana", "District": "Hyderabad", "Market": "Gudimalkapur", "Commodity": "Tomato",
            "Variety": "Local", "Grade": "FAQ", "Arrival_Date": "18/12/2026", "Min_Price": "1500",
            "Max_Price": "2500", "Modal_Price": "2000"},
           {"Market": "Other", "Modal_Price": "1", "Arrival_Date": "18/12/2026"}]
    out = parse_official(rec, markets)
    assert len(out) == 1 and out[0]["reported_date"] == "2026-12-18" and out[0]["is_simulated"] is False
