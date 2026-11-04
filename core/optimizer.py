"""Allocation policies, including the simulation-guided optimizer.

The decision: how many doses (units of 1,000) should each area receive, given a total budget,
a per-area coverage ceiling, and the fact that doses arrive late in remote areas?

Baselines (what planners usually do)
    proportional   - share doses by population
    risk_first     - serve the highest-risk areas first
    burden_first   - serve the largest population x risk first (the old static "priority")

Optimized (this project)
    CELF lazy greedy   - add the dose chunk with the best *simulated* reduction in infections;
                         lazy evaluation re-scores only candidates whose gain may have changed
                         (gains only shrink as coverage grows - diminishing returns).
                         Greedy gives a (1 - 1/e) guarantee when the objective is submodular.
    Exchange local search - then try moving a chunk from one area to another and keep any
                         move that lowers simulated infections, until none helps.

Every candidate is scored by running the SEIR model, batched so a whole round of candidates
costs about one simulation.
"""
from __future__ import annotations

import heapq

import numpy as np

from .epidemic import EpiModel, simulate


def caps_units(model: EpiModel) -> np.ndarray:
    return model.scenario.max_coverage * model.pop / 1000.0


def budget_units(model: EpiModel) -> float:
    return model.scenario.budget_pct * float(model.pop.sum()) / 1000.0


def ramp_params(model: EpiModel, profile: dict) -> tuple[np.ndarray, np.ndarray]:
    """Start day and persons/day for the fast planning model (no flow competition)."""
    start = np.zeros(len(model.ids))
    rate = np.zeros(len(model.ids))
    for a, i in model.index.items():
        lag = profile["lag"][a]
        if lag is None:
            start[i], rate[i] = 10**6, 0.0
            continue
        start[i] = lag
        rate[i] = 1000.0 * min(profile["admin"][a], 0.5 * profile["width"][a])
    return start, rate


# ------------------------------------------------------------------ baselines
def waterfill(weights: np.ndarray, caps: np.ndarray, budget: float) -> np.ndarray:
    """Split budget proportionally to weights without exceeding caps (iterative redistribution)."""
    alloc = np.zeros_like(caps)
    free = caps > 0
    left = budget
    for _ in range(len(caps) + 1):
        if left <= 1e-9 or not free.any():
            break
        w = np.where(free, weights, 0.0)
        if w.sum() <= 0:
            break
        share = left * w / w.sum()
        add = np.minimum(share, caps - alloc)
        alloc += add
        left -= add.sum()
        free = free & (alloc < caps - 1e-9)
    return alloc


def fill_in_order(order: list[int], caps: np.ndarray, budget: float) -> np.ndarray:
    alloc = np.zeros_like(caps)
    left = budget
    for i in order:
        take = min(caps[i], left)
        alloc[i] = take
        left -= take
        if left <= 1e-9:
            break
    return alloc


def rank_urgency(order: list[int], n: int) -> np.ndarray:
    u = np.zeros(n)
    for r, i in enumerate(order):
        u[i] = 1.0 - r / max(1, n - 1)
    return u


def baseline_policy(kind: str, model: EpiModel, depots: list[str]) -> dict:
    caps = caps_units(model)
    budget = budget_units(model)
    risk = np.array([model.net.areas[a].risk for a in model.ids])
    n = len(model.ids)
    if kind == "proportional":
        alloc = waterfill(model.pop, caps, budget)
        urg = np.full(n, 0.5)
    else:
        key = risk if kind == "risk_first" else model.pop * risk
        order = [int(i) for i in np.argsort(-key, kind="stable") if caps[i] > 0]
        alloc = fill_in_order(order, caps, budget)
        urg = rank_urgency(order, n)
    return {"alloc": alloc, "urgency": urg, "log": []}


