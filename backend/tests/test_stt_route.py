"""/api/stt end to end with a fake provider (no Sarvam call). Guards the base64 decode path."""
import base64
from fastapi.testclient import TestClient
from app.api import routes
from app.main import app


class _Fake:
    name = "fake"

    def available(self):
        return True

    def transcribe(self, audio, mime, language):
        assert audio == b"a" * 500
        return "టమాటా"


def test_stt_decodes_valid_audio_and_rejects_bad_base64(monkeypatch):
    monkeypatch.setattr(routes, "get_stt_provider", lambda: _Fake())
    with TestClient(app) as c:
        ok = c.post("/api/stt", json={"audio_base64": base64.b64encode(b"a" * 500).decode(), "mime": "audio/webm"})
        assert ok.status_code == 200 and ok.json()["transcript"] == "టమాటా"
        bad = c.post("/api/stt", json={"audio_base64": "not base64 !!!!!!!!!!!!"})
        assert bad.status_code == 400
