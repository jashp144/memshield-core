"""Fair Reader-Writer Lock avoiding both reader starvation and writer starvation."""

from __future__ import annotations

import threading
from collections import deque
from types import TracebackType
from typing import Literal

from memshield.core.exceptions import LockTimeoutError


class _Waiter:
    __slots__ = ("acquired", "event", "mode", "thread_id")

    def __init__(self, mode: Literal["r", "w"], thread_id: int) -> None:
        self.mode: Literal["r", "w"] = mode
        self.thread_id: int = thread_id
        self.event: threading.Event = threading.Event()
        self.acquired: bool = False


class FairRWLock:
    """A mathematically fair Readers-Writer lock using FIFO queue scheduling.

    Guarantees:
    1. Multiple readers can share the lock concurrently.
    2. Writers receive exclusive ownership.
    3. Neither readers nor writers can starve each other: requests are serviced
       in strict FIFO arrival order.
    """

    def __init__(self) -> None:
        self._mutex = threading.Lock()
        self._active_readers: int = 0
        self._writer_active: bool = False
        self._writer_thread: int | None = None
        self._waiters: deque[_Waiter] = deque()

    @property
    def active_readers(self) -> int:
        """Return number of concurrent active readers holding lock."""
        with self._mutex:
            return self._active_readers

    @property
    def is_writer_active(self) -> bool:
        """Return whether an exclusive writer currently holds lock."""
        with self._mutex:
            return self._writer_active

    @property
    def waiting_count(self) -> int:
        """Return number of threads currently queued waiting for lock."""
        with self._mutex:
            return len(self._waiters)

    def acquire_read(self, timeout: float | None = None) -> bool:
        """Acquire a shared read lock. Blocks until acquired or timeout expires."""
        current_thread = threading.get_ident()
        with self._mutex:
            # Grant immediately if no active writer and no waiting queue ahead
            if not self._writer_active and len(self._waiters) == 0:
                self._active_readers += 1
                return True

            waiter = _Waiter("r", current_thread)
            self._waiters.append(waiter)

        # Wait outside mutex lock
        got_signal = waiter.event.wait(timeout)

        if got_signal:
            return True

        # Timeout occurred: clean up waiter
        with self._mutex:
            if waiter.acquired:
                # Signal was sent just as timeout fired
                self._active_readers -= 1
                self._schedule_next_locked()
                return False
            if waiter in self._waiters:
                self._waiters.remove(waiter)
            return False

    def release_read(self) -> None:
        """Release a previously acquired read lock."""
        with self._mutex:
            if self._active_readers <= 0:
                raise RuntimeError("release_read() called on unheld read lock")
            self._active_readers -= 1
            if self._active_readers == 0:
                self._schedule_next_locked()

    def acquire_write(self, timeout: float | None = None) -> bool:
        """Acquire an exclusive write lock. Blocks until acquired or timeout expires."""
        current_thread = threading.get_ident()
        with self._mutex:
            # Grant immediately if zero active readers, no active writer, and no queue
            if not self._writer_active and self._active_readers == 0 and len(self._waiters) == 0:
                self._writer_active = True
                self._writer_thread = current_thread
                return True

            waiter = _Waiter("w", current_thread)
            self._waiters.append(waiter)

        got_signal = waiter.event.wait(timeout)

        if got_signal:
            with self._mutex:
                self._writer_thread = current_thread
            return True

        # Timeout occurred
        with self._mutex:
            if waiter.acquired:
                self._writer_active = False
                self._writer_thread = None
                self._schedule_next_locked()
                return False
            if waiter in self._waiters:
                self._waiters.remove(waiter)
            return False

    def release_write(self) -> None:
        """Release an exclusive write lock."""
        with self._mutex:
            if not self._writer_active:
                raise RuntimeError("release_write() called on unheld write lock")
            self._writer_active = False
            self._writer_thread = None
            self._schedule_next_locked()

    def _schedule_next_locked(self) -> None:
        """Schedule next pending request in FIFO arrival order. Must hold _mutex."""
        if not self._waiters:
            return

        head = self._waiters[0]
        if head.mode == "w":
            # Next in line is a writer; needs 0 active readers
            if self._active_readers == 0 and not self._writer_active:
                writer = self._waiters.popleft()
                self._writer_active = True
                writer.acquired = True
                writer.event.set()
        else:
            # Next in line is reader(s); wake all consecutive readers at front
            if not self._writer_active:
                while self._waiters and self._waiters[0].mode == "r":
                    reader = self._waiters.popleft()
                    self._active_readers += 1
                    reader.acquired = True
                    reader.event.set()

    def read_lock(self, timeout: float | None = None) -> _ReadLockContext:
        """Context manager for acquiring a shared read lock."""
        return _ReadLockContext(self, timeout)

    def reader(self, timeout: float | None = None) -> _ReadLockContext:
        """Alias for read_lock()."""
        return _ReadLockContext(self, timeout)

    def write_lock(self, timeout: float | None = None) -> _WriteLockContext:
        """Context manager for acquiring an exclusive write lock."""
        return _WriteLockContext(self, timeout)

    def writer(self, timeout: float | None = None) -> _WriteLockContext:
        """Alias for write_lock()."""
        return _WriteLockContext(self, timeout)

    def __enter__(self) -> bool:
        acquired = self.acquire_write()
        if not acquired:
            raise LockTimeoutError("Failed to acquire write lock")
        return True

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        self.release_write()


class _ReadLockContext:
    def __init__(self, lock: FairRWLock, timeout: float | None = None) -> None:
        self.lock = lock
        self.timeout = timeout

    def __enter__(self) -> bool:
        acquired = self.lock.acquire_read(self.timeout)
        if not acquired:
            raise LockTimeoutError("Timed out acquiring read lock")
        return True

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        self.lock.release_read()


class _WriteLockContext:
    def __init__(self, lock: FairRWLock, timeout: float | None = None) -> None:
        self.lock = lock
        self.timeout = timeout

    def __enter__(self) -> bool:
        acquired = self.lock.acquire_write(self.timeout)
        if not acquired:
            raise LockTimeoutError("Timed out acquiring write lock")
        return True

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        self.lock.release_write()


# Public alias for compatibility
RWLock = FairRWLock
