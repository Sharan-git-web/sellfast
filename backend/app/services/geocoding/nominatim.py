import httpx
from ... import config


def resolve(query: str, limit: int = 3) -> dict:
    """Candidate places for a village/PIN. Returns status 'ok' | 'not_found' | 'unavailable'."""
    try:
        r = httpx.get("https://nominatim.openstreetmap.org/search",
                      params={"q": query, "format": "jsonv2", "limit": limit, "countrycodes": "in",
                              "accept-language": "en,te,hi"},
                      headers={"User-Agent": config.GEO_USER_AGENT}, timeout=10)
        r.raise_for_status()
        cands = [{"display_name": x["display_name"], "latitude": float(x["lat"]), "longitude": float(x["lon"])}
                 for x in r.json()]
    except Exception as e:
        return {"status": "unavailable", "candidates": [], "error": type(e).__name__}
    return {"status": "ok" if cands else "not_found", "candidates": cands, "error": None}


def reverse(latitude: float, longitude: float, language: str = "en") -> dict:
    """Place name for device coordinates. Returns status 'ok' | 'not_found' | 'unavailable'."""
    try:
        r = httpx.get("https://nominatim.openstreetmap.org/reverse",
                      params={"lat": latitude, "lon": longitude, "format": "jsonv2", "zoom": 14,
                              "accept-language": f"{language},en"},
                      headers={"User-Agent": config.GEO_USER_AGENT}, timeout=10)
        r.raise_for_status()
        x = r.json()
        a = x.get("address") or {}
        name = next((a[k] for k in ("village", "town", "suburb", "city", "municipality", "county", "state_district") if a.get(k)), None)
    except Exception as e:
        return {"status": "unavailable", "error": type(e).__name__}
    if not name:
        return {"status": "not_found", "error": None}
    iso = a.get("ISO3166-2-lvl4", "")
    region = iso.split("-")[-1] if iso.startswith("IN-") else a.get("state")
    return {"status": "ok", "name": name, "label": f"{name}, {region}" if region else name,
            "display_name": x.get("display_name", name), "error": None}
