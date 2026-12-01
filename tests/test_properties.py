"""Property-based tests: Hypothesis generates many random inputs per property and, if one fails,
shrinks it to the smallest failing example. Each property is a fact the algorithm must satisfy on
*every* input, not just on hand-picked cases."""
import itertools
import math

import numpy as np
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from core.assignment import greedy_assignment, hungarian
from core.csv_import import parse, to_csv
from core.divide_conquer import merge_sort
from core.epidemic import build_model, simulate
from core.graph_structure import kruskal, prim
from core.greedy import greedy_01, greedy_fractional
from core.knapsack_dp import knapsack_dp, knapsack_fptas
from core.max_flow import edmonds_karp
from core.mincost_flow import MinCostFlow
from core.models import Area, Item, Network, Road
from core.routing import held_karp, nearest_neighbour, two_opt
from core.scenario import Scenario
from core.scheduling import schedule_exact, schedule_greedy
from core.shortest_path import dijkstra

FAST = settings(max_examples=60, deadline=None, suppress_health_check=[HealthCheck.too_slow])


# ------------------------------------------------------------------ generators
@st.composite
def digraphs(draw, max_nodes=7):
    n = draw(st.integers(2, max_nodes))
    edges = draw(st.lists(st.tuples(st.integers(0, n - 1), st.integers(0, n - 1), st.integers(1, 20)), max_size=3 * n))
    cap: dict[str, dict[str, float]] = {}
    for u, v, c in edges:
        if u != v:
            cap.setdefault(str(u), {})[str(v)] = cap.get(str(u), {}).get(str(v), 0) + c
    return n, cap


@st.composite
def networks(draw, max_nodes=8):
    n = draw(st.integers(2, max_nodes))
    areas = {f"A{i}": Area(f"A{i}", f"Area {i}", draw(st.integers(1_000, 500_000)),
                          draw(st.floats(0, 1)), draw(st.integers(0, 50)),
                          draw(st.floats(0, 100)), draw(st.floats(0, 100))) for i in range(n)}
    pairs = draw(st.lists(st.tuples(st.integers(0, n - 1), st.integers(0, n - 1)), max_size=3 * n))
    roads = [Road(f"A{u}", f"A{v}", draw(st.integers(0, 300)), draw(st.integers(0, 60))) for u, v in pairs if u != v]
    return Network(areas, roads, ["A0"])


items_st = st.lists(st.builds(lambda i, w, v: Item(str(i), w, v), st.integers(0, 10**6), st.integers(1, 12),
                              st.integers(0, 500)), max_size=8, unique_by=lambda it: it.id)


# ------------------------------------------------------------------ flows
@FAST
@given(digraphs())
def test_max_flow_equals_min_cut_and_respects_capacities(g):
    n, cap = g
    res = edmonds_karp(cap, "0", str(n - 1))
    cut = sum(cap[u][v] for u, v in res["cut"])
    assert math.isclose(res["value"], cut, abs_tol=1e-9)                # max-flow min-cut theorem
    flow = res["flow"]
    for u, nbrs in cap.items():
        for v, c in nbrs.items():
            assert flow[u][v] <= c + 1e-9
    for node in map(str, range(1, n - 1)):                               # conservation at inner nodes
        assert abs(sum(flow[node][v] for v in list(flow[node]))) < 1e-9


@FAST
@given(digraphs(), st.lists(st.integers(1, 9), min_size=60, max_size=60))
def test_min_cost_flow_moves_the_maximum_flow(g, costs):
    n, cap = g
    mcf = MinCostFlow()
    k = 0
    for u, nbrs in cap.items():
        for v, c in nbrs.items():
            mcf.add_edge(u, v, c, costs[k % len(costs)])
            k += 1
    mcf.node("0"), mcf.node(str(n - 1))
    res = mcf.solve("0", str(n - 1), stop_when_unprofitable=False)
    assert math.isclose(res["flow"], edmonds_karp(cap, "0", str(n - 1))["value"], abs_tol=1e-9)


# ------------------------------------------------------------------ shortest paths and trees
@FAST
@given(networks())
def test_dijkstra_distances_are_consistent(net):
    res = dijkstra(net, ["A0"])
    d = res["dist"]
    assert d["A0"] == 0
    for r in net.roads:                                                  # no road can shorten a distance
        assert d[r.v] <= d[r.u] + r.distance_km + 1e-9
        assert d[r.u] <= d[r.v] + r.distance_km + 1e-9
    for v, p in res["parent"].items():                                   # parents lie on a shortest path
        if p is not None:
            best = min(r.distance_km for r in net.roads if {r.u, r.v} == {p, v})
            assert math.isclose(d[v], d[p] + best, abs_tol=1e-9)


@FAST
@given(networks())
def test_kruskal_and_prim_agree(net):
    k, p = kruskal(net), prim(net)
    assert math.isclose(k["total_km"], p["total_km"], abs_tol=1e-9)
    assert len(k["edges"]) == len(net.areas) - k["components"]


