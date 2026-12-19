"""Market price adapter.

Official source: AGMARKNET via the data.gov.in "Current Daily Price of Various Commodities from Various Markets (Mandi)"
resource (needs DATA_GOV_IN_API_KEY). The response is validated record-by-record; nothing is invented or "repaired".

STATUS: written from the published schema and exercised ONLY against mocked responses in tests. It has NOT been
run against the live API (no key in this repo). See docs/DATA_SOURCES.md for the exact key setup + a live smoke test.

Data modes returned by get_prices():
  "official"    - records really fetched from data.gov.in (is_simulated=False)
  "simulated"   - labelled demo fixtures (is_simulated=True); used only if ALLOW_SIMULATED_FALLBACK
  "unavailable" - a key is configured but no usable official records; NO fake prices are substituted
"""
import json
import time
from datetime import datetime
import httpx
from ... import config
from ...db import db, all_markets
from .fixtures import simulated_records
from .freshness import IST

DATE_FORMATS = ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y")
# dataset documents prices as Rs per quintal; the API response carries no unit field, so this is an explicit assumption
DATASET_PRICE_UNIT = "Rs/Quintal"

_cache: dict = {"key": None, "at": 0.0, "value": None}


def clear_cache():
    _cache.update(key=None, at=0.0, value=None)


class OfficialDataError(Exception):
    """Raised with a stable machine-readable `code` (shown to users via NOTICE_TEXT)."""
    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}")
        self.code, self.detail = code, detail


NOTICE_TEXT = {
    "no_api_key": ("డేటా API కీ సెట్ చేయలేదు — డెమో ధరలు చూపిస్తున్నాము.", "No data.gov.in API key configured — showing labelled demo prices."),
    "official_auth_failed": ("data.gov.in కీ తిరస్కరించబడింది.", "data.gov.in rejected the API key (check DATA_GOV_IN_API_KEY)."),
    "official_rate_limited": ("data.gov.in పరిమితి దాటింది. కొద్దిసేపటి తర్వాత ప్రయత్నించండి.", "data.gov.in rate limit hit. Try again shortly."),
    "official_timeout": ("data.gov.in స్పందించలేదు.", "data.gov.in timed out."),
    "official_network_error": ("data.gov.in కు కనెక్ట్ కాలేదు.", "Could not reach data.gov.in."),
    "official_bad_schema": ("data.gov.in ప్రతిస్పందన ఊహించిన రూపంలో లేదు.", "data.gov.in response did not match the expected schema."),
    "official_no_matching_records": ("మా మార్కెట్ల కోసం అధికారిక రికార్డులు లేవు.", "The official feed has no tomato records for our markets."),
    "official_all_records_rejected": ("అధికారిక రికార్డులు ధృవీకరణలో విఫలమయ్యాయి.", "All official records failed validation."),
}


def notice_text(code: str | None) -> dict | None:
    if not code:
        return None
    base = code.split(":")[0]
    if base.startswith("official_http_"):
        return {"code": code, "te": "data.gov.in లోపం.", "en": f"data.gov.in returned HTTP {base.rsplit('_', 1)[-1]}."}
    te, en = NOTICE_TEXT.get(base, ("డేటా లోపం.", f"Data issue: {code}"))
    return {"code": code, "te": te, "en": en}


def _norm_keys(rec: dict) -> dict:
    return {str(k).strip().lower().replace(" ", "_"): v for k, v in rec.items()}


def _num(v):
    try:
        f = float(str(v).replace(",", "").strip())
        return f if f == f else None
    except (TypeError, ValueError):
        return None


def _text(v):
    if v is None:
        return None
    v = str(v).strip()
    return None if v in ("", "NA", "N/A", "null", "None") else v


def _date(v):
    v = _text(v)
    for f in DATE_FORMATS:
        try:
            return datetime.strptime(v, f).date().isoformat() if v else None
        except ValueError:
            pass
    return None


