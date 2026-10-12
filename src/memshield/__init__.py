"""MemShield: Production-Grade Concurrency-Safe Cache Engine & Rate Limiter.

Features:
- Deterministic O(1) Least Frequently Used (LFU) cache with frequency bucket linked lists.
- High-throughput O(1) Least Recently Used (LRU) cache with hash-map & doubly-linked list.
- Active & lazy Time-To-Live (TTL) cache with min-heap sweeper daemon.
- Strict Byte-Budget cache with deep memory estimation.
- Continuous microsecond refill Token Bucket rate limiter.
- Zero-leakage Sliding Window Log & memory-efficient Sliding Window Counter rate limiters.
- Multi-tier cascading atomic rate limiters.
- Starvation-free Fair Reader-Writer Lock (RWLock).
- Performance telemetry and metrics collector.
"""

from memshield.cache.base import BaseCache
from memshield.cache.budget import ByteBudgetCache
from memshield.cache.lfu import LFUCache
from memshield.cache.lru import LRUCache
from memshield.cache.ttl import TTLCache
from memshield.core.exceptions import (
    CacheCapacityError,
    KeyNotFoundError,
    LockTimeoutError,
    MemShieldError,
    RateLimitExceededError,
)
from memshield.core.models import (
    CacheEntry,
    CacheStats,
    EvictionPolicy,
    RateLimitResult,
)
from memshield.core.sizing import estimate_object_size
from memshield.limiter.base import BaseRateLimiter
from memshield.limiter.composite import MultiTierRateLimiter
from memshield.limiter.sliding_counter import SlidingWindowCounterRateLimiter
from memshield.limiter.sliding_log import SlidingWindowLogRateLimiter
from memshield.limiter.token_bucket import TokenBucketRateLimiter
from memshield.metrics.collector import MetricsCollector
from memshield.structures.dll import DoublyLinkedList, Node
from memshield.structures.rwlock import FairRWLock, RWLock

__version__ = "1.0.0"

__all__ = [
    "BaseCache",
    "BaseRateLimiter",
    "ByteBudgetCache",
    "CacheCapacityError",
    "CacheEntry",
    "CacheStats",
    "DoublyLinkedList",
    "EvictionPolicy",
    "FairRWLock",
    "KeyNotFoundError",
    "LFUCache",
    "LRUCache",
    "LockTimeoutError",
    "MemShieldError",
    "MetricsCollector",
    "MultiTierRateLimiter",
    "Node",
    "RWLock",
    "RateLimitExceededError",
    "RateLimitResult",
    "SlidingWindowCounterRateLimiter",
    "SlidingWindowLogRateLimiter",
    "TTLCache",
    "TokenBucketRateLimiter",
    "__version__",
    "estimate_object_size",
]
