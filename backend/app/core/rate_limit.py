"""Simple in-memory sliding-window rate limiter for login and upload endpoints."""

import math
import os
import threading
import time
from collections import defaultdict, deque
from typing import Deque, Dict, Tuple

from fastapi import HTTPException, Request, status


class SlidingWindowRateLimiter:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._events: Dict[Tuple[str, str], Deque[float]] = defaultdict(deque)

    def reset(self, bucket: str | None = None) -> None:
        with self._lock:
            if bucket is None:
                self._events.clear()
            else:
                keys = [k for k in self._events if k[0] == bucket]
                for k in keys:
                    del self._events[k]

    def check(self, bucket: str, client_key: str, max_requests: int, window_sec: int) -> None:
        if os.getenv("RATE_LIMIT_ENABLED", "true").lower() not in ("1", "true", "yes"):
            return
        if max_requests <= 0 or window_sec <= 0:
            return
        now = time.monotonic()
        cutoff = now - float(window_sec)
        key = (bucket, client_key)
        with self._lock:
            q = self._events[key]
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= max_requests:
                retry_after = max(1, math.ceil(q[0] + window_sec - now))
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=f"Rate limit exceeded for {bucket}. Retry after {retry_after}s.",
                    headers={"Retry-After": str(retry_after)},
                )
            q.append(now)


rate_limiter = SlidingWindowRateLimiter()


def get_client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"
