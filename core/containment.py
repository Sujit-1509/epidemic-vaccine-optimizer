"""Outbreak containment: when will it arrive, and which roads should be closed to seal it?

1. predict_arrival  - Dijkstra on "infection delay" weights. A road that carries a large share
                      of an area's contacts passes the virus on quickly (short delay), so the
                      shortest path is the most probable chain of infection.
2. cordon           - minimum cut. Outbreak areas are the source; every other area is wired to
                      the sink with capacity = value of protecting it; each road has capacity =
                      cost of closing it. By max-flow/min-cut the cheapest cut is the optimal
                      lockdown boundary: it may sacrifice a low-value area to avoid closing many
                      busy roads.
"""
from __future__ import annotations

import math

import numpy as np

from .epidemic import EpiModel
from .max_flow import SINK, SOURCE, edmonds_karp
from .models import Network
from .scenario import Scenario
from .shortest_path import dijkstra, path_to


def predict_arrival(model: EpiModel, seeds: list[str]) -> dict:
    sc = model.scenario
    generation = sc.latent_days + sc.infectious_days / 2.0
    mob = max(sc.mobility, 1e-9)

    def delay(u: str, v: str, _d: float, _c: float) -> float:
        share = model.M[model.index[v], model.index[u]] / mob       # u's weight in v's contacts
        return generation * (1.0 + math.log(1.0 / max(share, 1e-6)))

    res = dijkstra(model.net, seeds, delay)
    return {"eta": {a: (None if not math.isfinite(d) else round(d, 1)) for a, d in res["dist"].items()},
            "parent": res["parent"], "path_to": lambda t: path_to(res["parent"], t)}


def simulated_arrival(model: EpiModel, hist_cum: np.ndarray, threshold: float = 1e-4) -> dict:
    """First day an area's cumulative infection share exceeds `threshold`."""
    out = {}
    share = hist_cum / model.pop[None, :]
    for a, i in model.index.items():
        hit = np.where(share[:, i] >= threshold)[0]
        out[a] = int(hit[0]) if len(hit) else None
    return out


def cordon(net: Network, sc: Scenario, seeds: list[str]) -> dict:
    cap: dict[str, dict[str, float]] = {}
    big = 1e12
    cap[SOURCE] = {s: big for s in seeds}
    for r in net.roads:
        c = float(r.capacity)
        cap.setdefault(r.u, {})[r.v] = cap.get(r.u, {}).get(r.v, 0) + c
        cap.setdefault(r.v, {})[r.u] = cap.get(r.v, {}).get(r.u, 0) + c
    # value of protecting an area is scaled so a typical area is worth about one typical road
    mean_pop = sum(a.population for a in net.areas.values()) / len(net.areas)
    caps_sorted = sorted(r.capacity for r in net.roads) or [1]
    typical_road = caps_sorted[len(caps_sorted) // 2]
    for a in net.areas.values():
        if a.id in seeds:
            continue
        cap.setdefault(a.id, {})[SINK] = sc.protect_value * typical_road * (a.population / mean_pop) * (0.5 + a.risk)
    res = edmonds_karp(cap, SOURCE, SINK)
    side = {a for a in res["source_side"] if a in net.areas}
    closed, sacrificed = [], sorted(a for a in side if a not in seeds)
    seen = set()
    for r in net.roads:
        if (r.u in side) != (r.v in side):
            key = tuple(sorted((r.u, r.v)))
            if key not in seen:
                seen.add(key)
                closed.append({"u": r.u, "v": r.v, "capacity": r.capacity})
    protected = [a for a in net.areas if a not in side]
    return {"contained": sorted(side), "sacrificed": sacrificed, "closed_roads": closed,
            "protected": protected, "cut_value": res["value"],
            "closure_cost": sum(c["capacity"] for c in closed),
            "protected_population": sum(net.areas[a].population for a in protected)}
