import os, tempfile
# One isolated DB for the whole test session (set before app.main is imported anywhere).
os.environ["SQLITE_PATH"] = os.path.join(tempfile.mkdtemp(), "test.db")
os.environ["DATA_GOV_IN_API_KEY"] = ""
os.environ["SARVAM_API_KEY"] = ""


import pytest


@pytest.fixture(autouse=True)
def _reset_state():
    """Fresh limiter + price cache for every test."""
    from app.ratelimit import limiter
    from app.services.market_data import adapter
    limiter.reset(); adapter.clear_cache()
    yield
    limiter.reset(); adapter.clear_cache()
