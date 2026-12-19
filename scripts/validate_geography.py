import csv, json, re
from datetime import datetime, timezone
from pathlib import Path

RAW = Path("data/raw")
VAL = Path("data/validated")
EXP = Path("data/exports")
VAL.mkdir(parents=True, exist_ok=True)
EXP.mkdir(parents=True, exist_ok=True)

TS = datetime.now(timezone.utc).isoformat()
SRC_TGRAC = "TGRAC Master_Administrative_Boundary MapServer (tgrac.telangana.gov.in)"

def clean_ws(s):
    if s is None:
        return ""
    return re.sub(r"\s+", " ", str(s).replace("\t", " ").replace("\u200c", "")).strip()

def norm_key(s):
    return re.sub(r"[^a-z0-9]", "", clean_ws(s).lower())

def clean_num(s):
    t = clean_ws(s).replace(",", "")
    try:
        return float(t) if t else None
    except ValueError:
        return None

def bbox_centroid(geom):
    if not geom or "rings" not in geom or not geom["rings"]:
        return None, None
    xs, ys = [], []
    for ring in geom["rings"]:
        for pt in ring:
            if len(pt) >= 2:
                xs.append(pt[0]); ys.append(pt[1])
    if not xs:
        return None, None
    return round((min(ys) + max(ys)) / 2, 6), round((min(xs) + max(xs)) / 2, 6)

# 1. State
states = [{
    "id": "IN-TG",
    "country": "India",
    "state_code": "36",
    "name": "Telangana",
    "name_telugu": "తెలంగాణ",
    "source": SRC_TGRAC,
    "verification_status": "VERIFIED_GOVERNMENT",
    "last_verified_at": TS,
}]

# 2. Districts (33)
raw_d = json.loads((RAW / "tgrac_districts_raw.json").read_text(encoding="utf-8"))
districts = []
d_by_lgd = {}
d_by_name = {}
for f in raw_d:
    a = f["attributes"]
    lgd = str(a.get("District_LGD_Code") or "").strip()
    name = clean_ws(a.get("District"))
    tel = clean_ws(a.get("District_Telugu"))
    lat, lng = bbox_centroid(f.get("geometry"))
    did = f"TG-D-{lgd or a.get('DCODE') or a.get('OBJECTID')}"
    row = {
        "id": did,
        "state_id": "IN-TG",
        "district_lgd_code": lgd,
        "census_2011_code": clean_ws(a.get("Census_2011_Code")),
        "dcode": clean_ws(a.get("DCODE")),
        "district_name": name,
        "district_telugu": tel,
        "zone": clean_ws(a.get("Zone_")),
        "area_sqkm": clean_num(a.get("Area_SqKm")),
        "population": int(clean_num(a.get("Population"))) if clean_num(a.get("Population")) is not None else None,
        "latitude": lat,
        "longitude": lng,
        "coordinate_crs": "EPSG:4326",
        "coordinate_accuracy": "POLYGON_BBOX_CENTROID",
        "source": f"{SRC_TGRAC} Layer 2",
        "verification_status": "VERIFIED_GOVERNMENT",
        "last_verified_at": TS,
    }
    districts.append(row)
    if lgd:
        d_by_lgd[lgd] = row
    d_by_name[norm_key(name)] = row

# Manual alias normalization for known spelling differences between layers
DIST_ALIASES = {
    "rangareddy": "rangareddy",
    "ranga_reddy": "rangareddy",
    "medchalmalkajgiri": "medchalmalkajgiri",
    "komarambheemasifabad": "kumarambheemasifabad",
    "kumarambheemasifabad": "kumarambheemasifabad",
    "warangalrural": "warangal",
    "warangalurban": "hanumakonda",
    "hanamkonda": "hanumakonda",
    "jayashankarbhupalapally": "jayashankarbhupalpally",
    "jayashankarbhupalpally": "jayashankarbhupalpally",
    "yadradribhuvanagiri": "yadadribhuvanagiri",
    "mahaboobnagar": "mahabubnagar",
    "mahabubnagar": "mahabubnagar",
    "jagtial": "jagtial",
    "jagitial": "jagtial",
}

def find_district(lgd, name):
    if lgd and str(lgd).strip() in d_by_lgd:
        return d_by_lgd[str(lgd).strip()]
    nk = norm_key(name)
    if nk in d_by_name:
        return d_by_name[nk]
    ak = DIST_ALIASES.get(nk)
    if ak and ak in d_by_name:
        return d_by_name[ak]
    return None

