"""Tiny in-memory per-client sliding-window limiter (protects Nominatim/OSRM/TTS quota).
Per-process only: with several workers/instances the effective limit multiplies. Behind a proxy request.client is the
proxy unless the server is started with --proxy-headers (uvicorn) and a trusted forwarded-for chain."""
import time
from collections import defaultdict, deque
from fastapi import HTTPException, Request


class Limiter:
    def __init__(self):
        self.hits: dict = defaultdict(deque)

    def check(self, key: str, limit: int, window: float = 60.0):
        now = time.monotonic()
        q = self.hits[key]
        while q and now - q[0] > window:
            q.popleft()
        if len(q) >= limit:
            raise HTTPException(429, "rate limit exceeded; slow down", headers={"Retry-After": str(int(window))})
        q.append(now)

    def reset(self):
        self.hits.clear()


limiter = Limiter()


def rate_limit(bucket: str, limit_getter):
    def dep(request: Request):
        host = request.client.host if request.client else "unknown"
        limiter.check(f"{bucket}:{host}", limit_getter())
    return dep
