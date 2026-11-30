"""Truck routing: the order in which vehicles visit clinics.

Distances between stops are road distances (Dijkstra from every stop), so the routes follow
real roads even when two clinics are not directly connected.

  * held_karp          - exact Travelling Salesman tour by DP over subsets: O(n^2 2^n).
                         TSP is NP-hard, so this only works for about a dozen stops.
  * nearest_neighbour  - always drive to the closest unvisited stop: O(n^2), no guarantee.
  * two_opt            - repeatedly reverse a segment of the tour while that shortens it.
  * clarke_wright      - Vehicle Routing with truck capacity: start with one round trip per
                         clinic and merge the pair of routes with the largest saving
                         d(0,i) + d(0,j) - d(i,j) while the load fits. O(n^2 log n).
"""
from __future__ import annotations

import math

from .models import Network
from .shortest_path import dijkstra

HELD_KARP_LIMIT = 13      # 13 stops: 13^2 * 2^13 ~ 1.4M DP steps


def distance_matrix(net: Network, stops: list[str]) -> list[list[float]]:
    """Road distance between every pair of stops (inf if unreachable)."""
    rows = []
    for s in stops:
        dist = dijkstra(net, [s])["dist"]
        rows.append([dist[t] for t in stops])
    return rows


def tour_length(tour: list[int], d: list[list[float]]) -> float:
    return sum(d[tour[k]][tour[k + 1]] for k in range(len(tour) - 1))


def held_karp(d: list[list[float]], start: int = 0) -> dict:
    """best[(S, j)] = shortest path that starts at `start`, visits exactly the set S, ends at j.
    best[S ∪ {k}, k] = min over j in S of best[S, j] + d[j][k]. Close the tour back to start."""
    n = len(d)
    if n > HELD_KARP_LIMIT:
        raise ValueError(f"Held-Karp refused above {HELD_KARP_LIMIT} stops")
    if n == 1:
        return {"tour": [start, start], "length": 0.0, "states": 0}
    others = [i for i in range(n) if i != start]
    pos = {c: b for b, c in enumerate(others)}         # city -> bit
    full = (1 << len(others)) - 1
    best: dict[tuple[int, int], float] = {}
    parent: dict[tuple[int, int], int] = {}
    for c in others:
        best[(1 << pos[c], c)] = d[start][c]
    for mask in range(1, full + 1):
        for j in others:
            if not mask & (1 << pos[j]) or (mask, j) not in best:
                continue
            base = best[(mask, j)]
            for k in others:
                bit = 1 << pos[k]
                if mask & bit:
                    continue
                key, val = (mask | bit, k), base + d[j][k]
                if val < best.get(key, math.inf):
                    best[key] = val
                    parent[key] = j
    end, length = min(((j, best[(full, j)] + d[j][start]) for j in others), key=lambda t: t[1])
    tour, mask, j = [start], full, end
    while True:
        tour.append(j)
        prev = parent.get((mask, j))
        if prev is None:
            break
        mask, j = mask ^ (1 << pos[j]), prev
    tour.append(start)
    tour = [start] + tour[1:-1][::-1] + [start]
    return {"tour": tour, "length": length, "states": len(best)}


def nearest_neighbour(d: list[list[float]], start: int = 0) -> dict:
    n = len(d)
    tour, seen = [start], {start}
    while len(tour) < n:
        here = tour[-1]
        nxt = min((j for j in range(n) if j not in seen), key=lambda j: d[here][j])
        tour.append(nxt)
        seen.add(nxt)
    tour.append(start)
    return {"tour": tour, "length": tour_length(tour, d)}


def two_opt(tour: list[int], d: list[list[float]]) -> dict:
    """Replace edges (a,b) and (c,e) by (a,c) and (b,e) - i.e. reverse b..c - whenever shorter."""
    tour = list(tour)
    improved, swaps = True, 0
    while improved:
        improved = False
        for i in range(1, len(tour) - 2):
            for k in range(i + 1, len(tour) - 1):
                a, b, c, e = tour[i - 1], tour[i], tour[k], tour[k + 1]
                if d[a][c] + d[b][e] < d[a][b] + d[c][e] - 1e-9:
                    tour[i:k + 1] = reversed(tour[i:k + 1])
                    improved, swaps = True, swaps + 1
    return {"tour": tour, "length": tour_length(tour, d), "swaps": swaps}


def clarke_wright(d: list[list[float]], demand: list[float], capacity: float, depot: int = 0) -> dict:
    """Savings algorithm. Stops whose demand exceeds the truck capacity are reported, not routed."""
    customers = [i for i in range(len(d)) if i != depot and demand[i] > 0 and math.isfinite(d[depot][i])]
    too_big = [i for i in customers if demand[i] > capacity]
    customers = [i for i in customers if demand[i] <= capacity]
    route_of = {i: [i] for i in customers}             # each customer starts on its own route
    load = {id(r): demand[r[0]] for r in route_of.values()}   # keyed by route object (ends can flip)
    savings = sorted(((d[depot][i] + d[depot][j] - d[i][j], i, j)
                      for a, i in enumerate(customers) for j in customers[a + 1:]
                      if math.isfinite(d[i][j])), reverse=True)
    merges = 0
    for s, i, j in savings:
        if s <= 0:
            break
        ri, rj = route_of[i], route_of[j]
        if ri is rj or load[id(ri)] + load[id(rj)] > capacity:
            continue
        # i and j must be at the ends of their routes so the two can be joined end to end
        if ri[-1] != i:
            if ri[0] != i:
                continue
            ri.reverse()
        if rj[0] != j:
            if rj[-1] != j:
                continue
            rj.reverse()
        load[id(ri)] += load.pop(id(rj))
        ri.extend(rj)
        for c in rj:
            route_of[c] = ri
        merges += 1
    routes, seen = [], set()
    for c in customers:
        r = route_of[c]
        if id(r) not in seen:
            seen.add(id(r))
            routes.append([depot] + r + [depot])
    lengths = [tour_length(r, d) for r in routes]
    return {"routes": routes, "lengths": lengths, "total": sum(lengths),
            "loads": [sum(demand[c] for c in r[1:-1]) for r in routes],
            "merges": merges, "unrouted": too_big}
