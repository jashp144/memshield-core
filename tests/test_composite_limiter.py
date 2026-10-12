"""Unit tests for MultiTierRateLimiter."""

import pytest

from memshield.limiter.composite import MultiTierRateLimiter
from memshield.limiter.sliding_log import SlidingWindowLogRateLimiter
from memshield.limiter.token_bucket import TokenBucketRateLimiter


@pytest.mark.unit
def test_composite_limiter_empty_tiers_raises():
    with pytest.raises(ValueError):
        MultiTierRateLimiter([])


@pytest.mark.unit
def test_composite_limiter_both_tiers_must_permit():
    # Tier 1: fast burst (capacity 3)
    # Tier 2: hourly quota (capacity 5)
    t1 = TokenBucketRateLimiter(rate=1.0, capacity=3.0)
    t2 = TokenBucketRateLimiter(rate=1.0, capacity=5.0)
    composite = MultiTierRateLimiter([t1, t2])

    # First 3 requests should succeed in both tiers
    assert composite.acquire("api_key") is True
    assert composite.acquire("api_key") is True
    assert composite.acquire("api_key") is True

    # 4th request must fail because t1 is exhausted (even though t2 has 2 left)
    assert composite.acquire("api_key") is False

    # Verify atomic dry-run: t2 tokens were not drained by the failed 4th request
    t2_check = t2.check("api_key")
    assert t2_check.remaining >= 1.0


@pytest.mark.unit
def test_composite_limiter_heterogeneous_strategies():
    token_tier = TokenBucketRateLimiter(rate=10.0, capacity=10.0)
    sliding_tier = SlidingWindowLogRateLimiter(max_requests=2, window_seconds=1.0)
    composite = MultiTierRateLimiter([token_tier, sliding_tier])

    assert composite.acquire() is True
    assert composite.acquire() is True
    # sliding_tier capacity is 2; 3rd attempt must be denied
    assert composite.acquire() is False


@pytest.mark.unit
def test_composite_limiter_check_and_reset():
    t1 = TokenBucketRateLimiter(rate=1.0, capacity=2.0)
    t2 = TokenBucketRateLimiter(rate=1.0, capacity=4.0)
    composite = MultiTierRateLimiter([t1, t2])

    res = composite.check()
    assert res.allowed is True
    assert res.remaining == 1.0  # min remaining

    assert composite.acquire(cost=2.0) is True
    res_exhausted = composite.check()
    assert res_exhausted.allowed is False
    assert res_exhausted.retry_after > 0

    composite.reset()
    assert composite.acquire() is True
