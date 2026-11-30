"""Performance comparison: time every algorithm on growing random inputs.

Run from the project folder:  python -m core.benchmark
"""
from __future__ import annotations

from .assignment import hungarian
from .backtracking import backtracking_allocate
from .divide_conquer import merge_sort
from .generator import random_network
from .greedy import greedy_01, greedy_fractional
from .facility import k_center_greedy
from .graph_structure import bridges_and_articulation, greedy_coloring, kruskal, prim
from .knapsack_dp import knapsack_dp, knapsack_fptas
from .logistics import delivery_profile, plan_campaign
from .max_flow import vaccine_max_flow
from .models import items_from_network
from .np_complete import EXACT_LIMIT, approx_vertex_cover, edges_of, exact_vertex_cover
from .routing import HELD_KARP_LIMIT, distance_matrix, held_karp, nearest_neighbour, two_opt
from .scenario import Scenario
from .scheduling import schedule_greedy
from .shortest_path import dijkstra
from .timing import timed
from .traversal import bfs_levels, dfs_components

COMPLEXITY = {
    "BFS": "O(V + E)",
    "DFS (components)": "O(V + E)",
    "Dijkstra (heap)": "O((V + E) log V)",
    "Greedy 0/1": "O(n log n)",
    "Greedy fractional": "O(n log n)",
    "Knapsack DP": "O(n · W)",
    "Backtracking (B&B)": "O(2^n) worst case",
    "Max flow (Edmonds-Karp)": "O(V · E²)",
    "Min-cost flow campaign": "O(F · V · E) per phase",
    "Merge sort (D&C)": "O(n log n)",
    "Vertex cover exact": "O(2^n · E)",
    "Vertex cover 2-approx": "O(V + E)",
    "Bridges (Tarjan)": "O(V + E)",
    "MST Kruskal": "O(E log E)",
    "MST Prim": "O(E log V)",
    "Colouring (DSatur)": "O(V²)",
    "TSP Held-Karp (exact)": "O(n² · 2^n)",
    "TSP nearest + 2-opt": "O(n²) per pass",
    "k-center greedy": "O(k · n)",
    "Hungarian assignment": "O(n² · m)",
    "Deadline scheduling": "O(n log n)",
    "Knapsack FPTAS": "O(n³ / ε)",
}

DEFAULT_SIZES = [10, 20, 40, 80, 160]
HEURISTIC_LIMIT = 80      # 2-opt and the FPTAS are polynomial but slow in pure Python past this
BACKTRACK_LIMIT = 40      # backtracking gets slow beyond this many areas
EXACT_VC_LIMIT = 18       # brute force vertex cover beyond this takes too long for a demo


def _best_of(fn, *args, repeats: int = 3):
    best_ms, result = float("inf"), None
    for _ in range(repeats):
        result, ms = timed(fn, *args)
        best_ms = min(best_ms, ms)
    return result, best_ms


