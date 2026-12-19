import os
import re
from pathlib import Path

BASE = Path(__file__).resolve().parent


def load_env_file(path: Path) -> int:
    """Load KEY=VALUE lines from a local .env file into os.environ WITHOUT overriding variables that are already set
    (so Render/host environment variables always win). Values are never logged or printed. Returns the count loaded."""
    try:
        text = path.read_text()
    except OSError:
        return 0
    n = 0
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip()
        if v[:1] in "\"'" and v[-1:] == v[:1] and len(v) >= 2:
            v = v[1:-1]
        else:
            v = re.split(r"\s+#", v, maxsplit=1)[0].strip()  # strip trailing inline comment
        if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", k) and k not in os.environ:
            os.environ[k] = v
            n += 1
    return n


# backend/.env (local development only; absent in the Docker image via .dockerignore)
load_env_file(BASE.parent / ".env")
DATA_GOV_IN_API_KEY = os.getenv("DATA_GOV_IN_API_KEY", "").strip()
ORS_API_KEY = os.getenv("ORS_API_KEY", "").strip()
GEO_USER_AGENT = os.getenv("GEO_USER_AGENT", "SellSmartAI-hackathon/0.1")
SQLITE_PATH = os.getenv("SQLITE_PATH", str(BASE.parent / "sellsmart.db"))
AGMARKNET_RESOURCE_ID = "9ef84268-d588-465a-a308-a864a43d0070"

# --- Phase 2 ---
# Max one-way road distance (km) a market may be from the farmer to be recommended. Override per deployment.
MAX_TRAVEL_KM = float(os.getenv("MAX_TRAVEL_KM", "100"))
MAX_TRAVEL_KM_CEILING = 500.0  # a request may lower/raise the limit but never beyond this
# Optional server-side Telugu/Hindi/English TTS & STT (Sarvam). Empty key => provider reported as unavailable.
SARVAM_API_KEY = os.getenv("SARVAM_API_KEY", "").strip()
SARVAM_TTS_URL = os.getenv("SARVAM_TTS_URL", "https://api.sarvam.ai/text-to-speech")
SARVAM_TTS_MODEL = os.getenv("SARVAM_TTS_MODEL", "bulbul:v4-flash")  # docs: bulbul:v4-flash | bulbul:v3
# Speaker names are model-specific (a mismatch gives HTTP 400). Telugu persona documented for bulbul:v4-flash:
# kavitha_te_conversation (also kavitha_te_narration, pooja_te_conversation, tarun_te_narration). For bulbul:v3 use e.g. "kavitha".
SARVAM_TTS_SPEAKER = os.getenv("SARVAM_TTS_SPEAKER", "tarun_te_narration").strip()   # Telugu (te-IN)
# Other languages need their own speaker (a Telugu persona cannot speak Hindi/English). Names from Sarvam's docs, bulbul:v4-flash.
SARVAM_TTS_SPEAKER_HI = os.getenv("SARVAM_TTS_SPEAKER_HI", "kabir_hi_conversational").strip()
SARVAM_TTS_SPEAKER_EN = os.getenv("SARVAM_TTS_SPEAKER_EN", "shubh_en_narration").strip()


def tts_speaker_for(language: str) -> str:
    return {"hi-IN": SARVAM_TTS_SPEAKER_HI, "en-IN": SARVAM_TTS_SPEAKER_EN}.get(language, SARVAM_TTS_SPEAKER)

# Output codec: "mp3" (default, broadest Android Chrome support) or "wav". Anything else falls back to mp3.
SARVAM_TTS_CODEC = os.getenv("SARVAM_TTS_CODEC", "mp3").strip().lower()
if SARVAM_TTS_CODEC not in ("mp3", "wav"):
    SARVAM_TTS_CODEC = "mp3"
SARVAM_TTS_PACE = float(os.getenv("SARVAM_TTS_PACE", "1.15"))
SARVAM_STT_URL = os.getenv("SARVAM_STT_URL", "https://api.sarvam.ai/speech-to-text")
SARVAM_STT_MODEL = os.getenv("SARVAM_STT_MODEL", "saaras:v4").strip()

# --- Phase 3 ---
APP_ENV = os.getenv("APP_ENV", "development").strip().lower()  # "production" enables strict startup checks


def _bool(name: str, default: bool) -> bool:
    v = os.getenv(name)
    return default if v is None or v.strip() == "" else v.strip().lower() in ("1", "true", "yes", "on")


