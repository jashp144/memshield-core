"""Deep memory estimation utilities for byte-budget cache policies."""

from __future__ import annotations

import sys
from collections import deque
from collections.abc import Mapping, Set
from typing import Any


def estimate_object_size(obj: Any) -> int:
    """Calculate the deep memory footprint (in bytes) of a Python object.

    Uses an iterative traversal to prevent recursion depth exhaustion and
    tracks visited object identities to avoid infinite loops on cyclical structures.
    """
    seen_ids: set[int] = set()
    total_bytes: int = 0
    queue: deque[Any] = deque([obj])

    while queue:
        current = queue.popleft()
        obj_id = id(current)
        if obj_id in seen_ids:
            continue
        seen_ids.add(obj_id)

        try:
            total_bytes += sys.getsizeof(current)
        except (TypeError, ValueError):
            total_bytes += 16  # fallback default estimate

        if isinstance(current, str | bytes | bytearray | int | float | bool) or current is None:
            continue

        if isinstance(current, Mapping):
            for k, v in current.items():
                queue.append(k)
                queue.append(v)
        elif isinstance(current, list | tuple | Set | deque):
            for item in current:
                queue.append(item)
        elif hasattr(current, "__dict__"):
            queue.append(vars(current))
        elif hasattr(current, "__slots__"):
            for slot in current.__slots__:
                if hasattr(current, slot):
                    queue.append(getattr(current, slot))

    return total_bytes
