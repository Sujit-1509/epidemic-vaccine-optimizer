"""Monte Carlo uncertainty: how sure are we about each policy's result?

The headline numbers come from one expected-value run with fixed parameters. Real outbreaks
differ in R0, in how long people stay infectious, in how many people seed the outbreak, and in
plain chance while case numbers are small. Here K parameter sets are drawn and the simulator
runs them all at once (batched), optionally with binomial noise on every transition.

Every policy is run on the *same* K draws and the same random stream ("common random
numbers"), so differences between policies come from the policies, not from luck, and the
share of draws in which one policy beats another is meaningful.
"""
from __future__ import annotations

import numpy as np

from .epidemic import EpiModel, risk_factor, simulate

DEFAULT_RUNS = 60
DEFAULT_SPREAD = 0.15        # coefficient of variation of R0, latent and infectious periods


def sample_params(model: EpiModel, runs: int, spread: float, rng: np.random.Generator) -> dict:
    sc = model.scenario
    risk = np.array([model.net.areas[a].risk for a in model.ids])

    def lognormal(mean: float) -> np.ndarray:
        # median = mean, coefficient of variation ~ spread
        return mean * np.exp(rng.normal(0.0, spread, runs)) if spread > 0 else np.full(runs, mean)

    r0 = lognormal(sc.r0)
    infectious = lognormal(sc.infectious_days)
    latent = lognormal(sc.latent_days)
    seed_scale = np.exp(rng.uniform(np.log(0.5), np.log(2.0), runs)) if spread > 0 else np.ones(runs)
    gamma = 1.0 / infectious
    return {
        "beta": (r0 * gamma)[:, None] * risk_factor(risk)[None, :],
        "p_e": (1.0 - np.exp(-1.0 / latent))[:, None],
        "p_r": (1.0 - np.exp(-gamma))[:, None],
        "I0": np.minimum(model.pop[None, :], model.I0[None, :] * seed_scale[:, None]),
        "r0": r0,
    }


def _pct(x: np.ndarray, axis: int = 0) -> dict:
    p10, p50, p90 = np.percentile(x, [10, 50, 90], axis=axis)
    return {"p10": p10, "p50": p50, "p90": p90}


def ensemble(model: EpiModel, schedules: dict[str, np.ndarray], T: int, runs: int = DEFAULT_RUNS,
             spread: float = DEFAULT_SPREAD, noise: bool = True, seed: int = 0, stride: int = 1) -> dict:
    """schedules: policy id -> (T, V) people vaccinated per day (from the campaign planner)."""
    draws = sample_params(model, runs, spread, np.random.default_rng(seed))
    params = {k: v for k, v in draws.items() if k != "r0"}
    ifr = model.scenario.ifr
    out: dict = {"runs": runs, "spread": spread, "noise": noise,
                 "r0": {k: float(v) for k, v in _pct(draws["r0"]).items()}, "policies": {}}
    infections = {}
    for pid, sched in schedules.items():
        rng = np.random.default_rng(seed + 1) if noise else None      # same stream for every policy
        res = simulate(model, T, schedule=sched, params=params, rng=rng, track=True)
        inf = res["infections"]
        infections[pid] = inf
        I_tot = res["totals"]["I"]                                     # (T, runs)
        band = _pct(I_tot, axis=1)
        peak = I_tot.max(axis=0)
        out["policies"][pid] = {
            "infections": {k: float(v) for k, v in _pct(inf).items()},
            "deaths": {k: float(v) * ifr for k, v in _pct(inf).items()},
            "peak": {k: float(v) for k, v in _pct(peak).items()},
            "peak_day": {k: float(v) for k, v in _pct(I_tot.argmax(axis=0).astype(float)).items()},
            "band": {k: [round(float(x)) for x in v[::stride]] for k, v in band.items()},
        }
    out["stride"] = stride
    if "optimized" in infections:
        rivals = [p for p in infections if p not in ("optimized", "none")]
        if rivals:
            best = min(rivals, key=lambda p: np.median(infections[p]))
            diff = infections[best] - infections["optimized"]
            out["comparison"] = {"rival": best, "win_share": float(np.mean(diff > 0)),
                                 "averted": {k: float(v) for k, v in _pct(diff).items()}}
    return out
