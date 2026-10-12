"""Unit tests for LRUCache."""

import time

import pytest

from memshield.cache.lru import LRUCache
from memshield.core.exceptions import KeyNotFoundError


@pytest.mark.unit
def test_lru_cache_initialization():
    cache = LRUCache(capacity=5)
    assert cache.capacity == 5
    assert cache.size() == 0
    assert len(cache) == 0

    with pytest.raises(ValueError):
        LRUCache(capacity=0)

    with pytest.raises(ValueError):
        LRUCache(capacity=-10)


@pytest.mark.unit
def test_lru_cache_basic_put_get():
    cache = LRUCache(capacity=3)
    cache.put("a", 1)
    cache.put("b", 2)
    cache.put("c", 3)

    assert cache.get("a") == 1
    assert cache.get("b") == 2
    assert cache.get("c") == 3
    assert cache.get("d") is None
    assert cache.get("d", default=999) == 999


@pytest.mark.unit
def test_lru_eviction_order():
    cache = LRUCache(capacity=3)
    cache.put("k1", 1)
    cache.put("k2", 2)
    cache.put("k3", 3)

    # Access k1 to make k2 the LRU
    assert cache.get("k1") == 1

    # Put k4 -> should evict k2
    cache.put("k4", 4)

    assert cache.get("k2") is None
    assert cache.get("k1") == 1
    assert cache.get("k3") == 3
    assert cache.get("k4") == 4


@pytest.mark.unit
def test_lru_update_existing_key():
    cache = LRUCache(capacity=2)
    cache.put("x", 10)
    cache.put("y", 20)
    cache.put("x", 99)  # update x, making y the LRU

    cache.put("z", 30)  # should evict y
    assert cache.get("x") == 99
    assert cache.get("y") is None
    assert cache.get("z") == 30


@pytest.mark.unit
def test_lru_dict_style_access():
    cache = LRUCache(capacity=2)
    cache["name"] = "Alice"
    assert "name" in cache
    assert cache["name"] == "Alice"
    assert len(cache) == 1

    del cache["name"]
    assert "name" not in cache
    assert len(cache) == 0

    with pytest.raises(KeyNotFoundError):
        _ = cache["missing"]

    with pytest.raises(KeyNotFoundError):
        del cache["missing"]


@pytest.mark.unit
def test_lru_evict_and_clear():
    cache = LRUCache(capacity=3)
    cache.put("a", 1)
    cache.put("b", 2)

    assert cache.evict("a") is True
    assert cache.evict("a") is False
    assert cache.size() == 1

    cache.clear()
    assert cache.size() == 0
    assert cache.get("b") is None


@pytest.mark.unit
def test_lru_stats():
    cache = LRUCache(capacity=2)
    cache.put("a", 1)
    cache.put("b", 2)

    _ = cache.get("a")  # hit
    _ = cache.get("b")  # hit
    _ = cache.get("c")  # miss
    cache.put("d", 4)  # evicts 'a'

    stats = cache.stats()
    assert stats.hits == 2
    assert stats.misses == 1
    assert stats.evictions == 1
    assert stats.size == 2
    assert stats.capacity == 2
    assert stats.hit_rate == 2 / 3
    assert stats.miss_rate == 1 / 3
    assert stats.memory_used_bytes > 0


@pytest.mark.unit
def test_lru_ttl_expiration():
    cache = LRUCache(capacity=5, default_ttl=0.05)
    cache.put("fast", "val1")
    cache.put("slow", "val2", ttl=10.0)

    assert cache.get("fast") == "val1"
    assert cache.contains("fast") is True

    time.sleep(0.08)

    # 'fast' has expired
    assert cache.get("fast") is None
    assert cache.contains("fast") is False
    # 'slow' still valid
    assert cache.get("slow") == "val2"

    # sweep expired
    cache.put("expired_item", "xyz", ttl=0.01)
    time.sleep(0.02)
    purged = cache.sweep_expired()
    assert purged >= 1
