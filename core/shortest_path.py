"""Dijkstra shortest paths (binary heap) and widest (bottleneck) paths.

Both are greedy "settle the best frontier node" algorithms: O((V + E) log V) with a heap.
  * dijkstra       - least total weight from one or many sources (multi-source = add all at 0).
                     Used for truck travel time from warehouses and for the most-likely
                     infection arrival time from the outbreak.
  * widest_path    - maximise the minimum edge capacity along the route. Tells how many doses
                     per day a single route can ever deliver to an area.
"""
from __future__ import annotations

import heapq
import math
from typing import Callable

from .models import Network


def dijkstra(net: Network, sources: list[str],
             weight: Callable[[str, str, float, float], float] | None = None,
             trace: list | None = None) -> dict:
    """Multi-source Dijkstra. weight(u, v, distance_km, capacity) -> edge cost (default distance)."""
    w = weight or (lambda u, v, d, c: d)
    nbrs: dict[str, list[tuple[str, float]]] = {a: [] for a in net.areas}
    for r in net.roads:
        nbrs[r.u].append((r.v, w(r.u, r.v, r.distance_km, r.capacity)))
        nbrs[r.v].append((r.u, w(r.v, r.u, r.distance_km, r.capacity)))
    dist = {a: math.inf for a in net.areas}
    parent: dict[str, str | None] = {a: None for a in net.areas}
    heap = []
    for s in sources:
        dist[s] = 0.0
        heap.append((0.0, s))
    heapq.heapify(heap)
    settled = 0
    while heap:
        d, u = heapq.heappop(heap)
        if d > dist[u]:
            continue                      # stale heap entry
        settled += 1
        for v, c in nbrs[u]:
            nd = d + c
            if nd < dist[v]:
                dist[v] = nd
                parent[v] = u
                heapq.heappush(heap, (nd, v))
        if trace is not None:             # snapshot for the step-by-step visualizer
            trace.append({"settled": u, "dist": {a: x for a, x in dist.items() if x < math.inf},
                          "parent": dict(parent)})
    return {"dist": dist, "parent": parent, "settled": settled}


def path_to(parent: dict[str, str | None], target: str) -> list[str]:
    path, node = [], target
    while node is not None:
        path.append(node)
        node = parent[node]
    return path[::-1]


def widest_path(net: Network, sources: list[str]) -> dict:
    """Max-bottleneck capacity from the nearest source to every area (modified Dijkstra)."""
    nbrs: dict[str, list[tuple[str, float]]] = {a: [] for a in net.areas}
    for r in net.roads:
        nbrs[r.u].append((r.v, r.capacity))
        nbrs[r.v].append((r.u, r.capacity))
    best = {a: 0.0 for a in net.areas}
    parent: dict[str, str | None] = {a: None for a in net.areas}
    heap = []
    for s in sources:
        best[s] = math.inf
        heap.append((-math.inf, s))
    heapq.heapify(heap)
    while heap:
        negb, u = heapq.heappop(heap)
        b = -negb
        if b < best[u]:
            continue
        for v, c in nbrs[u]:
            nb = min(b, c)
            if nb > best[v]:
                best[v] = nb
                parent[v] = u
                heapq.heappush(heap, (-nb, v))
    return {"width": best, "parent": parent}
