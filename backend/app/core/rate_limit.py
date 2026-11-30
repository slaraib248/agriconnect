"""Lightweight sliding-window rate limiter dependency for FastAPI routes."""

from collections import defaultdict, deque
import time
from typing import Callable, Deque, Dict

from fastapi import HTTPException, Request, status

_REQUEST_BUCKETS: Dict[str, Deque[float]] = defaultdict(deque)


def rate_limit(max_requests: int = 60, window_seconds: int = 60) -> Callable[[Request], None]:
    """Enforce per-IP + route request quota within a sliding time window."""

    def dependency(request: Request) -> None:
        client_host = request.client.host if request.client else "unknown"
        key = f"{client_host}:{request.url.path}"
        now = time.monotonic()
        bucket = _REQUEST_BUCKETS[key]

        while bucket and now - bucket[0] > window_seconds:
            bucket.popleft()

        if len(bucket) >= max_requests:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many requests. Please wait a moment and try again.",
            )
        bucket.append(now)

    return dependency
