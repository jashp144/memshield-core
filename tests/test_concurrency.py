"""Concurrency stress tests validating thread safety under high contention."""

import random
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from memshield.cache.lfu import LFUCache
from memshield.cache.lru import LRUCache
from memshield.limiter.token_bucket import TokenBucketRateLimiter
from memshield.structures.rwlock import FairRWLock


@pytest.mark.concurrency
def test_concurrent_lru_cache_operations(thread_pool: ThreadPoolExecutor):
    cache = LRUCache(capacity=50)
    errors: list[Exception] = []
    num_tasks = 2000

    def worker_action(i: int) -> None:
        try:
            key = f"key_{i % 100}"
            if random.random() < 0.6:
                cache.get(key)
            else:
                cache.put(key, i)
        except Exception as e:
            errors.append(e)

    futures = [thread_pool.submit(worker_action, i) for i in range(num_tasks)]
    for f in futures:
        f.result()

    assert not errors
    assert cache.size() <= 50
    stats = cache.stats()
    assert (stats.hits + stats.misses) > 0


@pytest.mark.concurrency
def test_concurrent_lfu_cache_operations(thread_pool: ThreadPoolExecutor):
    cache = LFUCache(capacity=50)
    errors: list[Exception] = []
    num_tasks = 2000

    def worker_action(i: int) -> None:
        try:
            key = f"key_{i % 100}"
            if random.random() < 0.6:
                cache.get(key)
            else:
                cache.put(key, i)
        except Exception as e:
            errors.append(e)

    futures = [thread_pool.submit(worker_action, i) for i in range(num_tasks)]
    for f in futures:
        f.result()

    assert not errors
    assert cache.size() <= 50


@pytest.mark.concurrency
def test_concurrent_token_bucket_rate_limiter(thread_pool: ThreadPoolExecutor):
    limiter = TokenBucketRateLimiter(rate=500.0, capacity=100.0)
    granted_count = 0
    denied_count = 0
    lock = threading.Lock()
    num_requests = 1000

    def worker():
        nonlocal granted_count, denied_count
        res = limiter.acquire()
        with lock:
            if res:
                granted_count += 1
            else:
                denied_count += 1

    futures = [thread_pool.submit(worker) for _ in range(num_requests)]
    for f in futures:
        f.result()

    assert granted_count + denied_count == num_requests
    assert granted_count > 0


@pytest.mark.concurrency
def test_concurrent_fair_rwlock_invariants(thread_pool: ThreadPoolExecutor):
    rwlock = FairRWLock()
    shared_counter = 0
    invariants_broken = []
    num_ops = 500

    def reader_task():
        for _ in range(10):
            with rwlock.reader():
                # Invariant: No writer can be active while readers read
                if rwlock.is_writer_active:
                    invariants_broken.append("Writer active during read!")

    def writer_task():
        nonlocal shared_counter
        for _ in range(10):
            with rwlock.writer():
                # Invariant: Must be exactly zero active readers
                if rwlock.active_readers != 0:
                    invariants_broken.append("Active readers during write!")
                shared_counter += 1

    futures = []
    for i in range(num_ops):
        if i % 4 == 0:
            futures.append(thread_pool.submit(writer_task))
        else:
            futures.append(thread_pool.submit(reader_task))

    for f in futures:
        f.result()

    assert not invariants_broken
    assert shared_counter > 0
