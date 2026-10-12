"""Unit tests for LFUCache with frequency elevation and tie-breaking eviction."""

import time

import pytest

from memshield.cache.lfu import LFUCache
from memshield.core.exceptions import KeyNotFoundError


@pytest.mark.unit
def test_lfu_cache_initialization():
    cache = LFUCache(capacity=3)
    assert cache.capacity == 3
    assert cache.size() == 0

    with pytest.raises(ValueError):
        LFUCache(capacity=0)


@pytest.mark.unit
def test_lfu_frequency_elevation_and_eviction():
    # Capacity 3: Insert A, B, C
    cache = LFUCache(capacity=3)
    cache.put("A", 10)
    cache.put("B", 20)
    cache.put("C", 30)

    # Access A twice -> freq becomes 3
    assert cache.get("A") == 10
    assert cache.get("A") == 10

    # Access B once -> freq becomes 2
    assert cache.get("B") == 20

    # C has freq 1. Inserting D should evict C!
    cache.put("D", 40)
    assert cache.get("C") is None
    assert cache.get("A") == 10
    assert cache.get("B") == 20
    assert cache.get("D") == 40

    # Now promote D to freq 3
    assert cache.get("D") == 40
    assert cache.get("D") == 40

    # Frequencies: A=4, D=3, B=2.
    # Inserting E should evict B!
    cache.put("E", 50)
    assert cache.get("B") is None
    assert cache.get("A") == 10
    assert cache.get("D") == 40
    assert cache.get("E") == 50


@pytest.mark.unit
def test_lfu_tie_breaking_lru():
    # When frequencies are tied, the least recently used within that frequency bucket is evicted
    cache = LFUCache(capacity=2)
    cache.put("X", 100)
    cache.put("Y", 200)

    # Both X and Y have frequency 1, but X was inserted before Y (older).
    # Inserting Z should evict X!
    cache.put("Z", 300)

    assert cache.get("X") is None
    assert cache.get("Y") == 200
    assert cache.get("Z") == 300


@pytest.mark.unit
def test_lfu_update_key():
    cache = LFUCache(capacity=2)
    cache.put("k", 1)
    assert cache.get("k") == 1  # freq = 2

    cache.put("k", 999)  # update value, freq elevated to 3
    assert cache.get("k") == 999

    cache.put("other", 2)
    # Insert third item; 'other' (freq 1) must be evicted, 'k' (freq 4) must stay
    cache.put("new", 3)
    assert cache.get("other") is None
    assert cache.get("k") == 999
    assert cache.get("new") == 3


@pytest.mark.unit
def test_lfu_evict_and_clear():
    cache = LFUCache(capacity=3)
    cache.put("a", 1)
    cache.put("b", 2)

    assert cache.evict("a") is True
    assert cache.evict("a") is False
    assert cache.size() == 1
    assert "a" not in cache

    cache.clear()
    assert cache.size() == 0
    assert cache.get("b") is None


@pytest.mark.unit
def test_lfu_dict_access_and_exceptions():
    cache = LFUCache(capacity=2)
    cache["m"] = 500
    assert cache["m"] == 500
    assert "m" in cache

    del cache["m"]
    assert "m" not in cache

    with pytest.raises(KeyNotFoundError):
        _ = cache["missing"]

    with pytest.raises(KeyNotFoundError):
        del cache["missing"]


@pytest.mark.unit
def test_lfu_stats_and_ttl():
    cache = LFUCache(capacity=2, default_ttl=0.05)
    cache.put("exp", 10)
    assert cache.get("exp") == 10  # hit

    time.sleep(0.08)
    assert cache.get("exp") is None  # miss & lazy eviction

    stats = cache.stats()
    assert stats.hits == 1
    assert stats.misses == 1
    assert stats.evictions == 1
    assert stats.size == 0

    # sweep
    cache.put("item1", 1, ttl=0.01)
    time.sleep(0.02)
    assert cache.sweep_expired() == 1
