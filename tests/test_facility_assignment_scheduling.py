import itertools
import math
import random

import pytest

from conftest import brute_force_knapsack
from core.assignment import greedy_assignment, hungarian
from core.facility import (coverage_sets, exact_set_cover, greedy_set_cover, k_center_exact,
                           k_center_greedy)
from core.knapsack_dp import knapsack_dp, knapsack_fptas
from core.models import Item
from core.scheduling import schedule_edf, schedule_exact, schedule_greedy


def random_matrix(seed, n):
    rng = random.Random(seed)
    pts = [(rng.uniform(0, 100), rng.uniform(0, 100)) for _ in range(n)]
    return [[math.dist(a, b) for b in pts] for a in pts]


# ------------------------------------------------------------------ k-center
@pytest.mark.parametrize("seed", range(15))
@pytest.mark.parametrize("k", [1, 2, 3])
def test_k_center_greedy_within_twice_optimal(seed, k):
    d = random_matrix(seed, 10)
    g, ex = k_center_greedy(d, k), k_center_exact(d, k)
    assert len(set(g["centres"])) == k
    assert ex["radius"] <= g["radius"] + 1e-9 <= 2 * ex["radius"] + 1e-9


def test_k_center_exact_refuses_huge():
    with pytest.raises(ValueError):
        k_center_exact(random_matrix(0, 60), 8)


# ------------------------------------------------------------------ set cover
@pytest.mark.parametrize("seed", range(15))
def test_set_cover_greedy_valid_and_within_log_bound(seed):
    d = random_matrix(seed, 12)
    sets = coverage_sets(d, 35)
    universe = set(range(12))
    g, ex = greedy_set_cover(sets, universe), exact_set_cover(sets, universe)
    for res in (g, ex):
        assert set().union(*(sets[j] for j in res["chosen"])) >= universe
    assert ex["size"] <= g["size"] <= ex["size"] * g["ratio_bound"] + 1e-9


# ------------------------------------------------------------------ Hungarian
@pytest.mark.parametrize("seed", range(20))
@pytest.mark.parametrize("shape", [(4, 4), (3, 6), (5, 5)])
def test_hungarian_matches_brute_force(seed, shape):
    rng = random.Random(seed)
    n, m = shape
    cost = [[rng.randint(0, 50) for _ in range(m)] for _ in range(n)]
    res = hungarian(cost)
    best = min(sum(cost[i][p[i]] for i in range(n)) for p in itertools.permutations(range(m), n))
    assert res["cost"] == best
    assert len(set(res["assignment"])) == n
    assert greedy_assignment(cost)["cost"] >= best


def test_hungarian_rejects_more_teams_than_districts():
    with pytest.raises(ValueError):
        hungarian([[1, 2], [3, 4], [5, 6]])


# ------------------------------------------------------------------ deadline scheduling
@pytest.mark.parametrize("seed", range(25))
def test_greedy_schedule_is_optimal(seed):
    rng = random.Random(seed)
    n = rng.randint(1, 10)
    value = [rng.randint(1, 100) for _ in range(n)]
    deadline = [rng.randint(0, 6) for _ in range(n)]
    g = schedule_greedy(value, deadline)
    assert g["value"] == schedule_exact(value, deadline)["value"]
    days = list(g["day"].values())
    assert len(days) == len(set(days))                              # one batch per day
    assert all(1 <= g["day"][i] <= deadline[i] for i in g["day"])    # before expiry
    assert schedule_edf(value, deadline)["value"] <= g["value"]


def test_edf_ships_most_batches_but_can_lose_value():
    value, deadline = [100, 1, 1], [1, 1, 2]
    edf, g = schedule_edf(value, deadline), schedule_greedy(value, deadline)
    assert len(edf["order"]) == len(g["order"]) == 2
    assert g["value"] == 101


# ------------------------------------------------------------------ knapsack FPTAS
@pytest.mark.parametrize("seed", range(25))
@pytest.mark.parametrize("eps", [0.5, 0.1])
def test_fptas_within_epsilon(seed, eps):
    rng = random.Random(seed)
    items = [Item(str(i), rng.randint(1, 15), rng.randint(1, 1000)) for i in range(rng.randint(1, 10))]
    cap = rng.randint(0, 50)
    res = knapsack_fptas(items, cap, eps)
    opt = brute_force_knapsack(items, cap)
    assert res.doses_used <= cap
    assert (1 - eps) * opt - 1e-9 <= res.value <= opt + 1e-9


def test_fptas_table_does_not_grow_with_supply():
    items = [Item(str(i), 10_000 * (i + 1), 50 + i) for i in range(8)]
    small, huge = knapsack_fptas(items, 100_000, 0.2), knapsack_fptas(items, 10_000_000, 0.2)
    assert small.stats["table_cells"] == huge.stats["table_cells"]
    assert knapsack_dp(items, 100_000).value == pytest.approx(small.value, rel=0.2)
