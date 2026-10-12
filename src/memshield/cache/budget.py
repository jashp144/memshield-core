"""Byte-Budget cache with dynamic memory usage estimation and automatic eviction."""

from __future__ import annotations

import time
from typing import Generic, TypeVar

from memshield.cache.base import BaseCache
from memshield.core.exceptions import CacheCapacityError
from memshield.core.models import CacheStats
from memshield.core.sizing import estimate_object_size
from memshield.structures.dll import DoublyLinkedList, Node
from memshield.structures.rwlock import FairRWLock

K = TypeVar("K")
V = TypeVar("V")


class ByteBudgetCache(BaseCache[K, V], Generic[K, V]):
    """Thread-safe cache enforcing strict upper memory bounds in bytes."""

    def __init__(self, max_bytes: int = 10 * 1024 * 1024, default_ttl: float | None = None) -> None:
        if max_bytes <= 0:
            raise ValueError(f"max_bytes must be positive integer, got {max_bytes}")
        self.max_bytes: int = max_bytes
        self.default_ttl: float | None = default_ttl
        self._items: dict[K, Node[K, V]] = {}
        self._dll: DoublyLinkedList[K, V] = DoublyLinkedList()
        self._current_bytes: int = 0
        self._lock: FairRWLock = FairRWLock()
        self._hits: int = 0
        self._misses: int = 0
        self._evictions: int = 0

    @property
    def current_bytes(self) -> int:
        """Current estimated memory consumption in bytes."""
        with self._lock.reader():
            return self._current_bytes

    def get(self, key: K, default: V | None = None) -> V | None:
        """Retrieve entry by key. Promotes unexpired entry to MRU."""
        with self._lock.writer():
            node = self._items.get(key)
            if node is None:
                self._misses += 1
                return default

            if node.is_expired():
                self._dll.detach(node)
                self._items.pop(key, None)
                self._current_bytes -= node.size_bytes
                self._evictions += 1
                self._misses += 1
                return default

            self._dll.move_to_tail(node)
            node.last_accessed = time.time()
            self._hits += 1
            return node.value

    def put(self, key: K, value: V, ttl: float | None = None) -> None:
        """Store key-value pair, evicting LRU items until memory usage is under budget."""
        item_size = estimate_object_size(key) + estimate_object_size(value)
        if item_size > self.max_bytes:
            raise CacheCapacityError(
                f"Item size ({item_size} bytes) exceeds total budget ({self.max_bytes} bytes)"
            )

        effective_ttl = self.default_ttl if ttl is None else ttl
        with self._lock.writer():
            # If key already exists, subtract its prior size first
            if key in self._items:
                old_node = self._items[key]
                self._current_bytes -= old_node.size_bytes
                self._dll.detach(old_node)

            # Evict LRU entries until new item fits within budget
            while (self._current_bytes + item_size > self.max_bytes) and self._items:
                victim = self._dll.pop_head()
                if victim is not None:
                    self._items.pop(victim.key, None)
                    self._current_bytes -= victim.size_bytes
                    self._evictions += 1

            new_node = Node(key=key, value=value, ttl=effective_ttl, size_bytes=item_size)
            self._dll.append(new_node)
            self._items[key] = new_node
            self._current_bytes += item_size

    def evict(self, key: K) -> bool:
        """Evict entry by key."""
        with self._lock.writer():
            node = self._items.pop(key, None)
            if node is None:
                return False
            self._dll.detach(node)
            self._current_bytes -= node.size_bytes
            self._evictions += 1
            return True

    def contains(self, key: K) -> bool:
        """Check presence of unexpired key."""
        with self._lock.reader():
            node = self._items.get(key)
            if node is None:
                return False
            return not node.is_expired()

    def clear(self) -> None:
        """Purge all entries."""
        with self._lock.writer():
            self._items.clear()
            self._dll.clear()
            self._current_bytes = 0

    def size(self) -> int:
        """Return number of cached entries."""
        with self._lock.reader():
            return len(self._items)

    def sweep_expired(self) -> int:
        """Purge all expired entries. Returns count of purged items."""
        now = time.time()
        purged = 0
        with self._lock.writer():
            expired_keys = [
                k for k, node in self._items.items() if node.is_expired(current_time=now)
            ]
            for k in expired_keys:
                node = self._items.pop(k, None)
                if node is not None:
                    self._dll.detach(node)
                    self._current_bytes -= node.size_bytes
                    purged += 1
                    self._evictions += 1
        return purged

    def stats(self) -> CacheStats:
        """Snapshot of cache activity."""
        with self._lock.reader():
            return CacheStats(
                hits=self._hits,
                misses=self._misses,
                evictions=self._evictions,
                size=len(self._items),
                capacity=self.max_bytes,
                memory_used_bytes=self._current_bytes,
            )
