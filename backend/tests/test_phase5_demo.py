"""Phase 5: demo-profile config and the four-record Telangana tomato comparability facts."""
import json
from collections import Counter
from pathlib import Path
from fastapi.testclient import TestClient
from app.main import app

ROOT = Path(__file__).resolve().parents[2]
FX = Path(__file__).parent / "fixtures" / "real_agmarknet_2026-12-19.json"


def test_render_yaml_demo_profile_is_safe():
    y = (ROOT / "render.yaml").read_text()
    assert "autoDeploy: false" in y
    assert "plan: free" in y
    # key and CORS origin are never in the file, only set in the dashboard
    for k in ("DATA_GOV_IN_API_KEY", "CORS_ORIGINS", "SARVAM_API_KEY"):
        i = y.index(k)
        assert "sync: false" in y[i:i + 120]
    assert 'value: "*"' not in y


def test_ready_reports_demo_flag_as_boolean():
    r = TestClient(app).get("/health/ready")
    assert r.status_code == 200
    assert isinstance(r.json()["demo_allow_unverified"], bool)


def test_recorded_telangana_tomato_rows_are_not_mutually_comparable():
    rows = json.loads(FX.read_text())["telangana_tomato"]
    assert len(rows) == 4
    combos = Counter((r["variety"], r["grade"]) for r in rows)
    # every (variety, grade) group is a singleton -> strict matching leaves no group of 2+
    assert max(combos.values()) == 1