# ------------------------------------------------------------------ allocation
@FAST
@given(items_st, st.integers(0, 40))
def test_knapsack_family_ordering(items, cap):
    g, d, f = greedy_01(items, cap), knapsack_dp(items, cap), greedy_fractional(items, cap)
    brute = max((sum(i.value for i in c) for k in range(len(items) + 1)
                 for c in itertools.combinations(items, k) if sum(i.weight for i in c) <= cap), default=0)
    assert d.value == brute                                             # DP is exact
    assert g.value <= d.value + 1e-9 <= f.value + 1e-6                   # greedy <= optimum <= relaxation
    assert knapsack_fptas(items, cap, 0.2).value >= 0.8 * d.value - 1e-9


@FAST
@given(st.lists(st.integers(-1000, 1000), max_size=200))
def test_merge_sort_sorts_and_is_stable(xs):
    pairs = list(enumerate(xs))
    out, comps = merge_sort(pairs, key=lambda p: p[1])
    assert out == sorted(pairs, key=lambda p: p[1])                      # sorted() is stable too
    n = len(xs)
    assert comps <= max(0, n * math.ceil(math.log2(n))) if n > 1 else comps == 0


@FAST
@given(st.integers(1, 5).flatmap(lambda n: st.tuples(
    st.just(n), st.integers(n, 6).flatmap(lambda m: st.lists(st.lists(st.integers(0, 50), min_size=m, max_size=m),
                                                         min_size=n, max_size=n)))))
def test_hungarian_is_optimal(data):
    n, cost = data
    m = len(cost[0])
    best = min(sum(cost[i][p[i]] for i in range(n)) for p in itertools.permutations(range(m), n))
    assert hungarian(cost)["cost"] == best <= greedy_assignment(cost)["cost"]


@FAST
@given(st.lists(st.tuples(st.integers(1, 100), st.integers(0, 8)), max_size=9))
def test_deadline_greedy_is_optimal(jobs):
    value, deadline = [j[0] for j in jobs], [j[1] for j in jobs]
    assert schedule_greedy(value, deadline)["value"] == schedule_exact(value, deadline)["value"]


@FAST
@given(st.lists(st.tuples(st.floats(0, 100), st.floats(0, 100)), min_size=2, max_size=8))
def test_tsp_heuristics_never_beat_held_karp(pts):
    d = [[math.dist(a, b) for b in pts] for a in pts]
    opt = held_karp(d)["length"]
    nn = nearest_neighbour(d)
    tw = two_opt(nn["tour"], d)
    assert opt <= tw["length"] + 1e-6 <= nn["length"] + 2e-6


# ------------------------------------------------------------------ input handling
@FAST
@given(networks())
def test_csv_round_trip(net):
    back = parse(**to_csv(net))
    for a in net.areas.values():
        b = back.areas[a.id]
        assert (b.population, b.doses_required) == (a.population, a.doses_required)
        assert math.isclose(b.risk, a.risk, abs_tol=1e-12)
    assert [(r.u, r.v, r.distance_km, r.capacity) for r in back.roads] == \
           [(r.u, r.v, float(r.distance_km), float(r.capacity)) for r in net.roads]


@FAST
@given(st.dictionaries(st.sampled_from(["r0", "mobility", "efficacy", "horizon", "budget_pct", "closure_day",
                                        "admin_rate", "speed_kmpd", "max_coverage"]),
                       st.floats(-1e6, 1e6, allow_nan=False)))
def test_scenario_values_always_clamped(d):
    sc = Scenario.from_dict(d)
    assert 0.5 <= sc.r0 <= 8 and 0 <= sc.mobility <= 0.9 and 0.05 <= sc.efficacy <= 1
    assert 30 <= sc.horizon <= 365 and 0 <= sc.closure_day <= sc.horizon and 0 <= sc.budget_pct <= 1


# ------------------------------------------------------------------ simulator invariants
@settings(max_examples=25, deadline=None)
@given(networks(max_nodes=6), st.floats(0.6, 6), st.floats(0, 0.9), st.integers(30, 120))
def test_simulation_stays_physical(net, r0, mobility, days):
    model = build_model(net, Scenario(seeds=["A0"], r0=r0, mobility=mobility))
    sched = np.full((days, len(net.areas)), 50.0)
    res = simulate(model, days, schedule=sched, record=True)
    h, N = res["hist"], model.pop
    assert (h["I"] >= -1e-6).all() and (h["E"] >= -1e-6).all()
    assert (h["cum"] <= N[None, :] * (1 + 1e-9)).all()                   # nobody infected twice
    assert (np.diff(h["cum"], axis=0) >= -1e-6).all()                    # cumulative never falls
    assert (h["V"] + h["cum"] <= N[None, :] * (1 + 1e-6) + 1e-6).all()   # immune + ever-infected <= population
