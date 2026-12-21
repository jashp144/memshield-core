"""Unit tests for Sliding Window Log and Sliding Window Counter rate limiters."""

import time

import pytest

from memshield.limiter.sliding_counter import SlidingWindowCounterRateLimiter
from memshield.limiter.sliding_log import SlidingWindowLogRateLimiter


@pytest.mark.unit
def test_sliding_log_initialization():
    limiter = SlidingWindowLogRateLimiter(max_requests=10, window_seconds=1.0)
    assert limiter.max_requests == 10
    assert limiter.window_seconds == 1.0

    with pytest.raises(ValueError):
        SlidingWindowLogRateLimiter(max_requests=0)

    with pytest.raises(ValueError):
        SlidingWindowLogRateLimiter(window_seconds=0)


@pytest.mark.unit
def test_sliding_log_acquire_and_window_expiry():
    limiter = SlidingWindowLogRateLimiter(max_requests=3, window_seconds=0.08)

    assert limiter.acquire("k") is True
    assert limiter.acquire("k") is True
    assert limiter.acquire("k") is True
    assert limiter.acquire("k") is False  # limit reached

    # Wait for window to slide past
    time.sleep(0.10)

    # Should permit again
    assert limiter.acquire("k") is True


@pytest.mark.unit
def test_sliding_log_check_and_reset():
    limiter = SlidingWindowLogRateLimiter(max_requests=2, window_seconds=1.0)
    res1 = limiter.check("k")
    assert res1.allowed is True
    assert res1.remaining == 1.0

    assert limiter.acquire("k", 2) is True
    res2 = limiter.check("k")
    assert res2.allowed is False
    assert res2.retry_after > 0

    limiter.reset("k")
    assert limiter.acquire("k") is True


@pytest.mark.unit
def test_sliding_counter_initialization():
    limiter = SlidingWindowCounterRateLimiter(max_requests=5, window_seconds=1.0)
    assert limiter.max_requests == 5.0
    assert limiter.window_seconds == 1.0

    with pytest.raises(ValueError):
        SlidingWindowCounterRateLimiter(max_requests=-1)

    with pytest.raises(ValueError):
        SlidingWindowCounterRateLimiter(window_seconds=-1)


@pytest.mark.unit
def test_sliding_counter_burst_and_recovery():
    limiter = SlidingWindowCounterRateLimiter(max_requests=3, window_seconds=0.1)

    assert limiter.acquire("user1") is True
    assert limiter.acquire("user1") is True
    assert limiter.acquire("user1") is True
    assert limiter.acquire("user1") is False

    time.sleep(0.22)
    # Full sliding-window decay completed (prev_count cleared across >= 2 windows)
    assert limiter.acquire("user1") is True


@pytest.mark.unit
def test_sliding_counter_check_and_reset():
    limiter = SlidingWindowCounterRateLimiter(max_requests=4, window_seconds=2.0)
    res = limiter.check("x")
    assert res.allowed is True
    assert res.remaining == 3.0

    assert limiter.acquire("x", cost=4.0) is True
    res_full = limiter.check("x")
    assert res_full.allowed is False

    limiter.reset("x")
    assert limiter.acquire("x") is True
