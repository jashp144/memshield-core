"""Unit tests for ByteBudgetCache and memory sizing estimation."""

import pytest

from memshield.cache.budget import ByteBudgetCache
from memshield.core.exceptions import CacheCapacityError
from memshield.core.sizing import estimate_object_size


@pytest.mark.unit
def test_estimate_object_size_primitives_and_containers():
    assert estimate_object_size(42) > 0
    assert estimate_object_size("hello world") > 0
    assert estimate_object_size([1, 2, 3]) > estimate_object_size(1)
    assert estimate_object_size({"k": "v"}) > estimate_object_size("k")

    # Cyclical reference should not cause infinite loop
    cyclic_list = [1, 2]
    cyclic_list.append(cyclic_list)
    size = estimate_object_size(cyclic_list)
    assert size > 0


@pytest.mark.unit
def test_byte_budget_cache_initialization():
    cache = ByteBudgetCache(max_bytes=1024)
    assert cache.max_bytes == 1024
    assert cache.current_bytes == 0

    with pytest.raises(ValueError):
        ByteBudgetCache(max_bytes=0)


@pytest.mark.unit
def test_byte_budget_cache_put_and_eviction():
    # Set a small budget (two 94-byte items fit in 220 bytes, 3rd requires eviction)
    cache = ByteBudgetCache(max_bytes=220)
    cache.put("a", "short_val_1")
    cache.put("b", "short_val_2")

    assert cache.current_bytes <= 220
    assert cache.get("a") == "short_val_1"

    # Insert a third item that forces eviction of LRU 'b' (since 'a' was accessed)
    cache.put("c", "short_val_3")
    assert cache.current_bytes <= 220
    assert cache.get("c") == "short_val_3"
    assert cache.get("a") == "short_val_1"
    assert cache.get("b") is None


@pytest.mark.unit
def test_byte_budget_ttl_expiration_and_sweep():
    cache = ByteBudgetCache(max_bytes=1000, default_ttl=0.02)
    cache.put("exp_key", "exp_val")
    assert cache.get("exp_key") == "exp_val"

    import time

    time.sleep(0.04)
    # Lazy check
    assert cache.get("exp_key") is None

    cache.put("sweep_key", "sweep_val", ttl=0.01)
    time.sleep(0.02)
    purged = cache.sweep_expired()
    assert purged == 1


@pytest.mark.unit
def test_byte_budget_oversized_item_raises():
    cache = ByteBudgetCache(max_bytes=100)
    huge_payload = "x" * 2000

    with pytest.raises(CacheCapacityError):
        cache.put("huge", huge_payload)


@pytest.mark.unit
def test_byte_budget_update_and_evict():
    cache = ByteBudgetCache(max_bytes=2000)
    cache.put("key", "initial_value")
    bytes_1 = cache.current_bytes

    cache.put("key", "a_much_longer_value_replacing_initial_value")
    bytes_2 = cache.current_bytes
    assert bytes_2 > bytes_1

    assert cache.evict("key") is True
    assert cache.current_bytes == 0
    assert cache.evict("key") is False


@pytest.mark.unit
def test_byte_budget_stats_and_clear():
    cache = ByteBudgetCache(max_bytes=1000)
    cache.put("k", "v")
    assert cache.contains("k") is True

    stats = cache.stats()
    assert stats.size == 1
    assert stats.capacity == 1000
    assert stats.memory_used_bytes > 0

    cache.clear()
    assert cache.size() == 0
    assert cache.current_bytes == 0
