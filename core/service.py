"""Glue layer: turns a network + scenario into the JSON the dashboard shows."""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np

from . import benchmark as bench
from .backtracking import backtracking_allocate
from .containment import cordon, predict_arrival, simulated_arrival
from .divide_conquer import flatten_tree, rank_areas, regional_split
from .epidemic import build_model, metrics_from, simulate
from .generator import random_network
from .greedy import greedy_01, greedy_fractional
from .knapsack_dp import knapsack_dp, knapsack_fptas
from .lab_planning import planning_lab
from .logistics import delivery_profile, plan_campaign
from .max_flow import vaccine_max_flow
from .models import Network, items_from_network
from .np_complete import approx_vertex_cover, edges_of, exact_vertex_cover
from .optimizer import baseline_policy, budget_units, optimize
from .scenario import Scenario
from .shortest_path import path_to
from .timing import timed
from .traversal import bfs_levels, dfs_components, dfs_reachable

DATA = Path(__file__).resolve().parents[1] / "data"
MAX_AREAS = 80
MAX_ROADS = 4 * MAX_AREAS
MAX_LAB_SUPPLY = 100_000     # caps the knapsack DP table at about (n+1) x 100k cells

POLICIES = [
    ("none", "No vaccination", "Baseline: the epidemic runs unchecked."),
    ("proportional", "Population share", "Equity rule: doses split in proportion to population."),
    ("risk_first", "Highest risk first", "Serve the areas with the highest risk score first."),
    ("burden_first", "Largest burden first", "Serve population x risk first (the classic static priority)."),
    ("optimized", "Network optimizer", "Simulation-guided CELF greedy + exchange search, routed by min-cost flow."),
]


# ------------------------------------------------------------------ datasets
def list_datasets() -> list[dict]:
    out = []
    for p in sorted(DATA.glob("*.json")):
        net = Network.from_json(p)
        out.append({"id": p.stem, "name": net.name, "areas": len(net.areas), "roads": len(net.roads),
                    "population": sum(a.population for a in net.areas.values()),
                    "default_seed": default_seed(net)})
    return out


def default_seed(net: Network) -> str:
    cand = [a for a in net.demand_areas() if a.id not in net.warehouses]
    cand.sort(key=lambda a: a.population * a.risk, reverse=True)
    return cand[0].id if cand else next(iter(net.areas))


def load_dataset(ds: str) -> Network:
    path = (DATA / f"{Path(ds).name}.json")
    if not path.exists():
        raise KeyError(ds)
    return Network.from_json(path)


def network_from_payload(payload: dict) -> Network:
    if payload.get("network"):
        try:
            net = Network.from_dict(payload["network"])
        except KeyError as e:                 # a missing field, not an unknown dataset
            raise ValueError(f"Network is missing the field {e}")
    elif payload.get("generate"):
        g = payload["generate"]
        n = int(min(MAX_AREAS, max(5, g.get("n", 30))))
        net = random_network(n, seed=int(g.get("seed", 1)), n_warehouses=int(min(3, max(1, g.get("warehouses", 2)))))
    else:
        net = load_dataset(payload.get("dataset", "maharashtra_districts"))
    if len(net.areas) > MAX_AREAS:
        raise ValueError(f"Networks are limited to {MAX_AREAS} areas")
    if len(net.areas) < 2:
        raise ValueError("A network needs at least two areas")
    if len(net.roads) > MAX_ROADS:
        raise ValueError(f"Networks are limited to {MAX_ROADS} roads")
    validate_network(net)
    return net


def _number(value, what: str, lo: float, hi: float = math.inf, lo_open: bool = False) -> None:
    ok = isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
    if ok:
        ok = (value > lo if lo_open else value >= lo) and value <= hi
    if not ok:
        bound = f"{'>' if lo_open else '>='} {lo:g}" + (f" and <= {hi:g}" if math.isfinite(hi) else "")
        raise ValueError(f"{what} must be a number {bound} (got {value!r})")


ID_FORBIDDEN = set('<>"\'&\\')      # ids go into HTML attributes and CSS selectors
NAME_FORBIDDEN = set("<>")           # names go into page text; without < and > they cannot become tags


def _text(value, what: str, forbidden: set[str], limit: int = 120) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{what} must be non-empty text (got {value!r})")
    if len(value) > limit:
        raise ValueError(f"{what} is longer than {limit} characters")
    bad = sorted(set(value) & forbidden)
    if bad:
        raise ValueError(f"{what} {value!r} may not contain {' '.join(bad)}")


