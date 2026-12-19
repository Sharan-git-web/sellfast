import json, httpx
from datetime import datetime, timezone
from pathlib import Path
import sys
sys.path.insert(0, "backend")
from app import config

assert config.DATA_GOV_IN_API_KEY, "missing key"
url = f"https://api.data.gov.in/resource/{config.AGMARKNET_RESOURCE_ID}"
all_rows = []
offset = 0
while True:
    params = {"api-key": config.DATA_GOV_IN_API_KEY, "format": "json", "limit": 500, "offset": offset, "filters[state]": "Telangana"}
    r = httpx.get(url, params=params, timeout=30, headers={"User-Agent": config.DATA_API_USER_AGENT})
    r.raise_for_status()
    b = r.json()
    recs = b.get("records", [])
    all_rows.extend(recs)
    if len(recs) < 500:
        break
    offset += len(recs)

by_mkt = {}
for row in all_rows:
    mname = (row.get("market") or "").strip()
    if not mname:
        continue
    key = mname.lower()
    entry = by_mkt.setdefault(key, {
        "market_name": mname,
        "district": (row.get("district") or "").strip(),
        "state": (row.get("state") or "Telangana").strip(),
        "market_type": "Rythu Bazar" if ("RBZ" in mname.upper() or "RYTHU" in mname.upper()) else "APMC",
        "commodities": set(),
        "latest_arrival_date": row.get("arrival_date"),
        "source": "AGMARKNET via data.gov.in",
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
    })
    if row.get("commodity"):
        entry["commodities"].add(row["commodity"].strip())

out = [{**v, "commodities": sorted(v["commodities"])} for v in sorted(by_mkt.values(), key=lambda x: (x["district"], x["market_name"]))]
Path("data/raw/agmarknet_telangana_markets_raw.json").write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
print(f"OFFICIAL TELANGANA AGMARKNET ROWS TODAY: {len(all_rows)} | UNIQUE MARKETS: {len(out)}")
for m in out[:12]:
    print(" ", m["district"], "|", m["market_name"], "|", len(m["commodities"]), "commodities")
