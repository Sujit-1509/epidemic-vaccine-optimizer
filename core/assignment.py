"""Assigning medical teams to districts: the Hungarian algorithm.

Given an n x m cost matrix (n teams <= m districts), give every team a different district so
the total cost (road km travelled) is as small as possible. The Hungarian method keeps a
dual potential for every row and column and grows a shortest augmenting path one team at a
time, so it is exact and runs in O(n^2 m). Trying every assignment would take m!/(m-n)! steps.

greedy_assignment is the obvious rule - each team in turn takes its nearest free district -
which is fast but can be far from optimal.
"""
from __future__ import annotations

import math


def hungarian(cost: list[list[float]]) -> dict:
    n = len(cost)
    m = len(cost[0]) if n else 0
    if n > m:
        raise ValueError("Need at least as many districts (columns) as teams (rows)")
    INF = math.inf
    # 1-indexed potentials u (rows), v (columns); match[j] = row assigned to column j (0 = none)
    u, v = [0.0] * (n + 1), [0.0] * (m + 1)
    match, way = [0] * (m + 1), [0] * (m + 1)
    for i in range(1, n + 1):
        match[0] = i
        j0 = 0
        minv = [INF] * (m + 1)
        used = [False] * (m + 1)
        while True:                              # Dijkstra-like search for an augmenting path
            used[j0] = True
            i0, delta, j1 = match[j0], INF, 0
            for j in range(1, m + 1):
                if not used[j]:
                    cur = cost[i0 - 1][j - 1] - u[i0] - v[j]
                    if cur < minv[j]:
                        minv[j], way[j] = cur, j0
                    if minv[j] < delta:
                        delta, j1 = minv[j], j
            for j in range(m + 1):
                if used[j]:
                    u[match[j]] += delta
                    v[j] -= delta
                else:
                    minv[j] -= delta
            j0 = j1
            if match[j0] == 0:
                break
        while j0:                                # flip the path
            j1 = way[j0]
            match[j0] = match[j1]
            j0 = j1
    assign = [-1] * n
    for j in range(1, m + 1):
        if match[j]:
            assign[match[j] - 1] = j - 1
    return {"assignment": assign, "cost": sum(cost[i][assign[i]] for i in range(n))}


def greedy_assignment(cost: list[list[float]]) -> dict:
    n = len(cost)
    taken: set[int] = set()
    assign = []
    for i in range(n):
        j = min((j for j in range(len(cost[i])) if j not in taken), key=lambda j: cost[i][j])
        taken.add(j)
        assign.append(j)
    return {"assignment": assign, "cost": sum(cost[i][assign[i]] for i in range(n))}
