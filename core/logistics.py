"""Vaccine delivery campaign: turns "area X should get N doses" into a day-by-day schedule.

Each *phase* solves one minimum-cost flow on the road network:

    SRC -> depot            cap = depot dispatch limit per day          cost 0
    road u -> v             cap = road capacity per day                 cost = distance (tie-break)
    area -> SNK             cap = min(still needed, admin capacity/day) cost = -urgency (reward)

so doses go to the most urgent areas first while every road respects its capacity. The flow
rates stay valid until some area is complete or the stock is exhausted, so the campaign is
simulated as a short list of constant-rate phases instead of re-solving every day.
Doses reach an area after a travel lag computed with Dijkstra from the depots.

Optional manufacturer level: with `production` set (units/day), only `initial_stock` is in the
depots on day 0 and the factory adds `production` per day. While stock is on hand the depots
ship as fast as the roads allow; once it runs out, SRC -> MFG caps the total at the production
rate, so a phase can also end when the stock on hand is used up.
"""
from __future__ import annotations

import math

import numpy as np

from .mincost_flow import MinCostFlow
from .models import Network
from .scenario import Scenario
from .shortest_path import dijkstra, widest_path

URGENCY_SCALE = 1000.0
BASE_REWARD = 100.0      # larger than any route cost, so every reachable area is worth serving


def depots_of(net: Network) -> list[str]:
    """Warehouses, or the most populous area if none was declared."""
    if net.warehouses:
        return list(net.warehouses)
    return [max(net.areas.values(), key=lambda a: a.population).id]


def delivery_profile(net: Network, sc: Scenario) -> dict:
    """Per-area travel lag (days), bottleneck road capacity and admin capacity (units/day)."""
    dep = depots_of(net)
    sp = dijkstra(net, dep)
    wp = widest_path(net, dep)
    lag, admin, width = {}, {}, {}
    for a in net.areas.values():
        d = sp["dist"][a.id]
        lag[a.id] = int(math.ceil(d / sc.speed_kmpd - 1e-9)) if math.isfinite(d) else None
        admin[a.id] = sc.admin_rate * a.population / 1000.0
        width[a.id] = wp["width"][a.id] if a.id not in dep else math.inf
    return {"depots": dep, "lag": lag, "admin": admin, "width": width,
            "dist": sp["dist"], "parent": sp["parent"]}


def plan_campaign(net: Network, sc: Scenario, targets: dict[str, float],
                  urgency: dict[str, float], T: int, profile: dict | None = None,
                  production: float | None = None, initial_stock: float = 0.0) -> dict:
    """targets: units (1,000 doses) per area; urgency in [0, 1], higher is served first.
    production: units/day the factory makes (None = the whole stock is in the depots on day 0)."""
    prof = profile or delivery_profile(net, sc)
    ids = list(net.areas)
    index = {a: i for i, a in enumerate(ids)}
    rem = {a: float(v) for a, v in targets.items() if v > 1e-9 and prof["lag"].get(a) is not None}
    stock = sum(targets.values())
    on_hand = stock if production is None else min(stock, max(0.0, initial_stock))
    # outbound road capacity plus the depot's own clinic rate: local doses don't use a road
    dispatch = {w: sum(r.capacity for r in net.roads if w in (r.u, r.v)) + prof["admin"][w]
                for w in prof["depots"]}
    dmax = max([r.distance_km for r in net.roads] + [1.0])

    schedule = np.zeros((T, len(ids)))             # people vaccinated per day
    phases, first_day, last_day = [], {}, {}
    late: dict[str, float] = {}                   # dispatched but arriving after day T-1
    day = 0
    def solve_phase(total_cap: float | None):
        """One min-cost flow; total_cap limits all shipments together (factory output)."""
        mcf = MinCostFlow()
        src = "SRC"
        if total_cap is not None:
            src = "MFG"
            mcf.add_edge("SRC", "MFG", min(total_cap, stock), 0.0)
        for w, cap in dispatch.items():
            mcf.add_edge(src, w, min(cap, stock), 0.0)
        road_arcs = []
        for r in net.roads:
            c = r.distance_km / dmax
            road_arcs.append((r, mcf.add_edge(r.u, r.v, r.capacity, c),
                              mcf.add_edge(r.v, r.u, r.capacity, c)))
        sink_arcs = {}
        for a, need in rem.items():
            cap = min(need, prof["admin"][a])
            sink_arcs[a] = mcf.add_edge(a, "SNK", cap, -(BASE_REWARD + URGENCY_SCALE * urgency.get(a, 0.0)))
        res = mcf.solve("SRC", "SNK")
        rates = {a: mcf.flow_on(e) for a, e in sink_arcs.items() if mcf.flow_on(e) > 1e-9}
        return mcf, res, road_arcs, rates

    while day < T and rem and stock > 1e-9:
        # with a factory: ship freely while the depots hold stock, else only what is made each day
        cap_now = None if production is None or on_hand > 1e-9 else production
        mcf, res, road_arcs, rates = solve_phase(cap_now)
        if not rates:
            break
        total_rate = sum(rates.values())
        span = min(min(rem[a] / f for a, f in rates.items()), stock / total_rate)
        if cap_now is None and production is not None and total_rate > production:
            dry = on_hand / (total_rate - production)                 # days until the depots run dry
            if dry < 1:                                              # not even one full day left:
                mcf, res, road_arcs, rates = solve_phase(on_hand + production)   # ship today's supply
                if not rates:
                    break
                total_rate = sum(rates.values())
                span = min(min(rem[a] / f for a, f in rates.items()), stock / total_rate, 1.0)
            else:
                span = min(span, dry)
        d = max(1, int(math.floor(span + 1e-9)))
        d = min(d, T - day)
        edge_flow = []
        for r, e1, e2 in road_arcs:
            f1, f2 = mcf.flow_on(e1), mcf.flow_on(e2)
            if f1 > 1e-9 or f2 > 1e-9:
                u, v, f = (r.u, r.v, f1 - f2) if f1 >= f2 else (r.v, r.u, f2 - f1)
                if f > 1e-9:
                    edge_flow.append({"from": u, "to": v, "flow": round(f, 3), "capacity": r.capacity})
        delivered = {}
        for a, f in rates.items():
            amount = min(rem[a], f * d)
            delivered[a] = amount
            left = amount
            for k in range(d):
                give = min(f, left)
                if give <= 1e-12:
                    break
                t_arr = day + k + prof["lag"][a]
                if t_arr < T:
                    schedule[t_arr, index[a]] += give * 1000.0
                    first_day.setdefault(a, t_arr)
                    last_day[a] = t_arr
                else:
                    late[a] = late.get(a, 0.0) + give
                left -= give
            rem[a] -= amount
            if rem[a] <= 1e-9:
                del rem[a]
        stock -= sum(delivered.values())
        if production is not None:
            on_hand = min(stock, max(0.0, on_hand + production * d - sum(delivered.values())))
        phases.append({"start": day, "days": d, "flows": edge_flow,
                       "rates": {a: round(f, 3) for a, f in rates.items()},
                       "augmentations": res["augmentations"]})
        day += d

    saturated = []
    if phases:
        for fl in phases[0]["flows"]:
            if fl["flow"] >= fl["capacity"] - 1e-6:
                saturated.append([fl["from"], fl["to"]])
    return {"schedule": schedule, "phases": phases, "first_day": first_day, "last_day": last_day,
            "undelivered": {a: round(rem.get(a, 0.0) + late.get(a, 0.0), 3) for a in {*rem, *late}},
            "saturated": saturated,
            "unspent": max(0.0, stock), "profile": prof}
