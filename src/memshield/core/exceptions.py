"""Custom exceptions for memshield-core."""


class MemShieldError(Exception):
    """Base exception for all memshield-core errors."""


class CacheCapacityError(MemShieldError):
    """Raised when an operation violates cache capacity constraints."""


class KeyNotFoundError(MemShieldError, KeyError):
    """Raised when a requested key does not exist in the cache."""


class RateLimitExceededError(MemShieldError):
    """Raised when an operation exceeds configured rate limit thresholds."""

    def __init__(self, message: str, retry_after: float = 0.0):
        super().__init__(message)
        self.retry_after = retry_after


class LockTimeoutError(MemShieldError):
    """Raised when acquiring a synchronization lock times out."""
