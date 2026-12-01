"""Step-by-step traces for the algorithm visualizer.

Each trace runs the real implementation (with its `trace` hook where it has one) and turns
its snapshots into frames:
    graph traces: {"kind": "graph", "nodes": [...], "edges": [...],
                   "steps": [{"text", "nodes": {id: state}, "edges": {road_index: state}, "labels": {id: str}}]}
    table traces: {"kind": "table", "rows": [...], "cols": W + 1,
                   "steps": [{"text", "cell": [i, w], "value", "from": [[i, w], ...], "chosen": [...]}]}
Node states: start, current, frontier, done, unreached. Edge states: tree, candidate, rejected,
path, flow, cut.
"""
from __future__ import annotations

import math

from .graph_structure import kruskal
from .knapsack_dp import knapsack_dp
from .logistics import depots_of
from .max_flow import SINK, SOURCE, edmonds_karp
from .models import Item, Network
from .shortest_path import dijkstra
from .traversal import bfs_levels

ALGORITHMS = {
    "bfs": "Breadth-first search",
    "dijkstra": "Dijkstra shortest paths",
    "kruskal": "Kruskal minimum spanning tree",
    "max_flow": "Max flow (Edmonds-Karp)",
    "knapsack": "0/1 knapsack DP table",
}
KNAPSACK_ITEMS = 6
KNAPSACK_TOTAL_UNITS = 60      # weights are rescaled so the table stays readable


def _graph(net: Network) -> dict:
    return {"kind": "graph", "geo": net.geo,
            "nodes": [{"id": a.id, "name": a.name, "x": a.x, "y": a.y, "depot": a.id in net.warehouses}
                      for a in net.areas.values()],
            "edges": [{"u": r.u, "v": r.v, "km": r.distance_km, "capacity": r.capacity} for r in net.roads]}


def _road_index(net: Network) -> dict[frozenset, list[int]]:
    idx: dict[frozenset, list[int]] = {}
    for k, r in enumerate(net.roads):
        idx.setdefault(frozenset((r.u, r.v)), []).append(k)
    return idx


def _tree_edges(net: Network, parent: dict, roads: dict[frozenset, list[int]]) -> dict[int, str]:
    out = {}
    for v, u in parent.items():
        if u is not None and frozenset((u, v)) in roads:
            out[roads[frozenset((u, v))][0]] = "tree"
    return out


def trace_bfs(net: Network, start: str) -> dict:
    snaps: list = []
    res = bfs_levels(net, start, snaps)
    roads = _road_index(net)
    steps = [{"text": f"Start at {net.areas[start].name}: it is wave 0. Put it in the queue.",
              "nodes": {start: "start"}, "edges": {}, "labels": {start: "0"}}]
    for s in snaps:
        nodes = {a: "done" for a in s["level"]}
        for q in s["queue"]:
            nodes[q] = "frontier"
        nodes[s["current"]] = "current"
        new = [v for v in s["queue"] if s["parent"].get(v) == s["current"]]
        steps.append({"text": f"Dequeue {net.areas[s['current']].name} (wave {s['level'][s['current']]}). "
                              + (f"Discover {', '.join(net.areas[v].name for v in new)} at wave {s['level'][s['current']] + 1}."
                                 if new else "No new neighbours."),
                      "nodes": nodes, "edges": _tree_edges(net, s["parent"], roads),
                      "labels": {a: str(lv) for a, lv in s["level"].items()}})
    final = {a: "done" for a in res["level"]} | {a: "unreached" for a in res["unreachable"]}
    steps.append({"text": f"Done: {len(res['waves'])} waves. "
                          + (f"{len(res['unreachable'])} area(s) cannot be reached." if res["unreachable"] else
                             "Every area was reached."),
                  "nodes": final, "edges": _tree_edges(net, res["parent"], roads),
                  "labels": {a: str(lv) for a, lv in res["level"].items()}})
    return {**_graph(net), "steps": steps}


