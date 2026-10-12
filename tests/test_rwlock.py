"""Unit and synchronization tests for FairRWLock."""

import threading
import time

import pytest

from memshield.core.exceptions import LockTimeoutError
from memshield.structures.rwlock import FairRWLock, RWLock


@pytest.mark.unit
def test_rwlock_basic_read_write():
    lock = FairRWLock()

    # Read lock
    assert lock.acquire_read() is True
    assert lock.active_readers == 1
    assert lock.is_writer_active is False
    lock.release_read()
    assert lock.active_readers == 0

    # Write lock
    assert lock.acquire_write() is True
    assert lock.is_writer_active is True
    assert lock.active_readers == 0
    lock.release_write()
    assert lock.is_writer_active is False


@pytest.mark.unit
def test_rwlock_context_managers():
    lock = FairRWLock()

    with lock.reader():
        assert lock.active_readers == 1

    assert lock.active_readers == 0

    with lock.writer():
        assert lock.is_writer_active is True

    assert lock.is_writer_active is False

    with lock.read_lock():
        assert lock.active_readers == 1

    with lock.write_lock():
        assert lock.is_writer_active is True

    # Default __enter__ is write lock
    with lock:
        assert lock.is_writer_active is True


@pytest.mark.unit
def test_rwlock_unheld_release_raises():
    lock = FairRWLock()
    with pytest.raises(RuntimeError):
        lock.release_read()

    with pytest.raises(RuntimeError):
        lock.release_write()


@pytest.mark.unit
def test_rwlock_concurrent_readers():
    lock = FairRWLock()
    num_readers = 5
    barrier = threading.Barrier(num_readers)
    errors = []

    def reader_task():
        try:
            with lock.reader():
                barrier.wait(timeout=2.0)
                time.sleep(0.01)
        except Exception as e:
            errors.append(e)

    threads = [threading.Thread(target=reader_task) for _ in range(num_readers)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert not errors
    assert lock.active_readers == 0


@pytest.mark.unit
def test_rwlock_writer_blocks_reader():
    lock = FairRWLock()
    reader_acquired = threading.Event()
    release_writer = threading.Event()

    def writer_task():
        with lock.writer():
            release_writer.wait(timeout=2.0)

    def reader_task():
        # Will block until writer releases
        with lock.reader():
            reader_acquired.set()

    t_writer = threading.Thread(target=writer_task)
    t_reader = threading.Thread(target=reader_task)

    t_writer.start()
    time.sleep(0.05)  # give writer time to acquire

    t_reader.start()
    time.sleep(0.05)

    assert not reader_acquired.is_set()  # reader must be blocked!

    release_writer.set()
    t_writer.join()
    t_reader.join()

    assert reader_acquired.is_set()


@pytest.mark.unit
def test_rwlock_timeout():
    lock = FairRWLock()
    assert lock.acquire_write() is True

    # Reader cannot acquire within timeout
    assert lock.acquire_read(timeout=0.05) is False

    # Writer cannot acquire within timeout
    assert lock.acquire_write(timeout=0.05) is False

    # Context manager raises on timeout
    with pytest.raises(LockTimeoutError), lock.reader(timeout=0.02):
        pass

    with pytest.raises(LockTimeoutError), lock.writer(timeout=0.02):
        pass

    lock.release_write()


@pytest.mark.unit
def test_rwlock_alias():
    assert RWLock is FairRWLock
