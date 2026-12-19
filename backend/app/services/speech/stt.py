"""Server-side STT provider interface. Keys stay in backend env. Never fakes transcripts:
a provider that is not configured reports unavailable; a failed upstream call raises STTError."""
from abc import ABC, abstractmethod
import httpx
from ... import config


class STTError(Exception):
    pass


class STTProvider(ABC):
    name = "none"

    @abstractmethod
    def available(self) -> bool: ...

    @abstractmethod
    def transcribe(self, audio_bytes: bytes, mime: str, language: str = "te-IN") -> str:
        """Return recognized transcript text or raise STTError."""


class NullSTT(STTProvider):
    name = "none"

    def available(self) -> bool:
        return False

    def transcribe(self, audio_bytes, mime, language="te-IN"):
        raise STTError("no STT provider configured")


_EXT_BY_MIME = {
    "audio/webm": "webm",
    "audio/ogg": "ogg",
    "audio/mp4": "mp4",
    "audio/m4a": "m4a",
    "audio/wav": "wav",
    "audio/x-wav": "wav",
    "audio/mpeg": "mp3",
}


class SarvamSTT(STTProvider):
    """Sarvam AI Speech-to-Text REST API.
    POST multipart/form-data {file, model, language_code[, mode]} header api-subscription-key -> {transcript}."""
    name = "sarvam"

    def available(self) -> bool:
        return bool(config.SARVAM_API_KEY)

    def transcribe(self, audio_bytes: bytes, mime: str, language: str = "te-IN") -> str:
        if not self.available():
            raise STTError("SARVAM_API_KEY not set")
        if not audio_bytes:
            raise STTError("empty audio")
        clean_mime = (mime or "audio/webm").split(";")[0].strip().lower()
        ext = _EXT_BY_MIME.get(clean_mime, "webm")
        data = {
            "model": config.SARVAM_STT_MODEL,
            "language_code": language,
        }
        if config.SARVAM_STT_MODEL.startswith("saaras"):
            data["mode"] = "transcribe"
        files = {
            "file": (f"recording.{ext}", audio_bytes, clean_mime),
        }
        try:
            r = httpx.post(
                config.SARVAM_STT_URL,
                data=data,
                files=files,
                headers={"api-subscription-key": config.SARVAM_API_KEY},
                timeout=25,
            )
        except httpx.HTTPError as e:
            raise STTError(f"upstream unreachable: {type(e).__name__}") from e
        if r.status_code != 200:
            raise STTError(f"upstream status {r.status_code}")
        try:
            payload = r.json()
            text = (payload.get("transcript") or "").strip()
            return text
        except Exception as e:
            raise STTError("unexpected upstream response") from e


def get_stt_provider() -> STTProvider:
    return SarvamSTT() if config.SARVAM_API_KEY else NullSTT()
