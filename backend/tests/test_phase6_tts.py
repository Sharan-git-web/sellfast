"""Phase 6: Sarvam request shape (per official docs), error classification, raw-audio endpoint."""
import base64
import io
import wave
import pytest
from fastapi.testclient import TestClient
from app import config
from app.main import app
from app.services.speech import tts as tts_mod

client = TestClient(app)


def wav(n=2000):
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(22050); w.writeframes(b"\x00\x01" * n)
    return b.getvalue()


class R:
    def __init__(self, code, payload=None):
        self.status_code, self._p = code, payload
    def json(self):
        if self._p is None: raise ValueError
        return self._p


def mp3(n=600):
    # ID3v2 header + an MPEG-1 Layer III frame sync, then padding: structurally recognisable as MP3
    return b"ID3\x04\x00\x00\x00\x00\x00\x00" + b"\xff\xfb\x90\x00" + b"\x00" * n


@pytest.fixture(autouse=True)
def key(monkeypatch):
    monkeypatch.setattr(config, "SARVAM_API_KEY", "test-key-not-real")
    monkeypatch.setattr(config, "SARVAM_TTS_CODEC", "wav")  # legacy tests below use WAV; MP3 tests set it explicitly


def test_request_uses_documented_field_names(monkeypatch):
    sent = {}
    def spy(url, json=None, headers=None, timeout=None):
        sent.update(url=url, body=json, headers=headers); return R(200, {"audios": [base64.b64encode(wav()).decode()]})
    monkeypatch.setattr(tts_mod.httpx, "post", spy)
    audio, mime = tts_mod.SarvamTTS().synthesize("నమస్కారం", "te-IN")
    b = sent["body"]
    assert sent["url"] == "https://api.sarvam.ai/text-to-speech"
    assert b["language_code"] == "te-IN" and "target_language_code" not in b   # regression: old wrong field
    assert b["model"] in ("bulbul:v4-flash", "bulbul:v3") and b["output_audio_codec"] == "wav"
    assert 0.5 <= b["pace"] <= 2.0 and len(b["text"]) <= 2500
    assert sent["headers"] == {"api-subscription-key": "test-key-not-real"}
    assert mime == "audio/wav" and audio[:4] == b"RIFF"


@pytest.mark.parametrize("code,hint", [(403, "key_rejected_or_no_tts_access"), (402, "no_credits"), (400, "bad_request"), (429, "rate_limited"), (500, "upstream_error")])
def test_upstream_errors_are_classified(monkeypatch, code, hint):
    monkeypatch.setattr(tts_mod.httpx, "post", lambda *a, **k: R(code, {"error": {"code": "x", "message": "boom"}}))
    r = client.post("/api/tts", json={"text": "నమస్కారం"})
    assert r.status_code == 502 and hint in r.json()["detail"]
    assert "test-key-not-real" not in r.text


def test_empty_or_non_wav_audio_is_a_failure_not_success(monkeypatch):
    monkeypatch.setattr(tts_mod.httpx, "post", lambda *a, **k: R(200, {"audios": [""]}))
    assert client.post("/api/tts", json={"text": "a"}).status_code == 502
    monkeypatch.setattr(tts_mod.httpx, "post", lambda *a, **k: R(200, {"audios": [base64.b64encode(b"x" * 500).decode()]}))
    r = client.post("/api/tts", json={"text": "a"})
    assert r.status_code == 502 and "not WAV" in r.json()["detail"]


def test_endpoint_returns_raw_audio_bytes(monkeypatch):
    w = wav()
    monkeypatch.setattr(tts_mod.httpx, "post", lambda *a, **k: R(200, {"audios": [base64.b64encode(w).decode()]}))
    r = client.post("/api/tts", json={"text": "నమస్కారం"})
    assert r.status_code == 200 and r.headers["content-type"] == "audio/wav" and r.content == w
    assert r.headers["cache-control"] == "no-store"


def test_unconfigured_is_501(monkeypatch):
    monkeypatch.setattr(config, "SARVAM_API_KEY", "")
    assert client.post("/api/tts", json={"text": "a"}).status_code == 501


