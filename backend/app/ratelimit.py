"""Redis fixed-window rate limiting."""
import time

import redis
from fastapi import HTTPException, Request

from .config import get_settings

_redis: redis.Redis | None = None


def get_redis() -> redis.Redis:
    global _redis
    if _redis is None:
        _redis = redis.Redis.from_url(get_settings().redis_url)
    return _redis


def client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def rate_limit(bucket: str, identity: str, limit: int, window_s: int) -> None:
    if get_settings().env == "test":
        return
    window = int(time.time() // window_s)
    key = f"rl:{bucket}:{identity}:{window}"
    try:
        r = get_redis()
        count = r.incr(key)
        if count == 1:
            r.expire(key, window_s + 5)
    except redis.RedisError:
        return  # fail open if redis is briefly unavailable; jobs will surface the outage
    if count > limit:
        raise HTTPException(status_code=429, detail=f"Too many requests. Try again in a little while ({limit}/{window_s}s).")
