import os
import re
from pathlib import Path
import pytest
from app import config

ROOT = Path(__file__).resolve().parents[2]


# ---------- .env loader ----------
def test_env_loader_parses_and_never_overrides(tmp_path, monkeypatch):
    f = tmp_path / ".env"
    f.write_text('# comment\nFOO_A=1\nFOO_B = "quoted value"\nFOO_C=plain # trailing comment\nFOO_KEEP=from_file\nnot a line\n=bad\n1BAD=x\n')
    for k in ("FOO_A", "FOO_B", "FOO_C"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("FOO_KEEP", "from_host")  # host/Render env must always win
    n = config.load_env_file(f)
    assert os.environ["FOO_A"] == "1" and os.environ["FOO_B"] == "quoted value" and os.environ["FOO_C"] == "plain"
    assert os.environ["FOO_KEEP"] == "from_host" and n == 3
    for k in ("FOO_A", "FOO_B", "FOO_C"):
        monkeypatch.delenv(k, raising=False)


def test_env_loader_missing_file_is_fine(tmp_path):
    assert config.load_env_file(tmp_path / "nope.env") == 0


# ---------- repository hygiene ----------
def lines(p):
    return [l.strip() for l in (ROOT / p).read_text().splitlines()]


def test_env_files_are_git_and_docker_ignored():
    g = lines(".gitignore")
    assert ".env" in g and ".env.*" in g and "!.env.example" in g
    d = lines("backend/.dockerignore")
    assert ".env" in d and ".env.*" in d


def test_example_files_contain_placeholders_only():
    for rel in (".env.example", "frontend/.env.example"):
        text = (ROOT / rel).read_text()
        for key in ("DATA_GOV_IN_API_KEY", "SARVAM_API_KEY", "ORS_API_KEY"):
            for m in re.finditer(rf"^{key}=([^#\n]*)", text, re.M):   # ignore trailing "# comment"
                assert m.group(1).strip() == "", f"{rel}: {key} must be empty"
        assert not re.search(r"[0-9a-f]{40,}", text), f"{rel}: looks like a real key"


def test_no_secret_material_in_tracked_source():
    bad = re.compile(r"\b[0-9a-f]{50,}\b")
    for base in ("backend/app", "backend/tests", "frontend/src", "docs", "README.md", "render.yaml", "backend/Dockerfile"):
        p = ROOT / base
        files = [p] if p.is_file() else [x for x in p.rglob("*") if x.is_file() and x.suffix in (".py", ".js", ".jsx", ".md", ".json", ".yaml", ".yml", ".css", ".html")]
        for f in files:
            assert not bad.search(f.read_text(errors="ignore")), f"possible key material in {f}"


def test_frontend_reads_no_secret_env_vars():
    used = set()
    for f in (ROOT / "frontend" / "src").rglob("*.js*"):
        used |= set(re.findall(r"import\.meta\.env\.(\w+)", f.read_text()))
    assert used <= {"VITE_API_BASE"}


# ---------- Render / container config ----------
def test_dockerfile_binds_render_port_and_runs_unprivileged():
    d = (ROOT / "backend" / "Dockerfile").read_text()
    assert "--port ${PORT:-8000}" in d and "--host 0.0.0.0" in d       # Render injects PORT
    assert "USER app" in d and "APP_ENV=production" in d


def test_render_yaml_is_safe_by_default():
    y = (ROOT / "render.yaml").read_text()
    assert "plan: free" in y and "autoDeploy: false" in y
    assert re.search(r"key: DATA_GOV_IN_API_KEY\s*,?\s*sync: false", y) or "DATA_GOV_IN_API_KEY" in y and "sync: false" in y
    assert "healthCheckPath: /health" in y
    assert re.search(r"CORS_ORIGINS", y) and "*" not in re.findall(r"CORS_ORIGINS.*", y)[0]
    assert "DEMO_ALLOW_UNVERIFIED" in y
    assert not re.search(r"^\s*disk:", y, re.M)                  # disks are paid: only present commented-out