# ---- MP3 (Android target) ----
def test_default_codec_is_mp3_and_request_asks_for_it(monkeypatch):
    import os, subprocess, sys
    env = {k: v for k, v in os.environ.items() if k != "SARVAM_TTS_CODEC"}
    out = subprocess.run([sys.executable, "-c", "from app import config; print(config.SARVAM_TTS_CODEC)"], capture_output=True, text=True, env=env, cwd=str(__import__("pathlib").Path(__file__).resolve().parents[1]))
    assert out.stdout.strip() == "mp3"
    env["SARVAM_TTS_CODEC"] = "flac"   # unsupported value falls back to mp3
    out = subprocess.run([sys.executable, "-c", "from app import config; print(config.SARVAM_TTS_CODEC)"], capture_output=True, text=True, env=env, cwd=str(__import__("pathlib").Path(__file__).resolve().parents[1]))
    assert out.stdout.strip() == "mp3"
    monkeypatch.setattr(config, "SARVAM_TTS_CODEC", "mp3")
    sent = {}
    def spy(url, json=None, headers=None, timeout=None):
        sent.update(body=json); return R(200, {"audios": [base64.b64encode(mp3()).decode()]})
    monkeypatch.setattr(tts_mod.httpx, "post", spy)
    audio, mime = tts_mod.SarvamTTS().synthesize("నమస్కారం", "te-IN")
    assert sent["body"]["output_audio_codec"] == "mp3" and sent["body"]["language_code"] == "te-IN"
    assert mime == "audio/mpeg" and audio[:3] == b"ID3"


def test_mp3_endpoint_mime_matches_codec(monkeypatch):
    monkeypatch.setattr(config, "SARVAM_TTS_CODEC", "mp3")
    monkeypatch.setattr(tts_mod.httpx, "post", lambda *a, **k: R(200, {"audios": [base64.b64encode(mp3()).decode()]}))
    r = client.post("/api/tts", json={"text": "నమస్కారం"})
    assert r.status_code == 200 and r.headers["content-type"] == "audio/mpeg" and r.content == mp3()


def test_raw_mpeg_frame_sync_without_id3_is_accepted(monkeypatch):
    monkeypatch.setattr(config, "SARVAM_TTS_CODEC", "mp3")
    raw = b"\xff\xfb\x90\x00" + b"\x00" * 600
    monkeypatch.setattr(tts_mod.httpx, "post", lambda *a, **k: R(200, {"audios": [base64.b64encode(raw).decode()]}))
    assert client.post("/api/tts", json={"text": "a"}).headers["content-type"] == "audio/mpeg"


def test_mp3_mode_rejects_wav_empty_and_garbage(monkeypatch):
    monkeypatch.setattr(config, "SARVAM_TTS_CODEC", "mp3")
    for payload in (wav(), b"", b"x" * 500, b"<html>error</html>" + b" " * 100):
        monkeypatch.setattr(tts_mod.httpx, "post", lambda *a, _p=payload, **k: R(200, {"audios": [base64.b64encode(_p).decode()]}))
        assert client.post("/api/tts", json={"text": "a"}).status_code == 502


def test_invalid_json_shapes_are_rejected(monkeypatch):
    monkeypatch.setattr(config, "SARVAM_TTS_CODEC", "mp3")
    for body in ({"nope": 1}, {"audios": []}, {"audios": None}, "not json"):
        monkeypatch.setattr(tts_mod.httpx, "post", lambda *a, _b=body, **k: R(200, _b if body != "not json" else None))
        assert client.post("/api/tts", json={"text": "a"}).status_code == 502


def test_provider_error_logged_without_secret(monkeypatch, caplog):
    monkeypatch.setattr(tts_mod.httpx, "post", lambda *a, **k: R(403, {"error": {"code": "invalid_api_key_error", "message": "bad key"}}))
    r = client.post("/api/tts", json={"text": "a"})
    assert r.status_code == 502 and "key_rejected_or_no_tts_access" in r.json()["detail"]
    assert "test-key-not-real" not in r.text and "test-key-not-real" not in caplog.text


# ---- per-language speakers (Telugu persona must never be sent for Hindi/English) ----
@pytest.mark.parametrize("lang,speaker", [("te-IN", config.SARVAM_TTS_SPEAKER), ("hi-IN", config.SARVAM_TTS_SPEAKER_HI), ("en-IN", config.SARVAM_TTS_SPEAKER_EN)])
def test_each_language_uses_its_own_speaker(monkeypatch, lang, speaker):
    monkeypatch.setattr(config, "SARVAM_TTS_CODEC", "mp3")
    sent = {}
    def spy(url, json=None, headers=None, timeout=None):
        sent.update(body=json); return R(200, {"audios": [base64.b64encode(mp3()).decode()]})
    monkeypatch.setattr(tts_mod.httpx, "post", spy)
    r = client.post("/api/tts", json={"text": "x", "language": lang})
    assert r.status_code == 200
    assert sent["body"]["language_code"] == lang and sent["body"]["speaker"] == speaker
    assert ("_te_" in speaker or speaker.startswith("tarun")) == (lang == "te-IN") or lang != "te-IN"
    if lang != "te-IN":
        assert "_te_" not in sent["body"]["speaker"]


def test_unsupported_language_is_rejected():
    assert client.post("/api/tts", json={"text": "x", "language": "fr-FR"}).status_code == 422
