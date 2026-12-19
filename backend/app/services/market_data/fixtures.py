"""SIMULATED demo prices. Not real. Every record carries is_simulated=True."""
from datetime import datetime, timedelta, timezone
from .freshness import IST

# (agmarknet market name, min, max, modal Rs/quintal, days ago, arrival qtl)
_SIM = {  # keyed by OUR market_id (demo data is ours; it does not need to match real feed spellings)
    "gudimalkapur": (1400, 2600, 2000, 0, None),
    "bowenpally": (1500, 2400, 1900, 1, None),
    "vantimamidi": (1700, 3000, 2400, 0, None),
}


def simulated_records(markets: list[dict]) -> list[dict]:
    now = datetime.now(IST)
    out = []
    for m in markets:
        s = _SIM.get(m["market_id"])
        if not s:
            continue
        out.append({
            "market_id": m["market_id"], "state": m["state"], "district": m["district"],
            "market_name": m["agmarknet_market_name"], "commodity": "Tomato", "variety": "Local", "grade": "FAQ",
            "min_price": s[0], "max_price": s[1], "modal_price": s[2], "price_unit": "Rs/Quintal",
            "arrival_quantity": s[4], "reported_date": (now - timedelta(days=s[3])).date().isoformat(),
            "retrieved_at": now.isoformat(), "source": "SIMULATED_DEMO_FIXTURE", "is_simulated": True,
        })
    return out