def validate_network(net: Network) -> None:
    """Reject values the algorithms or the web page cannot handle: a negative road length is a
    negative cycle (Dijkstra and min-cost flow would never finish), a zero population divides by
    zero, fractional doses break the knapsack table, an infinite coordinate cannot be sent as
    JSON, and ids or names with HTML characters could inject markup into the page."""
    _text(net.name, "Network name", NAME_FORBIDDEN)
    for a in net.areas.values():
        _text(a.id, "Area id", ID_FORBIDDEN, limit=40)
        _text(a.name, f"Area {a.id}: name", NAME_FORBIDDEN)
        _number(a.population, f"Area {a.id}: population", 0, lo_open=True)
        _number(a.risk, f"Area {a.id}: risk", 0, 1)
        _number(a.doses_required, f"Area {a.id}: doses_required", 0)
        if float(a.doses_required) != int(a.doses_required):
            raise ValueError(f"Area {a.id}: doses_required must be a whole number of thousands (got {a.doses_required!r})")
        _number(a.x, f"Area {a.id}: x", -math.inf)
        _number(a.y, f"Area {a.id}: y", -math.inf)
    for r in net.roads:
        _number(r.distance_km, f"Road {r.u}-{r.v}: distance_km", 0)
        _number(r.capacity, f"Road {r.u}-{r.v}: capacity", 0)


def network_view(net: Network) -> dict:
    return {"name": net.name, "geo": net.geo, "warehouses": net.warehouses,
            "areas": [{"id": a.id, "name": a.name, "population": a.population, "risk": a.risk,
                       "doses_required": a.doses_required, "x": a.x, "y": a.y,
                       **({"beds": a.beds} if a.beds is not None else {}),
                       **({"icu_beds": a.icu_beds} if a.icu_beds is not None else {}),
                       **({"active_cases": a.active_cases} if a.active_cases is not None else {})}
                      for a in net.areas.values()],
            "roads": [{"u": r.u, "v": r.v, "distance_km": r.distance_km, "capacity": r.capacity}
                      for r in net.roads]}


def _r(arr, nd=4):
    return np.round(np.asarray(arr, dtype=float), nd).tolist()


# ------------------------------------------------------------------ main run
def prepare(net: Network, sc: Scenario) -> tuple:
    """Outbreak model and delivery profile shared by every analysis of one scenario."""
    sc.seeds = [s for s in sc.seeds if s in net.areas] or [default_seed(net)]
    return build_model(net, sc), delivery_profile(net, sc)


def policy_runs(net: Network, sc: Scenario, model, prof) -> tuple[dict, dict]:
    """Allocate, route and simulate every policy. Returns (results by policy id, optimizer info)."""
    ids, T = list(net.areas), sc.horizon
    results, opt_info = {}, None
    for pid, _name, _tagline in POLICIES:
        if pid == "none":
            alloc, urg = np.zeros(len(ids)), np.zeros(len(ids))
        elif pid == "optimized":
            opt_info = optimize(model, prof, T)
            alloc, urg = opt_info["alloc"], opt_info["urgency"]
        else:
            b = baseline_policy(pid, model, prof["depots"])
            alloc, urg = b["alloc"], b["urgency"]
        targets = {ids[i]: float(v) for i, v in enumerate(alloc) if v > 1e-9}
        urgency = {ids[i]: float(v) for i, v in enumerate(urg)}
        camp = plan_campaign(net, sc, targets, urgency, T, prof)
        res = simulate(model, T, schedule=camp["schedule"], record=True)
        met = metrics_from(model, res)
        met["doses_planned"] = float(alloc.sum())
        met["campaign_days"] = (max(camp["last_day"].values()) + 1) if camp["last_day"] else 0
        results[pid] = {"alloc": alloc, "urgency": urg, "camp": camp, "res": res, "metrics": met}
    return results, opt_info


