# MemShield Core Architecture & Design Decisions

This document outlines the architectural specifications, mathematical algorithmic foundations, and Architectural Decision Records (ADRs) underpinning **MemShield Core**.

---

## 1. Algorithmic Deep Dive: $O(1)$ Least Frequently Used (LFU) Cache

### 1.1 The Classical Complexity Bottleneck
Naive LFU implementations often maintain entries in a priority queue (min-heap) ordered by access frequency. While providing straightforward frequency ordering, min-heap implementations have inherent operational trade-offs:
- Frequency elevation on access (`get(key)`) requires $O(\log N)$ heap bubbling or $O(N)$ linear repositioning.
- Node updates require tracking index positions within internal binary trees.

### 1.2 The $O(1)$ Dual-Map Frequency Bucket Design
MemShield Core implements an optimal $O(1)$ LFU algorithm using two hash maps and sentinel-bounded doubly linked lists:

```
┌────────────────────────────────────────────────────────┐
│                      _key_to_node                      │
│     "k1" -> Node(k1, f=2)      "k2" -> Node(k2, f=1)   │
└───────────────────────────┬────────────────────────────┘
                            │
┌───────────────────────────▼────────────────────────────┐
│                      _freq_to_dll                      │
│  Freq 1: Head <──> [Node(k2)] <──> Tail                │
│  Freq 2: Head <──> [Node(k1)] <──> Tail                │
└────────────────────────────────────────────────────────┘
                            ▲
                            │
     _min_freq = 1 ─────────┴── Points directly to lowest non-empty bucket
```

#### State Invariants:
1. Every cached node resides simultaneously in `_key_to_node[key]` and in exactly one doubly linked list `_freq_to_dll[node.freq]`.
2. Each doubly linked list in `_freq_to_dll[f]` contains all entries with access count exactly equal to $f$, arranged in **Least Recently Used (LRU)** order from head to tail.
3. `_min_freq` continuously tracks the global minimum frequency across all stored items.

#### Operation Complexity Proofs:
1. **`get(key)`**:
   - Lookup in `_key_to_node`: $O(1)$ average.
   - Detach `node` from `_freq_to_dll[node.freq]`: $O(1)$ pointer swaps.
   - If `_freq_to_dll[old_freq]` becomes empty: delete list in $O(1)$. If `_min_freq == old_freq`, advance `_min_freq = old_freq + 1` in $O(1)$.
   - Append `node` to `_freq_to_dll[node.freq + 1]`: $O(1)$.
   - **Total Time: $O(1)$**.
2. **`put(key, value)`**:
   - If key exists: update value and elevate frequency as in `get(key)` in $O(1)$.
   - If capacity is exhausted:
     - Access `min_list = _freq_to_dll[_min_freq]` in $O(1)$.
     - Remove least recently used victim: `victim = min_list.pop_head()` in $O(1)$.
     - Delete `_key_to_node[victim.key]` in $O(1)$.
   - Insert new `Node(key, value, freq=1)` into `_freq_to_dll[1]` in $O(1)$.
   - Reset `_min_freq = 1` in $O(1)$.
   - **Total Time: $O(1)$**.

---

## 2. Rate Limiting Mathematical Formulations

### 2.1 Continuous-Refill Token Bucket
Traditional rate limiters frequently rely on timer threads periodically pushing tokens into a queue. Under multi-core loads, timer tick threads introduce context-switching churn, lock contention, and drift under process pauses.

MemShield computes token replenishment continuously and lazily upon request arrival:

$$\Delta t = \max(0, t_{\text{now}} - t_{\text{last\_refill}})$$
$$\text{tokens}_{\text{new}} = \min\left(C, \text{tokens}_{\text{current}} + \Delta t \times r\right)$$

Where:
- $C$: Bucket capacity (burst ceiling).
- $r$: Token replenishment rate (tokens/second).
- $t_{\text{now}}$: Microsecond-precision epoch timestamp (`time.time()`).

