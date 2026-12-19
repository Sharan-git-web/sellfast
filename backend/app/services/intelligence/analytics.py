"""Price Intelligence, Demand/Arrival Intelligence, Risk Analysis & Data Quality Validation.

Strict guarantees:
- Only computes 7/15/30-day averages from actual DB observations (never fabricates history).
- Strictly keeps `simulation` and `official` modes separated.
- Explicitly reports `buyer_availability: "unknown"` when not reported by source.
- Never silently alters financial records during validation.
- Never invents weather, strike, or road-closure claims.
"""
from __future__ import annotations
import json
import math
import statistics
import uuid
from datetime import datetime, timedelta, timezone
from typing import Literal
from ...db import db
from .db_schema import init_intelligence_tables


# ---------------------------------------------------------------------------
# Phase 6: Price Intelligence Agent
# ---------------------------------------------------------------------------
def analyze_price_intelligence(
    crop_id: str,
    mode: Literal["simulation", "official"] = "simulation",
    market_id: str | None = None,
) -> dict:
    """Compute price averages (7/15/30d), volatility, movement, spreads, and anomalies."""
    if mode == "official":
        with db() as c:
            sql = "SELECT market_id, market_name, modal_price, min_price, max_price, reported_date, source FROM market_prices WHERE LOWER(commodity) LIKE ? AND is_simulated=0"
            params: list = [f"%{crop_id.replace('_', ' ').lower()}%"]
            if market_id:
                sql += " AND market_id=?"
                params.append(market_id)
            sql += " ORDER BY reported_date DESC"
            rows = [dict(r) for r in c.execute(sql, params)]
        source_label = "AGMARKNET via data.gov.in"
    else:
        with db() as c:
            sql = """SELECT p.market_id, COALESCE(m.market_name, p.market_id) AS market_name,
                            p.modal_price, p.min_price, p.max_price, p.reported_date, p.source
                     FROM sim_crop_prices p
                     LEFT JOIN sim_markets m ON m.market_id = p.market_id
                     WHERE LOWER(p.crop_id)=LOWER(?)"""
            params = [crop_id]
            if market_id:
                sql += " AND p.market_id=?"
                params.append(market_id)
            sql += " ORDER BY p.reported_date DESC"
            rows = [dict(r) for r in c.execute(sql, params)]
        source_label = "SELLSMART_SIMULATION_V1"

    if not rows:
        return {
            "crop_id": crop_id,
            "mode": mode,
            "source": source_label,
            "status": "insufficient_data",
            "observation_count": 0,
            "distinct_dates": 0,
            "current_modal_avg": None,
            "min_price": None,
            "max_price": None,
            "avg_7d": None,
            "avg_15d": None,
            "avg_30d": None,
            "price_change_pct": None,
            "volatility_pct": None,
            "trend": "insufficient_data",
            "improving_markets": [],
            "declining_markets": [],
            "cross_market_spread": None,
            "unusual_movements": [],
            "note": "No observations available for this crop in the selected mode.",
        }

    # Group by date for chronological series
    by_date: dict[str, list[float]] = {}
    by_market: dict[str, list[dict]] = {}
    for r in rows:
        mp = r.get("modal_price")
        if mp is None or mp <= 0:
            continue
        dt = (r.get("reported_date") or "")[:10]
        if dt:
            by_date.setdefault(dt, []).append(float(mp))
        by_market.setdefault(r["market_id"], []).append(r)

    dates_sorted = sorted(by_date.keys(), reverse=True)
    if not dates_sorted:
        return {"crop_id": crop_id, "mode": mode, "status": "insufficient_data", "observation_count": len(rows)}

    latest_date = dates_sorted[0]
    latest_dt_obj = datetime.fromisoformat(latest_date).date()
    latest_vals = by_date[latest_date]

    def _window_avg(days: int) -> float | None:
        cutoff = (latest_dt_obj - timedelta(days=days - 1)).isoformat()
        vals = [v for dt, vs in by_date.items() if dt >= cutoff for v in vs]
        return round(statistics.mean(vals), 2) if vals else None

    all_modals = [float(r["modal_price"]) for r in rows if r.get("modal_price") and r["modal_price"] > 0]
    all_mins = [float(r["min_price"]) for r in rows if r.get("min_price") is not None]
    all_maxs = [float(r["max_price"]) for r in rows if r.get("max_price") is not None]
    mean_all = statistics.mean(all_modals)
    stdev_all = statistics.pstdev(all_modals) if len(all_modals) >= 2 else 0.0
    volatility_pct = round(stdev_all / mean_all * 100.0, 2) if mean_all > 0 else None

    # Price change between latest and oldest available date
    pct_change = None
    trend = "insufficient_data"
    if len(dates_sorted) >= 2:
        newest_avg = statistics.mean(by_date[dates_sorted[0]])
        oldest_avg = statistics.mean(by_date[dates_sorted[-1]])
        if oldest_avg > 0:
            pct_change = round((newest_avg - oldest_avg) / oldest_avg * 100.0, 2)
            trend = "improving" if pct_change > 2.0 else ("declining" if pct_change < -2.0 else "stable")

    # Market-level improving/declining & anomaly detection (>20% jump or |z| >= 2.0)
    improving, declining, anomalies = [], [], []
    for mid, mrows in by_market.items():
        mrows_sorted = sorted(mrows, key=lambda x: x.get("reported_date") or "")
        if len(mrows_sorted) >= 2:
            p_old = float(mrows_sorted[0]["modal_price"])
            p_new = float(mrows_sorted[-1]["modal_price"])
            if p_old > 0:
                delta_pct = round((p_new - p_old) / p_old * 100.0, 2)
                entry = {"market_id": mid, "market_name": mrows_sorted[-1]["market_name"], "from_price": p_old, "to_price": p_new, "change_pct": delta_pct}
                if delta_pct >= 2.0:
                    improving.append(entry)
                elif delta_pct <= -2.0:
                    declining.append(entry)
                if abs(delta_pct) >= 20.0:
                    anomalies.append({**entry, "reason": "large_period_move"})
        # Cross-sectional z-score check on latest observation
        if stdev_all > 0:
            latest_m = mrows_sorted[-1]
            z = (float(latest_m["modal_price"]) - mean_all) / stdev_all
            if abs(z) >= 2.0:
                anomalies.append({
                    "market_id": mid,
                    "market_name": latest_m["market_name"],
                    "modal_price": float(latest_m["modal_price"]),
                    "z_score": round(z, 2),
                    "reason": "statistical_outlier",
                })

    spread = None
    if len(latest_vals) >= 2:
        spread = {
            "lowest_modal": round(min(latest_vals), 2),
            "highest_modal": round(max(latest_vals), 2),
            "difference": round(max(latest_vals) - min(latest_vals), 2),
            "spread_pct": round((max(latest_vals) - min(latest_vals)) / min(latest_vals) * 100.0, 2) if min(latest_vals) > 0 else None,
        }

    return {
        "crop_id": crop_id,
        "mode": mode,
        "source": source_label,
        "is_simulated": mode != "official",
        "status": "ok",
        "latest_date": latest_date,
        "observation_count": len(rows),
        "distinct_dates": len(dates_sorted),
        "current_modal_avg": round(statistics.mean(latest_vals), 2),
        "min_price": round(min(all_mins), 2) if all_mins else round(min(all_modals), 2),
        "max_price": round(max(all_maxs), 2) if all_maxs else round(max(all_modals), 2),
        "avg_7d": _window_avg(7) if len(dates_sorted) >= 1 else None,
        "avg_15d": _window_avg(15) if len(dates_sorted) >= 1 else None,
        "avg_30d": _window_avg(30) if len(dates_sorted) >= 1 else None,
        "price_change_pct": pct_change,
        "volatility_pct": volatility_pct,
        "trend": trend,
        "improving_markets": sorted(improving, key=lambda x: -x["change_pct"])[:5],
        "declining_markets": sorted(declining, key=lambda x: x["change_pct"])[:5],
        "cross_market_spread": spread,
        "unusual_movements": anomalies[:10],
        "series": [{"date": dt, "avg_modal": round(statistics.mean(by_date[dt]), 2), "observations": len(by_date[dt])} for dt in sorted(dates_sorted)],
    }


