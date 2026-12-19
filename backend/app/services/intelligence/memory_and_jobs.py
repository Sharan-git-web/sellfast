"""Persistent Farmer Memory & Scheduled/On-Demand Background Automation Jobs."""
from __future__ import annotations
import json
import time
import uuid
from datetime import datetime, timezone
from ... import config
from ...db import db
from .db_schema import init_intelligence_tables
from .analytics import run_data_quality_audit, analyze_price_intelligence
from .sources import seed_source_registry, record_source_retrieval


# ---------------------------------------------------------------------------
# Phase 11: Farmer Memory & Personalization
# ---------------------------------------------------------------------------
def get_preferences(owner_id: str) -> dict | None:
    init_intelligence_tables()
    with db() as c:
        row = c.execute("SELECT * FROM farmer_preferences WHERE owner_id=?", (owner_id,)).fetchone()
    if not row:
        return None
    d = dict(row)
    d["frequent_crops"] = json.loads(d.pop("frequent_crops_json"))
    d["saved_markets"] = json.loads(d.pop("saved_markets_json"))
    d["consent_granted"] = bool(d["consent_granted"])
    return d


def upsert_preferences(owner_id: str, patch: dict) -> dict:
    init_intelligence_tables()
    existing = get_preferences(owner_id) or {
        "owner_id": owner_id,
        "preferred_language": "en",
        "frequent_location": None,
        "frequent_lat": None,
        "frequent_lng": None,
        "frequent_crops": [],
        "typical_quantity_kg": None,
        "preferred_vehicle_id": None,
        "saved_markets": [],
        "consent_granted": True,
    }
    merged = {**existing}
    for k in (
        "preferred_language", "frequent_location", "frequent_lat", "frequent_lng",
        "frequent_crops", "typical_quantity_kg", "preferred_vehicle_id", "saved_markets", "consent_granted",
    ):
        if k in patch and patch[k] is not None:
            merged[k] = patch[k]
    now = datetime.now(timezone.utc).isoformat()
    with db() as c:
        c.execute(
            "INSERT OR REPLACE INTO farmer_preferences VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (
                owner_id,
                merged["preferred_language"],
                merged["frequent_location"],
                merged["frequent_lat"],
                merged["frequent_lng"],
                json.dumps(list(dict.fromkeys(merged["frequent_crops"]))[:10]),
                merged["typical_quantity_kg"],
                merged["preferred_vehicle_id"],
                json.dumps(list(dict.fromkeys(merged["saved_markets"]))[:10]),
                1 if merged["consent_granted"] else 0,
                now,
            ),
        )
    return get_preferences(owner_id)


def record_farmer_interaction(
    owner_id: str | None,
    crop_id: str | None = None,
    location: str | None = None,
    lat: float | None = None,
    lng: float | None = None,
    qty_kg: float | None = None,
    vehicle_id: str | None = None,
    language: str | None = None,
) -> None:
    if not owner_id:
        return
    existing = get_preferences(owner_id)
    if existing and not existing.get("consent_granted", True):
        return
    crops = list((existing or {}).get("frequent_crops") or [])
    if crop_id:
        crops = [crop_id] + [c for c in crops if c != crop_id]
    patch = {
        "frequent_crops": crops[:10],
        "preferred_language": language or (existing or {}).get("preferred_language", "en"),
        "frequent_location": location or (existing or {}).get("frequent_location"),
        "frequent_lat": lat if lat is not None else (existing or {}).get("frequent_lat"),
        "frequent_lng": lng if lng is not None else (existing or {}).get("frequent_lng"),
        "typical_quantity_kg": qty_kg if qty_kg is not None else (existing or {}).get("typical_quantity_kg"),
        "preferred_vehicle_id": vehicle_id or (existing or {}).get("preferred_vehicle_id"),
    }
    upsert_preferences(owner_id, patch)


def clear_preferences(owner_id: str) -> bool:
    init_intelligence_tables()
    with db() as c:
        cur = c.execute("DELETE FROM farmer_preferences WHERE owner_id=?", (owner_id,))
        return cur.rowcount > 0


