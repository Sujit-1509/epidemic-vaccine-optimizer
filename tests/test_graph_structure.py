import itertools
import random

import pytest

from core.generator import random_network
from core.graph_structure import (UnionFind, bridges_and_articulation, exact_chromatic_number,
                                  greedy_coloring, kruskal, prim)
from core.models import Area, Network, Road


def net_of(n, edges):
    areas = {str(i): Area(str(i), str(i), 1000, 0.5, 1) for i in range(n)}
    return Network(areas, [Road(str(u), str(v), w, 5) for u, v, w in edges])


def random_small(seed, n=7, p=0.35):
    rng = random.Random(seed)
    edges = [(u, v, rng.randint(1, 20)) for u in range(n) for v in range(u + 1, n) if rng.random() < p]
    return net_of(n, edges)


def components(areas, roads):
    uf = UnionFind(areas)
    for r in roads:
        uf.union(r.u, r.v)
    return len({uf.find(a) for a in areas})


@pytest.mark.parametrize("seed", range(25))
def test_bridges_and_articulation_match_brute_force(seed):
    net = random_small(seed)
    res = bridges_and_articulation(net)
    base = components(net.areas, net.roads)
    brute_bridges = {frozenset((r.u, r.v)) for k, r in enumerate(net.roads)
                     if components(net.areas, net.roads[:k] + net.roads[k + 1:]) > base}
    assert {frozenset(b) for b in res["bridges"]} == brute_bridges
    brute_cut = set()
    for a in net.areas:
        rest = [x for x in net.areas if x != a]
        if components(rest, [r for r in net.roads if a not in (r.u, r.v)]) > base - (len(net.adj[a]) == 0):
            brute_cut.add(a)
    assert set(res["articulation_points"]) == brute_cut


def test_parallel_roads_are_not_bridges():
    net = net_of(3, [(0, 1, 5), (0, 1, 7), (1, 2, 3)])
    assert [frozenset(b) for b in bridges_and_articulation(net)["bridges"]] == [frozenset(("1", "2"))]


@pytest.mark.parametrize("seed", range(25))
def test_kruskal_and_prim_give_minimum_spanning_forest(seed):
    net = random_small(seed, n=6, p=0.5)
    k, p = kruskal(net), prim(net)
    assert k["total_km"] == pytest.approx(p["total_km"])
    assert k["components"] == p["components"] == components(net.areas, net.roads)
    size = len(net.areas) - k["components"]
    best = min((sum(r.distance_km for r in combo) for combo in itertools.combinations(net.roads, size)
                if components(net.areas, list(combo)) == k["components"]), default=0.0)
    assert k["total_km"] == pytest.approx(best)


def test_kruskal_trace_records_every_decision():
    net = net_of(3, [(0, 1, 1), (1, 2, 2), (0, 2, 3)])
    trace = []
    res = kruskal(net, trace)
    assert [t["accepted"] for t in trace] == [True, True]   # stops once the tree is complete
    assert res["total_km"] == 3


@pytest.mark.parametrize("seed", range(15))
@pytest.mark.parametrize("strategy", ["dsatur", "largest_first"])
def test_coloring_is_proper_and_not_below_exact(seed, strategy):
    net = random_small(seed, n=8, p=0.45)
    g, ex = greedy_coloring(net, strategy), exact_chromatic_number(net)
    for res in (g, ex):
        assert all(res["colors"][r.u] != res["colors"][r.v] for r in net.roads)
    assert g["rounds"] >= ex["rounds"]
    # exact really is minimal: no proper colouring with one colour fewer exists
    k = ex["rounds"] - 1
    if k >= 1:
        ids = list(net.areas)
        assert not any(all(c[ids.index(r.u)] != c[ids.index(r.v)] for r in net.roads)
                       for c in itertools.product(range(k), repeat=len(ids)))


def test_odd_cycle_needs_three_rounds():
    net = net_of(5, [(i, (i + 1) % 5, 1) for i in range(5)])
    assert exact_chromatic_number(net)["rounds"] == 3


def test_structure_runs_on_larger_network():
    net = random_network(160, seed=3)
    assert kruskal(net)["total_km"] == pytest.approx(prim(net)["total_km"])
    bridges_and_articulation(net)          # deep DFS must not hit the recursion limit
