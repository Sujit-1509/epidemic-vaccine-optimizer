"""Saved scenarios: store a scenario and its headline results, then compare them side by side.

Each row keeps the request that produced it (dataset / network / generate + scenario
settings) and a compact summary of the results, so the list and comparisons are instant and a
saved scenario can be loaded back into the planner and re-run.

Storage is one SQLite file (path from the EPIROUTE_DB environment variable, default
instance/scenarios.db next to the project). The standard library's sqlite3 is enough.
"""
from __future__ import annotations

import json
import os
import sqlite3
import time
from contextlib import closing
from pathlib import Path

DEFAULT_DB = Path(__file__).resolve().parents[1] / "instance" / "scenarios.db"
MAX_NAME = 80
MAX_COMPARE = 4

# outcome fields shown in comparisons, and whether lower is better
OUTCOMES = {
    "infections": True, "deaths": True, "peak_infectious": True, "peak_day": False,
    "campaign_days": True, "doses_wasted": True, "infections_averted": False,
}
SETTINGS = ["r0", "mobility", "horizon", "budget_pct", "efficacy", "max_coverage", "admin_rate",
            "speed_kmpd", "closure_day", "protect_value"]


def db_path() -> Path:
    return Path(os.environ.get("EPIROUTE_DB", DEFAULT_DB))


def _connect() -> sqlite3.Connection:
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    con.execute("""CREATE TABLE IF NOT EXISTS scenarios (
                       id INTEGER PRIMARY KEY AUTOINCREMENT,
                       name TEXT NOT NULL,
                       created REAL NOT NULL,
                       request TEXT NOT NULL,
                       summary TEXT NOT NULL)""")
    return con


def summarise(result: dict) -> dict:
    """Keep only what the list and the comparison need from a full /api/run result."""
    pols = {p["id"]: {k: p["metrics"].get(k) for k in OUTCOMES} | {"name": p["name"]} for p in result["policies"]}
    best_rule = min((p for pid, p in pols.items() if pid not in ("none", "optimized")),
                    key=lambda p: p["infections"], default=None)
    return {
        "network": result["network"]["name"], "areas": len(result["areas"]),
        "population": result["total_population"], "seeds": result["scenario"]["seeds"],
        "settings": {k: result["scenario"].get(k) for k in SETTINGS},
        "policies": pols, "best_rule": best_rule["name"] if best_rule else None,
        "containment": result["containment"]["infections"],
    }


def check_name(name) -> str:
    name = name.strip() if isinstance(name, str) else ""
    if not name:
        raise ValueError("Give the scenario a name")
    if len(name) > MAX_NAME:
        raise ValueError(f"Names are limited to {MAX_NAME} characters")
    return name


def save(name: str, request: dict, result: dict) -> dict:
    name = check_name(name)
    summary = summarise(result)
    with closing(_connect()) as con, con:
        cur = con.execute("INSERT INTO scenarios (name, created, request, summary) VALUES (?, ?, ?, ?)",
                          (name, time.time(), json.dumps(request), json.dumps(summary)))
        sid = cur.lastrowid
    return get(sid)


def _row(r: sqlite3.Row, full: bool) -> dict:
    out = {"id": r["id"], "name": r["name"], "created": r["created"], "summary": json.loads(r["summary"])}
    if full:
        out["request"] = json.loads(r["request"])
    return out


def list_all() -> list[dict]:
    with closing(_connect()) as con:
        return [_row(r, False) for r in con.execute("SELECT * FROM scenarios ORDER BY created DESC, id DESC")]


def get(sid: int) -> dict:
    with closing(_connect()) as con:
        r = con.execute("SELECT * FROM scenarios WHERE id = ?", (sid,)).fetchone()
    if r is None:
        raise KeyError(sid)
    return _row(r, True)


def delete(sid: int) -> None:
    with closing(_connect()) as con, con:
        if con.execute("DELETE FROM scenarios WHERE id = ?", (sid,)).rowcount == 0:
            raise KeyError(sid)


def compare(ids: list[int]) -> dict:
    """Side-by-side table: which settings differ, and each outcome with the best value marked."""
    if not 2 <= len(ids) <= MAX_COMPARE:
        raise ValueError(f"Compare between 2 and {MAX_COMPARE} scenarios")
    rows = [get(i) for i in ids]
    sums = [r["summary"] for r in rows]
    differing = [k for k in SETTINGS if len({json.dumps(s["settings"].get(k)) for s in sums}) > 1]
    extra = []
    if len({s["network"] for s in sums}) > 1:
        extra.append("network")
    if len({tuple(s["seeds"]) for s in sums}) > 1:
        extra.append("seeds")
    outcomes = []
    for policy in ("optimized", "none"):
        for key, lower in OUTCOMES.items():
            vals = [s["policies"].get(policy, {}).get(key) for s in sums]
            nums = [v for v in vals if isinstance(v, (int, float))]
            best = (min(nums) if lower else max(nums)) if nums and len(set(nums)) > 1 else None
            outcomes.append({"policy": policy, "metric": key, "lower_is_better": lower, "values": vals,
                             "best": [v == best for v in vals] if best is not None else [False] * len(vals)})
    return {"scenarios": [{"id": r["id"], "name": r["name"], "created": r["created"], "network": s["network"],
                           "seeds": s["seeds"], "settings": s["settings"]} for r, s in zip(rows, sums)],
            "differing_settings": extra + differing, "outcomes": outcomes}
