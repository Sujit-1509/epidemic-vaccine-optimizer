"""0/1 Knapsack by Dynamic Programming.

dp[i][w] = best total priority using the first i areas with at most w doses.

    dp[i][w] = dp[i-1][w]                                    (skip area i)
             = max(dp[i-1][w], dp[i-1][w - wt_i] + val_i)    (if wt_i <= w)

Time O(n * W), space O(n * W). This is *pseudo-polynomial*: it is polynomial
in the numeric value W, not in the number of bits needed to write W, which is
why it does not contradict 0/1 Knapsack being NP-complete.
"""
from __future__ import annotations

from .models import AllocationResult, Item


def knapsack_dp(items: list[Item], capacity: int, keep_table: bool = False) -> AllocationResult:
    n, W = len(items), int(capacity)
    dp = [[0.0] * (W + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        wt, val = items[i - 1].weight, items[i - 1].value
        prev, row = dp[i - 1], dp[i]
        for w in range(W + 1):
            row[w] = prev[w]
            if wt <= w and prev[w - wt] + val > row[w]:
                row[w] = prev[w - wt] + val

    # walk back through the table to find which areas were chosen
    chosen, w = [], W
    for i in range(n, 0, -1):
        if dp[i][w] != dp[i - 1][w]:
            chosen.append(items[i - 1].id)
            w -= items[i - 1].weight
    chosen.reverse()

    stats = {"table_cells": (n + 1) * (W + 1)}
    if keep_table:
        stats["table"] = dp
    return AllocationResult(
        method="Dynamic Programming (0/1 Knapsack)", chosen=chosen,
        doses_used=W - w, value=dp[n][W], fractions={c: 1.0 for c in chosen}, stats=stats)


def knapsack_fptas(items: list[Item], capacity: int, eps: float = 0.1) -> AllocationResult:
    """Fully polynomial-time approximation scheme: value >= (1 - eps) x optimum.

    Round every value down to a multiple of K = eps * vmax / n, then run the *value-indexed* DP
        minw[i][p] = least doses needed to reach scaled value p using the first i areas.
    Scaled values are at most n / eps each, so the table has O(n^2 / eps) columns and the run
    takes O(n^3 / eps) - polynomial in n and 1/eps, independent of how large W is.
    """
    fit = [it for it in items if it.weight <= capacity and it.value > 0]
    if not fit:
        return AllocationResult(method=f"FPTAS (eps={eps:g})", chosen=[], doses_used=0, value=0.0,
                                stats={"scale": 0, "table_cells": 0})
    n, vmax = len(fit), max(it.value for it in fit)
    K = eps * vmax / n
    scaled = [int(it.value // K) for it in fit]
    P = sum(scaled)
    INF = float("inf")
    minw = [[INF] * (P + 1) for _ in range(n + 1)]
    minw[0][0] = 0
    for i in range(1, n + 1):
        wt, sv = fit[i - 1].weight, scaled[i - 1]
        prev, row = minw[i - 1], minw[i]
        for p in range(P + 1):
            row[p] = prev[p]
            if p >= sv and prev[p - sv] + wt < row[p]:
                row[p] = prev[p - sv] + wt
    best_p = max(p for p in range(P + 1) if minw[n][p] <= capacity)
    chosen, p = [], best_p
    for i in range(n, 0, -1):
        if minw[i][p] != minw[i - 1][p]:
            chosen.append(fit[i - 1].id)
            p -= scaled[i - 1]
    chosen.reverse()
    picked = {c for c in chosen}
    return AllocationResult(
        method=f"FPTAS (eps={eps:g})", chosen=chosen,
        doses_used=sum(it.weight for it in fit if it.id in picked),
        value=sum(it.value for it in fit if it.id in picked),
        fractions={c: 1.0 for c in chosen}, stats={"scale": K, "table_cells": (n + 1) * (P + 1)})
