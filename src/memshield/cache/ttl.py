"""Time-To-Live (TTL) cache with active min-heap sweep and lazy expiration."""

from __future__ import annotations

import heapq
import threading
import time
from typing import Generic, TypeVar

from memshield.cache.base import BaseCache
from memshield.core.models import CacheStats
from memshield.core.sizing import estimate_object_size
from memshield.structures.rwlock import FairRWLock

K = TypeVar("K")
V = TypeVar("V")


class _TTLEntry(Generic[V]):
    __slots__ = ("created_at", "expire_at", "ttl", "value")

    def __init__(self, value: V, ttl: float, created_at: float) -> None:
        self.value: V = value
        self.ttl: float = ttl
        self.created_at: float = created_at
        self.expire_at: float = created_at + ttl

    def is_expired(self, current_time: float) -> bool:
        return current_time > self.expire_at


class TTLCache(BaseCache[K, V], Generic[K, V]):
    """Thread-safe Time-To-Live cache combining fast lazy checks with min-heap active sweeps."""

    def __init__(self, capacity: int = 1000, default_ttl: float = 60.0) -> None:
        if capacity <= 0:
            raise ValueError(f"Capacity must be positive integer, got {capacity}")
        if default_ttl <= 0:
            raise ValueError(f"default_ttl must be positive, got {default_ttl}")

        self.capacity: int = capacity
        self.default_ttl: float = default_ttl
        self._items: dict[K, _TTLEntry[V]] = {}
        # Min-heap of (expire_at, key)
        self._heap: list[tuple[float, K]] = []
        self._lock: FairRWLock = FairRWLock()
        self._hits: int = 0
        self._misses: int = 0
        self._evictions: int = 0

        self._cleanup_thread: threading.Thread | None = None
        self._stop_event: threading.Event = threading.Event()

    def get(self, key: K, default: V | None = None) -> V | None:
        """Retrieve entry by key. Returns default if expired or missing."""
        now = time.time()
        with self._lock.writer():
            entry = self._items.get(key)
            if entry is None:
                self._misses += 1
                return default

            if entry.is_expired(now):
                del self._items[key]
                self._evictions += 1
                self._misses += 1
                return default

            self._hits += 1
            return entry.value

    def put(self, key: K, value: V, ttl: float | None = None) -> None:
        """Store key-value pair with active TTL."""
        effective_ttl = self.default_ttl if ttl is None else ttl
        if effective_ttl <= 0:
            raise ValueError(f"TTL must be positive, got {effective_ttl}")

        now = time.time()
        with self._lock.writer():
            # If at capacity, perform an immediate sweep of already expired entries
            if len(self._items) >= self.capacity:
                self._sweep_expired_locked(now)

            # If still at capacity, evict the earliest expiring item from heap
            if len(self._items) >= self.capacity:
                while self._heap:
                    _, earliest_key = heapq.heappop(self._heap)
                    if earliest_key in self._items:
                        del self._items[earliest_key]
                        self._evictions += 1
                        break

            entry = _TTLEntry(value=value, ttl=effective_ttl, created_at=now)
            self._items[key] = entry
            heapq.heappush(self._heap, (entry.expire_at, key))

    def evict(self, key: K) -> bool:
        """Manually evict a key from the cache."""
        with self._lock.writer():
            if key in self._items:
                del self._items[key]
                self._evictions += 1
                return True
            return False

    def contains(self, key: K) -> bool:
        """Check presence of unexpired key."""
        now = time.time()
        with self._lock.reader():
            entry = self._items.get(key)
            if entry is None:
                return False
            return not entry.is_expired(now)

    def clear(self) -> None:
        """Clear all entries and heap."""
        with self._lock.writer():
            self._items.clear()
            self._heap.clear()

    def size(self) -> int:
        """Return number of currently active unexpired entries."""
        now = time.time()
        with self._lock.reader():
            return sum(1 for e in self._items.values() if not e.is_expired(now))

    def sweep_expired(self) -> int:
        """Active min-heap sweep purging all expired items in O(k log N)."""
        now = time.time()
        with self._lock.writer():
            return self._sweep_expired_locked(now)

    def _sweep_expired_locked(self, now: float) -> int:
        purged = 0
        while self._heap and self._heap[0][0] <= now:
            expire_at, key = heapq.heappop(self._heap)
            current_entry = self._items.get(key)
            if current_entry is not None and current_entry.expire_at <= now:
                del self._items[key]
                self._evictions += 1
                purged += 1
        return purged

    def start_background_cleanup(self, interval_seconds: float = 1.0) -> None:
        """Start an autonomous background sweeper daemon."""
        if self._cleanup_thread is not None and self._cleanup_thread.is_alive():
            return

        self._stop_event.clear()

        def _cleanup_loop() -> None:
            while not self._stop_event.wait(interval_seconds):
                self.sweep_expired()

        self._cleanup_thread = threading.Thread(
            target=_cleanup_loop, name="memshield-ttl-worker", daemon=True
        )
        self._cleanup_thread.start()

    def stop_background_cleanup(self) -> None:
        """Stop autonomous background sweeper daemon."""
        self._stop_event.set()
        if self._cleanup_thread is not None:
            self._cleanup_thread.join(timeout=2.0)
            self._cleanup_thread = None

    def stats(self) -> CacheStats:
        """Produce a diagnostic snapshot of TTL cache activity."""
        now = time.time()
        with self._lock.reader():
            active_items = {k: e for k, e in self._items.items() if not e.is_expired(now)}
            memory_bytes = sum(
                estimate_object_size(k) + estimate_object_size(e.value)
                for k, e in active_items.items()
            )
            return CacheStats(
                hits=self._hits,
                misses=self._misses,
                evictions=self._evictions,
                size=len(active_items),
                capacity=self.capacity,
                memory_used_bytes=memory_bytes,
            )