def run(net: Network, sc: Scenario) -> dict:
    ids = list(net.areas)
    T = sc.horizon
    model, prof = prepare(net, sc)
    pop = model.pop
    stride = max(1, math.ceil(T / 80))
    results, opt_info = policy_runs(net, sc, model, prof)

    base_inf = results["none"]["metrics"]["infections"]
    base_deaths = results["none"]["metrics"]["deaths"]
    policies = []
    for pid, name, tagline in POLICIES:
        r = results[pid]
        h, camp, met = r["res"]["hist"], r["camp"], r["metrics"]
        met["infections_averted"] = base_inf - met["infections"]
        met["deaths_averted"] = base_deaths - met["deaths"]
        policies.append({
            "id": pid, "name": name, "tagline": tagline, "metrics": met,
            "allocation": {ids[i]: round(float(v), 2) for i, v in enumerate(r["alloc"]) if v > 1e-9},
            "curve": {"infectious": _r(h["I"].sum(axis=1), 0), "cumulative": _r(h["cum"].sum(axis=1), 0),
                      "new": _r(h["new"].sum(axis=1), 0), "vaccinated": _r(h["V"].sum(axis=1), 0)},
            "frames": {"stride": stride,
                       "infected": _r(((h["I"] + h["E"]) / pop[None, :])[::stride], 4),
                       "cumulative": _r((h["cum"] / pop[None, :])[::stride], 4),
                       "vaccinated": _r((h["V"] / pop[None, :])[::stride], 4)},
            "area_attack": {ids[i]: round(float(h["cum"][-1][i] / pop[i]), 4) for i in range(len(ids))},
            "campaign": {"phases": camp["phases"], "first_day": camp["first_day"], "last_day": camp["last_day"],
                         "saturated": camp["saturated"], "unspent": round(camp["unspent"], 2),
                         "undelivered": camp["undelivered"]},
        })

    # ---- spread analysis (BFS waves, Dijkstra ETA, simulated arrival) ----
    bfs = bfs_levels(net, sc.seeds[0])
    arrival = predict_arrival(model, sc.seeds)
    sim_arrival = simulated_arrival(model, results["none"]["res"]["hist"]["cum"])
    comps = dfs_components(net)
    reach = dfs_reachable(net, prof["depots"])

    areas = []
    for a in net.areas.values():
        areas.append({
            "id": a.id, "name": a.name, "population": a.population, "risk": a.risk,
            "x": a.x, "y": a.y, "depot": a.id in prof["depots"], "seed": a.id in sc.seeds,
            "beds": a.beds, "icu_beds": a.icu_beds, "active_cases": a.active_cases,
            "lag_days": prof["lag"][a.id], "admin_per_day": round(prof["admin"][a.id], 2),
            "route_capacity": None if math.isinf(prof["width"][a.id]) else prof["width"][a.id],
            "wave": bfs["level"].get(a.id), "eta": arrival["eta"][a.id], "sim_arrival": sim_arrival[a.id],
            "reachable_from_depot": a.id in reach})

    # ---- operational plan (optimized policy) ----
    camp = results["optimized"]["camp"]
    alloc = results["optimized"]["alloc"]
    urg = opt_info["urgency"]
    plan = []
    for a in net.areas.values():
        i = model.index[a.id]
        if alloc[i] <= 1e-9:
            continue
        route = path_to(prof["parent"], a.id)
        first, last = camp["first_day"].get(a.id), camp["last_day"].get(a.id)
        arr = sim_arrival[a.id]
        plan.append({"id": a.id, "name": a.name, "population": a.population, "doses": round(float(alloc[i]) * 1000),
                     "coverage": round(float(alloc[i]) * 1000 / a.population, 4), "depot": route[0], "route": route,
                     "dispatch_day": None if first is None else first - prof["lag"][a.id],
                     "first_dose_day": first, "last_dose_day": last, "infection_day": arr,
                     "urgency": round(float(urg[i]), 3),
                     "status": "no delivery" if first is None else ("ahead of infection" if arr is None or first <= arr else "infection first")})
    plan.sort(key=lambda r: (-r["urgency"], -r["doses"]))
    for rank, r in enumerate(plan, 1):
        r["rank"] = rank

    # ---- containment ----
    cut = cordon(net, sc, sc.seeds)
    closed = {(c["u"], c["v"]) for c in cut["closed_roads"]}
    closed_model = model.with_closures(closed)
    opt_sched = results["optimized"]["camp"]["schedule"]
    zero = np.zeros((T, len(ids)))
    runs = {
        "unchecked": simulate(model, T, schedule=zero, record=True),
        "cordon": simulate(model, T, schedule=zero, record=True, closure=(sc.closure_day, closed_model)),
        "vaccine": results["optimized"]["res"],
        "both": simulate(model, T, schedule=opt_sched, record=True, closure=(sc.closure_day, closed_model)),
    }
    containment = {
        **cut, "closure_day": sc.closure_day,
        "curves": {k: _r(v["hist"]["I"].sum(axis=1), 0) for k, v in runs.items()},
        "infections": {k: float(v["infections"][0]) for k, v in runs.items()},
        "area_attack": {k: {ids[i]: round(float(v["hist"]["cum"][-1][i] / pop[i]), 4) for i in range(len(ids))}
                        for k, v in runs.items()},
    }
    sweep_days = sorted({0, 1, 2, 3, 5, 8, 12, 18, 25, 35, sc.closure_day})
    containment["timing"] = [
        {"day": d, "infections": float(simulate(model, T, schedule=zero, closure=(d, closed_model))["infections"][0])}
        for d in sweep_days if d < T]
    edges = edges_of(net)
    useful = {x for e in edges for x in e}
    vc = {"approx": approx_vertex_cover(edges), "exact": None}
    if len(useful) <= 18:
        vc["exact"] = exact_vertex_cover(list(net.areas), edges)
    containment["checkpoints"] = vc

    # ---- narrative ----
    insights = _insights(net, sc, policies, areas, cut, prof, containment)
    opt_stats = opt_info["stats"]
    opt_stats = {k: (float(v) if isinstance(v, (np.floating, float)) else v) for k, v in opt_stats.items()}
    return {
        "network": network_view(net), "scenario": sc.__dict__.copy(), "days": T,
        "budget_units": budget_units(model), "total_population": float(pop.sum()),
        "areas": areas, "policies": policies, "depots": prof["depots"], "plan": plan,
        "optimizer": {"stats": opt_stats, "log": opt_info["log"][:80]},
        "spread": {"waves": bfs["waves"], "unreachable": bfs["unreachable"],
                   "components": comps, "cut_off": sorted(set(net.areas) - reach)},
        "containment": containment, "insights": insights,
    }


