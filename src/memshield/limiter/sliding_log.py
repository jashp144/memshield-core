"""Precise Sliding Window Log rate limiter maintaining exact timestamp history."""

from __future__ import annotations

import threading
import time
from collections import deque
from typing import Any

from memshield.core.models import RateLimitResult
from memshield.limiter.base import BaseRateLimiter


class SlidingWindowLogRateLimiter(BaseRateLimiter):
    """Sliding Window Log rate limiter ensuring zero boundary burst leakage.

    Maintains a sorted double-ended queue of request timestamps for each partition key,
    providing exact rolling window enforcement.
    """

    def __init__(self, max_requests: int = 100, window_seconds: float = 60.0) -> None:
        if max_requests <= 0:
            raise ValueError(f"max_requests must be positive, got {max_requests}")
        if window_seconds <= 0:
            raise ValueError(f"window_seconds must be positive, got {window_seconds}")

        self.max_requests: int = max_requests
        self.window_seconds: float = float(window_seconds)
        self._logs: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def _normalize_args(
        self, key_or_cost: Any = "default", cost: float | None = None
    ) -> tuple[str, int]:
        if isinstance(key_or_cost, int | float) and cost is None:
            return "default", int(key_or_cost)
        key = "default" if key_or_cost is None else str(key_or_cost)
        actual_cost = 1 if cost is None else int(cost)
        return key, max(1, actual_cost)

    def _cleanup_expired_locked(self, key: str, now: float) -> deque[float]:
        log = self._logs.setdefault(key, deque())
        cutoff = now - self.window_seconds
        while log and log[0] <= cutoff:
            log.popleft()
        return log

    def acquire(self, key: Any = "default", cost: float | None = None) -> bool:
        """Attempt to record request timestamps. Returns True if within quota."""
        target_key, req_cost = self._normalize_args(key, cost)
        now = time.time()
        with self._lock:
            log = self._cleanup_expired_locked(target_key, now)
            if len(log) + req_cost <= self.max_requests:
                for _ in range(req_cost):
                    log.append(now)
                return True
            return False

    def check(self, key: Any = "default", cost: float | None = None) -> RateLimitResult:
        """Inspect rate limit status without recording timestamps."""
        target_key, req_cost = self._normalize_args(key, cost)
        now = time.time()
        with self._lock:
            log = self._cleanup_expired_locked(target_key, now)
            current_count = len(log)
            allowed = (current_count + req_cost) <= self.max_requests
            remaining = max(0, self.max_requests - (current_count + (req_cost if allowed else 0)))

            retry_after = 0.0
            if not allowed and log:
                oldest_timestamp = log[0]
                retry_after = max(0.0, (oldest_timestamp + self.window_seconds) - now)

            reset_after = (
                max(0.0, (log[0] + self.window_seconds) - now) if log else self.window_seconds
            )

            return RateLimitResult(
                allowed=allowed,
                remaining=float(remaining),
                reset_after=reset_after,
                retry_after=retry_after,
                limit=float(self.max_requests),
                key=target_key,
                metadata={"window_seconds": self.window_seconds, "current_requests": current_count},
            )

    def reset(self, key: str | None = None) -> None:
        """Clear timestamp logs."""
        with self._lock:
            if key is None:
                self._logs.clear()
            elif key in self._logs:
                self._logs[key].clear()
