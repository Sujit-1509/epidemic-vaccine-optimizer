"""One test per bug found in the full-codebase bug hunt. Each failed before its fix."""
import copy
import json

import pytest
from fastapi.testclient import TestClient

import server
from core import csv_import
from core.generator import random_network
from server import app

client = TestClient(app, raise_server_exceptions=False)

NET = {"name": "t", "warehouses": ["W"], "areas": [
    {"id": "W", "name": "W", "population": 100_000, "risk": 0.5, "doses_required": 0, "x": 0, "y": 0},
    {"id": "A", "name": "A", "population": 100_000, "risk": 0.5, "doses_required": 2, "x": 1, "y": 1},
    {"id": "B", "name": "B", "population": 100_000, "risk": 0.5, "doses_required": 3, "x": 2, "y": 2}],
    "roads": [{"u": "W", "v": "A", "distance_km": 10, "capacity": 5}, {"u": "A", "v": "B", "distance_km": 10, "capacity": 5}]}


def net_with(area_index=1, **changes):
    n = copy.deepcopy(NET)
    n["areas"][area_index].update(changes)
    return n


# 1. fractional doses crashed the knapsack table with a 500
def test_fractional_doses_rejected_with_400():
    res = client.post("/api/lab", json={"network": net_with(doses_required=2.5), "lab": {"supply": 5}})
    assert res.status_code == 400
    assert "whole number" in res.json()["detail"]
    assert client.post("/api/lab", json={"network": NET, "lab": {"supply": 5}}).status_code == 200


# 2. CSV export + import turned schematic networks into world maps
@pytest.mark.parametrize("seed", range(1, 21))
def test_csv_round_trip_keeps_schematic_networks_schematic(seed):
    net = random_network(8, seed=seed)
    assert not net.geo
    assert csv_import.parse(**csv_import.to_csv(net)).geo is False


def test_csv_geo_only_from_lon_lat_columns():
    roads = "from,to,distance_km,capacity\nA,B,5,5\n"
    xy = csv_import.parse("id,population,risk,x,y\nA,1000,0.5,73.8,18.5\nB,1000,0.5,73.9,18.6\n", roads)
    lonlat = csv_import.parse("id,population,risk,lon,lat\nA,1000,0.5,73.8,18.5\nB,1000,0.5,73.9,18.6\n", roads)
    assert xy.geo is False and lonlat.geo is True
    with pytest.raises(csv_import.CSVImportError):
        csv_import.parse("id,population,risk,lon,lat\nA,1000,0.5,73.8,118.5\nB,1000,0.5,73.9,18.6\n", roads)


# 4. an infinite coordinate crashed the response with an unhandled 500
@pytest.mark.parametrize("token", ["1e999", "NaN", "-Infinity"])
def test_non_finite_coordinates_rejected(token):
    body = json.dumps({"network": net_with(x=12345.0)}).replace("12345.0", token)
    res = client.post("/api/network", content=body, headers={"Content-Type": "application/json"})
    assert res.status_code == 400
    assert "x" in res.json()["detail"]


# 5 and 9. ids and names that could inject HTML, or break CSS selectors, are rejected
@pytest.mark.parametrize("field, value", [("name", "<img src=x onerror=alert(1)>"), ("name", "a>b"),
                                          ("id", 'A"1'), ("id", "A'1"), ("id", "A<1"), ("id", "A&1"), ("name", "")])
def test_unsafe_ids_and_names_rejected(field, value):
    n = net_with(**{field: value})
    if field == "id":                                   # keep roads pointing at the renamed area
        for r in n["roads"]:
            r["u"], r["v"] = (value if r["u"] == "A" else r["u"]), (value if r["v"] == "A" else r["v"])
    assert client.post("/api/network", json={"network": n}).status_code == 400


def test_unsafe_network_name_and_csv_names_rejected():
    n = copy.deepcopy(NET)
    n["name"] = "<script>"
    assert client.post("/api/network", json={"network": n}).status_code == 400
    res = client.post("/api/import/csv", json={
        "areas_csv": "id,name,population,risk\nA,<b>x</b>,1000,0.5\nB,ok,1000,0.5\n",
        "roads_csv": "from,to,distance_km,capacity\nA,B,1,1\n"})
    assert res.status_code == 400


def test_ordinary_punctuation_still_allowed():
    n = net_with(name="Jammu & Kashmir (North) - \"Zone 1\"")
    assert client.post("/api/network", json={"network": n}).status_code == 200


# 6. a seed or start that is not a string gave a 500
def test_non_string_seed_and_start_rejected():
    assert client.post("/api/lab", json={"dataset": "small_city", "lab": {"seed": ["A"]}}).status_code == 400
    assert client.post("/api/trace", json={"dataset": "small_city", "algorithm": "bfs", "start": ["A"]}).status_code == 400
    assert client.post("/api/trace", json={"dataset": "small_city", "algorithm": "bfs", "start": 5}).status_code == 400


# 7. a network missing a field was reported as "404 Unknown dataset"
@pytest.mark.parametrize("missing", ["roads", "areas"])
def test_network_missing_field_is_400(missing):
    n = copy.deepcopy(NET)
    n.pop(missing)
    res = client.post("/api/run", json={"network": n})
    assert res.status_code == 400
    assert f"missing the field '{missing}'" in res.json()["detail"]
    assert client.post("/api/run", json={"dataset": "no_such_dataset"}).status_code == 404   # real unknown dataset


# 8. an empty scenario name was only rejected after the full analysis had run
def test_scenario_name_checked_before_analysis(monkeypatch, tmp_path):
    monkeypatch.setenv("EPIROUTE_DB", str(tmp_path / "s.db"))
    calls = []
    monkeypatch.setattr(server, "run", lambda payload: calls.append(payload) or {})
    res = client.post("/api/scenarios", json={"name": "   ", "request": {"dataset": "small_city"}})
    assert res.status_code == 400 and calls == []
