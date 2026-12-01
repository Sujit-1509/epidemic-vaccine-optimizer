"""Build a network from two spreadsheets (CSV): one row per area and one row per road.

areas.csv  columns: id, name, population, risk, doses_required, x, y, warehouse
           (name, doses_required, x, y and warehouse are optional; warehouse = yes/1/true marks a depot)
           Use lon/lat instead of x/y to place the areas on a real map; x/y are drawn as a diagram.
roads.csv  columns: from, to, distance_km, capacity   ("u"/"v" are accepted for from/to)

Every problem is reported with its file and line number, and all problems are collected
before failing, so a user can fix the whole file in one go.
"""
from __future__ import annotations

import csv
import io
import math
import re

from .models import Area, Network, Road

MAX_ERRORS = 25
GEO_LON = {"lon", "lng", "longitude"}
GEO_LAT = {"lat", "latitude"}
THOUSANDS = re.compile(r"-?\d{1,3}(,\d{2,3})+(\.\d+)?")
TRUE = {"yes", "y", "true", "1", "x", "depot", "warehouse"}
AREA_ALIASES = {"area": "id", "code": "id", "district": "name", "pop": "population",
                "doses": "doses_required", "lon": "x", "lng": "x", "longitude": "x", "lat": "y",
                "latitude": "y", "depot": "warehouse"}
ROAD_ALIASES = {"u": "from", "v": "to", "source": "from", "target": "to", "distance": "distance_km",
                "km": "distance_km", "cap": "capacity"}


class CSVImportError(ValueError):
    def __init__(self, errors: list[str]) -> None:
        super().__init__("; ".join(errors[:5]) + (f" (+{len(errors) - 5} more)" if len(errors) > 5 else ""))
        self.errors = errors


def _rows(text: str, label: str, aliases: dict, required: list[str], errors: list[str],
          allow_empty: bool = False, raw: set | None = None) -> list[tuple[int, dict]]:
    text = (text or "").lstrip("﻿")                    # Excel adds a byte-order mark
    if not text.strip():
        errors.append(f"{label}: the file is empty")
        return []
    sample = text[:2048]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.reader(io.StringIO(text), dialect)
    header = next(reader, [])
    names = [h.strip().lower().replace(" ", "_") for h in header]
    if raw is not None:
        raw.update(names)                               # header as written, before aliases
    cols = [aliases.get(n, n) for n in names]
    missing = [c for c in required if c not in cols]
    if missing:
        errors.append(f"{label}: missing column(s) {', '.join(missing)} (found: {', '.join(header) or 'none'})")
        return []
    out = []
    for line, values in enumerate(reader, start=2):
        if not any(v.strip() for v in values):
            continue
        out.append((line, {c: (values[k].strip() if k < len(values) else "") for k, c in enumerate(cols)}))
    if not out and not allow_empty:
        errors.append(f"{label}: no data rows below the header")
    return out


def _number(raw: str, where: str, field: str, errors: list[str], lo: float | None = None,
            hi: float | None = None, positive: bool = False, default: float | None = None) -> float | None:
    if raw == "" and default is not None:
        return default
    if THOUSANDS.fullmatch(raw):                       # 1,234,567 or 12,34,567 (Indian grouping)
        raw = raw.replace(",", "")
    try:
        v = float(raw)
    except ValueError:
        errors.append(f"{where}: {field} {raw!r} is not a number")
        return None
    if not math.isfinite(v) or (positive and v <= 0) or (lo is not None and v < lo) or (hi is not None and v > hi):
        rng = "greater than 0" if positive else f"between {lo:g} and {hi:g}" if hi is not None else f"at least {lo:g}"
        errors.append(f"{where}: {field} {raw!r} must be {rng}")
        return None
    return v


