import os, tempfile
# One isolated DB for the whole test session (set before app.main is imported anywhere).
os.environ["SQLITE_PATH"] = os.path.join(tempfile.mkdtemp(), "test.db")
os.environ["DATA_GOV_IN_API_KEY"] = ""
os.environ["SARVAM_API_KEY"] = ""
os.environ["ALLOW_SIMULATED_FALLBACK"] = "true"
os.environ["DEMO_ALLOW_UNVERIFIED"] = "true"
os.environ["CORS_ORIGINS"] = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:5174,http://127.0.0.1:5174"


import pytest


@pytest.fixture(autouse=True)
def _reset_state():
    """Fresh limiter + price cache for every test."""
    from app.ratelimit import limiter
    from app.services.market_data import adapter
    limiter.reset(); adapter.clear_cache()
    yield
    limiter.reset(); adapter.clear_cache()