def _insights(net, sc, policies, areas, cut, prof, containment) -> list[dict]:
    by = {p["id"]: p for p in policies}
    opt, none = by["optimized"]["metrics"], by["none"]["metrics"]
    rivals = [p for p in policies if p["id"] in ("proportional", "risk_first", "burden_first")]
    best = min(rivals, key=lambda p: p["metrics"]["infections"])
    out = []
    gain = best["metrics"]["infections"] - opt["infections"]
    if none["infections"] > 0:
        out.append({"kind": "win", "title": "Optimizer result",
                    "text": f"Averts {opt['infections_averted']:,.0f} infections ({opt['infections_averted'] / none['infections']:.0%} of the unchecked outbreak) "
                            f"and about {opt['deaths_averted']:,.0f} deaths. That is {max(gain, 0):,.0f} fewer infections than the best conventional rule ({best['name']})."})
    seed = areas[[a["id"] for a in areas].index(sc.seeds[0])]
    late = sorted([a for a in areas if a["sim_arrival"] is not None and not a["seed"]], key=lambda a: -a["sim_arrival"])
    if late:
        out.append({"kind": "info", "title": "Spread front",
                    "text": f"From {seed['name']} the virus crosses the network in about {late[0]['sim_arrival']} days; "
                            f"{late[0]['name']} is hit last. Vaccine that arrives after the local peak is mostly wasted."})
    sat = by["optimized"]["campaign"]["saturated"]
    if sat:
        u, v = sat[0]
        def nm(i: str) -> str:
            return net.areas[i].name
        out.append({"kind": "warn", "title": "Logistics bottleneck",
                    "text": f"The road {nm(u)} - {nm(v)} runs at full capacity from day 0. {len(sat)} road(s) are saturated, so widening them speeds the campaign more than adding doses."})
    unreach = [a["name"] for a in areas if a["lag_days"] is None]
    if unreach:
        out.append({"kind": "warn", "title": "Unreachable areas",
                    "text": f"No road connects {', '.join(unreach[:4])} to a vaccine depot, so they cannot be supplied by truck."})
    inf = containment["infections"]
    if inf["unchecked"] > 0:
        out.append({"kind": "info", "title": "Containment cordon",
                    "text": f"The min-cut lockdown closes {len(cut['closed_roads'])} road(s) around {len(cut['contained'])} area(s) and "
                            f"cuts infections by {1 - inf['cordon'] / inf['unchecked']:.0%} on its own; combined with the optimized vaccination by {1 - inf['both'] / inf['unchecked']:.0%}."})
    return out


