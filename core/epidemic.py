"""Metapopulation SEIR model on the road network (expected-value, discrete daily steps).

Every area has Susceptible / Exposed / Infectious / Recovered / Vaccinated-immune groups.
Infection pressure on area i mixes its own infectious share with the shares of the areas
reached by road, weighted by a gravity-style mobility matrix M (row sums = mobility).

The model is written with numpy arrays that carry a leading *batch* axis, so the optimizer
can score hundreds of candidate vaccine plans in one pass. Cost: O(T * B * V^2) arithmetic.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .models import Network
from .scenario import Scenario


def risk_factor(risk: np.ndarray) -> np.ndarray:
    """Area risk (0-1) scales local transmissibility between 0.7x and 1.3x."""
    return 0.7 + 0.6 * risk


@dataclass
class EpiModel:
    ids: list[str]
    index: dict[str, int]
    pop: np.ndarray            # (V,)
    beta: np.ndarray           # (V,) daily transmission rate
    sigma: float               # E -> I rate
    gamma: float               # I -> R rate
    M: np.ndarray              # (V,V) M[i,j] = share of i's contacts made in j
    local: np.ndarray          # (V,) share of contacts kept at home
    I0: np.ndarray             # (V,) initial infectious people
    scenario: Scenario
    net: Network

    def with_closures(self, closed: set[tuple[str, str]]) -> "EpiModel":
        """Same model with some roads shut (mobility renormalised over the open roads)."""
        M, local = build_mobility(self.net, self.scenario, closed)
        return EpiModel(self.ids, self.index, self.pop, self.beta, self.sigma, self.gamma,
                        M, local, self.I0, self.scenario, self.net)


def build_mobility(net: Network, sc: Scenario, closed: set[tuple[str, str]] | None = None):
    ids = list(net.areas)
    idx = {a: i for i, a in enumerate(ids)}
    V = len(ids)
    closed = {tuple(sorted(e)) for e in (closed or set())}
    dists = [r.distance_km for r in net.roads if r.distance_km > 0]
    dscale = float(np.median(dists)) if dists else 1.0
    W = np.zeros((V, V))
    for r in net.roads:
        if tuple(sorted((r.u, r.v))) in closed:
            continue
        i, j = idx[r.u], idx[r.v]
        decay = 1.0 / (1.0 + r.distance_km / dscale)
        W[i, j] += r.capacity * np.sqrt(net.areas[r.v].population) * decay
        W[j, i] += r.capacity * np.sqrt(net.areas[r.u].population) * decay
    row = W.sum(axis=1)
    has = row > 0
    S = np.zeros_like(W)
    S[has] = W[has] / row[has, None]
    M = sc.mobility * S
    local = 1.0 - M.sum(axis=1)
    return M, local


def build_model(net: Network, sc: Scenario) -> EpiModel:
    ids = list(net.areas)
    idx = {a: i for i, a in enumerate(ids)}
    pop = np.array([net.areas[a].population for a in ids], dtype=float)
    risk = np.array([net.areas[a].risk for a in ids], dtype=float)
    gamma = 1.0 / sc.infectious_days
    sigma = 1.0 / sc.latent_days
    beta = sc.r0 * gamma * risk_factor(risk)
    M, local = build_mobility(net, sc)
    I0 = np.zeros(len(ids))
    for s in sc.seeds:
        if s in idx:
            # at least 25 people so the outbreak can take off, but never more than live there
            I0[idx[s]] = min(pop[idx[s]], max(25.0, sc.seed_fraction * pop[idx[s]]))
    return EpiModel(ids, idx, pop, beta, sigma, gamma, M, local, I0, sc, net)


def simulate(model: EpiModel, T: int, targets: np.ndarray | None = None,
             start: np.ndarray | None = None, rate: np.ndarray | None = None,
             schedule: np.ndarray | None = None, record: bool = False,
             closure: tuple[int, EpiModel] | None = None) -> dict:
    """Run T days. Vaccination comes either from

    * a ramp: `targets` (B,V people) given out at `rate` (V,) people/day from day `start` (V,), or
    * an explicit `schedule` (T,V) of people vaccinated per day (campaign output).

    `closure=(day, closed_model)` switches to the model with closed roads on that day.
    Returns final cumulative infections (B,) and, if record, daily histories (B must be 1).
    """
    V = len(model.ids)
    if targets is None:
        targets = np.zeros((1, V))
    B = targets.shape[0]
    N = model.pop[None, :]
    I = np.repeat(model.I0[None, :], B, axis=0)
    S = N - I
    E = np.zeros((B, V))
    R = np.zeros((B, V))
    Vc = np.zeros((B, V))           # vaccinated and immune
    cum = I.copy()                  # cumulative infections so far (incl. seeds)
    wasted = np.zeros(B)
    given = np.zeros(B)
    remaining = targets.copy()
    eff = model.scenario.efficacy
    p_e = 1.0 - np.exp(-model.sigma)
    p_r = 1.0 - np.exp(-model.gamma)
    cur = model
    hist = {"I": [], "E": [], "V": [], "cum": [], "new": []} if record else None

    for day in range(T):
        if closure is not None and day == closure[0]:
            cur = closure[1]
        # ---- vaccination ----
        dose = None
        if schedule is not None:
            if day < len(schedule):
                dose = np.repeat(schedule[day][None, :], B, axis=0)
        elif start is not None:
            active = (day >= start)[None, :]
            dose = np.where(active, np.minimum(remaining, rate[None, :]), 0.0)
            remaining = remaining - dose
        if dose is not None and np.any(dose > 0):
            elig = S + E + R + 1e-9                  # doses also land on already-exposed/immune people
            to_s = dose * S / elig
            moved = np.minimum(S, to_s * eff)
            S = S - moved
            Vc = Vc + moved
            wasted += (dose - to_s).sum(axis=1)
            given += dose.sum(axis=1)
        # ---- transmission ----
        p = I / N
        force = cur.local[None, :] * p + p @ cur.M.T
        newE = S * (1.0 - np.exp(-cur.beta[None, :] * force))
        newI = E * p_e
        newR = I * p_r
        S = S - newE
        E = E + newE - newI
        I = I + newI - newR
        R = R + newR
        cum = cum + newE
        if record:
            hist["I"].append(I[0].copy())
            hist["E"].append(E[0].copy())
            hist["V"].append(Vc[0].copy())
            hist["cum"].append(cum[0].copy())
            hist["new"].append(newE[0].copy())
    out = {"infections": cum.sum(axis=1), "cum_area": cum, "wasted": wasted, "given": given}
    if record:
        out["hist"] = {k: np.array(v) for k, v in hist.items()}
    return out


def metrics_from(model: EpiModel, res: dict) -> dict:
    """Headline numbers for one recorded run."""
    h = res["hist"]
    I_tot = h["I"].sum(axis=1)
    pk = int(I_tot.argmax())
    total = float(res["infections"][0])
    return {
        "infections": total,
        "attack_rate": total / float(model.pop.sum()),
        "deaths": total * model.scenario.ifr,
        "peak_infectious": float(I_tot[pk]),
        "peak_day": pk,
        "doses_wasted": float(res["wasted"][0]),
        "doses_given": float(res["given"][0]),
        "immune_vaccinated": float(h["V"][-1].sum()),
    }
