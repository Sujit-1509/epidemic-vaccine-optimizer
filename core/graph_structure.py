"""Structure of the road network: weak points, cheapest backbone, conflict-free scheduling.

  * bridges_and_articulation - Tarjan's DFS low-link: roads / areas whose loss disconnects
                               the network. O(V + E)
  * kruskal, prim            - minimum spanning tree: the cheapest set of roads that keeps
                               every area connected (the cold-chain backbone to keep open
                               during a lockdown). Kruskal O(E log E) with union-find,
                               Prim O(E log V) with a heap. Both must give the same total.
  * greedy_coloring          - give neighbouring areas different "rounds" so two adjacent
                               districts are never locked down at the same time. Greedy
                               (largest-degree-first or DSatur), compared with the exact
                               chromatic number by backtracking on small graphs.
"""
from __future__ import annotations

import heapq
import sys

from .models import Network


# ------------------------------------------------------------------ bridges & articulation points
def bridges_and_articulation(net: Network) -> dict:
    """Tarjan: disc[u] = DFS discovery time, low[u] = earliest disc reachable from u's subtree
    using at most one back edge. Road (p, u) is a bridge if low[u] > disc[p]; a non-root p is an
    articulation point if some child u has low[u] >= disc[p]; the root is one if it has 2+ children."""
    # edge ids let parallel roads count as two routes (neither is a bridge)
    inc: dict[str, list[tuple[str, int]]] = {a: [] for a in net.areas}
    for k, r in enumerate(net.roads):
        if r.u != r.v:
            inc[r.u].append((r.v, k))
            inc[r.v].append((r.u, k))
    disc: dict[str, int] = {}
    low: dict[str, int] = {}
    bridges: list[tuple[str, str]] = []
    cut_vertices: set[str] = set()
    timer = [0]
    sys.setrecursionlimit(max(sys.getrecursionlimit(), 4 * len(net.areas) + 100))

    def dfs(u: str, parent_edge: int | None) -> None:
        disc[u] = low[u] = timer[0]
        timer[0] += 1
        children = 0
        for v, k in inc[u]:
            if k == parent_edge:
                continue
            if v in disc:                      # back edge
                low[u] = min(low[u], disc[v])
            else:                              # tree edge
                children += 1
                dfs(v, k)
                low[u] = min(low[u], low[v])
                if low[v] > disc[u]:
                    bridges.append((u, v))
                if parent_edge is not None and low[v] >= disc[u]:
                    cut_vertices.add(u)
        if parent_edge is None and children >= 2:
            cut_vertices.add(u)

    for a in net.areas:
        if a not in disc:
            dfs(a, None)
    return {"bridges": bridges, "articulation_points": sorted(cut_vertices)}


# ------------------------------------------------------------------ minimum spanning tree
class UnionFind:
    """Disjoint sets with path compression and union by rank: near-O(1) per operation."""

    def __init__(self, items) -> None:
        self.parent = {x: x for x in items}
        self.rank = {x: 0 for x in items}

    def find(self, x):
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]   # path halving
            x = self.parent[x]
        return x

    def union(self, a, b) -> bool:
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return False
        if self.rank[ra] < self.rank[rb]:
            ra, rb = rb, ra
        self.parent[rb] = ra
        if self.rank[ra] == self.rank[rb]:
            self.rank[ra] += 1
        return True


def kruskal(net: Network, trace: list | None = None) -> dict:
    """Sort roads by length; keep a road unless it would close a cycle (same union-find set).
    On a disconnected network this gives a minimum spanning forest."""
    order = sorted(range(len(net.roads)), key=lambda k: net.roads[k].distance_km)
    uf = UnionFind(net.areas)
    chosen, total = [], 0.0
    for k in order:
        r = net.roads[k]
        accepted = uf.union(r.u, r.v)
        if accepted:
            chosen.append(k)
            total += r.distance_km
        if trace is not None:
            trace.append({"edge": k, "accepted": accepted, "tree": list(chosen), "total": total})
        if len(chosen) == len(net.areas) - 1:
            break
    roots = {uf.find(a) for a in net.areas}
    return {"edges": chosen, "total_km": total, "components": len(roots),
            "roads_considered": len(trace) if trace is not None else None}