# ---------------------------------------------------------------------------
# Phase 13: Background Automation Job Runner
# ---------------------------------------------------------------------------
def _job_validate_market_data() -> dict:
    rep = run_data_quality_audit(scope="all")
    return {
        "report_id": rep["report_id"],
        "total_checked": rep["total_checked"],
        "validated": rep["validated_count"],
        "rejected": rep["rejected_count"],
        "stale": rep["stale_count"],
    }


def _job_check_source_availability() -> dict:
    sources = seed_source_registry()
    if config.DATA_GOV_IN_API_KEY:
        record_source_retrieval("agmarknet_datagovin", status="configured")
    record_source_retrieval("sellsmart_simulation_v1", status="active_simulation")
    record_source_retrieval("sellsmart_dynamic_simulation_v1", status="active_simulation")
    return {"sources_tracked": len(sources), "agmarknet_configured": bool(config.DATA_GOV_IN_API_KEY)}


def _job_refresh_intelligence_summaries() -> dict:
    with db() as c:
        crop_cnt = c.execute("SELECT COUNT(*) FROM crops_master").fetchone()[0]
        sim_mkt_cnt = c.execute("SELECT COUNT(*) FROM sim_markets").fetchone()[0]
        sim_price_cnt = c.execute("SELECT COUNT(*) FROM sim_crop_prices").fetchone()[0]
        live_price_cnt = c.execute("SELECT COUNT(*) FROM market_prices WHERE is_simulated=0").fetchone()[0]
        dyn_mkt_cnt = c.execute("SELECT COUNT(*) FROM dynamic_markets").fetchone()[0] if c.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='dynamic_markets'"
        ).fetchone() else 0
    return {
        "crops": crop_cnt,
        "sim_markets": sim_mkt_cnt,
        "dynamic_markets": dyn_mkt_cnt,
        "sim_prices": sim_price_cnt,
        "live_official_prices": live_price_cnt,
    }


def _job_detect_unusual_price_movements() -> dict:
    with db() as c:
        crop_ids = [r[0] for r in c.execute("SELECT crop_id FROM crops_master LIMIT 60")]
    flagged = []
    for cid in crop_ids:
        pi = analyze_price_intelligence(cid, mode="simulation")
        if pi.get("unusual_movements"):
            flagged.append({"crop_id": cid, "count": len(pi["unusual_movements"])})
    return {"crops_scanned": len(crop_ids), "crops_with_anomalies": len(flagged), "details": flagged[:15]}


AVAILABLE_JOBS = {
    "validate_market_data": _job_validate_market_data,
    "check_source_availability": _job_check_source_availability,
    "refresh_intelligence_summaries": _job_refresh_intelligence_summaries,
    "detect_unusual_price_movements": _job_detect_unusual_price_movements,
}


def run_job(job_name: str) -> dict:
    init_intelligence_tables()
    if job_name not in AVAILABLE_JOBS:
        raise KeyError(f"Unknown job '{job_name}'. Available: {sorted(AVAILABLE_JOBS)}")
    jid = f"job_{uuid.uuid4().hex[:12]}"
    t0 = time.perf_counter()
    started = datetime.now(timezone.utc).isoformat()
    status = "success"
    summary: dict = {}
    err: str | None = None
    try:
        summary = AVAILABLE_JOBS[job_name]()
    except Exception as e:
        status = "failed"
        err = f"{type(e).__name__}: {e}"
    dur_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    finished = datetime.now(timezone.utc).isoformat()
    with db() as c:
        c.execute(
            "INSERT INTO job_runs VALUES (?,?,?,?,?,?,?,?)",
            (jid, job_name, status, started, finished, dur_ms, json.dumps(summary), err),
        )
    return {
        "job_id": jid,
        "job_name": job_name,
        "status": status,
        "started_at": started,
        "finished_at": finished,
        "duration_ms": dur_ms,
        "summary": summary,
        "error": err,
    }


def list_job_runs(limit: int = 25) -> dict:
    init_intelligence_tables()
    with db() as c:
        rows = [dict(r) for r in c.execute("SELECT * FROM job_runs ORDER BY started_at DESC LIMIT ?", (limit,))]
    for r in rows:
        r["summary"] = json.loads(r.pop("summary_json"))
    return {"available_jobs": sorted(AVAILABLE_JOBS), "count": len(rows), "runs": rows}
