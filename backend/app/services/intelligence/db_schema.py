"""Idempotent SQLite schema for autonomous intelligence, memory, traces, validation & jobs."""
from __future__ import annotations
from ...db import db

INTELLIGENCE_SCHEMA = """
CREATE TABLE IF NOT EXISTS farmer_preferences(
  owner_id TEXT PRIMARY KEY,
  preferred_language TEXT DEFAULT 'en',
  frequent_location TEXT,
  frequent_lat REAL,
  frequent_lng REAL,
  frequent_crops_json TEXT NOT NULL DEFAULT '[]',
  typical_quantity_kg REAL,
  preferred_vehicle_id TEXT,
  saved_markets_json TEXT NOT NULL DEFAULT '[]',
  consent_granted INTEGER NOT NULL DEFAULT 1,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS execution_traces(
  trace_id TEXT PRIMARY KEY,
  session_id TEXT,
  owner_id TEXT,
  query_text TEXT,
  intent TEXT,
  crop_id TEXT,
  origin_name TEXT,
  status TEXT NOT NULL,
  duration_ms REAL NOT NULL,
  steps_json TEXT NOT NULL,
  missing_info_json TEXT NOT NULL,
  failed_integrations_json TEXT NOT NULL,
  data_sources_json TEXT NOT NULL,
  output_summary_json TEXT NOT NULL,
  created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_traces_created ON execution_traces(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_traces_session ON execution_traces(session_id);

CREATE TABLE IF NOT EXISTS data_quality_reports(
  report_id TEXT PRIMARY KEY,
  scope TEXT NOT NULL,
  total_checked INTEGER NOT NULL,
  validated_count INTEGER NOT NULL,
  pending_count INTEGER NOT NULL,
  stale_count INTEGER NOT NULL,
  rejected_count INTEGER NOT NULL,
  unavailable_count INTEGER NOT NULL,
  issues_json TEXT NOT NULL,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS job_runs(
  job_id TEXT PRIMARY KEY,
  job_name TEXT NOT NULL,
  status TEXT NOT NULL,
  started_at TEXT NOT NULL,
  finished_at TEXT,
  duration_ms REAL,
  summary_json TEXT NOT NULL DEFAULT '{}',
  error TEXT
);

CREATE INDEX IF NOT EXISTS idx_job_runs_name ON job_runs(job_name, started_at DESC);

CREATE TABLE IF NOT EXISTS source_registry(
  source_id TEXT PRIMARY KEY,
  source_name TEXT NOT NULL,
  source_type TEXT NOT NULL,
  official_url TEXT,
  method TEXT NOT NULL,
  datasets_json TEXT NOT NULL,
  update_frequency TEXT,
  auth_required INTEGER NOT NULL DEFAULT 0,
  limitations TEXT,
  last_successful_retrieval TEXT,
  reliability_status TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
"""


def init_intelligence_tables() -> None:
    with db() as c:
        c.executescript(INTELLIGENCE_SCHEMA)