def parse_official(records: list[dict], markets: list[dict], commodity: str = "Tomato", state: str | None = None,
                   retrieved_at: str | None = None, diag: dict | None = None) -> list[dict]:
    """Validate and normalise official records. Rejections are counted by reason in `diag['rejected']`."""
    diag = diag if diag is not None else {}
    rej = diag.setdefault("rejected", {})
    unmatched = diag.setdefault("unmatched_markets", set())
    reject = lambda why: rej.__setitem__(why, rej.get(why, 0) + 1)
    by_name = {m["agmarknet_market_name"].strip().lower(): m for m in markets}
    retrieved_at = retrieved_at or datetime.now(IST).isoformat()
    best: dict = {}
    for raw in records:
        if not isinstance(raw, dict):
            reject("not_an_object"); continue
        r = _norm_keys(raw)
        name = _text(r.get("market"))
        if not name:
            reject("missing_market"); continue
        m = by_name.get(name.lower())
        if not m:
            unmatched.add(name); continue  # a market we do not track: not an error, just not ours
        if (_text(r.get("commodity")) or "").lower() != commodity.lower():
            reject("wrong_commodity"); continue
        st = _text(r.get("state"))
        if state and st and st.lower() != state.lower():
            reject("wrong_state"); continue
        reported = _date(r.get("arrival_date") or r.get("reported_date"))
        if not reported:
            reject("missing_or_bad_date"); continue
        modal, mn, mx = _num(r.get("modal_price")), _num(r.get("min_price")), _num(r.get("max_price"))
        if modal is None or modal <= 0:
            reject("missing_or_bad_modal_price"); continue
        if (mn is not None and mn > modal) or (mx is not None and mx < modal):
            reject("price_range_inconsistent"); continue
        rec = {
            "market_id": m["market_id"], "state": st, "district": _text(r.get("district")), "market_name": name,
            "commodity": _text(r.get("commodity")), "variety": _text(r.get("variety")), "grade": _text(r.get("grade")),
            "min_price": mn, "max_price": mx, "modal_price": modal, "price_unit": DATASET_PRICE_UNIT,
            "arrival_quantity": None,  # arrivals are not used (they are not buying capacity)
            "reported_date": reported, "retrieved_at": retrieved_at, "source": "AGMARKNET via data.gov.in",
            "is_simulated": False, "_raw": raw,
        }
        k = (m["market_id"], rec["variety"], rec["grade"])
        if k in best:
            reject("duplicate_superseded")
            if best[k]["reported_date"] >= reported:
                continue
        best[k] = rec  # newest report per market/variety/grade wins
    return list(best.values())


def _is_auth_error_body(resp) -> bool:
    if resp.status_code == 200:
        return False
    try:
        err = str((resp.json() or {}).get("error", "")).lower()
    except Exception:
        return False
    return any(w in err for w in ("authoriz", "authoris", "api key", "api-key", "key not"))


