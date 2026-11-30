"""Algorithm-lab sections for network structure, routing, hubs, teams and expiry.

Each section runs the exact method (when the input is small enough) next to the fast
heuristic, so the page can show solution quality against running time.
"""
from __future__ import annotations

import math

from .assignment import greedy_assignment, hungarian
from .facility import (K_CENTER_EXACT_LIMIT, SET_COVER_EXACT_LIMIT, coverage_sets, exact_set_cover,
                       greedy_set_cover, k_center_exact, k_center_greedy)
from .graph_structure import (bridges_and_articulation, exact_chromatic_number, greedy_coloring,
                              kruskal, prim)
from .logistics import depots_of
from .models import Network
from .routing import (HELD_KARP_LIMIT, clarke_wright, distance_matrix, held_karp,
                      nearest_neighbour, two_opt)
from .scheduling import EXACT_LIMIT as SCHEDULE_EXACT_LIMIT
from .scheduling import schedule_edf, schedule_exact, schedule_greedy
from .timing import timed

UNREACHABLE = 1e9          # stands in for "no road" where an algorithm needs finite costs
EXACT_COLOR_LIMIT = 12
K_CENTER_EXACT_WORK = 1_500_000   # combinations x k x n; about 0.2 s in pure Python
TEAMS_PER_DEPOT = 2


def _int(params: dict, key: str, default: int, lo: int, hi: int) -> int:
    try:
        v = int(params.get(key) or default)
    except (TypeError, ValueError):
        raise ValueError(f"{key} must be a whole number")
    return max(lo, min(hi, v))


def _finite(d: list[list[float]]) -> list[list[float]]:
    return [[x if math.isfinite(x) else UNREACHABLE for x in row] for row in d]


def structure(net: Network) -> dict:
    bc, ms_bc = timed(bridges_and_articulation, net)
    kr, ms_k = timed(kruskal, net)
    pr, ms_p = timed(prim, net)
    ds, ms_ds = timed(greedy_coloring, net, "dsatur")
    lf, ms_lf = timed(greedy_coloring, net, "largest_first")
    exact = None
    if len(net.areas) <= EXACT_COLOR_LIMIT:
        ex, ms_ex = timed(exact_chromatic_number, net, EXACT_COLOR_LIMIT)
        exact = {"rounds": ex["rounds"], "nodes_explored": ex["nodes_explored"], "time_ms": round(ms_ex, 3)}
    rounds: dict[int, list[str]] = {}
    for a, c in ds["colors"].items():
        rounds.setdefault(c, []).append(a)
    return {
        "bridges": [list(b) for b in bc["bridges"]], "articulation_points": bc["articulation_points"],
        "bridges_ms": round(ms_bc, 3),
        "mst": {"roads": [[net.roads[k].u, net.roads[k].v, net.roads[k].distance_km] for k in kr["edges"]],
                "total_km": round(kr["total_km"], 1), "prim_total_km": round(pr["total_km"], 1),
                "all_roads_km": round(sum(r.distance_km for r in net.roads), 1),
                "components": kr["components"], "kruskal_ms": round(ms_k, 3), "prim_ms": round(ms_p, 3)},
        "coloring": {"dsatur": ds["rounds"], "largest_first": lf["rounds"], "exact": exact,
                     "dsatur_ms": round(ms_ds, 3), "largest_first_ms": round(ms_lf, 3),
                     "rounds": [rounds[c] for c in sorted(rounds)]},
    }


def routing(net: Network, d_all: list[list[float]], ids: list[str], params: dict) -> dict:
    idx = {a: i for i, a in enumerate(ids)}
    depot = depots_of(net)[0]
    reach = [a for a in net.demand_areas() if a.id != depot and math.isfinite(d_all[idx[depot]][idx[a.id]])]
    stops_n = _int(params, "tsp_stops", 9, 2, HELD_KARP_LIMIT - 1)
    stops = [depot] + [a.id for a in sorted(reach, key=lambda a: -a.priority)[:stops_n]]
    d = [[d_all[idx[u]][idx[v]] for v in stops] for u in stops]
    def as_ids(tour: list[int]) -> list[str]:
        return [stops[i] for i in tour]

    tsp = {"depot": depot, "stops": stops}
    if len(stops) >= 2:
        hk, ms_hk = timed(held_karp, d)
        nn, ms_nn = timed(nearest_neighbour, d)
        to, ms_to = timed(two_opt, nn["tour"], d)
        tsp.update({
            "exact": {"tour": as_ids(hk["tour"]), "length": round(hk["length"], 1), "time_ms": round(ms_hk, 3),
                      "states": hk["states"]},
            "nearest": {"tour": as_ids(nn["tour"]), "length": round(nn["length"], 1), "time_ms": round(ms_nn, 3)},
            "two_opt": {"tour": as_ids(to["tour"]), "length": round(to["length"], 1),
                        "time_ms": round(ms_nn + ms_to, 3), "swaps": to["swaps"]},
        })

    # vehicle routing over every reachable clinic, demand = doses required
    vids = [depot] + [a.id for a in reach]
    vd = [[d_all[idx[u]][idx[v]] for v in vids] for u in vids]
    demand = [0.0] + [float(net.areas[a].doses_required) for a in vids[1:]]
    default_cap = max(max(demand, default=1), math.ceil(sum(demand) / 4)) or 1
    cap = _int(params, "truck_capacity", default_cap, 1, 10**9)
    cw, ms_cw = timed(clarke_wright, vd, demand, cap)
    return {"tsp": tsp, "vrp": {
        "capacity": cap, "routes": [[vids[i] for i in r] for r in cw["routes"]],
        "lengths": [round(x, 1) for x in cw["lengths"]], "loads": cw["loads"], "total": round(cw["total"], 1),
        "round_trips": round(sum(2 * vd[0][i] for i in range(1, len(vids)) if demand[i] <= cap), 1),
        "merges": cw["merges"], "unrouted": [vids[i] for i in cw["unrouted"]], "time_ms": round(ms_cw, 3)}}


