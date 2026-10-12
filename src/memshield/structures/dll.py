"""High-performance Doubly-Linked List with O(1) node append, detach, and move operations."""

from __future__ import annotations

import time
from collections.abc import Iterator
from typing import Generic, TypeVar

K = TypeVar("K")
V = TypeVar("V")


class Node(Generic[K, V]):
    """Node in a Doubly-Linked List containing cache entry payload and frequency metadata."""

    __slots__ = (
        "created_at",
        "freq",
        "key",
        "last_accessed",
        "next",
        "prev",
        "size_bytes",
        "ttl",
        "value",
    )

    def __init__(
        self,
        key: K,
        value: V,
        freq: int = 1,
        ttl: float | None = None,
        size_bytes: int = 0,
        created_at: float | None = None,
    ) -> None:
        now = time.time() if created_at is None else created_at
        self.key: K = key
        self.value: V = value
        self.freq: int = freq
        self.ttl: float | None = ttl
        self.size_bytes: int = size_bytes
        self.created_at: float = now
        self.last_accessed: float = now
        self.prev: Node[K, V] | None = None
        self.next: Node[K, V] | None = None

    def is_expired(self, current_time: float | None = None) -> bool:
        """Check if node's TTL has expired."""
        if self.ttl is None:
            return False
        now = time.time() if current_time is None else current_time
        return (now - self.created_at) > self.ttl

    def remaining_ttl(self, current_time: float | None = None) -> float | None:
        """Get remaining TTL in seconds, or None if no TTL."""
        if self.ttl is None:
            return None
        now = time.time() if current_time is None else current_time
        return max(0.0, self.ttl - (now - self.created_at))

    def touch(self, current_time: float | None = None) -> None:
        """Update last accessed timestamp and increment frequency."""
        self.last_accessed = time.time() if current_time is None else current_time
        self.freq += 1

    def __repr__(self) -> str:
        return f"Node(key={self.key!r}, value={self.value!r}, freq={self.freq})"


class DoublyLinkedList(Generic[K, V]):
    """Sentinel-bounded doubly linked list providing strict O(1) operations."""

    __slots__ = ("_head", "_size", "_tail")

    def __init__(self) -> None:
        # Sentinel dummy nodes
        self._head: Node[K, V] = Node(None, None, freq=0)  # type: ignore[arg-type]
        self._tail: Node[K, V] = Node(None, None, freq=0)  # type: ignore[arg-type]
        self._head.next = self._tail
        self._tail.prev = self._head
        self._size: int = 0

    @property
    def size(self) -> int:
        """Return number of active nodes in list."""
        return self._size

    def __len__(self) -> int:
        return self._size

    def is_empty(self) -> bool:
        """Return True if list contains zero elements."""
        return self._size == 0

    def append(self, node: Node[K, V]) -> None:
        """Insert node before the tail sentinel (MRU position) in O(1)."""
        assert self._tail.prev is not None
        prev_node = self._tail.prev
        prev_node.next = node
        node.prev = prev_node
        node.next = self._tail
        self._tail.prev = node
        self._size += 1

    def prepend(self, node: Node[K, V]) -> None:
        """Insert node after the head sentinel (LRU position) in O(1)."""
        assert self._head.next is not None
        next_node = self._head.next
        self._head.next = node
        node.prev = self._head
        node.next = next_node
        next_node.prev = node
        self._size += 1

    def detach(self, node: Node[K, V]) -> Node[K, V]:
        """Unlink node from its current position in O(1)."""
        if node.prev is None or node.next is None:
            return node
        node.prev.next = node.next
        node.next.prev = node.prev
        node.prev = None
        node.next = None
        self._size -= 1
        return node

    def pop_head(self) -> Node[K, V] | None:
        """Remove and return the first real node after head sentinel (LRU) in O(1)."""
        if self._size == 0 or self._head.next is self._tail:
            return None
        assert self._head.next is not None
        return self.detach(self._head.next)

    def pop_tail(self) -> Node[K, V] | None:
        """Remove and return the last real node before tail sentinel (MRU) in O(1)."""
        if self._size == 0 or self._tail.prev is self._head:
            return None
        assert self._tail.prev is not None
        return self.detach(self._tail.prev)

    def move_to_tail(self, node: Node[K, V]) -> None:
        """Move existing node to the tail sentinel (MRU) in O(1)."""
        self.detach(node)
        self.append(node)

    def move_to_head(self, node: Node[K, V]) -> None:
        """Move existing node to the head sentinel (LRU) in O(1)."""
        self.detach(node)
        self.prepend(node)

    def peek_head(self) -> Node[K, V] | None:
        """Inspect the oldest node without detaching."""
        if self._size == 0 or self._head.next is self._tail:
            return None
        return self._head.next

    def peek_tail(self) -> Node[K, V] | None:
        """Inspect the newest node without detaching."""
        if self._size == 0 or self._tail.prev is self._head:
            return None
        return self._tail.prev

    def clear(self) -> None:
        """Remove all nodes from list."""
        self._head.next = self._tail
        self._tail.prev = self._head
        self._size = 0

    def __iter__(self) -> Iterator[Node[K, V]]:
        curr = self._head.next
        while curr is not None and curr is not self._tail:
            next_node = curr.next
            yield curr
            curr = next_node

    def to_list(self) -> list[Node[K, V]]:
        """Return all elements as a standard Python list."""
        return list(self)
