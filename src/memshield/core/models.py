"""Data models and schemas for cache and rate limiter primitives."""

from __future__ import annotations

import time
from enum import Enum
from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field

K = TypeVar("K")
V = TypeVar("V")


class EvictionPolicy(str, Enum):
    """Eviction policies supported by MemShield caches."""

    LRU = "lru"
    LFU = "lfu"
    TTL = "ttl"
    FIFO = "fifo"
    BYTE_BUDGET = "byte_budget"


class CacheStats(BaseModel):
    """Structured statistics for cache monitoring."""

    hits: int = Field(default=0, description="Total cache hit count")
    misses: int = Field(default=0, description="Total cache miss count")
    evictions: int = Field(default=0, description="Total evicted entries count")
    size: int = Field(default=0, description="Current number of entries stored")
    capacity: int = Field(default=0, description="Maximum cache capacity")
    memory_used_bytes: int = Field(default=0, description="Estimated memory consumption in bytes")

    @property
    def hit_rate(self) -> float:
        """Calculate cache hit ratio (0.0 to 1.0)."""
        total = self.hits + self.misses
        if total == 0:
            return 0.0
        return self.hits / total

    @property
    def miss_rate(self) -> float:
        """Calculate cache miss ratio (0.0 to 1.0)."""
        total = self.hits + self.misses
        if total == 0:
            return 0.0
        return self.misses / total


class CacheEntry(Generic[K, V]):
    """Represents an individual cache entry with metadata."""

    __slots__ = (
        "created_at",
        "frequency",
        "key",
        "last_accessed",
        "size_bytes",
        "ttl",
        "value",
    )

    def __init__(
        self,
        key: K,
        value: V,
        ttl: float | None = None,
        frequency: int = 1,
        size_bytes: int = 0,
        created_at: float | None = None,
    ) -> None:
        now = time.time() if created_at is None else created_at
        self.key: K = key
        self.value: V = value
        self.ttl: float | None = ttl
        self.frequency: int = frequency
        self.size_bytes: int = size_bytes
        self.created_at: float = now
        self.last_accessed: float = now

    def is_expired(self, current_time: float | None = None) -> bool:
        """Check whether entry has passed its time-to-live threshold."""
        if self.ttl is None:
            return False
        now = time.time() if current_time is None else current_time
        return (now - self.created_at) > self.ttl

    def remaining_ttl(self, current_time: float | None = None) -> float | None:
        """Return remaining seconds before expiration, or None if TTL is not set."""
        if self.ttl is None:
            return None
        now = time.time() if current_time is None else current_time
        remaining = self.ttl - (now - self.created_at)
        return max(0.0, remaining)

    def __repr__(self) -> str:
        return (
            f"CacheEntry(key={self.key!r}, value={self.value!r}, freq={self.frequency}, "
            f"ttl={self.ttl}, size={self.size_bytes})"
        )


class RateLimitResult(BaseModel):
    """Result of a rate limit evaluation."""

    allowed: bool = Field(description="Whether the request is permitted")
    remaining: float = Field(description="Remaining requests or tokens in the window")
    reset_after: float = Field(description="Seconds until limit resets completely")
    retry_after: float = Field(default=0.0, description="Seconds caller should back off if denied")
    limit: float = Field(description="Max capacity or burst allowance")
    key: str = Field(default="default", description="Subject or partition key evaluated")
    metadata: dict[str, Any] = Field(default_factory=dict, description="Diagnostic metadata")
