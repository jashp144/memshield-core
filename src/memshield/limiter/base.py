"""Base rate limiter interface and contracts."""

from __future__ import annotations

from abc import ABC, abstractmethod

from memshield.core.models import RateLimitResult


class BaseRateLimiter(ABC):
    """Abstract base class for all traffic rate limiting strategies."""

    @abstractmethod
    def acquire(self, key: str = "default", cost: float = 1.0) -> bool:
        """Attempt to acquire permission for an operation with specified token cost.

        Returns True if permitted, False otherwise.
        """

    @abstractmethod
    def check(self, key: str = "default", cost: float = 1.0) -> RateLimitResult:
        """Inspect rate limit status without consuming capacity."""

    @abstractmethod
    def reset(self, key: str | None = None) -> None:
        """Reset state for a specific partition key, or all keys if key is None."""