# ---------------------------------------------------------------------------
# Phase 7: Demand & Market Arrival Intelligence Agent
# ---------------------------------------------------------------------------
def analyze_demand_intelligence(crop_id: str, market_id: str | None = None) -> dict:
    with db() as c:
        a_sql = """SELECT a.*, COALESCE(m.market_name, a.market_id) AS market_name
                   FROM sim_market_arrivals a LEFT JOIN sim_markets m ON m.market_id=a.market_id
                   WHERE LOWER(a.crop_id)=LOWER(?)"""
        d_sql = """SELECT d.*, COALESCE(m.market_name, d.market_id) AS market_name
                   FROM sim_market_demand d LEFT JOIN sim_markets m ON m.market_id=d.market_id
                   WHERE LOWER(d.crop_id)=LOWER(?)"""
        params: list = [crop_id]
        if market_id:
            a_sql += " AND a.market_id=?"
            d_sql += " AND d.market_id=?"
            params.append(market_id)
        arrivals = [dict(r) for r in c.execute(a_sql, params)]
        demands = [dict(r) for r in c.execute(d_sql, params)]

    if not arrivals and not demands:
        return {
            "crop_id": crop_id,
            "status": "insufficient_data",
            "demand_indicator": "insufficient_data",
            "buyer_availability": "unknown",
            "guaranteed_purchase_qty": "unknown",
            "note": "Arrival/demand records unavailable; AGMARKNET prices alone do not indicate buyer capacity.",
        }

    total_arr = round(sum(float(a["arrival_quantity"]) for a in arrivals), 2)
    avg_seas = round(statistics.mean(float(a["seasonal_factor"]) for a in arrivals), 2) if arrivals else None
    high_cnt = sum(1 for d in demands if d.get("demand_level") == "high")
    low_cnt = sum(1 for d in demands if d.get("demand_level") == "low")
    indicator = "high" if high_cnt > len(demands) / 2 else ("low" if low_cnt > len(demands) / 2 else "moderate")

    return {
        "crop_id": crop_id,
        "status": "ok",
        "source": "SELLSMART_SIMULATION_V1",
        "is_simulated": True,
        "markets_covered": max(len(arrivals), len(demands)),
        "total_arrivals_quintals": total_arr,
        "avg_seasonal_factor": avg_seas,
        "demand_indicator": indicator,
        "high_demand_markets": sorted(
            [d for d in demands if d.get("demand_level") == "high"],
            key=lambda x: -float(x.get("estimated_demand_qty") or 0),
        )[:5],
        "buyer_availability": "unknown",
        "guaranteed_purchase_qty": "unknown",
        "limitations": "Demand indicators reflect synthetic arrival/demand simulation; actual buyer capacity and guaranteed purchase quantities are unknown.",
    }


