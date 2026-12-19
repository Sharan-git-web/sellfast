import base64
import json
import uuid
from datetime import datetime, timezone
from typing import Literal, Optional
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from ..db import db, all_markets
from ..services.speech.tts import get_provider, TTSError
from ..services.speech.stt import get_stt_provider, STTError
from ..ratelimit import rate_limit
from .. import config
from ..services.geocoding.nominatim import resolve, reverse
from ..services.market_data.adapter import get_prices
from ..services.recommendation.service import compute
from ..services.recommendation.estimate import estimate_ranking

router = APIRouter()
rl_api = Depends(rate_limit("api", lambda: config.RATE_LIMIT_PER_MIN))
rl_tts = Depends(rate_limit("tts", lambda: config.RATE_LIMIT_TTS_PER_MIN))
now = lambda: datetime.now(timezone.utc).isoformat()


class SessionIn(BaseModel):
    language: str = "te-IN"


class DetailsIn(BaseModel):
    crop: Literal["tomato"]
    quantity: float = Field(gt=0, le=1_000_000)
    unit: Literal["kg", "quintal"]
    quality: Literal["good", "average", "poor"]
    village: str = Field(min_length=1, max_length=200)
    origin_lat: float = Field(ge=-90, le=90)
    origin_lng: float = Field(ge=-180, le=180)
    waiting_days: int = Field(ge=0, le=60)


class LocationIn(BaseModel):
    query: str = Field(min_length=2, max_length=200)


