"""Server-side TTS provider interface. Keys stay in backend env. Never fakes success:
a provider that is not configured reports unavailable; a failed upstream call raises TTSError."""
import base64
from abc import ABC, abstractmethod
import httpx
from ... import config


class TTSError(Exception):
    pass


class TTSProvider(ABC):
    name = "none"

    @abstractmethod
    def available(self) -> bool: ...

    @abstractmethod
    def synthesize(self, text: str, language: str = "te-IN") -> tuple[bytes, str]:
        """Return (audio_bytes, mime_type) or raise TTSError."""


class NullTTS(TTSProvider):
    name = "none"

    def available(self) -> bool:
        return False

    def synthesize(self, text, language="te-IN"):
        raise TTSError("no TTS provider configured")


class SarvamTTS(TTSProvider):
    """Sarvam AI text-to-speech. Request/response shape VERIFIED against the official docs
    (https://docs.sarvam.ai/api-reference-docs/text-to-speech/convert.md, read 2026-12-19):
    POST https://api.sarvam.ai/text-to-speech, header `api-subscription-key`,
    JSON {text (1-2500 chars), language_code ("te-IN"), model, speaker, pace, output_audio_codec (mp3|wav|...)}
    -> 200 {request_id, audios:[base64 audio]} in the requested codec (we ask mp3; wav is the API default).
    Errors: 400 bad request (e.g. speaker/model mismatch), 402 quota/credits, 403 bad key, 422, 429, 5xx.
    Whether YOUR key/account includes TTS is only known by calling it (see `python -m app.tools.tts_check`)."""
    name = "sarvam"

    def available(self) -> bool:
        return bool(config.SARVAM_API_KEY)

    def synthesize(self, text, language="te-IN"):
        if not self.available():
            raise TTSError("not_configured: SARVAM_API_KEY not set")
        text = (text or "").strip()
        if not text:
            raise TTSError("empty_text: nothing to speak")
        body = {"text": text[:2500], "language_code": language, "model": config.SARVAM_TTS_MODEL,
                "pace": config.SARVAM_TTS_PACE, "output_audio_codec": config.SARVAM_TTS_CODEC}
        speaker = config.tts_speaker_for(language)
        if speaker:
            body["speaker"] = speaker
        try:
            r = httpx.post(config.SARVAM_TTS_URL, json=body, headers={"api-subscription-key": config.SARVAM_API_KEY}, timeout=25)
        except httpx.HTTPError as e:
            raise TTSError(f"unreachable: {type(e).__name__}") from e
        if r.status_code != 200:
            raise TTSError(_upstream_error(r))
        try:
            audio = base64.b64decode("".join(r.json()["audios"]))
        except Exception as e:
            raise TTSError("bad_response: upstream JSON had no decodable audio") from e
        if len(audio) < 64:
            raise TTSError("empty_audio: provider returned no audio data")
        return audio, _validate_audio(audio, config.SARVAM_TTS_CODEC)


def _validate_audio(audio: bytes, codec: str) -> str:
    """Check the bytes really are the codec we asked for; return the matching MIME type."""
    if codec == "wav":
        if audio[:4] != b"RIFF" or audio[8:12] != b"WAVE":
            raise TTSError("bad_audio: provider audio is not WAV")
        return "audio/wav"
    # MP3 = optional ID3v2 tag, or a raw MPEG frame sync (11 set bits)
    if audio[:3] == b"ID3" or (audio[0] == 0xFF and (audio[1] & 0xE0) == 0xE0):
        return "audio/mpeg"
    raise TTSError("bad_audio: provider audio is not MP3")


_STATUS_HINT = {
    400: "bad_request", 402: "no_credits", 403: "key_rejected_or_no_tts_access", 404: "not_found",
    422: "unprocessable", 429: "rate_limited",
}


def _upstream_error(r) -> str:
    """Compact, secret-free description of an upstream failure. Never includes the request or the key."""
    hint = _STATUS_HINT.get(r.status_code, "upstream_error" if r.status_code >= 500 else "http_error")
    msg = ""
    try:
        e = r.json().get("error", {})
        msg = f" ({e.get('code', '')}: {str(e.get('message', ''))[:160]})"
    except Exception:
        pass
    return f"{hint}: upstream status {r.status_code}{msg}"


def get_provider() -> TTSProvider:
    return SarvamTTS() if config.SARVAM_API_KEY else NullTTS()
