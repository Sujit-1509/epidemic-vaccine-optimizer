"""Hospital demand, bed capacity, and patient transfers between districts.

From each area's daily new infections:
    admissions(t) = hospitalisation rate x new infections(t - days from infection to admission)
    occupied(t)   = admissions in the last `stay_days` days   (fixed length of stay)
    ICU(t)        = ICU share x occupied(t)
Capacity is beds (and ICU beds) per 1,000 residents of each area.

When some areas overflow while their neighbours have spare beds, patients can be moved. The
largest number that can be placed is a maximum flow: overflow areas are sources, areas with
spare beds are sinks, and roads up to `transfer_km` long carry the transfers (Edmonds-Karp).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, fields

import numpy as np

from .max_flow import edmonds_karp
from .models import Network


@dataclass
class HospitalParams:
    hosp_rate: float = 0.03          # share of infections that need a hospital bed
    icu_share: float = 0.2           # share of hospital patients that need ICU
    onset_days: int = 7              # infection -> admission
    stay_days: int = 9               # length of stay
    beds_per_1000: float = 1.3       # general beds per 1,000 residents (India's average is about 1.3)
    icu_per_1000: float = 0.1        # ICU beds per 1,000 residents
    transfer_km: float = 250.0       # longest single road an ambulance transfer may use

    @classmethod
    def from_dict(cls, d: dict | None) -> "HospitalParams":
        d = d or {}
        known = {f.name for f in fields(cls)}
        try:
            p = cls(**{k: type(getattr(cls, k))(v) for k, v in d.items() if k in known})
        except (TypeError, ValueError):
            raise ValueError("hospital parameters must be numbers")
        p.hosp_rate = min(1.0, max(0.0, p.hosp_rate))
        p.icu_share = min(1.0, max(0.0, p.icu_share))
        p.onset_days = int(min(60, max(0, p.onset_days)))
        p.stay_days = int(min(90, max(1, p.stay_days)))
        p.beds_per_1000 = min(100.0, max(0.0, p.beds_per_1000))
        p.icu_per_1000 = min(100.0, max(0.0, p.icu_per_1000))
        p.transfer_km = min(5000.0, max(0.0, p.transfer_km))
        return p


def demand(new: np.ndarray, p: HospitalParams) -> tuple[np.ndarray, np.ndarray]:
    """new: (T, V) new infections per day -> (beds, icu) occupied per day, both (T, V)."""
    T = new.shape[0]
    adm = np.zeros_like(new)
    if p.onset_days < T:
        adm[p.onset_days:] = new[:T - p.onset_days] * p.hosp_rate
    c = np.vstack([np.zeros((1, new.shape[1])), np.cumsum(adm, axis=0)])
    lo = np.maximum(np.arange(1, T + 1) - p.stay_days, 0)
    occupied = c[1:] - c[lo]                         # sliding window sum over the stay
    return occupied, occupied * p.icu_share


def transfers(net: Network, need: dict[str, float], spare: dict[str, float], p: HospitalParams) -> dict:
    """Max-flow placement of overflow patients into spare beds over short enough roads."""
    if not need or not spare:
        return {"moved": 0.0, "unplaced": sum(need.values()), "paths": []}
    cap: dict[str, dict[str, float]] = {"SRC": dict(need)}
    for r in net.roads:
        if r.distance_km <= p.transfer_km:
            cap.setdefault(r.u, {})[r.v] = math.inf
            cap.setdefault(r.v, {})[r.u] = math.inf
    for a, s in spare.items():
        cap.setdefault(a, {})["SNK"] = s
    res = edmonds_karp(cap, "SRC", "SNK")
    paths = [([x for x in path if x not in ("SRC", "SNK")], round(b)) for path, b in res["paths"]]
    return {"moved": res["value"], "unplaced": max(0.0, sum(need.values()) - res["value"]), "paths": paths[:20]}


def analyse(net: Network, pop: np.ndarray, new: np.ndarray, p: HospitalParams, stride: int = 1) -> dict:
    ids = list(net.areas)
    beds, icu = demand(new, p)
    cap_b = p.beds_per_1000 * pop / 1000.0
    cap_i = p.icu_per_1000 * pop / 1000.0
    tot_b, tot_i = beds.sum(axis=1), icu.sum(axis=1)
    over_b = np.maximum(beds - cap_b[None, :], 0)             # local overflow (no transfers)
    over_i = np.maximum(icu - cap_i[None, :], 0)
    first = np.flatnonzero(over_b.sum(axis=1) > 0.5)
    peak = int(tot_b.argmax())
    need = {ids[i]: float(over_b[peak, i]) for i in range(len(ids)) if over_b[peak, i] > 0.5}
    spare = {ids[i]: float(cap_b[i] - beds[peak, i]) for i in range(len(ids)) if cap_b[i] - beds[peak, i] > 0.5}
    return {
        "capacity": {"beds": float(cap_b.sum()), "icu": float(cap_i.sum())},
        "peak_day": peak, "peak_beds": float(tot_b[peak]), "peak_icu": float(tot_i.max()),
        "overflow_bed_days": float(over_b.sum()), "overflow_icu_days": float(over_i.sum()),
        "first_overflow_day": int(first[0]) if len(first) else None,
        "areas_overflowing": [ids[i] for i in range(len(ids)) if over_b[:, i].max() > 0.5],
        "curve": {"beds": [round(float(x)) for x in tot_b[::stride]], "icu": [round(float(x)) for x in tot_i[::stride]]},
        "transfers_at_peak": transfers(net, need, spare, p),
    }
