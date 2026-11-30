"""Calibrate the model to reported cases: find the R0 that best explains the data.

Reported cases on day t are modelled as rho x (new infections on day t), where rho is the
share of infections that get reported. For a given R0 the best rho has a closed form (least
squares), so the fit only searches over one number:

    loss(R0) = min over rho of  sum_t (cases_t - rho * model_t(R0))^2

  * golden_section - assumes loss is unimodal in R0 and shrinks the bracket by the golden
                     ratio each step: O(log(1/tol)) simulations instead of a fine grid.
  * profile        - the loss on a coarse grid of R0 values, computed in one batched
                     simulation, to show the shape of the curve (and check unimodality).
"""
from __future__ import annotations

import math

import numpy as np

from .epidemic import EpiModel, risk_factor, simulate

GOLDEN = (math.sqrt(5) - 1) / 2
R0_RANGE = (0.6, 6.0)


def _curves(model: EpiModel, r0s: np.ndarray, days: int) -> np.ndarray:
    """New infections per day over all areas for each candidate R0: (days, len(r0s))."""
    risk = np.array([model.net.areas[a].risk for a in model.ids])
    beta = (np.asarray(r0s) * model.gamma)[:, None] * risk_factor(risk)[None, :]
    res = simulate(model, days, params={"beta": beta}, track=True)
    return res["totals"]["new"]


def _fit_rho(cases: np.ndarray, m: np.ndarray) -> tuple[float, float]:
    denom = float((m * m).sum())
    rho = float((cases * m).sum() / denom) if denom > 0 else 0.0
    rho = min(1.0, max(0.0, rho))
    return rho, float(((cases - rho * m) ** 2).sum())


def loss(model: EpiModel, cases: np.ndarray, r0: float) -> tuple[float, float]:
    m = _curves(model, np.array([r0]), len(cases))[:, 0]
    rho, sse = _fit_rho(cases, m)
    return sse, rho


def golden_section(model: EpiModel, cases: np.ndarray, lo: float = R0_RANGE[0], hi: float = R0_RANGE[1],
                   tol: float = 1e-3) -> dict:
    evals = 0

    def f(r: float) -> float:
        nonlocal evals
        evals += 1
        return loss(model, cases, r)[0]

    a, b = lo, hi
    c, d = b - GOLDEN * (b - a), a + GOLDEN * (b - a)
    fc, fd = f(c), f(d)
    while b - a > tol:
        if fc < fd:                          # minimum is in [a, d]
            b, d, fd = d, c, fc
            c = b - GOLDEN * (b - a)
            fc = f(c)
        else:                                # minimum is in [c, b]
            a, c, fc = c, d, fd
            d = a + GOLDEN * (b - a)
            fd = f(d)
    r0 = (a + b) / 2
    sse, rho = loss(model, cases, r0)
    return {"r0": r0, "rho": rho, "sse": sse, "evaluations": evals + 1}


def profile(model: EpiModel, cases: np.ndarray, points: int = 28) -> list[dict]:
    r0s = np.linspace(R0_RANGE[0], R0_RANGE[1], points)
    curves = _curves(model, r0s, len(cases))
    return [{"r0": float(r), "sse": _fit_rho(cases, curves[:, k])[1]} for k, r in enumerate(r0s)]


def synthetic_cases(model: EpiModel, r0: float, rho: float, days: int, seed: int = 7) -> list[int]:
    """Demo data: the model's own curve at a known R0, reported at rate rho, with Poisson noise."""
    m = _curves(model, np.array([r0]), days)[:, 0]
    return [int(x) for x in np.random.default_rng(seed).poisson(rho * m)]


def calibrate(model: EpiModel, cases: list[float]) -> dict:
    y = np.asarray(cases, dtype=float)
    if y.ndim != 1 or len(y) < 7:
        raise ValueError("Need at least 7 days of case counts")
    if not np.all(np.isfinite(y)) or (y < 0).any():
        raise ValueError("Case counts must be non-negative numbers")
    if len(y) > model.scenario.horizon:
        y = y[:model.scenario.horizon]
    fit = golden_section(model, y)
    fitted = _curves(model, np.array([fit["r0"]]), len(y))[:, 0] * fit["rho"]
    ss_tot = float(((y - y.mean()) ** 2).sum())
    return {**fit, "days": len(y), "cases": [float(v) for v in y], "fitted": [round(float(v), 1) for v in fitted],
            "r2": 1 - fit["sse"] / ss_tot if ss_tot > 0 else None, "profile": profile(model, y)}