def parse(areas_csv: str, roads_csv: str, name: str = "Imported network") -> Network:
    errors: list[str] = []
    area_header: set[str] = set()
    area_rows = _rows(areas_csv, "areas.csv", AREA_ALIASES, ["id", "population", "risk"], errors, raw=area_header)
    road_rows = _rows(roads_csv, "roads.csv", ROAD_ALIASES, ["from", "to", "distance_km", "capacity"], errors,
                      allow_empty=True)      # a network may have no roads (e.g. islands only)
    areas: dict[str, Area] = {}
    warehouses: list[str] = []
    has_xy = area_rows and all(r.get("x", "") != "" and r.get("y", "") != "" for _, r in area_rows)
    for k, (line, r) in enumerate(area_rows):
        where = f"areas.csv line {line}"
        aid = r["id"]
        if not aid:
            errors.append(f"{where}: id is empty")
            continue
        if aid in areas:
            errors.append(f"{where}: id {aid!r} is used twice")
            continue
        pop = _number(r["population"], where, "population", errors, positive=True)
        risk = _number(r["risk"], where, "risk", errors, 0, 1)
        doses = _number(r.get("doses_required", ""), where, "doses_required", errors, lo=0,
                        default=round(0.02 * pop / 1000) if pop else 0)
        x = _number(r.get("x", ""), where, "x", errors, default=float(k % 8) * 10)
        y = _number(r.get("y", ""), where, "y", errors, default=float(k // 8) * 10)
        if None in (pop, risk, doses, x, y):
            continue
        areas[aid] = Area(aid, r.get("name") or aid, int(round(pop)), risk, int(round(doses)), x, y)
        if r.get("warehouse", "").lower() in TRUE:
            warehouses.append(aid)
    roads: list[Road] = []
    listed = {r["id"] for _, r in area_rows}            # ids in areas.csv, even rows with errors
    for line, r in road_rows:
        where = f"roads.csv line {line}"
        u, v = r["from"], r["to"]
        bad = [e for e in (u, v) if e not in listed]
        if area_rows and bad:
            errors.append(f"{where}: unknown area {', '.join(repr(b) for b in bad)}")
            continue
        if u not in areas or v not in areas:            # its area row has an error, already reported
            continue
        if u == v:
            errors.append(f"{where}: a road cannot start and end at {u!r}")
            continue
        dist = _number(r["distance_km"], where, "distance_km", errors, lo=0)
        cap = _number(r["capacity"], where, "capacity", errors, lo=0)
        if dist is not None and cap is not None:
            roads.append(Road(u, v, dist, cap))
    if len(errors) > MAX_ERRORS:
        errors = errors[:MAX_ERRORS] + [f"... and {len(errors) - MAX_ERRORS} more problems"]
    if errors:
        raise CSVImportError(errors)
    if not warehouses:
        warehouses = [max(areas.values(), key=lambda a: a.population).id]
    # a real map only when the file says so (lon/lat columns): guessing from the numbers turned
    # schematic networks whose x/y happen to fall within +-180/+-90 into world maps
    geo = has_xy and bool(area_header & GEO_LON) and bool(area_header & GEO_LAT)
    if geo and not all(-180 <= a.x <= 180 and -90 <= a.y <= 90 for a in areas.values()):
        raise CSVImportError(["areas.csv: lon must be between -180 and 180 and lat between -90 and 90"])
    return Network(areas, roads, warehouses, name, geo=geo)


def to_csv(net: Network) -> dict[str, str]:
    """The reverse: a network as two CSV texts (used for the downloadable template)."""
    a, r = io.StringIO(), io.StringIO()
    wa, wr = csv.writer(a, lineterminator="\n"), csv.writer(r, lineterminator="\n")
    # lon/lat headers keep the "real map" setting through an export and re-import
    wa.writerow(["id", "name", "population", "risk", "doses_required"] + (["lon", "lat"] if net.geo else ["x", "y"])
                + ["warehouse"])
    for ar in net.areas.values():
        wa.writerow([ar.id, ar.name, ar.population, ar.risk, ar.doses_required, ar.x, ar.y,
                     "yes" if ar.id in net.warehouses else ""])
    wr.writerow(["from", "to", "distance_km", "capacity"])
    for rd in net.roads:
        wr.writerow([rd.u, rd.v, rd.distance_km, rd.capacity])
    return {"areas_csv": a.getvalue(), "roads_csv": r.getvalue()}
