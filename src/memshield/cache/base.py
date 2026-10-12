"""Base cache interface and abstract protocol."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Generic, TypeVar

from memshield.core.exceptions import KeyNotFoundError
from memshield.core.models import CacheStats

K = TypeVar("K")
V = TypeVar("V")


class BaseCache(ABC, Generic[K, V]):
    """Abstract base class establishing the contract for all caching implementations."""

    @abstractmethod
    def get(self, key: K, default: V | None = None) -> V | None:
        """Retrieve value for key, returning default if absent or expired."""

    @abstractmethod
    def put(self, key: K, value: V, ttl: float | None = None) -> None:
        """Store value under key, optionally overriding default TTL."""

    @abstractmethod
    def evict(self, key: K) -> bool:
        """Remove key from cache, returning True if key was present."""

    @abstractmethod
    def contains(self, key: K) -> bool:
        """Check presence of unexpired key without modifying access statistics."""

    @abstractmethod
    def clear(self) -> None:
        """Purge all entries from the cache."""

    @abstractmethod
    def size(self) -> int:
        """Return the current number of active entries."""

    @abstractmethod
    def stats(self) -> CacheStats:
        """Return point-in-time cache statistics snapshot."""

    def __getitem__(self, key: K) -> V:
        sentinel = object()
        val = self.get(key, default=sentinel)  # type: ignore[arg-type]
        if val is sentinel:
            raise KeyNotFoundError(f"Key {key!r} not found or expired")
        return val  # type: ignore[return-value]

    def __setitem__(self, key: K, value: V) -> None:
        self.put(key, value)

    def __delitem__(self, key: K) -> None:
        if not self.evict(key):
            raise KeyNotFoundError(f"Key {key!r} not found")

    def __contains__(self, key: object) -> bool:
        return self.contains(key)  # type: ignore[arg-type]

    def __len__(self) -> int:
        return self.size()
