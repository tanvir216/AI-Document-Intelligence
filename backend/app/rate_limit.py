"""Simple in-memory rate limiting (per-IP, sliding window).

- Overall: 120 requests/min/IP.
- Uploads: 10 uploads/min/IP.
Exceeding a limit returns HTTP 429 with a Retry-After header.
This is a single-process guard, not a distributed limiter; for multi-node
deployments use Redis (see docs/architecture.md).
"""
import time
from collections import defaultdict, deque

from fastapi import Request
from fastapi.responses import JSONResponse

OVERALL_LIMIT = 120
OVERALL_WINDOW_S = 60
UPLOAD_LIMIT = 10
UPLOAD_WINDOW_S = 60

_hits: dict[str, deque] = defaultdict(deque)
_upload_hits: dict[str, deque] = defaultdict(deque)


def _prune(bucket: deque, window: int, now: float) -> None:
    while bucket and bucket[0] <= now - window:
        bucket.popleft()


def _check(bucket: deque, limit: int, window: int, now: float) -> int | None:
    """Return seconds to wait if over the limit, else None."""
    _prune(bucket, window, now)
    if len(bucket) >= limit:
        return int(bucket[0] + window - now) + 1
    bucket.append(now)
    return None


def client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


async def rate_limit_middleware(request: Request, call_next):
    # Health/docs are exempt so monitoring and the smoke test stay usable.
    if request.url.path in ("/health", "/docs", "/openapi.json", "/redoc"):
        return await call_next(request)
    now = time.time()
    ip = client_ip(request)
    wait = _check(_hits[ip], OVERALL_LIMIT, OVERALL_WINDOW_S, now)
    if wait is not None:
        return JSONResponse({"detail": "Rate limit exceeded (120 requests/min)"},
                            status_code=429, headers={"Retry-After": str(wait)})
    if request.url.path == "/api/documents/upload" and request.method == "POST":
        wait = _check(_upload_hits[ip], UPLOAD_LIMIT, UPLOAD_WINDOW_S, now)
        if wait is not None:
            return JSONResponse({"detail": "Upload rate limit exceeded (10 uploads/min)"},
                                status_code=429, headers={"Retry-After": str(wait)})
    return await call_next(request)


def reset_limits() -> None:
    """Test helper: clear all recorded hits."""
    _hits.clear()
    _upload_hits.clear()