# 3. Mandals (621)
raw_m = json.loads((RAW / "tgrac_mandals_raw.json").read_text(encoding="utf-8"))
mandals = []
m_by_dm = {}
m_by_name_only = {}
orphan_mandals = []
for f in raw_m:
    a = f["attributes"]
    mname = clean_ws(a.get("Mandal"))
    if not mname:
        orphan_mandals.append({"reason": "blank_mandal_name", "oid": a.get("OBJECTID")})
        continue
    drow = find_district(a.get("District_LGD_Code"), a.get("District"))
    if not drow:
        orphan_mandals.append({"reason": "missing_district", "district": a.get("District"), "mandal": mname})
        continue
    lat, lng = bbox_centroid(f.get("geometry"))
    mid = f"{drow['id']}-M-{a.get('OBJECTID')}"
    row = {
        "id": mid,
        "district_id": drow["id"],
        "district_name": drow["district_name"],
        "mandal_code": clean_ws(a.get("OBJECTID")),
        "mandal_name": mname,
        "mandal_telugu": clean_ws(a.get("Mandal_Telugu")),
        "mandal_type": clean_ws(a.get("Mandal_Type")),
        "revenue_division": clean_ws(a.get("Revenue_Division")),
        "census_2011_code": clean_ws(a.get("Census_2011_Code")),
        "population": int(a["Sum_of_TOT_P"]) if a.get("Sum_of_TOT_P") is not None else None,
        "households": int(a["Sum_of_No_HH"]) if a.get("Sum_of_No_HH") is not None else None,
        "latitude": lat,
        "longitude": lng,
        "coordinate_crs": "EPSG:4326",
        "coordinate_accuracy": "POLYGON_BBOX_CENTROID" if lat is not None else "MISSING",
        "source": f"{SRC_TGRAC} Layer 4",
        "verification_status": "VERIFIED_GOVERNMENT",
        "last_verified_at": TS,
    }
    mandals.append(row)
    m_by_dm[(drow["id"], norm_key(mname))] = row
    m_by_name_only.setdefault(norm_key(mname), []).append(row)

# 4. Villages (10,923)
raw_v = json.loads((RAW / "tgrac_villages_raw.json").read_text(encoding="utf-8"))
villages = []
orphan_villages = []
dup_codes = 0
seen_vids = set()
telugu_v_count = 0
for f in raw_v:
    a = f["attributes"]
    vname = clean_ws(a.get("Village")) or clean_ws(a.get("Village_Name_"))
    mname = clean_ws(a.get("Mandal")) or clean_ws(a.get("Subdistrict_Name"))
    dname = clean_ws(a.get("District"))
    if not vname:
        orphan_villages.append({"reason": "blank_village_name", "oid": a.get("OBJECTID")})
        continue
    drow = find_district(None, dname)
    mrow = None
    if drow:
        mrow = m_by_dm.get((drow["id"], norm_key(mname)))
    if not mrow:
        cands = m_by_name_only.get(norm_key(mname), [])
        if len(cands) == 1:
            mrow = cands[0]
            drow = d_by_lgd.get(mrow["district_id"].replace("TG-D-", "")) or drow
        elif drow and cands:
            for c0 in cands:
                if c0["district_id"] == drow["id"]:
                    mrow = c0
                    break
    if not mrow or not drow:
        orphan_villages.append({"reason": "missing_parent_mandal", "district": dname, "mandal": mname, "village": vname})
        continue

    vcode = clean_ws(a.get("Village_Code")) or clean_ws(a.get("Census_2011_Code"))
    vid = f"TG-V-{vcode}" if vcode else f"TG-V-OID-{a.get('OBJECTID')}"
    if vid in seen_vids:
        dup_codes += 1
        vid = f"{vid}-{a.get('OBJECTID')}"
    seen_vids.add(vid)
    vtel = clean_ws(a.get("Village_Namet_"))
    if vtel:
        telugu_v_count += 1
    villages.append({
        "id": vid,
        "district_id": drow["id"],
        "district_name": drow["district_name"],
        "mandal_id": mrow["id"],
        "mandal_name": mrow["mandal_name"],
        "village_code": vcode,
        "subdistrict_lgd_code": clean_ws(a.get("Subdistrict_Code")),
        "district_lgd_code": clean_ws(a.get("District_Code")),
        "census_2011_code": clean_ws(a.get("Census_2011_Code")),
        "village_name": vname,
        "village_telugu": vtel,
        "village_status": clean_ws(a.get("Village_Status")),
        "revenue_division": clean_ws(a.get("Revenue_Division")),
        "population": int(a["TOT_P"]) if a.get("TOT_P") is not None else None,
        "households": int(a["No_HH"]) if a.get("No_HH") is not None else None,
        "latitude": mrow["latitude"],
        "longitude": mrow["longitude"],
        "coordinate_crs": "EPSG:4326",
        "coordinate_accuracy": "APPROX_MANDAL_CENTROID" if mrow["latitude"] is not None else "MISSING",
        "source": f"{SRC_TGRAC} Layer 5",
        "verification_status": "VERIFIED_GOVERNMENT",
        "last_verified_at": TS,
    })