def facilities(d_all: list[list[float]], ids: list[str], params: dict) -> dict:
    d = _finite(d_all)
    n = len(ids)
    k = _int(params, "hubs", 3, 1, max(1, n))
    g, ms_g = timed(k_center_greedy, d, k)
    exact = None
    if math.comb(n, k) <= K_CENTER_EXACT_LIMIT and math.comb(n, k) * k * n <= K_CENTER_EXACT_WORK:
        ex, ms_ex = timed(k_center_exact, d, k)
        exact = {"centres": [ids[c] for c in ex["centres"]], "radius": round(ex["radius"], 1),
                 "combinations": ex["combinations"], "time_ms": round(ms_ex, 3)}
    # checkpoint radius: default to the 25th percentile of road distances between areas
    finite = sorted(x for row in d_all for x in row if 0 < x < math.inf)
    try:
        radius = float(params.get("radius") or (finite[len(finite) // 4] if finite else 1.0))
    except (TypeError, ValueError):
        raise ValueError("radius must be a number")
    if not math.isfinite(radius) or radius < 0:
        raise ValueError("radius must be a non-negative number")
    sets = coverage_sets(d, radius)
    universe = set(range(n))
    gc, ms_gc = timed(greedy_set_cover, sets, universe)
    exc = None
    if n <= SET_COVER_EXACT_LIMIT:
        e, ms_e = timed(exact_set_cover, sets, universe)
        exc = {"sites": [ids[j] for j in e["chosen"]], "size": e["size"],
               "subsets_checked": e["subsets_checked"], "time_ms": round(ms_e, 3)}
    return {
        "k_center": {"k": k, "greedy": {"centres": [ids[c] for c in g["centres"]], "radius": round(g["radius"], 1),
                                        "time_ms": round(ms_g, 3)}, "exact": exact},
        "set_cover": {"radius": round(radius, 1),
                      "greedy": {"sites": [ids[j] for j in gc["chosen"]], "size": gc["size"],
                                 "ratio_bound": round(gc["ratio_bound"], 2), "time_ms": round(ms_gc, 3)},
                      "exact": exc},
    }


def teams(net: Network, d_all: list[list[float]], ids: list[str]) -> dict:
    idx = {a: i for i, a in enumerate(ids)}
    depots = depots_of(net)
    team_base = [w for w in depots for _ in range(TEAMS_PER_DEPOT)]
    targets = [a.id for a in sorted((a for a in net.demand_areas() if a.id not in depots),
                                    key=lambda a: -a.priority)[:len(team_base)]]
    team_base = team_base[:len(targets)]
    if not targets:
        return {"teams": [], "targets": []}
    cost = _finite([[d_all[idx[b]][idx[t]] for t in targets] for b in team_base])
    hu, ms_h = timed(hungarian, cost)
    gr, ms_g = timed(greedy_assignment, cost)
    def pairs(res: dict) -> list:
        return [[team_base[i], targets[j], round(cost[i][j], 1)] for i, j in enumerate(res["assignment"])]

    return {"teams": team_base, "targets": targets,
            "hungarian": {"pairs": pairs(hu), "cost": round(hu["cost"], 1), "time_ms": round(ms_h, 3)},
            "greedy": {"pairs": pairs(gr), "cost": round(gr["cost"], 1), "time_ms": round(ms_g, 3)}}


def expiry(net: Network, d_all: list[list[float]], ids: list[str], params: dict) -> dict:
    idx = {a: i for i, a in enumerate(ids)}
    depots = depots_of(net)
    shelf = _int(params, "shelf_days", 7, 1, 60)
    speed = 300.0                                       # km/day, same default as the scenario
    batches = [a for a in net.demand_areas() if a.id not in depots and a.doses_required > 0]
    value = [a.priority for a in batches]
    deadline = []
    for a in batches:
        dist = min(d_all[idx[w]][idx[a.id]] for w in depots)
        deadline.append(max(0, shelf - math.ceil(dist / speed)) if math.isfinite(dist) else 0)
    g, ms_g = timed(schedule_greedy, value, deadline)
    e, ms_e = timed(schedule_edf, value, deadline)
    exact = None
    if len(batches) <= SCHEDULE_EXACT_LIMIT:
        ex, ms_x = timed(schedule_exact, value, deadline)
        exact = {"value": round(ex["value"]), "time_ms": round(ms_x, 3)}
    def ship(res: dict) -> list:
        return [[batches[i].id, res["day"][i], deadline[i]] for i in res["order"]]

    return {"shelf_days": shelf, "batches": len(batches), "total_value": round(sum(value)),
            "greedy": {"shipped": ship(g), "value": round(g["value"]), "expired": [batches[i].id for i in g["expired"]],
                       "time_ms": round(ms_g, 3)},
            "edf": {"shipped": ship(e), "value": round(e["value"]), "expired": [batches[i].id for i in e["expired"]],
                    "time_ms": round(ms_e, 3)},
            "exact": exact}


def planning_lab(net: Network, params: dict) -> dict:
    ids = list(net.areas)
    d_all = distance_matrix(net, ids)
    return {"structure": structure(net), "routing": routing(net, d_all, ids, params),
            "facility": facilities(d_all, ids, params), "assignment": teams(net, d_all, ids),
            "scheduling": expiry(net, d_all, ids, params)}