# ---------------------------------------------------------------------------
# Phase 10: Risk Intelligence Agent
# ---------------------------------------------------------------------------
def evaluate_risk(
    crop: dict,
    distance_km: float | None,
    price_volatility_pct: float | None = None,
    data_age_hours: float | None = None,
    trips: int = 1,
    missing_fields: list[str] | None = None,
    is_simulated: bool = False,
) -> dict:
    """Assign Low / Moderate / High / Insufficient Information with transparent factors.

    Never makes unsupported claims about weather, road closures, strikes, or congestion.
    """
    missing = list(missing_fields or [])
    if distance_km is None or len(missing) >= 2:
        return {
            "level": "Insufficient Information",
            "score": None,
            "factors": ["Missing critical distance or cost inputs needed to quantify risk."],
            "missing_fields": missing,
            "unsupported_claims_excluded": ["weather", "road_closures", "strikes", "congestion"],
        }

    score = 0
    factors = []

    perish = (crop.get("perishability") or "").lower()
    if perish == "very_high":
        score += 3
        factors.append(f"Very high perishability ({crop.get('shelf_life_days')} days shelf life).")
    elif perish == "high":
        score += 2
        factors.append(f"High perishability ({crop.get('shelf_life_days')} days shelf life).")
    elif perish == "moderate":
        score += 1
        factors.append("Moderate perishability requiring timely transport.")

    if distance_km > 80:
        score += 2
        factors.append(f"Long haul distance ({distance_km:.1f} km) increases transit exposure and fuel cost.")
    elif distance_km > 40:
        score += 1
        factors.append(f"Moderate haul distance ({distance_km:.1f} km).")

    if trips > 1:
        score += 1
        factors.append(f"Requires {trips} vehicle trips, increasing coordination and delay risk.")

    if price_volatility_pct is not None:
        if price_volatility_pct >= 15.0:
            score += 2
            factors.append(f"Elevated price volatility ({price_volatility_pct:.1f}%).")
        elif price_volatility_pct >= 8.0:
            score += 1
            factors.append(f"Moderate price volatility ({price_volatility_pct:.1f}%).")

    if data_age_hours is not None and data_age_hours > 72:
        score += 2
        factors.append(f"Price observation is stale ({round(data_age_hours)} hours old).")
    elif is_simulated:
        score += 1
        factors.append("Prices use deterministic simulation estimates — verify live mandi rate before travelling.")

    if missing:
        score += 1
        factors.append(f"Missing inputs: {', '.join(missing)}.")

    level = "Low" if score <= 2 else ("Moderate" if score <= 5 else "High")
    return {
        "level": level,
        "score": score,
        "factors": factors or ["Inputs are fresh, perishability is manageable, and haul distance is short."],
        "missing_fields": missing,
        "unsupported_claims_excluded": ["weather", "road_closures", "strikes", "congestion"],
    }


