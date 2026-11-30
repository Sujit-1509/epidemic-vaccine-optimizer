"""Shipping vaccine batches before they expire: job sequencing with deadlines.

The depot can dispatch one batch per day. Batch i is worth value[i] and is only useful if it
leaves by day deadline[i] (shelf life minus travel time). Choose which batches to send and
when, to maximise the value shipped before expiry.

  * schedule_greedy - take batches from most to least valuable; put each in the latest free
                      day on or before its deadline. "Latest free day" is found with a
                      union-find over days, so the whole run is O(n log n) for the sort.
                      This greedy is provably optimal (the problem is a matroid).
  * schedule_edf    - Earliest Deadline First in day order, ignoring value: ships the most
                      batches, but may waste the valuable ones.
  * schedule_exact  - brute force over subsets (small inputs) to confirm the greedy.
"""
from __future__ import annotations

from itertools import combinations

EXACT_LIMIT = 16


def schedule_greedy(value: list[float], deadline: list[int]) -> dict:
    n = len(value)
    horizon = min(max(deadline, default=0), n)
    # slot[d] = latest free day <= d (day 0 means "no free day")
    parent = list(range(horizon + 1))

    def free(d: int) -> int:
        while parent[d] != d:
            parent[d] = parent[parent[d]]
            d = parent[d]
        return d

    day_of: dict[int, int] = {}
    for i in sorted(range(n), key=lambda i: -value[i]):
        d = free(min(deadline[i], horizon)) if deadline[i] >= 1 else 0
        if d > 0:
            day_of[i] = d
            parent[d] = d - 1                     # this day is taken; point to the one before
    shipped = sorted(day_of, key=day_of.get)
    return {"order": shipped, "day": day_of, "value": sum(value[i] for i in shipped),
            "expired": sorted(set(range(n)) - set(shipped))}


def schedule_edf(value: list[float], deadline: list[int]) -> dict:
    day, day_of = 0, {}
    for i in sorted(range(len(value)), key=lambda i: deadline[i]):
        if day + 1 <= deadline[i]:
            day += 1
            day_of[i] = day
    shipped = sorted(day_of, key=day_of.get)
    return {"order": shipped, "day": day_of, "value": sum(value[i] for i in shipped),
            "expired": sorted(set(range(len(value))) - set(shipped))}


def _feasible(batch: tuple[int, ...], deadline: list[int]) -> bool:
    # a set fits iff shipping it in deadline order meets every deadline
    return all(k + 1 <= deadline[i] for k, i in enumerate(sorted(batch, key=lambda i: deadline[i])))


def schedule_exact(value: list[float], deadline: list[int]) -> dict:
    n = len(value)
    if n > EXACT_LIMIT:
        raise ValueError(f"Exact scheduling refused above {EXACT_LIMIT} batches")
    best, best_set = 0.0, ()
    for k in range(n + 1):
        for combo in combinations(range(n), k):
            v = sum(value[i] for i in combo)
            if v > best and _feasible(combo, deadline):
                best, best_set = v, combo
    return {"value": best, "chosen": sorted(best_set)}
