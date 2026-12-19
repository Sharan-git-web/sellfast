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
    """Sarvam AI Bulbul. Request/response shape taken from public docs but NOT verified live (no key in this repo):
    POST {text,target_language_code,model[,speaker]} header api-subscription-key -> {audios:[base64 wav]}.
    Telugu (te-IN) support must be confirmed against your account/model."""
    name = "sarvam"

    def available(self) -> bool:
        return bool(config.SARVAM_API_KEY)

    def synthesize(self, text, language="te-IN"):
        if not self.available():
            raise TTSError("SARVAM_API_KEY not set")
        body = {"text": text[:2500], "target_language_code": language, "model": config.SARVAM_TTS_MODEL}
        if config.SARVAM_TTS_SPEAKER:
            body["speaker"] = config.SARVAM_TTS_SPEAKER
        try:
            r = httpx.post(config.SARVAM_TTS_URL, json=body, headers={"api-subscription-key": config.SARVAM_API_KEY}, timeout=20)
        except httpx.HTTPError as e:
            raise TTSError(f"upstream unreachable: {type(e).__name__}") from e
        if r.status_code != 200:
            raise TTSError(f"upstream status {r.status_code}")
        try:
            audios = r.json()["audios"]
            return base64.b64decode("".join(audios)), "audio/wav"
        except Exception as e:
            raise TTSError("unexpected upstream response") from e


def get_provider() -> TTSProvider:
    return SarvamTTS() if config.SARVAM_API_KEY else NullTTS()
