"""High-performance thread-safe O(1) LRU (Least Recently Used) cache."""

from __future__ import annotations

import time
from typing import Generic, TypeVar

from memshield.cache.base import BaseCache
from memshield.core.models import CacheStats
from memshield.core.sizing import estimate_object_size
from memshield.structures.dll import DoublyLinkedList, Node
from memshield.structures.rwlock import FairRWLock

K = TypeVar("K")
V = TypeVar("V")


class LRUCache(BaseCache[K, V], Generic[K, V]):
    """Thread-safe O(1) Least Recently Used cache backed by a Doubly-Linked List and Hash Map."""

    def __init__(self, capacity: int = 1000, default_ttl: float | None = None) -> None:
        if capacity <= 0:
            raise ValueError(f"Capacity must be positive integer, got {capacity}")
        self.capacity: int = capacity
        self.default_ttl: float | None = default_ttl
        self._items: dict[K, Node[K, V]] = {}
        self._dll: DoublyLinkedList[K, V] = DoublyLinkedList()
        self._lock: FairRWLock = FairRWLock()
        self._hits: int = 0
        self._misses: int = 0
        self._evictions: int = 0

    def get(self, key: K, default: V | None = None) -> V | None:
        """Retrieve entry by key in O(1). Promotes hit entries to Most Recently Used position."""
        with self._lock.writer():
            node = self._items.get(key)
            if node is None:
                self._misses += 1
                return default

            if node.is_expired():
                self._dll.detach(node)
                self._items.pop(key, None)
                self._evictions += 1
                self._misses += 1
                return default

            self._dll.move_to_tail(node)
            node.last_accessed = time.time()
            self._hits += 1
            return node.value

    def put(self, key: K, value: V, ttl: float | None = None) -> None:
        """Store key-value pair in O(1). Evicts least recently used entry if at capacity."""
        effective_ttl = self.default_ttl if ttl is None else ttl
        with self._lock.writer():
            if key in self._items:
                node = self._items[key]
                node.value = value
                node.ttl = effective_ttl
                node.created_at = time.time()
                node.last_accessed = time.time()
                self._dll.move_to_tail(node)
                return

            if len(self._items) >= self.capacity:
                lru_node = self._dll.pop_head()
                if lru_node is not None:
                    self._items.pop(lru_node.key, None)
                    self._evictions += 1

            new_node = Node(key=key, value=value, ttl=effective_ttl)
            self._dll.append(new_node)
            self._items[key] = new_node

    def evict(self, key: K) -> bool:
        """Explicitly remove a key from cache in O(1)."""
        with self._lock.writer():
            node = self._items.pop(key, None)
            if node is None:
                return False
            self._dll.detach(node)
            self._evictions += 1
            return True

    def contains(self, key: K) -> bool:
        """Check key membership without altering LRU order."""
        with self._lock.reader():
            node = self._items.get(key)
            if node is None:
                return False
            return not node.is_expired()

    def clear(self) -> None:
        """Evict all cached entries."""
        with self._lock.writer():
            self._items.clear()
            self._dll.clear()

    def size(self) -> int:
        """Return the count of active cache entries."""
        with self._lock.reader():
            return len(self._items)

    def sweep_expired(self) -> int:
        """Active expiration sweep across all stored entries. Returns number of purged items."""
        now = time.time()
        purged = 0
        with self._lock.writer():
            expired_keys = [
                key for key, node in self._items.items() if node.is_expired(current_time=now)
            ]
            for key in expired_keys:
                node = self._items.pop(key, None)
                if node is not None:
                    self._dll.detach(node)
                    purged += 1
                    self._evictions += 1
        return purged

    def stats(self) -> CacheStats:
        """Produce a diagnostic snapshot of cache activity."""
        with self._lock.reader():
            memory_bytes = sum(
                estimate_object_size(k) + estimate_object_size(n.value)
                for k, n in self._items.items()
            )
            return CacheStats(
                hits=self._hits,
                misses=self._misses,
                evictions=self._evictions,
                size=len(self._items),
                capacity=self.capacity,
                memory_used_bytes=memory_bytes,
            )
