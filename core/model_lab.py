"""Risk & capacity analyses for one scenario: uncertainty, hospitals, groups, vaccines, supply.

Every analysis reuses the same five policies, campaigns and outbreak model as the main run
(service.policy_runs), so its numbers line up with the rest of the dashboard.
"""
from __future__ import annotations

import math

from . import calibration, groups, hospital, uncertainty, vaccines
from .epidemic import simulate
from .logistics import plan_campaign
from .models import Network
from .optimizer import budget_units
from .scenario import Scenario
from .service import POLICIES, policy_runs, prepare

SUPPLY_DAYS = [0, 30, 60, 90, 120]     # days the factory needs to make the whole budget (0 = all in stock)
INITIAL_STOCK = 0.1                    # share of the budget already in the depots when production starts


def _num(params: dict, key: str, default: float, lo: float, hi: float) -> float:
    try:
        v = float(params.get(key, default))
    except (TypeError, ValueError):
        raise ValueError(f"{key} must be a number")
    if not math.isfinite(v):
        raise ValueError(f"{key} must be a finite number")
    return min(hi, max(lo, v))


def analyse(net: Network, sc: Scenario, params: dict) -> dict:
    model, prof = prepare(net, sc)
    T, ids = sc.horizon, list(net.areas)
    stride = max(1, math.ceil(T / 80))
    results, _ = policy_runs(net, sc, model, prof)
    names = {pid: name for pid, name, _ in POLICIES}
    pop = model.pop

    # ---- Monte Carlo ----
    runs = int(_num(params, "runs", uncertainty.DEFAULT_RUNS, 10, 200))
    spread = _num(params, "spread", uncertainty.DEFAULT_SPREAD, 0.0, 0.5)
    noise = params.get("noise", True) not in (False, 0, "false", "0", "off")
    unc = uncertainty.ensemble(model, {pid: r["camp"]["schedule"] for pid, r in results.items()}, T,
                               runs=runs, spread=spread, noise=noise, seed=int(_num(params, "seed", 0, 0, 10**6)),
                               stride=stride)

    # ---- hospitals ----
    hp = hospital.HospitalParams.from_dict(params.get("hospital"))
    hosp = {pid: hospital.analyse(net, pop, r["res"]["hist"]["new"], hp, stride) for pid, r in results.items()}

    # ---- priority groups (optimized allocation) ----
    opt = results["optimized"]
    dosed = opt["camp"]["schedule"].sum(axis=0)               # people given a dose, per area
    grp = groups.default_groups(_num(params, "elderly_share", 0.10, 0.0, 0.6),
                                _num(params, "worker_share", 0.01, 0.0, 0.2))
    group_rows = groups.compare(pop, opt["res"]["hist"]["cum"][-1], dosed, sc.efficacy, sc.ifr, sc.max_coverage, grp)

    # ---- vaccine products (optimized campaign) ----
    lag = [prof["lag"][a] for a in ids]
    products = vaccines.compare(model, opt["camp"]["schedule"], lag, T)

    # ---- manufacturer supply (optimized allocation) ----
    targets = {ids[i]: float(v) for i, v in enumerate(opt["alloc"]) if v > 1e-9}
    urgency = {ids[i]: float(v) for i, v in enumerate(opt["urgency"])}
    budget = budget_units(model)
    supply = []
    for days in SUPPLY_DAYS:
        if days == 0:
            camp = opt["camp"]
        else:
            camp = plan_campaign(net, sc, targets, urgency, T, prof,
                                 production=budget / days, initial_stock=INITIAL_STOCK * budget)
        inf = float(simulate(model, T, schedule=camp["schedule"])["infections"][0])
        supply.append({"days_to_produce": days, "production_per_day": None if days == 0 else budget / days * 1000,
                       "campaign_days": (max(camp["last_day"].values()) + 1) if camp["last_day"] else 0,
                       "infections": inf, "undelivered": float(sum(camp["undelivered"].values()))})

    return {
        "policies": [{"id": pid, "name": names[pid]} for pid in results],
        "days": T, "stride": stride, "total_population": float(pop.sum()),
        "uncertainty": unc,
        "hospital": {"params": hp.__dict__, "policies": hosp},
        "groups": {"shares": [{"key": g.key, "name": g.name, "share": g.share, "fatality_rr": g.fatality_rr,
                               "exposure": g.exposure} for g in grp], "strategies": group_rows},
        "vaccines": products,
        "supply": {"initial_stock_share": INITIAL_STOCK, "rows": supply},
    }


def calibrate(net: Network, sc: Scenario, payload: dict) -> dict:
    model, _ = prepare(net, sc)
    demo = payload.get("demo")
    truth = None
    if demo:
        d = demo if isinstance(demo, dict) else {}
        truth = {"r0": _num(d, "r0", 2.2, 0.8, 5.0), "rho": _num(d, "rho", 0.3, 0.01, 1.0)}
        days = int(_num(d, "days", 70, 14, sc.horizon))
        cases = calibration.synthetic_cases(model, truth["r0"], truth["rho"], days)
    else:
        cases = payload.get("cases")
        if not isinstance(cases, list):
            raise ValueError("Send 'cases' as a list of daily counts, or 'demo': true")
        try:
            cases = [float(c) for c in cases]
        except (TypeError, ValueError):
            raise ValueError("Case counts must be numbers")
    fit = calibration.calibrate(model, cases)
    fit["truth"] = truth
    fit["scenario_r0"] = sc.r0
    return fit