def trace_dijkstra(net: Network, start: str) -> dict:
    snaps: list = []
    dijkstra(net, [start], trace=snaps)
    roads = _road_index(net)
    settled: list[str] = []
    steps = [{"text": f"Start at {net.areas[start].name} with distance 0; every other area starts at infinity.",
              "nodes": {start: "start"}, "edges": {}, "labels": {start: "0"}}]
    for s in snaps:
        u = s["settled"]
        if u in settled:
            continue
        settled.append(u)
        nodes = {a: "frontier" for a in s["dist"]} | {a: "done" for a in settled}
        nodes[u] = "current"
        steps.append({"text": f"Settle {net.areas[u].name} at {s['dist'][u]:.0f} km: the closest unsettled area, so "
                              "its distance is final. Relax its roads.",
                      "nodes": nodes, "edges": _tree_edges(net, s["parent"], roads),
                      "labels": {a: f"{d:.0f}" for a, d in s["dist"].items()}})
    last = snaps[-1] if snaps else {"dist": {start: 0}, "parent": {}}
    unreached = [a for a in net.areas if a not in last["dist"]]
    steps.append({"text": "Done: the blue roads form the shortest-path tree from the start."
                          + (f" {len(unreached)} area(s) are unreachable." if unreached else ""),
                  "nodes": {a: "done" for a in last["dist"]} | {a: "unreached" for a in unreached},
                  "edges": _tree_edges(net, last["parent"], roads),
                  "labels": {a: f"{d:.0f}" for a, d in last["dist"].items()}})
    return {**_graph(net), "steps": steps}


def trace_kruskal(net: Network) -> dict:
    snaps: list = []
    res = kruskal(net, snaps)
    steps = [{"text": "Sort all roads from shortest to longest. Every area starts as its own tree.",
              "nodes": {}, "edges": {}, "labels": {}}]
    rejected: set[int] = set()
    for s in snaps:
        r = net.roads[s["edge"]]
        edges = {k: "tree" for k in s["tree"]} | {k: "rejected" for k in rejected}
        if s["accepted"]:
            text = f"Road {net.areas[r.u].name}–{net.areas[r.v].name} ({r.distance_km:g} km) joins two trees: keep it."
        else:
            rejected.add(s["edge"])
            edges[s["edge"]] = "rejected"
            text = (f"Road {net.areas[r.u].name}–{net.areas[r.v].name} ({r.distance_km:g} km) would close a cycle "
                    "(both ends already in the same tree): skip it.")
        edges.setdefault(s["edge"], "candidate")
        if s["accepted"]:
            edges[s["edge"]] = "path"
        in_tree = {x for k in s["tree"] for x in (net.roads[k].u, net.roads[k].v)}
        steps.append({"text": text + f" Total so far: {s['total']:g} km.",
                      "nodes": {a: "done" for a in in_tree}, "edges": edges, "labels": {}})
    steps.append({"text": f"Done: {len(res['edges'])} roads, {res['total_km']:g} km in total"
                          + (f" ({res['components']} separate trees, because the network is disconnected)."
                             if res["components"] > 1 else "."),
                  "nodes": {a: "done" for a in net.areas}, "edges": {k: "tree" for k in res["edges"]}, "labels": {}})
    return {**_graph(net), "steps": steps}


def trace_max_flow(net: Network) -> dict:
    depots = depots_of(net)
    cap: dict[str, dict[str, float]] = {SOURCE: {w: math.inf for w in depots}}
    for r in net.roads:
        cap.setdefault(r.u, {})[r.v] = cap.get(r.u, {}).get(r.v, 0) + r.capacity
        cap.setdefault(r.v, {})[r.u] = cap.get(r.v, {}).get(r.u, 0) + r.capacity
    demand = {a.id: a.doses_required for a in net.demand_areas() if a.id not in depots and a.doses_required > 0}
    for a, d in demand.items():
        cap.setdefault(a, {})[SINK] = d
    res = edmonds_karp(cap, SOURCE, SINK)
    roads = _road_index(net)
    flow: dict[int, float] = {}
    got: dict[str, float] = {}
    steps = [{"text": "Every depot is a source and every clinic can absorb its daily demand. "
                      "Repeatedly find the shortest path with spare capacity (BFS) and push as much as it allows.",
              "nodes": {w: "start" for w in depots}, "edges": {}, "labels": {}}]
    total = 0.0
    for path, b in res["paths"]:
        hops = [x for x in path if x not in (SOURCE, SINK)]
        edges = {k: "flow" for k, f in flow.items() if abs(f) > 1e-9}
        for u, v in zip(hops, hops[1:]):
            k = roads[frozenset((u, v))][0]
            sign = 1 if (net.roads[k].u, net.roads[k].v) == (u, v) else -1
            flow[k] = flow.get(k, 0.0) + sign * b
            edges[k] = "path"
        total += b
        got[hops[-1]] = got.get(hops[-1], 0.0) + b
        names = " → ".join(net.areas[x].name for x in hops)
        steps.append({"text": f"Augmenting path {names}: bottleneck {b:g}. Total flow {total:g}.",
                      "nodes": {hops[0]: "start", hops[-1]: "current"} | {x: "frontier" for x in hops[1:-1]},
                      "edges": edges,
                      "labels": {k2: f"{v:g}/{demand[k2]:g}" for k2, v in got.items()}})
    cut_side = res["source_side"]
    cut = {k: "cut" for k, r in enumerate(net.roads) if (r.u in cut_side) != (r.v in cut_side)}
    steps.append({"text": f"No path with spare capacity is left, so the flow ({total:g}) is maximal. The red roads "
                          "form a minimum cut: their capacity limits what can be delivered.",
                  "nodes": {a: ("done" if got.get(a, 0) >= demand.get(a, 0) - 1e-9 else "unreached") for a in demand}
                           | {w: "start" for w in depots},
                  "edges": {k: "flow" for k, f in flow.items() if abs(f) > 1e-9} | cut,
                  "labels": {a: f"{got.get(a, 0):g}/{demand[a]:g}" for a in demand}})
    return {**_graph(net), "steps": steps}


