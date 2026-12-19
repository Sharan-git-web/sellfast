"""Gemini conversation interpreter endpoints. Stateless: nothing is stored, so there is no cross-farmer data to leak."""
from typing import Literal, Optional
from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from .. import config
from ..ratelimit import rate_limit
from ..services.ai import gemini

router = APIRouter()
rl_ai = Depends(rate_limit("ai", lambda: config.RATE_LIMIT_PER_MIN))


class KnownData(BaseModel):
    crop: Optional[Literal["tomato"]] = None
    quantity: Optional[float] = Field(default=None, gt=0, le=100000)
    unit: Optional[Literal["kg", "quintal"]] = None
    variety: Optional[str] = Field(default=None, max_length=60)
    quality: Optional[Literal["good", "average", "poor"]] = None
    village: Optional[str] = Field(default=None, max_length=100)
    waiting_days: Optional[int] = Field(default=None, ge=0, le=60)
    transport_rate_per_km: Optional[float] = Field(default=None, gt=0, le=1000)


class Turn(BaseModel):
    role: Literal["farmer", "assistant"]
    text: str = Field(max_length=300)


class UnderstandIn(BaseModel):
    language: Literal["te-IN", "hi-IN", "en-IN"] = "te-IN"
    step: Optional[Literal["crop", "quantity", "variety", "quality", "location", "waiting_days", "transport"]] = None
    text: str = Field(min_length=1, max_length=500)
    data: KnownData = KnownData()
    skipped: list[Literal["variety", "transport"]] = []
    history: list[Turn] = Field(default=[], max_length=8)


@router.get("/api/ai/status")
def ai_status():
    """Booleans only. Never reveals the key or whether a particular key value is valid."""
    return {"available": gemini.is_configured(), "provider": "gemini", "model": config.GEMINI_MODEL}


@router.post("/api/ai/understand", dependencies=[rl_ai])
def ai_understand(body: UnderstandIn):
    try:
        out = gemini.understand(body.language, body.step, body.data.model_dump(exclude_none=True), body.text,
                                [t.model_dump() for t in body.history], list(body.skipped))
    except gemini.AIError as e:
        return JSONResponse(status_code=gemini.ERROR_STATUS.get(e.code, 503), content={"ok": False, "error": e.public()})
    return {"ok": True, **out}
