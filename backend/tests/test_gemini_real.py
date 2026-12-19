"""ONE real Gemini call. Skipped unless a key is configured AND RUN_REAL_API_TESTS=1 (keeps the default suite offline/free)."""
import os
import pytest
from app import config
from app.services.ai import gemini

pytestmark = pytest.mark.skipif(not (config.GEMINI_API_KEY and os.getenv("RUN_REAL_API_TESTS") == "1"),
                                reason="needs GEMINI_API_KEY and RUN_REAL_API_TESTS=1")


def test_real_gemini_telugu_extraction():
    r = gemini.understand("te-IN", "crop", {}, "నా దగ్గర 5 క్వింటాళ్ల టమాటా ఉంది, మూడు రోజులు ఆగగలను", [])
    assert r["extracted"].get("crop") == "tomato"
    assert r["extracted"].get("quantity") == 5.0 and r["extracted"].get("unit") == "quintal"
    assert r["extracted"].get("waiting_days") == 3
    assert r["reply"] is None or any("\u0c00" <= ch <= "\u0c7f" for ch in r["reply"])   # Telugu script when a reply is kept
