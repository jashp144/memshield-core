"""Observability and performance telemetry collector for cache and rate limiters."""

from __future__ import annotations

import math
import threading
import time
from contextlib import contextmanager
from typing import Any


class MetricsCollector:
    """Thread-safe telemetry collector tracking hit rates, evictions, throughput, and latencies."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._hits: int = 0
        self._misses: int = 0
        self._evictions: int = 0
        self._permits: int = 0
        self._throttled: int = 0
        self._latencies: dict[str, list[float]] = {}

    def record_hit(self, count: int = 1) -> None:
        """Record cache hit."""
        with self._lock:
            self._hits += count

    def record_miss(self, count: int = 1) -> None:
        """Record cache miss."""
        with self._lock:
            self._misses += count

    def record_eviction(self, count: int = 1) -> None:
        """Record cache eviction."""
        with self._lock:
            self._evictions += count

    def record_permit(self, count: int = 1) -> None:
        """Record rate limiter permit granted."""
        with self._lock:
            self._permits += count

    def record_throttled(self, count: int = 1) -> None:
        """Record rate limiter denial."""
        with self._lock:
            self._throttled += count

    def record_latency(self, operation: str, duration_seconds: float) -> None:
        """Record execution duration for an operation."""
        with self._lock:
            times = self._latencies.setdefault(operation, [])
            times.append(duration_seconds)
            # Bound history size per operation to prevent unbounded memory growth
            if len(times) > 10000:
                del times[:1000]

    @contextmanager
    def timed_operation(self, operation: str):
        """Context manager measuring execution latency of an operation block."""
        t0 = time.perf_counter()
        try:
            yield
        finally:
            t1 = time.perf_counter()
            self.record_latency(operation, t1 - t0)

    def get_latency_stats(self, operation: str) -> dict[str, float]:
        """Compute latency distribution (min, mean, max, p50, p95, p99)."""
        with self._lock:
            records = sorted(self._latencies.get(operation, []))

        if not records:
            return {
                "count": 0.0,
                "min": 0.0,
                "mean": 0.0,
                "p50": 0.0,
                "p95": 0.0,
                "p99": 0.0,
                "max": 0.0,
            }

        count = len(records)
        mean_val = sum(records) / count

        def _percentile(p: float) -> float:
            idx = max(0, min(count - 1, math.ceil(p * count) - 1))
            return records[idx]

        return {
            "count": float(count),
            "min": records[0],
            "mean": mean_val,
            "p50": _percentile(0.50),
            "p95": _percentile(0.95),
            "p99": _percentile(0.99),
            "max": records[-1],
        }

    def snapshot(self) -> dict[str, Any]:
        """Extract a structured diagnostic snapshot of all recorded metrics."""
        with self._lock:
            total_cache = self._hits + self._misses
            hit_ratio = (self._hits / total_cache) if total_cache > 0 else 0.0

            total_rate = self._permits + self._throttled
            permit_ratio = (self._permits / total_rate) if total_rate > 0 else 0.0

            ops = list(self._latencies.keys())

        latency_summary = {op: self.get_latency_stats(op) for op in ops}

        return {
            "cache": {
                "hits": self._hits,
                "misses": self._misses,
                "evictions": self._evictions,
                "hit_ratio": hit_ratio,
            },
            "rate_limiter": {
                "permits": self._permits,
                "throttled": self._throttled,
                "permit_ratio": permit_ratio,
            },
            "latency": latency_summary,
        }

    def reset(self) -> None:
        """Reset all counters and latency buffers."""
        with self._lock:
            self._hits = 0
            self._misses = 0
            self._evictions = 0
            self._permits = 0
            self._throttled = 0
            self._latencies.clear()
