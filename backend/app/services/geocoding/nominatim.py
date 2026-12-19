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
