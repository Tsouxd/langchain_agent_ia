import asyncio
from collections import deque
import math
import time

from app.domain.exceptions import RateLimitExceededError


class SlidingWindowRateLimiter:
    """In-memory async-safe sliding-window rate limiter."""

    def __init__(self, max_buckets: int = 10_000) -> None:
        self._buckets: dict[str, deque[float]] = {}
        self._lock = asyncio.Lock()
        self._max_buckets = max_buckets

    async def check(self, key: str, *, limit: int, window_seconds: int) -> None:
        now = time.monotonic()
        cutoff = now - window_seconds

        async with self._lock:
            if len(self._buckets) >= self._max_buckets:
                self._prune_expired(now, window_seconds)

            bucket = self._buckets.setdefault(key, deque())
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()

            if len(bucket) >= limit:
                retry_after = math.ceil(bucket[0] + window_seconds - now)
                raise RateLimitExceededError(
                    "Rate limit exceeded. Please try again later.",
                    retry_after_seconds=max(1, retry_after),
                )

            bucket.append(now)

    def _prune_expired(self, now: float, window_seconds: int) -> None:
        cutoff = now - window_seconds
        stale_keys = [
            bucket_key
            for bucket_key, timestamps in self._buckets.items()
            if not timestamps or timestamps[-1] <= cutoff
        ]
        for bucket_key in stale_keys:
            self._buckets.pop(bucket_key, None)
