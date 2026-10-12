"""Unit tests for Doubly-Linked List and Node data structures."""

import pytest

from memshield.structures.dll import DoublyLinkedList, Node


@pytest.mark.unit
def test_node_initialization_and_metadata():
    node = Node("k1", "v1", freq=1, ttl=10.0, size_bytes=64, created_at=100.0)
    assert node.key == "k1"
    assert node.value == "v1"
    assert node.freq == 1
    assert node.ttl == 10.0
    assert node.size_bytes == 64
    assert node.created_at == 100.0
    assert "k1" in repr(node)

    # TTL checks
    assert not node.is_expired(current_time=105.0)
    assert node.is_expired(current_time=110.1)
    assert node.remaining_ttl(current_time=105.0) == 5.0
    assert node.remaining_ttl(current_time=115.0) == 0.0

    # No TTL node
    node_no_ttl = Node("k2", "v2")
    assert not node_no_ttl.is_expired(current_time=9999.0)
    assert node_no_ttl.remaining_ttl() is None


@pytest.mark.unit
def test_node_touch():
    node = Node("k", "v", created_at=100.0)
    initial_freq = node.freq
    node.touch(current_time=200.0)
    assert node.freq == initial_freq + 1
    assert node.last_accessed == 200.0


@pytest.mark.unit
def test_doubly_linked_list_empty_operations():
    dll = DoublyLinkedList()
    assert dll.is_empty()
    assert len(dll) == 0
    assert dll.size == 0
    assert dll.pop_head() is None
    assert dll.pop_tail() is None
    assert dll.peek_head() is None
    assert dll.peek_tail() is None
    assert list(dll) == []


@pytest.mark.unit
def test_doubly_linked_list_append_and_peek():
    dll = DoublyLinkedList()
    n1 = Node("a", 1)
    n2 = Node("b", 2)
    n3 = Node("c", 3)

    dll.append(n1)
    dll.append(n2)
    dll.append(n3)

    assert len(dll) == 3
    assert not dll.is_empty()
    assert dll.peek_head() is n1
    assert dll.peek_tail() is n3
    assert [node.key for node in dll] == ["a", "b", "c"]
    assert [node.key for node in dll.to_list()] == ["a", "b", "c"]


@pytest.mark.unit
def test_doubly_linked_list_prepend():
    dll = DoublyLinkedList()
    n1 = Node("a", 1)
    n2 = Node("b", 2)

    dll.prepend(n1)
    dll.prepend(n2)  # n2 becomes head

    assert len(dll) == 2
    assert dll.peek_head() is n2
    assert dll.peek_tail() is n1
    assert [node.key for node in dll] == ["b", "a"]


@pytest.mark.unit
def test_doubly_linked_list_detach_and_pop():
    dll = DoublyLinkedList()
    n1 = Node("x", 10)
    n2 = Node("y", 20)
    n3 = Node("z", 30)

    dll.append(n1)
    dll.append(n2)
    dll.append(n3)

    # Detach middle
    detached = dll.detach(n2)
    assert detached is n2
    assert len(dll) == 2
    assert [n.key for n in dll] == ["x", "z"]

    # Detach unlinked node is safe
    dll.detach(n2)
    assert len(dll) == 2

    # Pop head
    popped_head = dll.pop_head()
    assert popped_head is n1
    assert len(dll) == 1

    # Pop tail
    popped_tail = dll.pop_tail()
    assert popped_tail is n3
    assert len(dll) == 0
    assert dll.is_empty()


@pytest.mark.unit
def test_doubly_linked_list_move_to_tail_and_head():
    dll = DoublyLinkedList()
    n1 = Node(1, "one")
    n2 = Node(2, "two")
    n3 = Node(3, "three")

    dll.append(n1)
    dll.append(n2)
    dll.append(n3)

    # Move n1 to tail
    dll.move_to_tail(n1)
    assert [n.key for n in dll] == [2, 3, 1]

    # Move n1 to head
    dll.move_to_head(n1)
    assert [n.key for n in dll] == [1, 2, 3]


@pytest.mark.unit
def test_doubly_linked_list_clear():
    dll = DoublyLinkedList()
    dll.append(Node("a", 1))
    dll.append(Node("b", 2))
    assert len(dll) == 2
    dll.clear()
    assert len(dll) == 0
    assert dll.is_empty()
    assert dll.pop_head() is None