If $\text{tokens}_{\text{new}} \ge \text{cost}$:
$$\text{tokens}_{\text{remaining}} = \text{tokens}_{\text{new}} - \text{cost}$$
Request is granted; $\text{tokens}_{\text{current}}$ and $t_{\text{last\_refill}}$ are updated atomically under re-entrant lock.

### 2.2 Sliding Window Counter: Weighted Blend Approximation
To eliminate the $O(N)$ memory overhead of storing individual timestamps in a sliding log, MemShield implements a sliding window counter approximation:

$$\text{offset} = t_{\text{now}} - (\lfloor t_{\text{now}} / W \rfloor \times W)$$
$$\text{weight} = \max\left(0, 1 - \frac{\text{offset}}{W}\right)$$
$$\text{EstimatedCount} = C_{\text{previous}} \times \text{weight} + C_{\text{current}}$$

Where $W$ is the window width in seconds. This provides bounded error estimation with $O(1)$ space and $O(1)$ CPU cycles.

---

## 3. Architecture Decision Records (ADRs)

### ADR-001: Fair Reader-Writer Lock Scheduling vs Biased Locks
- **Status**: Accepted
- **Context**: Standard read-write locks typically favor either readers (reader-preference) or writers (writer-preference). In high-throughput read environments, reader-preference starves pending writers indefinitely. Conversely, writer-preference starves reader threads whenever continuous writes arrive.
- **Decision**: Implement `FairRWLock` utilizing a FIFO waiter queue (`collections.deque` of thread wait events).
- **Consequences**:
  - Both readers and writers are guaranteed bounded waiting times.
  - Zero possibility of starvation for either read or write threads.
  - Minimal synchronization overhead: threads only wait if conflicting operations are active or ahead in the FIFO queue.

### ADR-002: Lazy Refill Evaluation vs Active Tick Workers
- **Status**: Accepted
- **Context**: Managing asynchronous background worker threads for token replenishment incurs CPU wake-up overhead and complicates lifecycle teardown in multi-process/daemon deployments.
- **Decision**: Adopt pure mathematical time-delta evaluation on `acquire()` and `check()`.
- **Consequences**:
  - Zero background thread overhead when rate limiters are idle.
  - Sub-microsecond evaluation latencies.
  - Deterministic behavior in tests and mock-clock environments.

### ADR-003: Memory Estimation via Recursive Cycle-Safe Sizing
- **Status**: Accepted
- **Context**: Python `sys.getsizeof()` computes only the shallow size of container objects (e.g., dict or list pointers without contents). Naive recursive sizers crash with `RecursionError` on circular references.
- **Decision**: Implement an iterative BFS object graph sizer in `memshield.core.sizing` tracking visited object identities in a hash set.
- **Consequences**:
  - Accurate memory footprint tracking for complex Python nested data structures.
  - Immune to stack overflow and cyclical loops.

### ADR-004: Zero Third-Party Runtime Dependencies
- **Status**: Accepted
- **Context**: Critical caching and synchronization primitives belong at the core of application runtimes. External dependency trees introduce version conflicts and supply chain attack surfaces.
- **Decision**: Implement all core algorithms using Python Standard Library (`collections`, `threading`, `heapq`, `time`) with optional Pydantic schemas for data validation.
- **Consequences**:
  - Maximum compatibility across Python 3.10 through 3.13.
  - Negligible package footprint (< 100 KB).
  - Frictionless adoption in embedded, cloud, and edge environments.

---

## 4. Verification and Concurrency Correctness Invariants

1. **Safety**: No read operation shall observe a partially mutated node during cache eviction or write execution.
2. **Liveness**: Fair queue scheduling guarantees every waiting thread eventually acquires the lock.
3. **Determinism**: Given an identical sequence of inputs, cache eviction decisions are strictly reproducible across platforms.
