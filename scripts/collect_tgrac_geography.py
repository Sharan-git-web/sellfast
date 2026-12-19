import json, time, httpx
from pathlib import Path

OUT_RAW = Path("data/raw")
OUT_PROC = Path("data/processed")
OUT_EXP = Path("data/exports")
BASE = "https://tgrac.telangana.gov.in/arcgis/rest/services/Master_Administrative_Folder/Master_Administrative_Boundary/MapServer"
HEADERS = {"User-Agent": "SellSmartAI-agri-research/0.1"}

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

def rings_to_geojson_geom(geom):
    if not geom or "rings" not in geom:
        return None
    # Simple Polygon / MultiPolygon conversion preserving EPSG:4326 rings
    rings = geom["rings"]
    if len(rings) == 1:
        return {"type": "Polygon", "coordinates": rings}
    return {"type": "MultiPolygon", "coordinates": [[r] for r in rings]}

def fetch_all(layer_id, out_fields, return_geom=False, precision=4, page_size=1000, max_pages=20, extra_params=None):
    all_feats = []
    offset = 0
    for page in range(max_pages):
        params = {
            "where": "1=1",
            "outFields": out_fields,
            "returnGeometry": "true" if return_geom else "false",
            "outSR": "4326",
            "resultOffset": offset,
            "resultRecordCount": page_size,
            "f": "json",
        }
        if return_geom:
            params["geometryPrecision"] = str(precision)
            params["maxAllowableOffset"] = "0.005" if layer_id == 2 else "0.01"
        if extra_params:
            params.update(extra_params)
        r = httpx.get(f"{BASE}/{layer_id}/query", params=params, timeout=90, headers=HEADERS)
        r.raise_for_status()
        j = r.json()
        if "error" in j:
            raise RuntimeError(f"TGRAC error layer {layer_id}: {j['error']}")
        feats = j.get("features", [])
        if not feats:
            break
        all_feats.extend(feats)
        print(f"  layer {layer_id} offset={offset} got={len(feats)} total={len(all_feats)}", flush=True)
        if len(feats) < page_size and not j.get("exceededTransferLimit"):
            break
        offset += len(feats)
        time.sleep(0.25)
    return all_feats

print("1) Fetching 33 Districts (with real EPSG:4326 boundary polygons)...")
d_fields = "OBJECTID,State_Code,District_LGD_Code,Census_2011_Code,DCODE,District,District_Telugu,Zone_,Population,Area_SqKm,Abbrevation"
d_feats = fetch_all(2, d_fields, return_geom=True, precision=4, page_size=100)
(OUT_RAW / "tgrac_districts_raw.json").write_text(json.dumps(d_feats, ensure_ascii=False), encoding="utf-8")

# Save real District Boundaries GeoJSON
gj_features = []
for f in d_feats:
    a = f["attributes"]
    lat, lng = bbox_centroid(f.get("geometry"))
    g = rings_to_geojson_geom(f.get("geometry"))
    if g:
        gj_features.append({
            "type": "Feature",
            "properties": {
                "district_lgd_code": a.get("District_LGD_Code"),
                "district_name": (a.get("District") or "").strip(),
                "district_telugu": (a.get("District_Telugu") or "").strip(),
                "census_2011_code": (a.get("Census_2011_Code") or "").strip(),
                "area_sqkm": (str(a.get("Area_SqKm") or "")).strip(),
                "population": (str(a.get("Population") or "")).strip(),
                "centroid_lat": lat,
                "centroid_lng": lng,
                "source": "TGRAC Master_Administrative_Boundary Layer 2",
                "verification_status": "VERIFIED_GOVERNMENT",
            },
            "geometry": g,
        })
(OUT_EXP / "telangana_districts_official.geojson").write_text(
    json.dumps({"type": "FeatureCollection", "name": "telangana_districts_official", "crs": {"type": "name", "properties": {"name": "EPSG:4326"}}, "features": gj_features}, ensure_ascii=False),
    encoding="utf-8",
)
print(f"   Saved {len(gj_features)} official district polygons!")

print("2) Fetching 621 Mandals (with centroid coords)...")
m_fields = "OBJECTID,State_Code,District_LGD_Code,District,District_Telugu,Mandal,Mandal_Telugu,Mandal_Type,Revenue_Division,DCODE,Census_2011_Code,Sum_of_TOT_P,Sum_of_No_HH"
m_feats = fetch_all(4, m_fields, return_geom=True, precision=3, page_size=1000, max_pages=5)
(OUT_RAW / "tgrac_mandals_raw.json").write_text(json.dumps(m_feats, ensure_ascii=False), encoding="utf-8")
print(f"   Saved {len(m_feats)} official mandals!")

print("3) Fetching 10,923 Revenue Villages (attributes + official codes + Telugu names)...")
v_fields = "OBJECTID,District_Code,District,Subdistrict_Code,Subdistrict_Name,Mandal,Village_Code,Village,Village_Name_,Village_Namet_,Village_Status,Revenue_Division,Census_2011_Code,TOT_P,No_HH,Class,ULB"
v_feats = fetch_all(5, v_fields, return_geom=False, page_size=1000, max_pages=20)
(OUT_RAW / "tgrac_villages_raw.json").write_text(json.dumps(v_feats, ensure_ascii=False), encoding="utf-8")
print(f"   Saved {len(v_feats)} official revenue villages!")