# ---------------------------------------------------------------------------
# Phase 12: Autonomous Data Quality Monitoring Agent
# ---------------------------------------------------------------------------
def run_data_quality_audit(scope: str = "all") -> dict:
    """Audit live + simulated prices and market coordinates WITHOUT mutating source rows."""
    init_intelligence_tables()
    now = datetime.now(timezone.utc)
    issues: list[dict] = []
    counts = {"Validated": 0, "Pending Verification": 0, "Stale": 0, "Rejected": 0, "Unavailable": 0}
    total = 0

    def _flag(status: str, table: str, rid: str, reason: str, value=None):
        counts[status] += 1
        if len(issues) < 100:
            issues.append({"status": status, "table": table, "record_id": str(rid), "reason": reason, "value": value})

    with db() as c:
        # 1. Validate sim_crop_prices
        if scope in ("all", "simulation"):
            seen_keys: set[tuple] = set()
            for r in c.execute("SELECT price_id, crop_id, market_id, min_price, max_price, modal_price, price_unit, reported_date FROM sim_crop_prices"):
                total += 1
                pid = r["price_id"]
                mn, mx, md = r["min_price"], r["max_price"], r["modal_price"]
                key = (r["crop_id"], r["market_id"], r["reported_date"])
                if key in seen_keys:
                    _flag("Rejected", "sim_crop_prices", pid, "duplicate_observation", str(key))
                    continue
                seen_keys.add(key)
                if md is None or md <= 0:
                    _flag("Unavailable", "sim_crop_prices", pid, "missing_or_non_positive_modal_price", md)
                elif mn is not None and mx is not None and not (mn <= md <= mx):
                    _flag("Rejected", "sim_crop_prices", pid, "invalid_price_range", {"min": mn, "modal": md, "max": mx})
                elif "quintal" not in (r["price_unit"] or "").lower() and "kg" not in (r["price_unit"] or "").lower():
                    _flag("Rejected", "sim_crop_prices", pid, "invalid_unit", r["price_unit"])
                else:
                    counts["Validated"] += 1

        # 2. Validate official market_prices (live AGMARKNET)
        if scope in ("all", "official"):
            for r in c.execute("SELECT id, market_id, market_name, commodity, min_price, max_price, modal_price, price_unit, reported_date, retrieved_at FROM market_prices WHERE is_simulated=0"):
                total += 1
                rid = r["id"]
                mn, mx, md = r["min_price"], r["max_price"], r["modal_price"]
                if not r["market_id"]:
                    _flag("Pending Verification", "market_prices", rid, "missing_market_id", r["market_name"])
                elif md is None or md <= 0:
                    _flag("Unavailable", "market_prices", rid, "missing_modal_price", md)
                elif mn is not None and mx is not None and not (mn <= md <= mx):
                    _flag("Rejected", "market_prices", rid, "invalid_price_range", {"min": mn, "modal": md, "max": mx})
                else:
                    stale = False
                    if r["retrieved_at"]:
                        try:
                            rt = datetime.fromisoformat(r["retrieved_at"].replace("Z", "+00:00"))
                            if rt.tzinfo is None:
                                rt = rt.replace(tzinfo=timezone.utc)
                            if (now - rt).total_seconds() > 72 * 3600:
                                stale = True
                        except Exception:
                            pass
                    if stale:
                        _flag("Stale", "market_prices", rid, "older_than_72h", r["retrieved_at"])
                    else:
                        counts["Validated"] += 1

        # 3. Validate coordinates across sim_markets & dynamic_markets
        for tbl in ("sim_markets", "dynamic_markets"):
            try:
                rows = list(c.execute(f"SELECT market_id, market_name, latitude, longitude FROM {tbl}"))
            except Exception:
                continue
            for r in rows:
                total += 1
                la, lo = r["latitude"], r["longitude"]
                if la is None or lo is None or not (-90 <= la <= 90 and -180 <= lo <= 180) or math.isnan(la) or math.isnan(lo):
                    _flag("Rejected", tbl, r["market_id"], "invalid_coordinates", {"lat": la, "lng": lo})
                elif not (6.0 <= la <= 38.0 and 68.0 <= lo <= 98.0):
                    _flag("Pending Verification", tbl, r["market_id"], "outside_india_bbox", {"lat": la, "lng": lo})
                else:
                    counts["Validated"] += 1

        report = {
            "report_id": f"dq_{uuid.uuid4().hex[:12]}",
            "scope": scope,
            "total_checked": total,
            "validated_count": counts["Validated"],
            "pending_count": counts["Pending Verification"],
            "stale_count": counts["Stale"],
            "rejected_count": counts["Rejected"],
            "unavailable_count": counts["Unavailable"],
            "issues_sample": issues,
            "created_at": now.isoformat(),
            "mutated_source_records": False,
        }
        c.execute(
            "INSERT INTO data_quality_reports VALUES (?,?,?,?,?,?,?,?,?,?)",
            (
                report["report_id"], report["scope"], report["total_checked"],
                report["validated_count"], report["pending_count"], report["stale_count"],
                report["rejected_count"], report["unavailable_count"],
                json.dumps(issues), report["created_at"],
            ),
        )
    return report


def latest_data_quality_report() -> dict | None:
    init_intelligence_tables()
    with db() as c:
        row = c.execute("SELECT * FROM data_quality_reports ORDER BY created_at DESC LIMIT 1").fetchone()
    if not row:
        return None
    d = dict(row)
    d["issues_sample"] = json.loads(d.pop("issues_json"))
    return d
