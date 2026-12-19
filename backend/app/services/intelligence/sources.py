"""Source-based agricultural data registry and provenance tracker.

Strictly separates official/live, historical, geographic, and synthetic simulation sources.
Never labels simulated records as live government data.
"""
from __future__ import annotations
import json
from datetime import datetime, timezone
from ... import config
from ...db import db
from .db_schema import init_intelligence_tables

DEFAULT_SOURCES = [
    {
        "source_id": "agmarknet_datagovin",
        "source_name": "AGMARKNET via data.gov.in",
        "source_type": "official_live",
        "official_url": "https://data.gov.in/resource/current-daily-price-various-commodities-various-markets-mandi",
        "method": "REST JSON API (resource 9ef84268-d588-465a-a308-a864a43d0070)",
        "datasets": ["daily_mandi_prices", "market_directory", "commodity_varieties"],
        "update_frequency": "Daily",
        "auth_required": 1,
        "limitations": "Subject to API rate limits and intermittent latency; buyer capacity not reported.",
        "reliability_status": "configured" if config.DATA_GOV_IN_API_KEY else "api_key_missing",
    },
    {
        "source_id": "enam_portal",
        "source_name": "e-NAM (National Agriculture Market)",
        "source_type": "official_reference",
        "official_url": "https://enam.gov.in/",
        "method": "Public portal / trade reference (no open unauthenticated real-time API)",
        "datasets": ["apmc_integration_list", "trade_reference"],
        "update_frequency": "Daily",
        "auth_required": 1,
        "limitations": "Automated public API unavailable; tracked as reference adapter.",
        "reliability_status": "reference_only",
    },
    {
        "source_id": "ts_agri_marketing",
        "source_name": "Telangana Agricultural Marketing Department",
        "source_type": "official_reference",
        "official_url": "https://tsmarketing.in/",
        "method": "State portal / committee directory",
        "datasets": ["market_committees", "rythu_bazar_directory"],
        "update_frequency": "Periodic",
        "auth_required": 0,
        "limitations": "Portal structure varies; used alongside AGMARKNET verified feeds.",
        "reliability_status": "reference_only",
    },
    {
        "source_id": "tgrac_official",
        "source_name": "Telangana State Remote Sensing Applications Centre (TGRAC)",
        "source_type": "official_geographic",
        "official_url": "https://tgrac.telangana.gov.in/",
        "method": "Imported administrative GIS polygons & village/mandal/district tables",
        "datasets": ["districts_official", "mandals_official", "villages_official"],
        "update_frequency": "Annual / administrative updates",
        "auth_required": 0,
        "limitations": "Telangana coverage only; 192 unmatched villages documented transparently.",
        "reliability_status": "active",
    },
    {
        "source_id": "osm_nominatim",
        "source_name": "OpenStreetMap Nominatim Geocoding & POI Search",
        "source_type": "geographic_reference",
        "official_url": "https://nominatim.openstreetmap.org/",
        "method": "REST JSON API (countrycodes=in, bounded viewbox)",
        "datasets": ["all_india_geocoding", "marketplace_pois"],
        "update_frequency": "Continuous community updates",
        "auth_required": 0,
        "limitations": "Strict rate limits (1 req/sec recommended); cached locally in SQLite.",
        "reliability_status": "active",
    },
    {
        "source_id": "osrm_routing",
        "source_name": "OSRM / Road-Factor Routing",
        "source_type": "routing",
        "official_url": "https://router.project-osrm.org/",
        "method": "REST routing API with cached routes + explicit road-factor fallback",
        "datasets": ["road_distance_km", "duration_minutes"],
        "update_frequency": "On-demand cached",
        "auth_required": 0,
        "limitations": "Estimated road-factor distances are explicitly flagged is_estimated_route=true.",
        "reliability_status": "active",
    },
    {
        "source_id": "sellsmart_simulation_v1",
        "source_name": "Sell Smart AI Deterministic Simulation Dataset",
        "source_type": "synthetic_simulation",
        "official_url": None,
        "method": "Idempotent SQLite seeder (seed_multicrop.py)",
        "datasets": ["sim_markets", "sim_crop_prices", "sim_market_arrivals", "sim_market_demand", "sim_transport_vehicles"],
        "update_frequency": "Seeded / repeatable",
        "auth_required": 0,
        "limitations": "Synthetic market-planning data; strictly segregated from live AGMARKNET rows.",
        "reliability_status": "active_simulation",
    },
    {
        "source_id": "sellsmart_dynamic_simulation_v1",
        "source_name": "Sell Smart AI Dynamic All-India Simulation Engine",
        "source_type": "synthetic_simulation",
        "official_url": None,
        "method": "SHA-256 deterministic per-(market, crop, date) simulation cached in SQLite",
        "datasets": ["dynamic_markets", "dynamic_crop_prices"],
        "update_frequency": "Daily deterministic cache",
        "auth_required": 0,
        "limitations": "Synthetic simulation for locations outside static seeded market tables.",
        "reliability_status": "active_simulation",
    },
]


def seed_source_registry() -> list[dict]:
    init_intelligence_tables()
    now = datetime.now(timezone.utc).isoformat()
    with db() as c:
        for s in DEFAULT_SOURCES:
            # Refresh configured status dynamically without erasing recorded last_successful_retrieval
            existing = c.execute(
                "SELECT last_successful_retrieval FROM source_registry WHERE source_id=?",
                (s["source_id"],),
            ).fetchone()
            last_ok = existing["last_successful_retrieval"] if existing else None
            rel = ("configured" if config.DATA_GOV_IN_API_KEY else "api_key_missing") if s["source_id"] == "agmarknet_datagovin" else s["reliability_status"]
            c.execute(
                "INSERT OR REPLACE INTO source_registry VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    s["source_id"], s["source_name"], s["source_type"], s["official_url"],
                    s["method"], json.dumps(s["datasets"]), s["update_frequency"],
                    s["auth_required"], s["limitations"], last_ok, rel, now,
                ),
            )
    return list_sources()


def record_source_retrieval(source_id: str, status: str = "active") -> None:
    init_intelligence_tables()
    now = datetime.now(timezone.utc).isoformat()
    with db() as c:
        c.execute(
            "UPDATE source_registry SET last_successful_retrieval=?, reliability_status=?, updated_at=? WHERE source_id=?",
            (now, status, now, source_id),
        )


def list_sources() -> list[dict]:
    init_intelligence_tables()
    with db() as c:
        rows = [dict(r) for r in c.execute("SELECT * FROM source_registry ORDER BY source_type, source_id")]
    if not rows:
        return seed_source_registry()
    for r in rows:
        r["datasets"] = json.loads(r.pop("datasets_json"))
        r["auth_required"] = bool(r["auth_required"])
    return rows
