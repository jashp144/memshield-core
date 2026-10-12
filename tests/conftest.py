"""Pytest test configuration and fixtures."""

import time
from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor

import pytest


class MockClock:
    """Controllable mock clock for deterministic temporal testing."""

    def __init__(self, start_time: float = 1000.0) -> None:
        self._current_time: float = start_time

    def time(self) -> float:
        return self._current_time

    def advance(self, seconds: float) -> None:
        self._current_time += seconds

    def sleep(self, seconds: float) -> None:
        self.advance(seconds)


@pytest.fixture
def mock_clock() -> MockClock:
    """Fixture providing a controllable mock clock."""
    return MockClock()


@pytest.fixture
def thread_pool() -> Generator[ThreadPoolExecutor, None, None]:
    """Fixture providing managed thread pool executor."""
    executor = ThreadPoolExecutor(max_workers=16)
    try:
        yield executor
    finally:
        executor.shutdown(wait=True)


@pytest.fixture
def perf_timer():
    """High-resolution elapsed timer fixture."""

    class Timer:
        def __init__(self) -> None:
            self.start_time = time.perf_counter()

        def elapsed(self) -> float:
            return time.perf_counter() - self.start_time

    return Timer()
