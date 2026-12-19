"""Live official AGMARKNET feed fetcher for Telangana agricultural markets.

Always uses the real data.gov.in API (DATA_GOV_IN_API_KEY from backend/.env).
Never substitutes simulated/fake prices on failure.
"""
from __future__ import annotations
import json
import re
import time
from datetime import datetime
import httpx
from ... import config
from ...db import db
from .freshness import IST, freshness

_live_cache: dict = {}


def clear_live_cache():
    _live_cache.clear()


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.strip().lower()).strip("_") or "market"


def _parse_date(val: str | None) -> str | None:
    if not val:
        return None
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(val.strip(), fmt).date().isoformat()
        except ValueError:
            continue
    return None


def get_live_markets() -> list[dict]:
    with db() as c:
        rows = [dict(r) for r in c.execute("SELECT * FROM live_markets ORDER BY display_name")]
    for r in rows:
        r["has_coordinates"] = r["latitude"] is not None and r["longitude"] is not None
        # SAFETY: a market is "verified" only if BOTH its physical yard location AND its feed-name link are verified.
        # These coordinates are OSM locality/town centres (see location_source), NOT surveyed yards, so they are never
        # verified here. Verification must come from evidence recorded by a human (see docs/MARKET_VERIFICATION.md).
        r["location_verified"] = False
        r["link_verified"] = True       # Exact market name observed in the official data.gov.in feed
        r["verified"] = bool(r["location_verified"] and r["link_verified"])
        r["verification_status"] = "verified" if r["verified"] else "unverified_locality_centre"
        r["coordinates_are_locality_centre"] = True
    return rows


def fetch_live_prices(commodity: str = "Tomato", state: str = "Telangana", force: bool = False) -> dict:
    """Fetch official live records from data.gov.in for all reporting markets.
    Returns {mode: 'official'|'unavailable', records: [...], updated_date, notice, count}.
    Never returns simulated/fake prices.
    """
    ckey = (commodity.strip().lower(), state.strip().lower())
    cached = _live_cache.get(ckey)
    if not force and cached and (time.time() - cached["at"]) < config.PRICE_CACHE_SECONDS:
        return cached["value"]

    if not config.DATA_GOV_IN_API_KEY:
        return {
            "mode": "unavailable",
            "records": [],
            "count": 0,
            "updated_date": None,
            "notice": "DATA_GOV_IN_API_KEY is not configured in backend/.env.",
            "source": "AGMARKNET via data.gov.in",
        }

    url = f"https://api.data.gov.in/resource/{config.AGMARKNET_RESOURCE_ID}"
    params = {
        "api-key": config.DATA_GOV_IN_API_KEY,
        "format": "json",
        "limit": 500,
        "filters[commodity]": commodity,
        "filters[state]": state,
    }
    try:
        r = httpx.get(
            url,
            params=params,
            timeout=config.DATA_API_TIMEOUT_S,
            headers={"User-Agent": config.DATA_API_USER_AGENT},
        )
        if r.status_code in (401, 403):
            return {
                "mode": "unavailable", "records": [], "count": 0, "updated_date": None,
                "notice": f"data.gov.in rejected the API key (HTTP {r.status_code}).",
                "source": "AGMARKNET via data.gov.in",
            }
        r.raise_for_status()
        body = r.json()
        raw_rows = body.get("records")
        if not isinstance(raw_rows, list):
            raise ValueError("Missing records list in data.gov.in response")
    except Exception as e:
        return {
            "mode": "unavailable", "records": [], "count": 0, "updated_date": None,
            "notice": f"Could not fetch live official prices: {type(e).__name__}.",
            "source": "AGMARKNET via data.gov.in",
        }

    by_name = {m["market_name"].strip().lower(): m for m in get_live_markets()}
    retrieved_at = datetime.now(IST).isoformat()
    updated_date = body.get("updated_date")
    records: list[dict] = []

    with db() as c:
        for raw in raw_rows:
            mname = (raw.get("market") or "").strip()
            if not mname:
                continue
            dt = _parse_date(raw.get("arrival_date"))
            modal = raw.get("modal_price")
            mn = raw.get("min_price")
            mx = raw.get("max_price")
            try:
                modal_f = float(modal)
                mn_f = float(mn) if mn is not None else modal_f
                mx_f = float(mx) if mx is not None else modal_f
            except (TypeError, ValueError):
                continue
            if not dt or modal_f <= 0 or mn_f > modal_f or mx_f < modal_f:
                continue

            meta = by_name.get(mname.lower())
            mid = meta["market_id"] if meta else _slug(mname)
            rec = {
                "market_id": mid,
                "market_name": mname,
                "display_name": meta["display_name"] if meta else mname,
                "state": (raw.get("state") or state).strip(),
                "district": (raw.get("district") or "").strip(),
                "market_type": meta["market_type"] if meta else ("Rythu Bazar" if "RBZ" in mname.upper() or "RYTHU" in mname.upper() else "APMC"),
                "commodity": (raw.get("commodity") or commodity).strip(),
                "variety": (raw.get("variety") or "Unspecified").strip(),
                "grade": (raw.get("grade") or "Unspecified").strip(),
                "min_price": mn_f,
                "max_price": mx_f,
                "modal_price": modal_f,
                "price_unit": "Rs/Quintal",
                "arrival_quantity": None,
                "reported_date": dt,
                "retrieved_at": retrieved_at,
                "updated_date": updated_date,
                "source": "AGMARKNET via data.gov.in",
                "is_simulated": False,
                "freshness": freshness(dt),
            }
            records.append(rec)
            c.execute(
                """INSERT OR REPLACE INTO market_prices
                   (market_id, state, district, market_name, commodity, variety, grade,
                    min_price, max_price, modal_price, price_unit, arrival_quantity,
                    reported_date, retrieved_at, source, is_simulated, raw)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,0,?)""",
                (
                    rec["market_id"], rec["state"], rec["district"], rec["market_name"],
                    rec["commodity"], rec["variety"], rec["grade"],
                    rec["min_price"], rec["max_price"], rec["modal_price"],
                    rec["price_unit"], None, rec["reported_date"], rec["retrieved_at"],
                    rec["source"], json.dumps(raw),
                ),
            )

    result = {
        "mode": "official" if records else "unavailable",
        "records": records,
        "count": len(records),
        "updated_date": updated_date,
        "retrieved_at": retrieved_at,
        "notice": None if records else f"No live {commodity} records reported for {state} right now.",
        "source": "AGMARKNET via data.gov.in",
        "resource_id": config.AGMARKNET_RESOURCE_ID,
    }
    if records:
        _live_cache[ckey] = {"at": time.time(), "value": result}
    return result