class ReverseIn(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    language: Literal["te", "hi", "en"] = "en"


class RecommendIn(BaseModel):
    session_id: Optional[str] = None
    quantity: float = Field(gt=0, le=1_000_000)
    unit: Literal["kg", "quintal"]
    quality: Literal["good", "average", "poor"] = "average"
    origin_lat: float = Field(ge=-90, le=90)
    origin_lng: float = Field(ge=-180, le=180)
    waiting_days: int = Field(default=0, ge=0, le=60)
    transport_rate_per_km: Optional[float] = Field(default=None, ge=0, le=1000)
    round_trip: bool = True
    handling_cost_per_quintal: float = Field(default=0, ge=0, le=100000)
    storage_cost_per_quintal_day: float = Field(default=0, ge=0, le=100000)
    spoilage_rate_percent: float = Field(default=0, ge=0, le=100)
    other_known_costs: float = Field(default=0, ge=0, le=10_000_000)
    max_distance_km: Optional[float] = Field(default=None, gt=0, le=500)


class TTSIn(BaseModel):
    text: str = Field(min_length=1, max_length=2500)
    language: Literal["te-IN", "hi-IN", "en-IN"] = "te-IN"


class STTIn(BaseModel):
    audio_base64: str = Field(min_length=16, max_length=12_000_000)
    mime: str = Field(default="audio/webm", max_length=100)
    language: Literal["te-IN", "hi-IN", "en-IN"] = "te-IN"


@router.api_route("/health", methods=["GET", "HEAD"])
def health():
    """Liveness: the process is up. Cheap, no dependencies."""
    return {"ok": True}


@router.api_route("/health/ready", methods=["GET", "HEAD"])
def ready():
    """Readiness: DB reachable + which data/voice modes are configured (booleans only, never secret values)."""
    try:
        with db() as c:
            n = c.execute("SELECT COUNT(*) FROM markets").fetchone()[0]
        db_ok = n > 0
    except Exception:
        db_ok = False
    body = {"ok": db_ok, "env": config.APP_ENV, "db": db_ok,
            "official_prices_configured": bool(config.DATA_GOV_IN_API_KEY),
            "simulated_fallback_allowed": config.ALLOW_SIMULATED_FALLBACK,
            "demo_allow_unverified": config.DEMO_ALLOW_UNVERIFIED,
            "tts_server_configured": bool(config.SARVAM_API_KEY)}
    if not db_ok:
        raise HTTPException(503, body)
    return body


@router.post("/api/session/start")
def start(body: SessionIn):
    sid = uuid.uuid4().hex
    with db() as c:
        c.execute("INSERT INTO farmer_sessions VALUES(?,?,?)", (sid, body.language, now()))
    return {"session_id": sid}


@router.put("/api/session/{sid}/details")
def save_details(sid: str, d: DetailsIn):
    with db() as c:
        if not c.execute("SELECT 1 FROM farmer_sessions WHERE id=?", (sid,)).fetchone():
            raise HTTPException(404, "session not found")
        c.execute("INSERT OR REPLACE INTO farmer_crop_details VALUES(?,?,?,?,?,?,?,?,?,?)",
                  (sid, d.crop, d.quantity, d.unit, d.quality, d.village, d.origin_lat, d.origin_lng, d.waiting_days, now()))
    return {"saved": True}


@router.get("/api/session/{sid}")
def get_session(sid: str):
    with db() as c:
        row = c.execute("SELECT * FROM farmer_crop_details WHERE session_id=?", (sid,)).fetchone()
    if not row:
        raise HTTPException(404, "no details for session")
    return dict(row)


@router.get("/api/markets")
def markets():
    return all_markets()


@router.get("/api/tts/status")
def tts_status():
    p = get_provider()
    return {"available": p.available(), "provider": p.name if p.available() else None,
            "language": "te-IN", "model": config.SARVAM_TTS_MODEL if p.available() else None}


@router.get("/api/stt/status")
def stt_status():
    p = get_stt_provider()
    return {"available": p.available(), "provider": p.name if p.available() else None}


@router.post("/api/stt", dependencies=[rl_tts])
def stt(body: STTIn):
    p = get_stt_provider()
    if not p.available():
        raise HTTPException(501, "no server-side STT provider configured")
    try:
        raw = base64.b64decode(body.audio_base64, validate=True)
    except Exception:
        raise HTTPException(400, "invalid audio encoding")
    if len(raw) < 100:
        raise HTTPException(400, "audio too short")
    if len(raw) > 8_000_000:
        raise HTTPException(413, "audio too large")
    try:
        transcript = p.transcribe(raw, body.mime, body.language)
    except STTError as e:
        raise HTTPException(502, f"STT provider failed: {e}")
    return {"provider": p.name, "transcript": transcript}


@router.post("/api/tts", dependencies=[rl_tts])
def tts(body: TTSIn):
    """Returns RAW audio bytes with a real audio/* content type (not JSON/base64)."""
    p = get_provider()
    if not p.available():
        raise HTTPException(501, "not_configured: no server-side TTS provider configured")
    try:
        audio, mime = p.synthesize(body.text, body.language)
    except TTSError as e:
        raise HTTPException(502, f"TTS provider failed: {e}")
    return Response(content=audio, media_type=mime, headers={"Cache-Control": "no-store", "X-TTS-Provider": p.name})


@router.get("/api/prices")
def prices(commodity: str = "Tomato", state: str = "Telangana"):
    return get_prices(commodity, state)


@router.post("/api/location/resolve", dependencies=[rl_api])
def location(body: LocationIn):
    return resolve(body.query)


@router.post("/api/location/reverse", dependencies=[rl_api])
def location_reverse(body: ReverseIn):
    return reverse(body.latitude, body.longitude, body.language)


@router.post("/api/recommendations", dependencies=[rl_api])
def recommend(body: RecommendIn):
    result = compute(body.model_dump())
    with db() as c:
        a = result["assumptions"]
        if body.session_id:
            c.execute("INSERT INTO cost_assumptions(session_id,transport_rate_per_km,round_trip,handling_cost_per_quintal,storage_cost_per_quintal_day,spoilage_rate,other_known_costs,created_at) VALUES(?,?,?,?,?,?,?,?)",
                      (body.session_id, a["transport_rate_per_km"], int(a["round_trip"]), a["handling_cost_per_quintal"],
                       a["storage_cost_per_quintal_day"], a["spoilage_rate_percent"] / 100, a["other_known_costs"], now()))
            c.execute("INSERT INTO recommendations(session_id,payload,created_at) VALUES(?,?,?)",
                      (body.session_id, json.dumps(result), now()))
    # Owner's decision: when nothing is VERIFIED enough to recommend, still rank the officially-priced markets, clearly
    # labelled as an estimate. Never mixed with demo data; best_market_id stays empty.
    if result["data_mode"] != "simulated" and not result.get("best_market_id"):
        result["estimate"] = estimate_ranking(body.model_dump())
    return result
