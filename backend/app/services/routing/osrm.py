"""Road routing. OSRM public demo server (no key) or OpenRouteService if ORS_API_KEY is set.
Never falls back to straight-line distance: failure => status 'unavailable'."""
from datetime import datetime, timezone
import httpx
from ... import config
from ...db import db


def _call(o_lat, o_lng, d_lat, d_lng):
    if config.ORS_API_KEY:
        r = httpx.post("https://api.openrouteservice.org/v2/directions/driving-car",
                       json={"coordinates": [[o_lng, o_lat], [d_lng, d_lat]]},
                       headers={"Authorization": config.ORS_API_KEY}, timeout=15)
        r.raise_for_status()
        s = r.json()["routes"][0]["summary"]
        return s["distance"] / 1000, s["duration"] / 60, "openrouteservice"
    r = httpx.get(f"https://router.project-osrm.org/route/v1/driving/{o_lng},{o_lat};{d_lng},{d_lat}",
                  params={"overview": "false"}, headers={"User-Agent": config.GEO_USER_AGENT}, timeout=15)
    r.raise_for_status()
    j = r.json()
    if j.get("code") != "Ok":
        raise RuntimeError(j.get("code"))
    rt = j["routes"][0]
    return rt["distance"] / 1000, rt["duration"] / 60, "osrm-demo"


def route(o_lat, o_lng, market_id, d_lat, d_lng) -> dict:
    key = (round(o_lat, 4), round(o_lng, 4), market_id)
    with db() as c:
        row = c.execute("""SELECT * FROM route_estimates WHERE origin_lat=? AND origin_lng=? AND market_id=?
                           AND status='ok' ORDER BY id DESC LIMIT 1""", key).fetchone()
        if row:
            return {"status": "ok", "distance_km": row["distance_km"], "duration_minutes": row["duration_minutes"],
                    "provider": row["provider"], "cached": True}
    try:
        km, mins, prov = _call(o_lat, o_lng, d_lat, d_lng)
    except Exception as e:
        return {"status": "unavailable", "distance_km": None, "duration_minutes": None,
                "provider": None, "error": type(e).__name__}
    km, mins = round(km, 1), round(mins)
    with db() as c:
        c.execute("INSERT INTO route_estimates(origin_lat,origin_lng,market_id,distance_km,duration_minutes,provider,status,retrieved_at) VALUES(?,?,?,?,?,?,?,?)",
                  (*key, km, mins, prov, "ok", datetime.now(timezone.utc).isoformat()))
    return {"status": "ok", "distance_km": km, "duration_minutes": mins, "provider": prov, "cached": False}


def route_with_geometry(o_lat: float, o_lng: float, d_lat: float, d_lng: float) -> dict:
    """Fetch road distance, duration, AND GeoJSON LineString geometry for map rendering.
    Never falls back to straight-line distance."""
    try:
        if config.ORS_API_KEY:
            r = httpx.post(
                "https://api.openrouteservice.org/v2/directions/driving-car/geojson",
                json={"coordinates": [[o_lng, o_lat], [d_lng, d_lat]]},
                headers={"Authorization": config.ORS_API_KEY},
                timeout=15,
            )
            r.raise_for_status()
            feat = r.json()["features"][0]
            s = feat["properties"]["summary"]
            return {
                "status": "ok",
                "distance_km": round(s["distance"] / 1000, 1),
                "duration_minutes": round(s["duration"] / 60),
                "provider": "openrouteservice",
                "geometry": feat["geometry"],
            }
        r = httpx.get(
            f"https://router.project-osrm.org/route/v1/driving/{o_lng},{o_lat};{d_lng},{d_lat}",
            params={"overview": "full", "geometries": "geojson"},
            headers={"User-Agent": config.GEO_USER_AGENT},
            timeout=15,
        )
        r.raise_for_status()
        j = r.json()
        if j.get("code") != "Ok":
            raise RuntimeError(j.get("code"))
        rt = j["routes"][0]
        return {
            "status": "ok",
            "distance_km": round(rt["distance"] / 1000, 1),
            "duration_minutes": round(rt["duration"] / 60),
            "provider": "osrm-demo",
            "geometry": rt.get("geometry"),
        }
    except Exception as e:
        return {
            "status": "unavailable",
            "distance_km": None,
            "duration_minutes": None,
            "provider": None,
            "geometry": None,
            "error": type(e).__name__,
        }
