"""Core domain models, schemas, exceptions, and memory estimation."""

from memshield.core.exceptions import (
    CacheCapacityError,
    KeyNotFoundError,
    LockTimeoutError,
    MemShieldError,
    RateLimitExceededError,
)
from memshield.core.models import CacheEntry, CacheStats, EvictionPolicy, RateLimitResult
from memshield.core.sizing import estimate_object_size

__all__ = [
    "CacheCapacityError",
    "CacheEntry",
    "CacheStats",
    "EvictionPolicy",
    "KeyNotFoundError",
    "LockTimeoutError",
    "MemShieldError",
    "RateLimitExceededError",
    "RateLimitResult",
    "estimate_object_size",
]
