"""In-process sliding window rate limiter (single instance; use Redis/sidecar for multi-replica)."""

from __future__ import annotations

import threading
import time
from collections import defaultdict

from fastapi import HTTPException


class LandedCostRateLimiter:
    """At most N POST /landed-cost-equivalent calls per key per rolling 60s window."""

    __slots__ = ("_per_minute", "_lock", "_hits")

    def __init__(self, per_minute: int) -> None:
        self._per_minute = max(0, int(per_minute))
        self._lock = threading.Lock()
        self._hits: dict[str, list[float]] = defaultdict(list)

    def check(self, key: str) -> None:
        if self._per_minute <= 0:
            return
        k = (key or "unknown").strip() or "unknown"
        now = time.monotonic()
        window_start = now - 60.0
        with self._lock:
            lst = self._hits[k]
            lst[:] = [t for t in lst if t > window_start]
            if len(lst) >= self._per_minute:
                retry_after = max(1, int(60.0 - (now - lst[0])) if lst else 60)
                raise HTTPException(
                    status_code=429,
                    detail="Rate limit exceeded for landed-cost requests. Try again shortly.",
                    headers={"Retry-After": str(retry_after)},
                )
            lst.append(now)