def fetch_official(commodity: str, state: str, markets: list[dict], diag: dict | None = None) -> list[dict]:
    diag = diag if diag is not None else {}
    params = {"api-key": config.DATA_GOV_IN_API_KEY, "format": "json", "limit": 500,
              "filters[commodity]": commodity, "filters[state]": state}
    url = f"https://api.data.gov.in/resource/{config.AGMARKNET_RESOURCE_ID}"
    last: Exception | None = None
    resp = None
    for attempt in range(max(1, config.DATA_API_RETRIES)):
        try:
            resp = httpx.get(url, params=params, timeout=config.DATA_API_TIMEOUT_S, headers={"User-Agent": config.DATA_API_USER_AGENT})
        except httpx.TimeoutException as e:
            last = OfficialDataError("official_timeout", type(e).__name__)
        except httpx.HTTPError as e:
            last = OfficialDataError("official_network_error", type(e).__name__)
        else:
            if resp.status_code in (401, 403) or _is_auth_error_body(resp):
                # real API: invalid key -> 403 {"error":"Key not authorised"}; missing/empty key -> 400 {"error":"Authorization field missing"}
                raise OfficialDataError("official_auth_failed", str(resp.status_code))
            if resp.status_code == 429:
                raise OfficialDataError("official_rate_limited", "429")
            if resp.status_code >= 500:
                last = OfficialDataError(f"official_http_{resp.status_code}", "")
            elif resp.status_code != 200:
                raise OfficialDataError(f"official_http_{resp.status_code}", "")
            else:
                last = None
                break
        time.sleep(0.2 * (attempt + 1))
    if last is not None:
        raise last
    try:
        body = resp.json()
    except ValueError as e:
        raise OfficialDataError("official_bad_schema", "not JSON") from e
    if not isinstance(body, dict):
        raise OfficialDataError("official_bad_schema", "top level is not an object")
    if body.get("error") and "records" not in body:
        raise OfficialDataError("official_auth_failed", str(body.get("error"))[:80])
    recs = body.get("records")
    if not isinstance(recs, list):
        raise OfficialDataError("official_bad_schema", "no 'records' list")
    diag["fetched"] = len(recs)
    diag["api_total"] = body.get("total")
    if isinstance(body.get("total"), int) and body["total"] > len(recs):
        diag["truncated"] = True  # more rows exist than the one page we asked for
    out = parse_official(recs, markets, commodity, state, diag=diag)
    if recs and not out:
        n_rej = sum(diag.get("rejected", {}).values())
        raise OfficialDataError("official_all_records_rejected" if n_rej else "official_no_matching_records", "")
    if not recs:
        raise OfficialDataError("official_no_matching_records", "empty page")
    return out


def _store(recs: list[dict]) -> None:
    with db() as c:
        for r in recs:
            c.execute("""INSERT OR IGNORE INTO market_prices(market_id,state,district,market_name,commodity,variety,grade,
                min_price,max_price,modal_price,price_unit,arrival_quantity,reported_date,retrieved_at,source,
                is_simulated,raw) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (r["market_id"], r["state"], r["district"], r["market_name"], r["commodity"], r["variety"], r["grade"],
                 r["min_price"], r["max_price"], r["modal_price"], r["price_unit"], r["arrival_quantity"],
                 r["reported_date"], r["retrieved_at"], r["source"], int(r["is_simulated"]),
                 json.dumps(r.get("_raw"))))


def get_prices(commodity: str = "Tomato", state: str = "Telangana") -> dict:
    """{records, mode, notice(code|None), notice_text, diagnostics}. Official and simulated are never mixed."""
    markets = all_markets()
    diag: dict = {}
    notice, recs, mode = None, [], "unavailable"
    if config.DATA_GOV_IN_API_KEY:
        ckey = (commodity, state)
        if _cache["key"] == ckey and time.time() - _cache["at"] < config.PRICE_CACHE_SECONDS and _cache["value"]:
            return _cache["value"]
        try:
            recs = fetch_official(commodity, state, markets, diag)
            mode = "official"
        except OfficialDataError as e:
            notice = e.code if not e.detail else f"{e.code}: {e.detail}"
        except Exception as e:  # never let an adapter bug take the API down
            notice = f"official_bad_schema: {type(e).__name__}"
    else:
        notice = "no_api_key"
    if mode != "official":
        if config.ALLOW_SIMULATED_FALLBACK:
            recs, mode = simulated_records(markets), "simulated"
        else:
            recs, mode = [], "unavailable"
    if recs:
        _store(recs)
    for r in recs:
        r.pop("_raw", None)
    diag["unmatched_markets"] = sorted(diag.get("unmatched_markets", []))
    out = {"records": recs, "mode": mode, "notice": notice, "notice_text": notice_text(notice), "diagnostics": diag}
    if mode == "official":
        _cache.update(key=(commodity, state), at=time.time(), value=out)
    return out
