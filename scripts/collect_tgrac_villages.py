import json, time, httpx
from pathlib import Path

BASE = "https://tgrac.telangana.gov.in/arcgis/rest/services/Master_Administrative_Folder/Master_Administrative_Boundary/MapServer"
HEADERS = {"User-Agent": "SellSmartAI-agri-research/0.1"}

# First get exact count and unique OBJECTID list
oid_resp = httpx.get(f"{BASE}/5/query", params={"where": "1=1", "returnIdsOnly": "true", "f": "json"}, timeout=60, headers=HEADERS).json()
oids = sorted(oid_resp["objectIds"])
print(f"EXACT TGRAC Village OBJECTID count: {len(oids)} (min={oids[0]}, max={oids[-1]})", flush=True)

v_fields = "OBJECTID,District_Code,District,Subdistrict_Code,Subdistrict_Name,Mandal,Village_Code,Village,Village_Name_,Village_Namet_,Village_Status,Revenue_Division,Census_2011_Code,TOT_P,No_HH,Class,ULB"
seen = {}
for i in range(0, len(oids), 1000):
    chunk = oids[i:i+1000]
    r = httpx.post(
        f"{BASE}/5/query",
        data={
            "objectIds": ",".join(str(x) for x in chunk),
            "outFields": v_fields,
            "returnGeometry": "false",
            "f": "json",
        },
        timeout=90,
        headers=HEADERS,
    )
    r.raise_for_status()
    feats = r.json().get("features", [])
    for f in feats:
        oid = f["attributes"]["OBJECTID"]
        seen[oid] = f
    print(f"  chunk {i}..{i+len(chunk)}: got={len(feats)} unique_total={len(seen)}", flush=True)
    time.sleep(0.2)

Path("data/raw/tgrac_villages_raw.json").write_text(json.dumps(list(seen.values()), ensure_ascii=False), encoding="utf-8")
print(f"SAVED EXACT UNIQUE OFFICIAL VILLAGES: {len(seen)}")