# 5. Official Markets (35 from data.gov.in)
raw_mkts = json.loads((RAW / "agmarknet_telangana_markets_raw.json").read_text(encoding="utf-8"))
existing_live = json.loads(Path("backend/app/data/live_telangana_markets.json").read_text(encoding="utf-8"))
coords_by_name = {m["market_name"].strip().lower(): (m["latitude"], m["longitude"], m["location_source"]) for m in existing_live}

official_markets = []
for idx, m in enumerate(raw_mkts, 1):
    mname = clean_ws(m["market_name"])
    drow = find_district(None, m.get("district"))
    cinfo = coords_by_name.get(mname.lower())
    mid = re.sub(r"[^a-z0-9]+", "_", mname.lower()).strip("_")
    official_markets.append({
        "id": f"TG-MKT-{mid}",
        "market_name": mname,
        "market_type": m.get("market_type"),
        "state": "Telangana",
        "district_id": drow["id"] if drow else "",
        "district_name": drow["district_name"] if drow else clean_ws(m.get("district")),
        "commodities_observed": "; ".join(m.get("commodities", [])),
        "latest_arrival_date": m.get("latest_arrival_date"),
        "latitude": cinfo[0] if cinfo else None,
        "longitude": cinfo[1] if cinfo else None,
        "coordinate_source": cinfo[2] if cinfo else "",
        "coordinate_status": "OSM_LOCALITY_POINT" if cinfo else "AWAITING_GEOCODING",
        "source": "AGMARKNET via data.gov.in",
        "verification_status": "VERIFIED_PRICE_FEED",
        "last_verified_at": TS,
    })

def write_csv(path, rows):
    if not rows:
        return
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

write_csv(VAL / "states.csv", states)
write_csv(VAL / "districts.csv", districts)
write_csv(VAL / "mandals.csv", mandals)
write_csv(VAL / "villages.csv", villages)
write_csv(VAL / "official_markets.csv", official_markets)

report = {
    "generated_at": TS,
    "sources": [
        {"name": "TGRAC Master_Administrative_Boundary MapServer", "url": "https://tgrac.telangana.gov.in/arcgis/rest/services/Master_Administrative_Folder/Master_Administrative_Boundary/MapServer", "status": "VERIFIED_GOVERNMENT"},
        {"name": "AGMARKNET via data.gov.in", "url": "https://api.data.gov.in/resource/9ef84268-d588-465a-a308-a864a43d0070", "status": "VERIFIED_PRICE_FEED"},
        {"name": "OpenStreetMap Nominatim (market locality points)", "url": "https://nominatim.openstreetmap.org", "status": "SECONDARY_APPROXIMATE"},
    ],
    "counts": {
        "states": len(states),
        "districts_verified": len(districts),
        "districts_with_telugu": sum(1 for d in districts if d["district_telugu"]),
        "districts_with_coords": sum(1 for d in districts if d["latitude"] is not None),
        "mandals_verified": len(mandals),
        "mandals_with_telugu": sum(1 for m in mandals if m["mandal_telugu"]),
        "mandals_with_coords": sum(1 for m in mandals if m["latitude"] is not None),
        "villages_verified": len(villages),
        "villages_with_telugu": telugu_v_count,
        "villages_with_lgd_code": sum(1 for v in villages if v["village_code"]),
        "official_markets_observed_today": len(official_markets),
        "official_markets_with_coords": sum(1 for m in official_markets if m["latitude"] is not None),
        "orphan_mandals": len(orphan_mandals),
        "orphan_villages": len(orphan_villages),
        "duplicate_village_codes_disambiguated": dup_codes,
    },
    "missing_data_notes": [
        "Sub-village hamlets/settlements are not included in TGRAC Layer 5 (revenue villages only). Zero settlement names were fabricated.",
        f"{len(orphan_villages)} village records could not be automatically linked to a parent mandal (saved in missing_data_report.json for manual review).",
        f"{sum(1 for m in official_markets if m['latitude'] is None)} of {len(official_markets)} AGMARKNET markets await coordinate geocoding (kept null rather than fabricated).",
        "Village coordinates currently use parent mandal polygon bbox centroids (labelled APPROX_MANDAL_CENTROID) because Layer 5 polygon download exceeds single-request payload limits.",
    ],
}
(VAL / "validation_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
(VAL / "missing_data_report.json").write_text(json.dumps({"orphan_mandals": orphan_mandals, "orphan_villages": orphan_villages[:200], "orphan_villages_total": len(orphan_villages)}, indent=2, ensure_ascii=False), encoding="utf-8")

print(json.dumps(report["counts"], indent=2))