def prim(net: Network) -> dict:
    """Grow one tree from each unvisited area, always adding the shortest road leaving it."""
    inc: dict[str, list[tuple[float, int, str]]] = {a: [] for a in net.areas}
    for k, r in enumerate(net.roads):
        inc[r.u].append((r.distance_km, k, r.v))
        inc[r.v].append((r.distance_km, k, r.u))
    seen: set[str] = set()
    chosen, total, components = [], 0.0, 0
    for start in net.areas:
        if start in seen:
            continue
        components += 1
        seen.add(start)
        heap = list(inc[start])
        heapq.heapify(heap)
        while heap:
            d, k, v = heapq.heappop(heap)
            if v in seen:
                continue
            seen.add(v)
            chosen.append(k)
            total += d
            for e in inc[v]:
                if e[2] not in seen:
                    heapq.heappush(heap, e)
    return {"edges": chosen, "total_km": total, "components": components}


# ------------------------------------------------------------------ graph colouring
def _neighbours(net: Network) -> dict[str, set[str]]:
    nb: dict[str, set[str]] = {a: set() for a in net.areas}
    for r in net.roads:
        if r.u != r.v:
            nb[r.u].add(r.v)
            nb[r.v].add(r.u)
    return nb


def greedy_coloring(net: Network, strategy: str = "dsatur") -> dict:
    """Colour = lockdown round. Each area takes the smallest round not used by a neighbour.
    'largest_first' fixes the order by degree; 'dsatur' always colours the area whose
    neighbours already use the most distinct rounds (ties: higher degree)."""
    nb = _neighbours(net)
    color: dict[str, int] = {}
    if strategy == "largest_first":
        order = sorted(net.areas, key=lambda a: -len(nb[a]))
        for a in order:
            used = {color[v] for v in nb[a] if v in color}
            color[a] = next(c for c in range(len(nb[a]) + 1) if c not in used)
    elif strategy == "dsatur":
        while len(color) < len(net.areas):
            a = max((x for x in net.areas if x not in color),
                    key=lambda x: (len({color[v] for v in nb[x] if v in color}), len(nb[x])))
            used = {color[v] for v in nb[a] if v in color}
            color[a] = next(c for c in range(len(nb[a]) + 1) if c not in used)
    else:
        raise ValueError(f"Unknown strategy {strategy!r}")
    return {"colors": color, "rounds": (max(color.values()) + 1) if color else 0}


def exact_chromatic_number(net: Network, limit: int = 14) -> dict:
    """Smallest k for which a backtracking k-colouring exists. Exponential: small graphs only."""
    if len(net.areas) > limit:
        raise ValueError(f"Exact colouring refused above {limit} areas")
    nb = _neighbours(net)
    order = sorted(net.areas, key=lambda a: -len(nb[a]))
    nodes = [0]

    def colour(k: int) -> dict[str, int] | None:
        color: dict[str, int] = {}

        def place(i: int) -> bool:
            nodes[0] += 1
            if i == len(order):
                return True
            a = order[i]
            used = {color[v] for v in nb[a] if v in color}
            # symmetry breaking: never open a colour more than one above those already used
            top = max(color.values(), default=-1) + 1
            for c in range(min(k, top + 1)):
                if c not in used:
                    color[a] = c
                    if place(i + 1):
                        return True
                    del color[a]
            return False

        return color if place(0) else None

    for k in range(1, len(net.areas) + 1):
        found = colour(k)
        if found is not None:
            return {"colors": found, "rounds": k, "nodes_explored": nodes[0]}
    return {"colors": {}, "rounds": 0, "nodes_explored": nodes[0]}
