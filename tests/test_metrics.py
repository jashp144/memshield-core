"""Unit tests for MetricsCollector telemetry."""

import time

import pytest

from memshield.metrics.collector import MetricsCollector


@pytest.mark.unit
def test_metrics_collector_basic_counts():
    collector = MetricsCollector()
    collector.record_hit(10)
    collector.record_miss(5)
    collector.record_eviction(2)
    collector.record_permit(50)
    collector.record_throttled(10)

    snap = collector.snapshot()
    assert snap["cache"]["hits"] == 10
    assert snap["cache"]["misses"] == 5
    assert snap["cache"]["evictions"] == 2
    assert snap["cache"]["hit_ratio"] == pytest.approx(10 / 15)

    assert snap["rate_limiter"]["permits"] == 50
    assert snap["rate_limiter"]["throttled"] == 10
    assert snap["rate_limiter"]["permit_ratio"] == pytest.approx(50 / 60)


@pytest.mark.unit
def test_metrics_collector_latencies_and_percentiles():
    collector = MetricsCollector()

    for d in [0.001, 0.002, 0.003, 0.004, 0.005, 0.010]:
        collector.record_latency("cache_get", d)

    stats = collector.get_latency_stats("cache_get")
    assert stats["count"] == 6.0
    assert stats["min"] == 0.001
    assert stats["max"] == 0.010
    assert stats["mean"] > 0
    assert stats["p50"] > 0
    assert stats["p95"] > 0

    # Empty op
    empty_stats = collector.get_latency_stats("non_existent")
    assert empty_stats["count"] == 0.0


@pytest.mark.unit
def test_metrics_collector_timed_operation():
    collector = MetricsCollector()

    with collector.timed_operation("simulated_query"):
        time.sleep(0.02)

    stats = collector.get_latency_stats("simulated_query")
    assert stats["count"] == 1.0
    assert stats["min"] >= 0.015


@pytest.mark.unit
def test_metrics_collector_reset():
    collector = MetricsCollector()
    collector.record_hit(5)
    collector.record_latency("op", 0.1)

    collector.reset()
    snap = collector.snapshot()
    assert snap["cache"]["hits"] == 0
    assert snap["cache"]["hit_ratio"] == 0.0
    assert snap["latency"] == {}