def run_benchmark(sizes: list[int] | None = None, supply_ratio: float = 0.4,
                  seed: int = 0, repeats: int = 3) -> list[dict]:
    """Rows of {n, algorithm, time_ms, value} (value = solution quality when meaningful)."""
    rows = []
    for n in sizes or DEFAULT_SIZES:
        net = random_network(n, seed=seed + n)
        items = items_from_network(net)
        supply = int(sum(i.weight for i in items) * supply_ratio)
        start = net.warehouses[0]

        def add(name, fn, *args, value=None):
            res, ms = _best_of(fn, *args, repeats=repeats)
            rows.append({"n": n, "algorithm": name, "time_ms": round(ms, 4),
                         "value": value(res) if value else None})

        add("BFS", bfs_levels, net, start)
        add("DFS (components)", dfs_components, net)
        add("Dijkstra (heap)", dijkstra, net, [start])
        add("Greedy 0/1", greedy_01, items, supply, value=lambda r: r.value)
        add("Greedy fractional", greedy_fractional, items, supply, value=lambda r: r.value)
        add("Knapsack DP", knapsack_dp, items, supply, value=lambda r: r.value)
        if n <= BACKTRACK_LIMIT:
            add("Backtracking (B&B)", backtracking_allocate, items, supply, value=lambda r: r.value)
        add("Max flow (Edmonds-Karp)", vaccine_max_flow, net, value=lambda r: r["value"])
        sc = Scenario()
        prof = delivery_profile(net, sc)
        targets = {a.id: a.population * 0.1 / 1000 for a in net.demand_areas()}
        add("Min-cost flow campaign", plan_campaign, net, sc, targets, {}, 160, prof,
            value=lambda r: len(r["phases"]))
        add("Merge sort (D&C)", merge_sort, net.area_list(), lambda a: a.priority)
        edges = edges_of(net)
        if n <= min(EXACT_VC_LIMIT, EXACT_LIMIT):
            add("Vertex cover exact", exact_vertex_cover, list(net.areas), edges,
                value=lambda r: r["size"])
        add("Vertex cover 2-approx", approx_vertex_cover, edges, value=lambda r: r["size"])

        add("Bridges (Tarjan)", bridges_and_articulation, net, value=lambda r: len(r["bridges"]))
        add("MST Kruskal", kruskal, net, value=lambda r: round(r["total_km"], 1))
        add("MST Prim", prim, net, value=lambda r: round(r["total_km"], 1))
        add("Colouring (DSatur)", greedy_coloring, net, value=lambda r: r["rounds"])
        d = distance_matrix(net, list(net.areas))          # input prep, not timed
        if n <= HELD_KARP_LIMIT:
            add("TSP Held-Karp (exact)", held_karp, d, value=lambda r: round(r["length"], 1))
        if n <= HEURISTIC_LIMIT:
            add("TSP nearest + 2-opt", lambda m: two_opt(nearest_neighbour(m)["tour"], m), d,
                value=lambda r: round(r["length"], 1))
            add("Knapsack FPTAS", knapsack_fptas, items, supply, 0.25, value=lambda r: r.value)
        add("k-center greedy", k_center_greedy, d, max(2, n // 10), value=lambda r: round(r["radius"], 1))
        add("Hungarian assignment", hungarian, d[: n // 2], value=lambda r: round(r["cost"], 1))
        add("Deadline scheduling", schedule_greedy, [a.priority for a in net.area_list()],
            [1 + int(a.x) % 10 for a in net.area_list()], value=lambda r: round(r["value"]))
    return rows


def vertex_cover_scaling(sizes: list[int] | None = None, seed: int = 0) -> list[dict]:
    """Exact vs approximate vertex cover on small graphs - shows exponential blow-up."""
    rows = []
    for n in sizes or list(range(4, EXACT_VC_LIMIT + 1, 2)):
        net = random_network(n, seed=seed + n, extra_edge_ratio=0.3)
        edges = edges_of(net)
        ex, ms_ex = timed(exact_vertex_cover, list(net.areas), edges)
        ap, ms_ap = timed(approx_vertex_cover, edges)
        rows.append({"n": n, "exact_ms": round(ms_ex, 3), "approx_ms": round(ms_ap, 3),
                     "exact_size": ex["size"], "approx_size": ap["size"],
                     "subsets_checked": ex["subsets_checked"]})
    return rows


if __name__ == "__main__":
    rows = run_benchmark()
    sizes = sorted({r["n"] for r in rows})
    print("Time (ms) by input size\n")
    print(f"{'algorithm':28}" + "".join(f"{n:>10}" for n in sizes))
    for name in COMPLEXITY:
        by_n = {r["n"]: r["time_ms"] for r in rows if r["algorithm"] == name}
        if by_n:
            print(f"{name:28}" + "".join(f"{by_n[n]:>10.3f}" if n in by_n else f"{'-':>10}" for n in sizes))
    print("\nExact vs approximate vertex cover\n")
    for r in vertex_cover_scaling():
        print(r)