def parse_cors(value: str, app_env: str) -> list[str]:
    """Validate configured browser origins. Production: explicit list required, https only, never '*'."""
    out = []
    for o in (x.strip().rstrip("/") for x in value.split(",")):
        if not o:
            continue
        if o == "*":
            if app_env == "production":
                raise RuntimeError("CORS_ORIGINS must not contain '*' in production")
            out.append(o); continue
        m = re.fullmatch(r"(https?)://([A-Za-z0-9.-]+)(:\d+)?", o)
        if not m:
            raise RuntimeError(f"Invalid CORS origin {o!r}: expected scheme://host[:port] with no path")
        if app_env == "production" and m.group(1) != "https" and m.group(2) not in ("localhost", "127.0.0.1"):
            raise RuntimeError(f"CORS origin {o!r} must be https in production")
        out.append(o)
    if app_env == "production" and not out:
        raise RuntimeError("CORS_ORIGINS must be set explicitly in production")
    return out


def parse_cors_regex(value: str, app_env: str) -> str | None:
    value = value.strip()
    if not value:
        return None
    try:
        re.compile(value)
    except re.error as e:
        raise RuntimeError(f"Invalid CORS_ORIGIN_REGEX: {e}")
    if app_env == "production" and not (value.startswith("^") and value.endswith("$") and value.startswith("^https://")):
        raise RuntimeError("CORS_ORIGIN_REGEX in production must be anchored and start with ^https://")
    return value


CORS_ORIGINS = parse_cors(os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173,http://localhost:5174,http://127.0.0.1:5174") if APP_ENV != "production" else os.getenv("CORS_ORIGINS", ""), APP_ENV)
CORS_ORIGIN_REGEX = parse_cors_regex(os.getenv("CORS_ORIGIN_REGEX", ""), APP_ENV)

# Official price API behaviour
# data.gov.in silently drops (tarpits) requests that use the default python-httpx / urllib User-Agent (observed
# 2026-12-19: ReadTimeout vs HTTP 400 in 0.5 s with a descriptive UA). Always send an honest, descriptive UA - project name
# only, no personal data. Not a browser impersonation.
DATA_API_USER_AGENT = os.getenv("DATA_API_USER_AGENT", "SellSmartAI-hackathon/0.1 (agri market comparison; data.gov.in client)")
DATA_API_TIMEOUT_S = float(os.getenv("DATA_API_TIMEOUT_S", "15"))
DATA_API_RETRIES = int(os.getenv("DATA_API_RETRIES", "2"))
PRICE_CACHE_SECONDS = int(os.getenv("PRICE_CACHE_SECONDS", "900"))
# Simulated fixtures replace missing official data ONLY if allowed. Default: allowed when no API key is configured,
# NOT allowed once a key is configured (so a live outage is reported, never papered over with fake prices).
ALLOW_SIMULATED_FALLBACK = _bool("ALLOW_SIMULATED_FALLBACK", not bool(DATA_GOV_IN_API_KEY))
# Price records older than this are never recommended (explicit "stale" exclusion)
PRICE_MAX_AGE_HOURS = float(os.getenv("PRICE_MAX_AGE_HOURS", "48"))
# Verified markets are REQUIRED for live data. For simulated demo data only, unverified markets with known
# coordinates may be shown (clearly labelled DEMO). Set false for any real deployment.
DEMO_ALLOW_UNVERIFIED = _bool("DEMO_ALLOW_UNVERIFIED", True)
# In-memory per-IP rate limits (requests/minute). Behind a proxy the client IP is the proxy's unless configured.
RATE_LIMIT_PER_MIN = int(os.getenv("RATE_LIMIT_PER_MIN", "60"))
RATE_LIMIT_TTS_PER_MIN = int(os.getenv("RATE_LIMIT_TTS_PER_MIN", "20"))

# ---- Google Gemini (conversation understanding ONLY; never prices, distances, markets or profit) ----
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()          # backend-only secret; never sent to the frontend
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()  # verified live for this key; gemini-2.5-flash is retired for new keys
GEMINI_FALLBACK_MODEL = os.getenv("GEMINI_FALLBACK_MODEL", "gemini-3.1-flash-lite").strip()
GEMINI_TIMEOUT_S = float(os.getenv("GEMINI_TIMEOUT_S", "12"))
