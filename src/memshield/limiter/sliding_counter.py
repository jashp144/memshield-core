"""Memory-efficient O(1) Sliding Window Counter rate limiter."""

from __future__ import annotations

import math
import threading
import time
from typing import Any

from memshield.core.models import RateLimitResult
from memshield.limiter.base import BaseRateLimiter


class _CounterBucket:
    __slots__ = ("curr_count", "prev_count", "window_idx")

    def __init__(self, window_idx: int) -> None:
        self.window_idx: int = window_idx
        self.prev_count: float = 0.0
        self.curr_count: float = 0.0


class SlidingWindowCounterRateLimiter(BaseRateLimiter):
    """High-throughput rate limiter blending previous and current window counts.

    Approximates a continuous sliding window with strict O(1) space and time overhead:
        estimated_count = prev_count * (1 - offset / window) + curr_count
    """

    def __init__(self, max_requests: int = 100, window_seconds: float = 60.0) -> None:
        if max_requests <= 0:
            raise ValueError(f"max_requests must be positive, got {max_requests}")
        if window_seconds <= 0:
            raise ValueError(f"window_seconds must be positive, got {window_seconds}")

        self.max_requests: float = float(max_requests)
        self.window_seconds: float = float(window_seconds)
        self._buckets: dict[str, _CounterBucket] = {}
        self._lock = threading.Lock()

    def _normalize_args(
        self, key_or_cost: Any = "default", cost: float | None = None
    ) -> tuple[str, float]:
        if isinstance(key_or_cost, int | float) and cost is None:
            return "default", float(key_or_cost)
        key = "default" if key_or_cost is None else str(key_or_cost)
        actual_cost = 1.0 if cost is None else float(cost)
        return key, max(1.0, actual_cost)

    def _get_estimated_count_locked(
        self, key: str, now: float
    ) -> tuple[_CounterBucket, float, float]:
        window_idx = math.floor(now / self.window_seconds)
        bucket = self._buckets.get(key)

        if bucket is None:
            bucket = _CounterBucket(window_idx)
            self._buckets[key] = bucket
        elif window_idx > bucket.window_idx:
            steps = window_idx - bucket.window_idx
            if steps == 1:
                bucket.prev_count = bucket.curr_count
            else:
                bucket.prev_count = 0.0
            bucket.curr_count = 0.0
            bucket.window_idx = window_idx

        window_start = bucket.window_idx * self.window_seconds
        offset = now - window_start
        weight = max(0.0, 1.0 - (offset / self.window_seconds))
        estimated = (bucket.prev_count * weight) + bucket.curr_count
        return bucket, estimated, offset

    def acquire(self, key: Any = "default", cost: float | None = None) -> bool:
        """Attempt to consume capacity. Returns True if granted."""
        target_key, req_cost = self._normalize_args(key, cost)
        now = time.time()
        with self._lock:
            bucket, estimated, _ = self._get_estimated_count_locked(target_key, now)
            if estimated + req_cost <= self.max_requests:
                bucket.curr_count += req_cost
                return True
            return False

    def check(self, key: Any = "default", cost: float | None = None) -> RateLimitResult:
        """Inspect current rate limit status without consuming capacity."""
        target_key, req_cost = self._normalize_args(key, cost)
        now = time.time()
        with self._lock:
            _, estimated, offset = self._get_estimated_count_locked(target_key, now)
            allowed = (estimated + req_cost) <= self.max_requests
            remaining = max(0.0, self.max_requests - (estimated + (req_cost if allowed else 0.0)))
            reset_after = max(0.0, self.window_seconds - offset)
            retry_after = reset_after if not allowed else 0.0

            return RateLimitResult(
                allowed=allowed,
                remaining=remaining,
                reset_after=reset_after,
                retry_after=retry_after,
                limit=self.max_requests,
                key=target_key,
                metadata={
                    "window_seconds": self.window_seconds,
                    "estimated_count": estimated,
                },
            )

    def reset(self, key: str | None = None) -> None:
        """Reset counter state."""
        with self._lock:
            if key is None:
                self._buckets.clear()
            elif key in self._buckets:
                del self._buckets[key]
