"""Vaccine products: one or two doses, open-vial wastage, and cold-chain transit limits.

The campaign planner decides how many doses reach each area each day. A product then turns
those doses into protection:
  * open-vial wastage - a share of doses is lost when multi-dose vials are opened;
  * cold chain        - doses that must stay ultra-cold spoil if the drive from the depot takes
                        longer than the product's transit limit, so remote areas get none;
  * two doses         - half the doses are first doses (partial protection on the day), and the
                        other half are second doses `interval` days later that top protection up.
Same doses, same routes, same outbreak: only the product changes.

Efficacy figures are illustrative round numbers in the range reported for each vaccine type.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .epidemic import EpiModel, simulate


@dataclass(frozen=True)
class Product:
    key: str
    name: str
    doses: int              # doses per person
    interval: int           # days between doses
    eff1: float             # protection after the first dose
    eff2: float             # protection after the full course
    wastage: float          # share of doses lost to open vials
    max_transit_days: int   # longest trip from the depot the cold chain survives


PRODUCTS = [
    Product("single", "Single-dose (viral vector)", 1, 0, 0.67, 0.67, 0.08, 30),
    Product("two_vector", "Two-dose viral vector", 2, 28, 0.60, 0.80, 0.10, 30),
    Product("two_mrna", "Two-dose mRNA (ultra-cold)", 2, 21, 0.52, 0.95, 0.05, 1),
]


def apply_product(schedule: np.ndarray, lag: list[int | None], product: Product) -> dict:
    """schedule: (T, V) doses given per day per area -> first-dose schedule, booster list, stats."""
    T, V = schedule.shape
    usable = schedule * (1.0 - product.wastage)
    spoil_mask = np.array([lv is None or lv > product.max_transit_days for lv in lag])
    spoiled = float(usable[:, spoil_mask].sum())
    usable[:, spoil_mask] = 0.0
    if product.doses == 1:
        return {"first": usable, "efficacy": product.eff1, "boosters": [],
                "people": float(usable.sum()), "spoiled": spoiled, "lost_vials": float(schedule.sum() * product.wastage)}
    first = usable / 2.0
    second = np.zeros_like(first)
    if product.interval < T:
        second[product.interval:] = first[:T - product.interval]
    extra = (product.eff2 - product.eff1) / max(1e-9, 1.0 - product.eff1)
    return {"first": first, "efficacy": product.eff1, "boosters": [(second, extra)],
            "people": float(first.sum()), "spoiled": spoiled, "lost_vials": float(schedule.sum() * product.wastage)}


def compare(model: EpiModel, schedule: np.ndarray, lag: list[int | None], T: int) -> list[dict]:
    rows = []
    base = float(simulate(model, T, schedule=np.zeros_like(schedule))["infections"][0])
    for prod in PRODUCTS:
        a = apply_product(schedule, lag, prod)
        res = simulate(model, T, schedule=a["first"], efficacy=a["efficacy"], boosters=a["boosters"])
        inf = float(res["infections"][0])
        rows.append({"key": prod.key, "name": prod.name, "doses": prod.doses, "interval": prod.interval,
                     "efficacy": prod.eff2, "first_dose_efficacy": prod.eff1, "wastage": prod.wastage,
                     "max_transit_days": prod.max_transit_days, "people_reached": a["people"],
                     "doses_spoiled": a["spoiled"], "doses_lost_vials": a["lost_vials"],
                     "infections": inf, "averted": base - inf,
                     "deaths": inf * model.scenario.ifr})
    return rows
