"""Priority groups inside each area: health workers, people aged 60+, everyone else.

The area-level simulation decides how many people in each area are infected and how many are
made immune by vaccine. This module then decides *who* those people are:

  * vaccine goes to groups in a priority order (up to the coverage ceiling in each group);
  * infections fall on the people still susceptible, weighted by how exposed each group is
    (health workers meet far more infectious people);
  * deaths = infections in each group x that group's fatality rate.

Fatality rates are relative risks scaled so that, with no vaccination, the population-average
rate equals the scenario's IFR. This is a post-hoc split: the strategy changes who is infected
and who dies, not the total number of infections in an area.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

STRATEGIES = {
    "elderly_first": ("60+ first", ["elderly", "workers", "others"]),
    "workers_first": ("Health workers, then 60+", ["workers", "elderly", "others"]),
    "proportional": ("Everyone equally", None),
}


@dataclass
class Group:
    key: str
    name: str
    share: float          # share of each area's population
    fatality_rr: float    # fatality risk relative to "others"
    exposure: float       # contact intensity relative to "others"


def default_groups(elderly_share: float = 0.10, worker_share: float = 0.01) -> list[Group]:
    elderly_share = min(0.6, max(0.0, elderly_share))
    worker_share = min(0.2, max(0.0, worker_share))
    return [Group("workers", "Health workers", worker_share, 1.0, 3.0),
            Group("elderly", "Aged 60+", elderly_share, 15.0, 1.0),
            Group("others", "Everyone else", 1.0 - elderly_share - worker_share, 1.0, 1.0)]


def _vaccinate(people: float, sizes: np.ndarray, order: list[int] | None, ceiling: float) -> np.ndarray:
    """Split `people` vaccinated in one area across groups (ceiling = max coverage per group)."""
    caps = sizes * ceiling
    if order is None:                                  # in proportion to group size
        return np.minimum(caps, people * sizes / max(sizes.sum(), 1e-9))
    out = np.zeros_like(sizes)
    left = people
    for g in order:
        out[g] = min(caps[g], left)
        left -= out[g]
    if left > 1e-9:                                    # any surplus spreads proportionally
        room = caps - out
        out += np.minimum(room, left * room / max(room.sum(), 1e-9))
    return out


def split(pop: np.ndarray, infections: np.ndarray, vaccinated: np.ndarray, efficacy: float,
          ifr: float, strategy: str, ceiling: float, groups: list[Group]) -> dict:
    """pop, infections, vaccinated (people given a full course): one value per area."""
    if strategy not in STRATEGIES:
        raise ValueError(f"Unknown strategy {strategy!r}")
    keys = [g.key for g in groups]
    share = np.array([g.share for g in groups])
    rr = np.array([g.fatality_rr for g in groups])
    expo = np.array([g.exposure for g in groups])
    # scale relative risks so an unvaccinated population averages the scenario IFR
    base = ifr * (share * expo).sum() / (share * expo * rr).sum()
    group_ifr = base * rr
    order = None if STRATEGIES[strategy][1] is None else [keys.index(k) for k in STRATEGIES[strategy][1]]
    inf_g = np.zeros(len(groups))
    vax_g = np.zeros(len(groups))
    for i in range(len(pop)):
        sizes = share * pop[i]
        vax = _vaccinate(float(vaccinated[i]), sizes, order, ceiling)
        exposed = expo * np.maximum(sizes - efficacy * vax, 0)
        if exposed.sum() > 0:
            inf_g += infections[i] * exposed / exposed.sum()
        vax_g += vax
    deaths_g = inf_g * group_ifr
    return {"strategy": strategy, "name": STRATEGIES[strategy][0], "deaths": float(deaths_g.sum()),
            "groups": [{"key": g.key, "name": g.name, "population": float(g.share * pop.sum()),
                        "vaccinated": float(vax_g[k]), "infections": float(inf_g[k]), "deaths": float(deaths_g[k]),
                        "ifr": float(group_ifr[k])} for k, g in enumerate(groups)]}


def compare(pop: np.ndarray, infections: np.ndarray, vaccinated: np.ndarray, efficacy: float, ifr: float,
            ceiling: float, groups: list[Group] | None = None) -> list[dict]:
    groups = groups or default_groups()
    return [split(pop, infections, vaccinated, efficacy, ifr, s, ceiling, groups) for s in STRATEGIES]
