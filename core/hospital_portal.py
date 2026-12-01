"""Hospital Portal backend: authentication, hospital data entry, and live sync to dataset."""
from __future__ import annotations

import json
import math
import secrets
from datetime import datetime, timezone
from pathlib import Path

DATA_PATH = Path(__file__).resolve().parents[1] / "data" / "hospital_surveillance_network.json"

# Demo credentials for existing hospitals + runtime registrations
HOSPITAL_ACCOUNTS: dict[str, dict] = {
    "KEM_MUM": {"pin": "kem123", "role": "Hospital Admin"},
    "SGH_PUN": {"pin": "sgh123", "role": "Depot & Hospital Admin"},
    "AIIMS_NAG": {"pin": "aiims123", "role": "Depot & Hospital Admin"},
    "JJ_MUM": {"pin": "jj123", "role": "Hospital Admin"},
    "CIV_THA": {"pin": "thane123", "role": "Hospital Admin"},
}
SESSIONS: dict[str, str] = {}       # token -> hospital_id
SUBMISSION_LOG: list[dict] = []


def _load_network() -> dict:
    return json.loads(DATA_PATH.read_text(encoding="utf-8"))


def _save_network(data: dict) -> None:
    DATA_PATH.write_text(json.dumps(data, indent=2), encoding="utf-8")


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return max(5.0, round(2 * r * math.asin(math.sqrt(a)), 1))


def list_accounts() -> list[dict]:
    net = _load_network()
    by_id = {a["id"]: a["name"] for a in net["areas"]}
    return [{"id": hid, "name": by_id.get(hid, hid), "pin_hint": info["pin"]}
            for hid, info in HOSPITAL_ACCOUNTS.items()]


def login(hospital_id: str, pin: str) -> dict:
    hid = (hospital_id or "").strip().upper()
    if not hid or not pin:
        raise ValueError("Hospital ID and password/PIN are required")
    net = _load_network()
    by_id = {a["id"]: a for a in net["areas"]}
    acct = HOSPITAL_ACCOUNTS.get(hid)
    if acct:
        if acct["pin"] != pin:
            raise ValueError("Invalid password/PIN for this hospital")
    elif hid in by_id and pin == "hosp123":
        HOSPITAL_ACCOUNTS[hid] = {"pin": pin, "role": "Hospital Admin"}
    else:
        raise ValueError("Unknown Hospital ID or incorrect password")
    token = secrets.token_urlsafe(24)
    SESSIONS[token] = hid
    return {"token": token, "hospital_id": hid, "hospital": by_id.get(hid), "warehouses": net.get("warehouses", [])}


def register(hospital_id: str, pin: str, name: str) -> dict:
    hid = "".join(c for c in (hospital_id or "").strip().upper() if c.isalnum() or c in "_-")
    if len(hid) < 3:
        raise ValueError("Hospital ID must be at least 3 alphanumeric characters")
    if len(pin or "") < 4:
        raise ValueError("Password/PIN must be at least 4 characters")
    if hid in HOSPITAL_ACCOUNTS:
        raise ValueError(f"Hospital ID {hid} is already registered")
    HOSPITAL_ACCOUNTS[hid] = {"pin": pin, "role": "Hospital Admin"}
    token = secrets.token_urlsafe(24)
    SESSIONS[token] = hid
    return {"token": token, "hospital_id": hid, "name": (name or hid).strip(), "hospital": None}


def require_hospital(token: str | None) -> str:
    if not token or token not in SESSIONS:
        raise PermissionError("Please log in as a hospital first")
    return SESSIONS[token]


def submit_hospital_data(token: str | None, payload: dict) -> dict:
    hid = require_hospital(token)
    net = _load_network()
    areas = net["areas"]
    existing = next((a for a in areas if a["id"] == hid), None)

    name = str(payload.get("name") or (existing["name"] if existing else hid)).strip()
    pop = max(1000, int(payload.get("population", existing["population"] if existing else 500000)))
    beds = max(0, int(payload.get("beds", existing.get("beds", 500) if existing else 500)))
    icu_beds = max(0, int(payload.get("icu_beds", existing.get("icu_beds", 50) if existing else 50)))
    active_cases = max(0, int(payload.get("active_cases", existing.get("active_cases", 50) if existing else 50)))
    risk = min(0.99, max(0.05, float(payload.get("risk", existing["risk"] if existing else 0.5))))
    lat = float(payload.get("y", payload.get("lat", existing["y"] if existing else 19.07)))
    lon = float(payload.get("x", payload.get("lon", existing["x"] if existing else 72.88)))
    is_depot = bool(payload.get("is_depot", hid in net.get("warehouses", [])))
    doses_req = 0 if is_depot else max(10, int(payload.get("doses_required", round(pop * 0.02 / 1000))))

    record = {
        "id": hid,
        "name": name,
        "population": pop,
        "risk": round(risk, 3),
        "doses_required": doses_req,
        "beds": beds,
        "icu_beds": icu_beds,
        "active_cases": active_cases,
        "x": round(lon, 4),
        "y": round(lat, 4),
    }

    if existing:
        idx = areas.index(existing)
        areas[idx] = record
    else:
        # Connect new hospital to 2 nearest existing hospitals
        dists = sorted(
            [(_haversine_km(lat, lon, a["y"], a["x"]), a) for a in areas],
            key=lambda t: t[0],
        )
        areas.append(record)
        for d_km, nbr in dists[:2]:
            cap = max(50, min(200, round((pop + nbr["population"]) / 120000)))
            net["roads"].append({"u": hid, "v": nbr["id"], "distance_km": d_km, "capacity": cap})

    warehouses = set(net.get("warehouses", []))
    if is_depot:
        warehouses.add(hid)
    else:
        warehouses.discard(hid)
    if warehouses:
        net["warehouses"] = list(warehouses)
    net["name"] = f"Hospital Surveillance Network ({len(areas)} Hospitals)"
    _save_network(net)

    SUBMISSION_LOG.insert(0, {
        "hospital_id": hid,
        "name": name,
        "beds": beds,
        "icu_beds": icu_beds,
        "active_cases": active_cases,
        "risk": record["risk"],
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
    })
    del SUBMISSION_LOG[25:]
    return {"saved": record, "warehouses": net["warehouses"], "total_hospitals": len(areas), "submissions": SUBMISSION_LOG}


def registry_summary() -> dict:
    net = _load_network()
    return {
        "network_name": net.get("name"),
        "warehouses": net.get("warehouses", []),
        "hospitals": net.get("areas", []),
        "submissions": SUBMISSION_LOG,
    }
