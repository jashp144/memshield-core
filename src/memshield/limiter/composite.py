"""Multi-tier composite rate limiter applying nested cascading limits atomically."""

from __future__ import annotations

import threading
from collections.abc import Sequence
from typing import Any

from memshield.core.models import RateLimitResult
from memshield.limiter.base import BaseRateLimiter


class MultiTierRateLimiter(BaseRateLimiter):
    """Enforces multiple simultaneous rate limiting policies atomically.

    For example: 10 requests / second AND 500 requests / hour.
    If any single tier denies access, no capacity is consumed from any tier.
    """

    def __init__(self, tiers: Sequence[BaseRateLimiter]) -> None:
        if not tiers:
            raise ValueError("MultiTierRateLimiter requires at least one rate limiting tier")
        self.tiers: list[BaseRateLimiter] = list(tiers)
        self._lock = threading.Lock()

    def _normalize_args(
        self, key_or_cost: Any = "default", cost: float | None = None
    ) -> tuple[str, float]:
        if isinstance(key_or_cost, int | float) and cost is None:
            return "default", float(key_or_cost)
        key = "default" if key_or_cost is None else str(key_or_cost)
        actual_cost = 1.0 if cost is None else float(cost)
        return key, actual_cost

    def acquire(self, key: Any = "default", cost: float | None = None) -> bool:
        """Atomically acquire capacity across all tiers."""
        target_key, req_cost = self._normalize_args(key, cost)
        with self._lock:
            # Phase 1: Dry run verification across all tiers
            for tier in self.tiers:
                result = tier.check(target_key, req_cost)
                if not result.allowed:
                    return False

            # Phase 2: Consume capacity from all tiers
            success = True
            for tier in self.tiers:
                if not tier.acquire(target_key, req_cost):
                    success = False

            return success

    def check(self, key: Any = "default", cost: float | None = None) -> RateLimitResult:
        """Inspect all tiers and return aggregated constraint result."""
        target_key, req_cost = self._normalize_args(key, cost)
        with self._lock:
            results = [tier.check(target_key, req_cost) for tier in self.tiers]

            all_allowed = all(r.allowed for r in results)
            min_remaining = min(r.remaining for r in results)
            max_retry_after = (
                max((r.retry_after for r in results if not r.allowed), default=0.0)
                if not all_allowed
                else 0.0
            )
            max_reset_after = max(r.reset_after for r in results)
            min_limit = min(r.limit for r in results)

            return RateLimitResult(
                allowed=all_allowed,
                remaining=min_remaining,
                reset_after=max_reset_after,
                retry_after=max_retry_after,
                limit=min_limit,
                key=target_key,
                metadata={"tier_count": len(self.tiers)},
            )

    def reset(self, key: str | None = None) -> None:
        """Reset all configured tiers."""
        with self._lock:
            for tier in self.tiers:
                tier.reset(key)
