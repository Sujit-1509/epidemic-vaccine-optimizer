import itertools
import math
import random

import pytest

from core.generator import random_network
from core.routing import (clarke_wright, distance_matrix, held_karp, nearest_neighbour, tour_length,
                          two_opt)


def random_matrix(seed, n):
    rng = random.Random(seed)
    pts = [(rng.uniform(0, 100), rng.uniform(0, 100)) for _ in range(n)]
    return [[math.dist(a, b) for b in pts] for a in pts]


def brute_force_tsp(d):
    n = len(d)
    return min(tour_length([0, *p, 0], d) for p in itertools.permutations(range(1, n)))


@pytest.mark.parametrize("seed", range(10))
@pytest.mark.parametrize("n", [2, 4, 7])
def test_held_karp_is_optimal(seed, n):
    d = random_matrix(seed, n)
    res = held_karp(d)
    assert res["length"] == pytest.approx(brute_force_tsp(d))
    assert res["length"] == pytest.approx(tour_length(res["tour"], d))
    assert sorted(res["tour"][:-1]) == list(range(n)) and res["tour"][0] == res["tour"][-1] == 0


@pytest.mark.parametrize("seed", range(10))
def test_heuristics_give_valid_tours_no_better_than_optimal(seed):
    d = random_matrix(seed, 8)
    opt = held_karp(d)["length"]
    nn = nearest_neighbour(d)
    tw = two_opt(nn["tour"], d)
    for res in (nn, tw):
        assert sorted(res["tour"][:-1]) == list(range(8))
        assert res["length"] >= opt - 1e-9
    assert tw["length"] <= nn["length"] + 1e-9


def test_held_karp_refuses_large():
    with pytest.raises(ValueError):
        held_karp(random_matrix(0, 14))


@pytest.mark.parametrize("seed", range(10))
def test_clarke_wright_respects_capacity_and_visits_everyone(seed):
    rng = random.Random(seed)
    d = random_matrix(seed, 10)
    demand = [0] + [rng.randint(1, 6) for _ in range(9)]
    res = clarke_wright(d, demand, capacity=10)
    visited = sorted(c for r in res["routes"] for c in r[1:-1])
    assert visited == list(range(1, 10))
    assert all(load <= 10 for load in res["loads"])
    assert all(r[0] == r[-1] == 0 for r in res["routes"])
    # merging never makes things worse than one round trip per clinic
    assert res["total"] <= sum(2 * d[0][i] for i in range(1, 10)) + 1e-9


def test_clarke_wright_reports_oversized_stops():
    d = random_matrix(1, 4)
    res = clarke_wright(d, [0, 5, 50, 5], capacity=10)
    assert res["unrouted"] == [2]


def test_distance_matrix_uses_road_distances():
    net = random_network(12, seed=2)
    stops = list(net.areas)[:5]
    d = distance_matrix(net, stops)
    for i in range(5):
        assert d[i][i] == 0
        for j in range(5):
            assert d[i][j] == pytest.approx(d[j][i])
            for k in range(5):
                assert d[i][j] <= d[i][k] + d[k][j] + 1e-9      # triangle inequality