# ------------------------------------------------------------------ optimizer
def optimize(model: EpiModel, profile: dict, T: int, chunks: int = 40, passes: int = 2) -> dict:
    n = len(model.ids)
    caps = caps_units(model)
    budget = budget_units(model)
    start, rate = ramp_params(model, profile)
    can = np.where((caps > 1e-9) & (rate > 0), caps, 0.0)
    chunk = max(budget / chunks, 1e-9)
    evals = 0

    def score(allocs: np.ndarray) -> np.ndarray:
        nonlocal evals
        evals += len(allocs)
        return simulate(model, T, targets=allocs * 1000.0, start=start, rate=rate)["infections"]

    alloc = np.zeros(n)
    base = float(score(alloc[None])[0])
    baseline_infections = base
    left = budget

    def amount(i: int) -> float:
        return min(chunk, can[i] - alloc[i], left)

    def batch_gain(idx: list[int]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        amts = np.array([amount(i) for i in idx])
        A = np.repeat(alloc[None, :], len(idx), axis=0)
        for k, i in enumerate(idx):
            A[k, i] += amts[k]
        inf = score(A)
        dens = np.where(amts > 1e-12, (base - inf) / np.maximum(amts, 1e-12), -1.0)
        return dens, inf, amts

    heap: list[tuple[float, int, int, float]] = []
    idx0 = [i for i in range(n) if can[i] > 1e-9]
    if idx0:
        dens, inf, _ = batch_gain(idx0)
        for k, i in enumerate(idx0):
            heapq.heappush(heap, (-float(dens[k]), i, 0, float(inf[k])))

    log: list[dict] = []
    first_density: dict[int, float] = {}
    rnd, lazy_skips = 0, 0
    while left > 1e-9 and heap:
        negd, i, stamp, inf_after = heap[0]
        if stamp == rnd:                                   # fresh -> accept (CELF)
            heapq.heappop(heap)
            gain = -negd
            if gain <= 1e-9:
                break
            a = amount(i)
            if a <= 1e-12:
                continue
            alloc[i] += a
            left -= a
            base = inf_after
            first_density.setdefault(i, gain)
            log.append({"round": rnd, "area": model.ids[i], "doses": round(a, 3),
                        "gain_per_dose": round(gain, 3), "infections_after": round(base)})
            rnd += 1
            if amount(i) > 1e-12:
                heapq.heappush(heap, (negd, i, rnd - 1, inf_after))   # stale entry, re-scored lazily
            continue
        stale = []
        while heap and len(stale) < 8 and heap[0][2] != rnd:
            stale.append(heapq.heappop(heap)[1])
        stale = [s for s in stale if amount(s) > 1e-12]
        if not stale:
            continue
        dens, inf, _ = batch_gain(stale)
        lazy_skips += max(0, len(idx0) - len(stale))
        for k, i2 in enumerate(stale):
            heapq.heappush(heap, (-float(dens[k]), i2, rnd, float(inf[k])))

    greedy_infections = base
    greedy_alloc = alloc.copy()

    # ---- exchange local search ----
    moves = 0
    for _ in range(passes):
        have = [i for i in range(n) if alloc[i] > 1e-9]
        room = [i for i in range(n) if can[i] - alloc[i] > 1e-9]
        if not have or not room:
            break
        left_save, left = left, 0.0
        out_alloc = np.repeat(alloc[None, :], len(have), axis=0)
        for k, i in enumerate(have):
            out_alloc[k, i] -= min(chunk, alloc[i])
        loss = score(out_alloc) - base                     # infections added by removing a chunk
        left = left_save
        donors = [have[k] for k in np.argsort(loss)[:10]]
        left_save, left = left, chunk
        dens, _, _ = batch_gain(room)
        left = left_save
        receivers = [room[k] for k in np.argsort(-dens)[:10]]
        pairs = [(a, b) for a in donors for b in receivers if a != b]
        if not pairs:
            break
        cand = np.repeat(alloc[None, :], len(pairs), axis=0)
        for k, (a, b) in enumerate(pairs):
            t = min(chunk, alloc[a], can[b] - alloc[b])
            cand[k, a] -= t
            cand[k, b] += t
        inf = score(cand)
        best = int(inf.argmin())
        if inf[best] < base * (1 - 1e-5):
            alloc = cand[best]
            base = float(inf[best])
            moves += 1
        else:
            break

    dens_arr = np.zeros(n)
    for i, d in first_density.items():
        dens_arr[i] = d
    urg = dens_arr / dens_arr.max() if dens_arr.max() > 0 else dens_arr
    return {"alloc": alloc, "urgency": urg, "log": log,
            "stats": {"simulations": evals, "rounds": rnd, "exchange_moves": moves,
                      "chunk_units": round(chunk, 2), "no_vaccine_infections": baseline_infections,
                      "greedy_infections": greedy_infections, "final_infections": base,
                      "unspent_units": round(max(left, 0.0), 2)},
            "greedy_alloc": greedy_alloc}
