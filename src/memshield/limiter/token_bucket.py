"""High-performance Token Bucket rate limiter with continuous time refill."""

from __future__ import annotations

import threading
import time
from typing import Any

from memshield.core.models import RateLimitResult
from memshield.limiter.base import BaseRateLimiter


class TokenBucketRateLimiter(BaseRateLimiter):
    """Thread-safe Token Bucket rate limiter with continuous microsecond refill.

    Does not rely on background ticking timers; evaluates token accrual lazily
    on each request based on elapsed time delta:
        tokens = min(capacity, current_tokens + delta_t * rate)
    """

    def __init__(
        self,
        rate: float = 10.0,
        capacity: float = 100.0,
        initial_tokens: float | None = None,
    ) -> None:
        if rate <= 0:
            raise ValueError(f"Rate must be positive, got {rate}")
        if capacity <= 0:
            raise ValueError(f"Capacity must be positive, got {capacity}")

        self.rate: float = float(rate)
        self.capacity: float = float(capacity)
        self.initial_tokens: float = float(capacity if initial_tokens is None else initial_tokens)

        # per-key map: key -> [current_tokens, last_refill_timestamp]
        self._buckets: dict[str, list[float]] = {}
        self._lock = threading.RLock()

    def _normalize_args(
        self, key_or_cost: Any = "default", cost: float | None = None
    ) -> tuple[str, float]:
        if isinstance(key_or_cost, int | float) and cost is None:
            return "default", float(key_or_cost)
        key = "default" if key_or_cost is None else str(key_or_cost)
        actual_cost = 1.0 if cost is None else float(cost)
        return key, actual_cost

    def _get_bucket_tokens_locked(self, key: str, now: float) -> tuple[float, float]:
        if key not in self._buckets:
            tokens = self.initial_tokens
            last_refill = now
            self._buckets[key] = [tokens, last_refill]
            return tokens, last_refill

        tokens, last_refill = self._buckets[key]
        delta = max(0.0, now - last_refill)
        refilled = delta * self.rate
        new_tokens = min(self.capacity, tokens + refilled)
        self._buckets[key] = [new_tokens, now]
        return new_tokens, now

    def acquire(self, key: Any = "default", cost: float | None = None) -> bool:
        """Attempt to consume tokens. Returns True if granted, False if rate limited."""
        target_key, req_cost = self._normalize_args(key, cost)
        if req_cost <= 0:
            return True

        now = time.time()
        with self._lock:
            tokens, _ = self._get_bucket_tokens_locked(target_key, now)
            if tokens >= req_cost:
                self._buckets[target_key][0] = tokens - req_cost
                return True
            return False

    def check(self, key: Any = "default", cost: float | None = None) -> RateLimitResult:
        """Inspect rate limit status without consuming tokens."""
        target_key, req_cost = self._normalize_args(key, cost)
        now = time.time()
        with self._lock:
            tokens, _ = self._get_bucket_tokens_locked(target_key, now)
            allowed = tokens >= req_cost
            remaining = max(0.0, tokens - (req_cost if allowed else 0.0))
            missing = max(0.0, req_cost - tokens)
            retry_after = missing / self.rate if missing > 0 else 0.0
            reset_after = (self.capacity - tokens) / self.rate

            return RateLimitResult(
                allowed=allowed,
                remaining=remaining,
                reset_after=reset_after,
                retry_after=retry_after,
                limit=self.capacity,
                key=target_key,
                metadata={"rate": self.rate, "current_tokens": tokens},
            )

    def wait_for_token(
        self,
        key: Any = "default",
        cost: float | None = None,
        timeout: float | None = None,
    ) -> bool:
        """Block until tokens become available, up to optional timeout. Returns True if acquired."""
        target_key, req_cost = self._normalize_args(key, cost)
        start_time = time.time()

        while True:
            now = time.time()
            if timeout is not None and (now - start_time) >= timeout:
                return False

            with self._lock:
                tokens, _ = self._get_bucket_tokens_locked(target_key, now)
                if tokens >= req_cost:
                    self._buckets[target_key][0] = tokens - req_cost
                    return True
                missing = req_cost - tokens
                wait_time = missing / self.rate

            if timeout is not None:
                remaining_time = timeout - (time.time() - start_time)
                if remaining_time <= 0:
                    return False
                wait_time = min(wait_time, remaining_time)

            time.sleep(min(wait_time, 0.05))

    def reset(self, key: str | None = None) -> None:
        """Reset bucket tokens to full capacity."""
        with self._lock:
            if key is None:
                self._buckets.clear()
            elif key in self._buckets:
                self._buckets[key] = [self.capacity, time.time()]
