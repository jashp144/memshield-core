"""Unit tests for TokenBucketRateLimiter."""

import time

import pytest

from memshield.limiter.token_bucket import TokenBucketRateLimiter


@pytest.mark.unit
def test_token_bucket_initialization():
    limiter = TokenBucketRateLimiter(rate=10.0, capacity=20.0)
    assert limiter.rate == 10.0
    assert limiter.capacity == 20.0

    with pytest.raises(ValueError):
        TokenBucketRateLimiter(rate=0)

    with pytest.raises(ValueError):
        TokenBucketRateLimiter(capacity=-5)


@pytest.mark.unit
def test_token_bucket_project_interface_contract():
    # As mandated in PROJECT.md:
    limiter = TokenBucketRateLimiter(rate=50.0, capacity=100)
    assert limiter.acquire() is True


@pytest.mark.unit
def test_token_bucket_burst_exhaustion():
    # Bucket capacity 5, refill rate 1/s
    limiter = TokenBucketRateLimiter(rate=1.0, capacity=5.0)

    # Acquire 5 times immediately
    for _ in range(5):
        assert limiter.acquire() is True

    # 6th attempt should be rejected
    assert limiter.acquire() is False


@pytest.mark.unit
def test_token_bucket_continuous_refill():
    # Rate 10 tokens/sec, capacity 2
    limiter = TokenBucketRateLimiter(rate=10.0, capacity=2.0)
    assert limiter.acquire(cost=2.0) is True
    assert limiter.acquire() is False

    # Sleep 150ms -> should refill ~1.5 tokens
    time.sleep(0.15)
    assert limiter.acquire(cost=1.0) is True
    assert limiter.acquire(cost=1.0) is False


@pytest.mark.unit
def test_token_bucket_fractional_tokens_and_args():
    limiter = TokenBucketRateLimiter(rate=100.0, capacity=10.0)

    # Various argument forms
    assert limiter.acquire("user_a", cost=0.5) is True
    assert limiter.acquire("user_a", 0.5) is True
    assert limiter.acquire(cost=1.0) is True
    assert limiter.acquire(1.0) is True
    assert limiter.acquire() is True


@pytest.mark.unit
def test_token_bucket_check_does_not_consume():
    limiter = TokenBucketRateLimiter(rate=5.0, capacity=2.0)
    res = limiter.check()
    assert res.allowed is True
    assert res.remaining == 1.0  # remaining if 1 is consumed
    assert res.limit == 2.0

    # Still full capacity available
    assert limiter.acquire(cost=2.0) is True
    res_after = limiter.check()
    assert res_after.allowed is False
    assert res_after.retry_after > 0


@pytest.mark.unit
def test_token_bucket_per_key_isolation():
    limiter = TokenBucketRateLimiter(rate=1.0, capacity=2.0)
    assert limiter.acquire("alice", cost=2.0) is True
    assert limiter.acquire("alice") is False

    # Bob's bucket is completely independent
    assert limiter.acquire("bob", cost=2.0) is True
    assert limiter.acquire("bob") is False


@pytest.mark.unit
def test_token_bucket_wait_for_token():
    limiter = TokenBucketRateLimiter(rate=20.0, capacity=1.0)
    assert limiter.acquire() is True

    # wait_for_token should succeed within reasonable timeout
    assert limiter.wait_for_token(cost=1.0, timeout=0.2) is True

    # With tiny timeout that cannot be satisfied
    assert limiter.wait_for_token(cost=100.0, timeout=0.01) is False


@pytest.mark.unit
def test_token_bucket_reset():
    limiter = TokenBucketRateLimiter(rate=1.0, capacity=2.0)
    assert limiter.acquire("u1", cost=2.0) is True
    assert limiter.acquire("u1") is False

    limiter.reset("u1")
    assert limiter.acquire("u1", cost=2.0) is True

    assert limiter.acquire("u2", cost=2.0) is True
    limiter.reset()  # reset all
    assert limiter.acquire("u2", cost=2.0) is True
