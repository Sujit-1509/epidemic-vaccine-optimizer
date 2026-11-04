"""Minimum-cost flow by Successive Shortest Paths (Bellman-Ford / SPFA).

Repeatedly send flow along the cheapest augmenting path in the residual graph.
Negative costs are allowed (they encode "reward for delivering to an urgent area"), and we
stop as soon as the cheapest path is no longer profitable. Costs make the flow serve the
most urgent areas first while still pushing as many doses as the roads can carry.

Time: O(F * V * E) worst case, where F is the number of augmentations (bounded by the
number of distinct bottlenecks in practice). Residual-graph correctness follows from the
same skew-symmetry argument as Ford-Fulkerson.
"""
from __future__ import annotations

from collections import deque

INF = float("inf")


class MinCostFlow:
    def __init__(self) -> None:
        self.ids: dict[str, int] = {}
        self.names: list[str] = []
        self.adj: list[list[int]] = []
        self.to: list[int] = []
        self.cap: list[float] = []
        self.cost: list[float] = []
        self.orig: list[float] = []

    def node(self, name: str) -> int:
        if name not in self.ids:
            self.ids[name] = len(self.names)
            self.names.append(name)
            self.adj.append([])
        return self.ids[name]

    def add_edge(self, u: str, v: str, cap: float, cost: float) -> int:
        a, b = self.node(u), self.node(v)
        e = len(self.to)
        self.to += [b, a]
        self.cap += [cap, 0.0]
        self.orig += [cap, 0.0]
        self.cost += [cost, -cost]
        self.adj[a].append(e)
        self.adj[b].append(e + 1)
        return e

    def flow_on(self, e: int) -> float:
        return self.orig[e] - self.cap[e]

    def solve(self, s: str, t: str, stop_when_unprofitable: bool = True) -> dict:
        S, T = self.node(s), self.node(t)
        n = len(self.names)
        total, total_cost, augmentations = 0.0, 0.0, 0
        while True:
            dist = [INF] * n
            inq = [False] * n
            prev_e = [-1] * n
            dist[S] = 0.0
            q = deque([S])
            while q:                                   # SPFA
                u = q.popleft()
                inq[u] = False
                for e in self.adj[u]:
                    if self.cap[e] > 1e-12 and dist[u] + self.cost[e] < dist[self.to[e]] - 1e-12:
                        v = self.to[e]
                        dist[v] = dist[u] + self.cost[e]
                        prev_e[v] = e
                        if not inq[v]:
                            inq[v] = True
                            q.append(v)
            if dist[T] == INF or (stop_when_unprofitable and dist[T] >= -1e-12):
                break
            push, v = INF, T
            while v != S:
                e = prev_e[v]
                push = min(push, self.cap[e])
                v = self.to[e ^ 1]
            v = T
            while v != S:
                e = prev_e[v]
                self.cap[e] -= push
                self.cap[e ^ 1] += push
                v = self.to[e ^ 1]
            total += push
            total_cost += push * dist[T]
            augmentations += 1
        return {"flow": total, "cost": total_cost, "augmentations": augmentations}