# ------------------------------------------------------------------ algorithm lab
def lab(net: Network, params: dict) -> dict:
    seed = params.get("seed") or default_seed(net)
    if not isinstance(seed, str) or seed not in net.areas:
        raise ValueError(f"Unknown seed area {seed!r}")
    items = items_from_network(net)
    total_need = sum(i.weight for i in items)
    try:
        supply = int(params.get("supply") or round(total_need * float(params.get("supply_ratio", 0.4))))
        thr = float(params.get("must_risk", 0.8))
        max_areas = int(params["max_areas"]) if params.get("max_areas") else None
    except (TypeError, ValueError):
        raise ValueError("supply, supply_ratio, must_risk and max_areas must be numbers")
    # DP time and memory grow with the supply, so keep it within what can actually be used
    supply = max(1, min(supply, max(1, total_need), MAX_LAB_SUPPLY))
    must = {a.id for a in net.demand_areas() if a.risk >= thr and a.doses_required > 0}
    alloc = []
    g01, ms = timed(greedy_01, items, supply)
    alloc.append(_alloc_row(g01, ms, "O(n log n)", "Takes areas by priority per dose. Fast; can miss the optimum."))
    gf, ms = timed(greedy_fractional, items, supply)
    alloc.append(_alloc_row(gf, ms, "O(n log n)", "Allows partial areas, so it is an upper bound on any 0/1 plan."))
    dp, ms = timed(knapsack_dp, items, supply)
    alloc.append(_alloc_row(dp, ms, "O(n * W)", "Exact best whole-area plan (pseudo-polynomial in the supply W)."))
    eps = 0.1 if len(items) <= 30 else 0.25
    fp, ms = timed(knapsack_fptas, items, supply, eps)
    alloc.append(_alloc_row(fp, ms, "O(n^3 / eps)", f"Rounds values to run a value-indexed DP: guaranteed within {eps:.0%} "
                            "of the optimum, and its table does not grow with the supply."))
    if len(items) <= 28:
        bt, ms = timed(backtracking_allocate, items, supply, must, max_areas)
        row = _alloc_row(bt, ms, "O(2^n) worst", f"Exact under constraints: must cover {len(must)} area(s) with risk >= {thr:.2f}"
                         + (f", at most {max_areas} teams." if max_areas else "."))
        row["feasible"] = bt.feasible
        alloc.append(row)
    names = {a.id: a.name for a in net.areas.values()}
    for row in alloc:
        row["names"] = [names[c] for c in row["chosen"]]

    ranked, comps = rank_areas(net)
    tree = flatten_tree(regional_split(net.demand_areas()))
    flow = vaccine_max_flow(net)
    edges = edges_of(net)
    vc = {"approx": approx_vertex_cover(edges), "exact": None}
    if len({x for e in edges for x in e}) <= 18:
        vc["exact"] = exact_vertex_cover(list(net.areas), edges)
    bfs = bfs_levels(net, seed)
    return {
        "supply": supply, "total_need": total_need, "must": sorted(must), "allocation": alloc,
        "ranking": {"comparisons": comps, "order": [{"id": a.id, "name": a.name, "priority": round(a.priority)} for a in ranked]},
        "zones": tree,
        "max_flow": {"value": flow["value"], "demand": flow["total_demand"],
                     "cut_roads": [list(c) for c in flow["cut_roads"]],
                     "unmet": {k: round(v, 2) for k, v in flow["unmet"].items()},
                     "paths": len(flow["augmenting_paths"])},
        "traversal": {"seed": seed, "waves": bfs["waves"], "components": dfs_components(net)},
        "vertex_cover": vc,
        **planning_lab(net, params),
    }


def _alloc_row(res, ms: float, complexity: str, note: str) -> dict:
    return {"method": res.method, "chosen": res.chosen, "doses_used": res.doses_used,
            "value": round(res.value), "time_ms": round(ms, 3), "complexity": complexity, "note": note,
            "stats": {k: v for k, v in res.stats.items() if k != "table"}, "feasible": res.feasible,
            "fractions": res.fractions}


def benchmark(sizes: list[int] | None = None) -> dict:
    try:
        sizes = [int(s) for s in (sizes or [10, 20, 40, 80])]
    except (TypeError, ValueError):
        raise ValueError("sizes must be a list of whole numbers")
    sizes = [s for s in sizes if 3 <= s <= 160][:6]
    return {"rows": bench.run_benchmark(sizes, repeats=2), "complexity": bench.COMPLEXITY,
            "vertex_cover": bench.vertex_cover_scaling(list(range(4, 17, 2)))}
