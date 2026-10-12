"""Genuine O(1) LFU (Least Frequently Used) cache with frequency bucket linked lists."""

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


class LFUCache(BaseCache[K, V], Generic[K, V]):
    """Thread-safe O(1) Least Frequently Used cache using frequency bucket linked lists.

    Every get() and put() operation completes in deterministic O(1) time complexity.
    Ties within the same frequency bucket are resolved using LRU (least recently used) order.
    """

    def __init__(self, capacity: int = 1000, default_ttl: float | None = None) -> None:
        if capacity <= 0:
            raise ValueError(f"Capacity must be positive integer, got {capacity}")
        self.capacity: int = capacity
        self.default_ttl: float | None = default_ttl
        self._key_to_node: dict[K, Node[K, V]] = {}
        self._freq_to_dll: dict[int, DoublyLinkedList[K, V]] = {}
        self._min_freq: int = 1
        self._lock: FairRWLock = FairRWLock()
        self._hits: int = 0
        self._misses: int = 0
        self._evictions: int = 0

    def _touch(self, node: Node[K, V]) -> None:
        """Promote node frequency bucket from f to f+1 in strict O(1)."""
        old_freq = node.freq
        old_dll = self._freq_to_dll[old_freq]
        old_dll.detach(node)

        if old_dll.is_empty():
            del self._freq_to_dll[old_freq]
            if self._min_freq == old_freq:
                self._min_freq = old_freq + 1

        node.freq += 1
        node.last_accessed = time.time()
        new_freq = node.freq
        if new_freq not in self._freq_to_dll:
            self._freq_to_dll[new_freq] = DoublyLinkedList()
        self._freq_to_dll[new_freq].append(node)

    def _remove_node_internal(self, node: Node[K, V]) -> None:
        """Remove a node from key map and its frequency bucket in O(1)."""
        freq = node.freq
        if freq in self._freq_to_dll:
            dll = self._freq_to_dll[freq]
            dll.detach(node)
            if dll.is_empty():
                del self._freq_to_dll[freq]
        self._key_to_node.pop(node.key, None)

    def get(self, key: K, default: V | None = None) -> V | None:
        """Retrieve entry by key in O(1). Increments frequency bucket and updates recency."""
        with self._lock.writer():
            node = self._key_to_node.get(key)
            if node is None:
                self._misses += 1
                return default

            if node.is_expired():
                self._remove_node_internal(node)
                self._evictions += 1
                self._misses += 1
                return default

            self._touch(node)
            self._hits += 1
            return node.value

    def put(self, key: K, value: V, ttl: float | None = None) -> None:
        """Store key-value pair in O(1). Evicts least frequently used entry if full."""
        effective_ttl = self.default_ttl if ttl is None else ttl
        with self._lock.writer():
            if key in self._key_to_node:
                node = self._key_to_node[key]
                node.value = value
                node.ttl = effective_ttl
                node.created_at = time.time()
                self._touch(node)
                return

            if len(self._key_to_node) >= self.capacity:
                # Evict least recently used node from the minimum frequency bucket in O(1)
                min_dll = self._freq_to_dll.get(self._min_freq)
                if min_dll is not None and not min_dll.is_empty():
                    victim = min_dll.pop_head()
                    if victim is not None:
                        self._key_to_node.pop(victim.key, None)
                        self._evictions += 1
                    if min_dll.is_empty():
                        self._freq_to_dll.pop(self._min_freq, None)

            # Insert new entry with frequency = 1
            new_node = Node(key=key, value=value, freq=1, ttl=effective_ttl)
            self._key_to_node[key] = new_node
            if 1 not in self._freq_to_dll:
                self._freq_to_dll[1] = DoublyLinkedList()
            self._freq_to_dll[1].append(new_node)
            self._min_freq = 1

    def evict(self, key: K) -> bool:
        """Explicitly purge key from LFU cache in O(1)."""
        with self._lock.writer():
            node = self._key_to_node.get(key)
            if node is None:
                return False
            self._remove_node_internal(node)
            self._evictions += 1
            return True

    def contains(self, key: K) -> bool:
        """Check presence of unexpired key without modifying access frequency."""
        with self._lock.reader():
            node = self._key_to_node.get(key)
            if node is None:
                return False
            return not node.is_expired()

    def clear(self) -> None:
        """Purge all entries and frequency buckets."""
        with self._lock.writer():
            self._key_to_node.clear()
            self._freq_to_dll.clear()
            self._min_freq = 1

    def size(self) -> int:
        """Return the count of active cache entries."""
        with self._lock.reader():
            return len(self._key_to_node)

    def sweep_expired(self) -> int:
        """Actively remove expired keys from all buckets. Returns count of purged keys."""
        now = time.time()
        purged = 0
        with self._lock.writer():
            expired = [
                node for node in self._key_to_node.values() if node.is_expired(current_time=now)
            ]
            for node in expired:
                self._remove_node_internal(node)
                self._evictions += 1
                purged += 1
        return purged

    def stats(self) -> CacheStats:
        """Produce a diagnostic snapshot of LFU cache activity."""
        with self._lock.reader():
            memory_bytes = sum(
                estimate_object_size(k) + estimate_object_size(n.value)
                for k, n in self._key_to_node.items()
            )
            return CacheStats(
                hits=self._hits,
                misses=self._misses,
                evictions=self._evictions,
                size=len(self._key_to_node),
                capacity=self.capacity,
                memory_used_bytes=memory_bytes,
            )
