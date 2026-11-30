"""Where to put temporary vaccination hubs and screening checkpoints.

  * k_center_greedy  - open k hubs so the farthest area is as close as possible to a hub.
                       Farthest-first (Gonzalez): open the area that is currently worst served.
                       O(k n). Guaranteed within 2x of optimal (k-center is NP-hard, and no
                       better ratio is possible unless P = NP).
  * k_center_exact   - try every set of k hubs: O(C(n, k) * k n). Small inputs only.
  * greedy_set_cover - checkpoints with a coverage radius: repeatedly open the site that covers
                       the most still-uncovered areas. Within H(max set size) <= ln n + 1 of optimal.
  * exact_set_cover  - smallest cover by trying sets of increasing size. Exponential.
"""
from __future__ import annotations

import math
from itertools import combinations

K_CENTER_EXACT_LIMIT = 200_000     # max hub combinations to try
SET_COVER_EXACT_LIMIT = 20         # max candidate sites for brute force


def _radius(d: list[list[float]], centres: list[int]) -> tuple[float, list[int]]:
    """Worst-served distance, and the nearest hub of every area."""
    nearest = [min(centres, key=lambda c: d[c][i]) for i in range(len(d))]
    return max(d[nearest[i]][i] for i in range(len(d))), nearest


def k_center_greedy(d: list[list[float]], k: int, first: int = 0) -> dict:
    n = len(d)
    k = max(1, min(k, n))
    centres = [first]
    gap = list(d[first])                       # distance from each area to its nearest hub
    while len(centres) < k:
        far = max(range(n), key=lambda i: gap[i])
        centres.append(far)
        gap = [min(gap[i], d[far][i]) for i in range(n)]
    radius, nearest = _radius(d, centres)
    return {"centres": centres, "radius": radius, "assignment": nearest}


def k_center_exact(d: list[list[float]], k: int) -> dict:
    n = len(d)
    k = max(1, min(k, n))
    if math.comb(n, k) > K_CENTER_EXACT_LIMIT:
        raise ValueError(f"Exact k-center refused: C({n},{k}) = {math.comb(n, k):,} combinations")
    best, best_c, tried = math.inf, None, 0
    for combo in combinations(range(n), k):
        tried += 1
        r = max(min(d[c][i] for c in combo) for i in range(n))
        if r < best:
            best, best_c = r, list(combo)
    radius, nearest = _radius(d, best_c)
    return {"centres": best_c, "radius": radius, "assignment": nearest, "combinations": tried}


def coverage_sets(d: list[list[float]], radius: float) -> list[set[int]]:
    """Site j covers every area within `radius` road-km of it (itself included)."""
    return [{i for i in range(len(d)) if d[j][i] <= radius} for j in range(len(d))]


def greedy_set_cover(sets: list[set[int]], universe: set[int]) -> dict:
    uncovered, chosen = set(universe), []
    while uncovered:
        j = max(range(len(sets)), key=lambda s: len(sets[s] & uncovered))
        gain = sets[j] & uncovered
        if not gain:
            break                               # remaining areas cannot be covered by any site
        chosen.append(j)
        uncovered -= gain
    bound = sum(1 / i for i in range(1, max((len(s) for s in sets), default=1) + 1))
    return {"chosen": chosen, "size": len(chosen), "uncovered": sorted(uncovered), "ratio_bound": bound}


def exact_set_cover(sets: list[set[int]], universe: set[int]) -> dict:
    if len(sets) > SET_COVER_EXACT_LIMIT:
        raise ValueError(f"Exact set cover refused above {SET_COVER_EXACT_LIMIT} candidate sites")
    reachable = set().union(*sets) & universe if sets else set()
    tried = 0
    for k in range(len(sets) + 1):
        for combo in combinations(range(len(sets)), k):
            tried += 1
            if reachable <= set().union(*(sets[j] for j in combo)):
                return {"chosen": list(combo), "size": k, "subsets_checked": tried,
                        "uncovered": sorted(universe - reachable)}
    return {"chosen": [], "size": 0, "subsets_checked": tried, "uncovered": sorted(universe)}
