"""Unit tests for core models, schemas, and sizing estimators."""

import pytest

from memshield.core.exceptions import RateLimitExceededError
from memshield.core.models import CacheEntry, CacheStats, EvictionPolicy, RateLimitResult
from memshield.core.sizing import estimate_object_size


@pytest.mark.unit
def test_cache_entry_methods():
    entry = CacheEntry(key="k", value="v", ttl=5.0, created_at=100.0)
    assert entry.key == "k"
    assert entry.value == "v"
    assert entry.remaining_ttl(current_time=102.0) == 3.0
    assert entry.remaining_ttl(current_time=110.0) == 0.0
    assert not entry.is_expired(current_time=102.0)
    assert entry.is_expired(current_time=106.0)
    assert "k" in repr(entry)

    entry_no_ttl = CacheEntry("k2", "v2")
    assert not entry_no_ttl.is_expired()
    assert entry_no_ttl.remaining_ttl() is None


@pytest.mark.unit
def test_cache_stats_zero_rates():
    stats = CacheStats(hits=0, misses=0, evictions=0)
    assert stats.hit_rate == 0.0
    assert stats.miss_rate == 0.0


@pytest.mark.unit
def test_rate_limit_models_and_exceptions():
    err = RateLimitExceededError("Too fast", retry_after=2.5)
    assert str(err) == "Too fast"
    assert err.retry_after == 2.5

    result = RateLimitResult(
        allowed=True,
        remaining=10.0,
        reset_after=30.0,
        limit=100.0,
        key="api_key_1",
    )
    assert result.allowed is True
    assert result.limit == 100.0
    assert EvictionPolicy.LRU.value == "lru"


class CustomClassWithDict:
    def __init__(self) -> None:
        self.attr1 = "hello"
        self.attr2 = [1, 2, 3]


class CustomClassWithSlots:
    __slots__ = ("x", "y")

    def __init__(self) -> None:
        self.x = 10
        self.y = "world"


@pytest.mark.unit
def test_estimate_object_size_custom_classes():
    obj1 = CustomClassWithDict()
    size1 = estimate_object_size(obj1)
    assert size1 > 0

    obj2 = CustomClassWithSlots()
    size2 = estimate_object_size(obj2)
    assert size2 > 0