def trace_knapsack(net: Network, supply_ratio: float = 0.4) -> dict:
    areas = sorted((a for a in net.demand_areas() if a.doses_required > 0), key=lambda a: -a.priority)[:KNAPSACK_ITEMS]
    unit = max(1, math.ceil(sum(a.doses_required for a in areas) / KNAPSACK_TOTAL_UNITS))
    items = [Item(a.id, max(1, round(a.doses_required / unit)), round(a.priority)) for a in areas]
    W = max(1, round(sum(i.weight for i in items) * supply_ratio))
    res = knapsack_dp(items, W, keep_table=True)
    dp = res.stats["table"]
    steps = [{"text": f"Rows add one area at a time; column w = doses available ({unit}k per unit). "
                      "Row 0 is all zeros: no areas, no value.", "cell": None, "from": [], "chosen": []}]
    for i in range(1, len(items) + 1):
        it = items[i - 1]
        for w in range(W + 1):
            skip = dp[i - 1][w]
            if it.weight <= w:
                take = dp[i - 1][w - it.weight] + it.value
                took = take > skip
                text = (f"{net.areas[it.id].name} (weight {it.weight}, value {it.value:,}) with w = {w}: "
                        f"skip = {skip:,.0f}, take = {dp[i - 1][w - it.weight]:,.0f} + {it.value:,} = {take:,.0f}. "
                        + ("Take it." if took else "Skip it."))
                src = [[i - 1, w], [i - 1, w - it.weight]]
            else:
                text = f"{net.areas[it.id].name} weighs {it.weight} > {w}: it cannot fit, copy {skip:,.0f} from above."
                src = [[i - 1, w]]
            steps.append({"text": text, "cell": [i, w], "value": dp[i][w], "from": src, "chosen": []})
    steps.append({"text": f"Best value {res.value:,.0f} with {res.doses_used} units. Walking back up the table "
                          "(a value change means the area was taken) recovers the chosen areas.",
                  "cell": [len(items), W], "value": res.value, "from": [], "chosen": res.chosen})
    return {"kind": "table", "unit": unit, "capacity": W,
            "rows": [{"id": it.id, "name": net.areas[it.id].name, "weight": it.weight, "value": it.value}
                     for it in items],
            "cols": W + 1, "table": [[round(x) for x in row] for row in dp], "steps": steps}


def build_trace(net: Network, algorithm: str, start: str | None = None) -> dict:
    if algorithm not in ALGORITHMS:
        raise ValueError(f"Unknown algorithm {algorithm!r}; choose one of {', '.join(ALGORITHMS)}")
    start = start or depots_of(net)[0]
    if not isinstance(start, str) or start not in net.areas:
        raise ValueError(f"Unknown start area {start!r}")
    if algorithm == "bfs":
        out = trace_bfs(net, start)
    elif algorithm == "dijkstra":
        out = trace_dijkstra(net, start)
    elif algorithm == "kruskal":
        out = trace_kruskal(net)
    elif algorithm == "max_flow":
        out = trace_max_flow(net)
    else:
        out = trace_knapsack(net)
    return {"algorithm": algorithm, "title": ALGORITHMS[algorithm], **out}
