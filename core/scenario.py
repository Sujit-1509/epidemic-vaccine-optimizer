"""Scenario parameters shared by the simulator, optimizer and API."""
from __future__ import annotations

from dataclasses import dataclass, field, fields


@dataclass
class Scenario:
    seeds: list[str] = field(default_factory=list)   # outbreak areas
    r0: float = 2.6                  # basic reproduction number
    latent_days: float = 3.0         # exposed -> infectious
    infectious_days: float = 5.0     # infectious -> recovered
    mobility: float = 0.18           # share of contacts made outside the home area
    efficacy: float = 0.85           # share of vaccinated people who become immune
    ifr: float = 0.008               # infection fatality ratio
    horizon: int = 160               # days simulated
    budget_pct: float = 0.15         # doses available, as a share of total population
    max_coverage: float = 0.85       # no area is vaccinated above this share
    admin_rate: float = 0.012        # max share of an area's population vaccinated per day
    speed_kmpd: float = 300.0        # truck speed in km/day (delivery lag)
    seed_fraction: float = 0.0005    # share of a seed area that starts infectious
    closure_day: int = 6             # day the containment cordon is enforced
    protect_value: float = 1.0       # containment: value of protecting a person vs closing roads

    @classmethod
    def from_dict(cls, d: dict | None) -> "Scenario":
        d = d or {}
        known = {f.name for f in fields(cls)}
        s = cls(**{k: v for k, v in d.items() if k in known})
        s.validate()
        return s

    def validate(self) -> None:
        # a bare string is one area id; iterating it would split "AB" into seeds A and B
        if self.seeds is None:
            self.seeds = []
        elif isinstance(self.seeds, str):
            self.seeds = [self.seeds]
        if not isinstance(self.seeds, list) or not all(isinstance(s, str) for s in self.seeds):
            raise ValueError("seeds must be a list of area ids")
        def clamp(name: str, lo: float, hi: float) -> None:
            setattr(self, name, min(hi, max(lo, float(getattr(self, name)))))
        clamp("r0", 0.5, 8)
        clamp("latent_days", 0.5, 14)
        clamp("infectious_days", 1, 21)
        clamp("mobility", 0, 0.9)
        clamp("efficacy", 0.05, 1)
        clamp("ifr", 0, 0.2)
        clamp("budget_pct", 0, 1)
        clamp("max_coverage", 0.05, 1)
        clamp("admin_rate", 0.001, 0.2)
        clamp("speed_kmpd", 20, 2000)
        clamp("seed_fraction", 1e-6, 0.05)
        clamp("protect_value", 0.01, 100)
        self.horizon = int(min(365, max(30, self.horizon)))
        self.closure_day = int(min(self.horizon, max(0, self.closure_day)))
