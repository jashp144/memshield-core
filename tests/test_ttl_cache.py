"""Unit tests for TTLCache with active min-heap and background cleanup."""

import time

import pytest

from memshield.cache.ttl import TTLCache


@pytest.mark.unit
def test_ttl_cache_initialization():
    cache = TTLCache(capacity=10, default_ttl=5.0)
    assert cache.capacity == 10
    assert cache.default_ttl == 5.0
    assert cache.size() == 0

    with pytest.raises(ValueError):
        TTLCache(capacity=0)

    with pytest.raises(ValueError):
        TTLCache(default_ttl=-1)


@pytest.mark.unit
def test_ttl_cache_lazy_expiration():
    cache = TTLCache(capacity=5, default_ttl=0.05)
    cache.put("k1", "v1")
    cache.put("k2", "v2", ttl=1.0)

    assert cache.get("k1") == "v1"
    assert cache.contains("k1") is True

    time.sleep(0.08)

    assert cache.get("k1") is None
    assert cache.contains("k1") is False
    assert cache.get("k2") == "v2"


@pytest.mark.unit
def test_ttl_cache_active_min_heap_sweep():
    cache = TTLCache(capacity=10, default_ttl=10.0)
    cache.put("a", 1, ttl=0.02)
    cache.put("b", 2, ttl=0.02)
    cache.put("c", 3, ttl=10.0)

    assert cache.size() == 3
    time.sleep(0.05)

    purged = cache.sweep_expired()
    assert purged == 2
    assert cache.size() == 1
    assert cache.get("c") == 3


@pytest.mark.unit
def test_ttl_cache_capacity_eviction():
    cache = TTLCache(capacity=2, default_ttl=10.0)
    cache.put("first", 1, ttl=0.01)
    time.sleep(0.02)
    # Cache has 1 expired item; inserting 2 more should sweep and succeed without dropping valid items
    cache.put("second", 2)
    cache.put("third", 3)

    assert cache.get("second") == 2
    assert cache.get("third") == 3


@pytest.mark.unit
def test_ttl_cache_background_cleanup():
    cache = TTLCache(capacity=10, default_ttl=0.02)
    cache.put("temp1", "val1")
    cache.put("temp2", "val2")

    cache.start_background_cleanup(interval_seconds=0.03)
    time.sleep(0.08)

    # Background worker should have purged expired entries
    assert cache.size() == 0
    cache.stop_background_cleanup()


@pytest.mark.unit
def test_ttl_cache_stats_and_clear():
    cache = TTLCache(capacity=5, default_ttl=60.0)
    cache.put("x", 10)
    _ = cache.get("x")
    _ = cache.get("missing")
    cache.evict("x")

    stats = cache.stats()
    assert stats.hits == 1
    assert stats.misses == 1
    assert stats.evictions == 1

    cache.put("y", 20)
    cache.clear()
    assert cache.size() == 0
