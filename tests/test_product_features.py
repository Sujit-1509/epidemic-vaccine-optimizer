import pytest
from fastapi.testclient import TestClient

from conftest import ROOT
from core import csv_import
from core.models import Network
from core.traversal import dfs_components
from server import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    monkeypatch.setenv("EPIROUTE_DB", str(tmp_path / "scenarios.db"))


# ------------------------------------------------------------------ saved scenarios
def save(name, **scenario):
    res = client.post("/api/scenarios", json={"name": name, "request": {"dataset": "small_city", "scenario": scenario}})
    assert res.status_code == 200, res.text
    return res.json()


def test_save_list_get_delete():
    a = save("Baseline")
    b = save("High R0", r0=3.0)
    listed = client.get("/api/scenarios").json()
    assert [s["name"] for s in listed] == ["High R0", "Baseline"]              # newest first
    assert "request" not in listed[0]                                          # list stays light
    got = client.get(f"/api/scenarios/{a['id']}").json()
    assert got["request"]["dataset"] == "small_city"
    assert got["summary"]["policies"]["optimized"]["infections"] > 0
    assert client.delete(f"/api/scenarios/{b['id']}").status_code == 200
    assert client.get(f"/api/scenarios/{b['id']}").status_code == 404
    assert client.delete(f"/api/scenarios/{b['id']}").status_code == 404


def test_compare_marks_differences_and_best():
    a = save("Low R0", r0=1.5)
    b = save("High R0", r0=3.0)
    cmp = client.get(f"/api/scenarios/compare?ids={a['id']},{b['id']}").json()
    assert cmp["differing_settings"] == ["r0"]
    row = next(o for o in cmp["outcomes"] if o["policy"] == "optimized" and o["metric"] == "infections")
    assert row["values"][0] < row["values"][1]
    assert row["best"] == [True, False]


@pytest.mark.parametrize("payload", [{"name": "", "request": {"dataset": "small_city"}},
                                     {"name": "x" * 81, "request": {"dataset": "small_city"}},
                                     {"name": "ok", "request": "nope"}])
def test_save_rejects_bad_input(payload):
    assert client.post("/api/scenarios", json=payload).status_code == 400


@pytest.mark.parametrize("ids", ["1", "1,2,3,4,5", "a,b"])
def test_compare_rejects_bad_ids(ids):
    save("one")
    save("two")
    assert client.get(f"/api/scenarios/compare?ids={ids}").status_code == 400


# ------------------------------------------------------------------ CSV import / export
AREAS = """id,name,population,risk,doses_required,lon,lat,warehouse
W,Depot town,"120,000",0.2,0,73.8,18.5,yes
A,Alpha,80000,0.7,,73.9,18.6,
B,Beta,50000,0.4,3,74.0,18.4,
"""
ROADS = "from,to,distance_km,capacity\nW,A,20,10\nA,B,15,5\n"


def test_csv_import_builds_network():
    res = client.post("/api/import/csv", json={"areas_csv": AREAS, "roads_csv": ROADS, "name": "Test"})
    assert res.status_code == 200, res.text
    net = Network.from_dict(res.json()["network"])
    assert net.warehouses == ["W"] and net.geo
    assert net.areas["W"].population == 120_000                  # thousands separator handled
    assert net.areas["A"].doses_required == round(0.02 * 80_000 / 1000)   # default doses
    assert len(net.roads) == 2


def test_csv_import_reports_every_problem_with_line_numbers():
    areas = "id,population,risk\nA,abc,0.5\nA,1000,0.5\nB,1000,1.7\n"
    roads = "from,to,distance_km,capacity\nA,Z,5,5\nA,A,1,1\n"
    res = client.post("/api/import/csv", json={"areas_csv": areas, "roads_csv": roads})
    assert res.status_code == 400
    errors = res.json()["errors"]
    assert "areas.csv line 2: population 'abc' is not a number" in errors
    assert any("line 3" in e and "used twice" in e for e in errors) is False   # first A was invalid, so not a duplicate
    assert any("line 4: risk '1.7' must be between 0 and 1" in e for e in errors)
    assert any("roads.csv line 2: unknown area 'Z'" in e for e in errors)
    assert any("roads.csv line 3" in e for e in errors)


def test_csv_import_missing_columns():
    res = client.post("/api/import/csv", json={"areas_csv": "id,name\nA,a\n", "roads_csv": "a,b\n"})
    assert res.status_code == 400
    errors = res.json()["errors"]
    assert any("missing column(s) population, risk" in e for e in errors)
    assert any("roads.csv: missing column(s)" in e for e in errors)


@pytest.mark.parametrize("dataset", ["small_city", "kerala_districts", "india_states"])
def test_csv_export_import_round_trip(dataset):
    exported = client.post("/api/export/csv", json={"dataset": dataset}).json()
    back = csv_import.parse(exported["areas_csv"], exported["roads_csv"])
    orig = Network.from_json(ROOT / "data" / f"{dataset}.json")
    assert {a.id: (a.population, a.risk, a.doses_required) for a in back.areas.values()} == \
           {a.id: (a.population, a.risk, a.doses_required) for a in orig.areas.values()}
    assert len(back.roads) == len(orig.roads) and sorted(back.warehouses) == sorted(orig.warehouses)


def test_csv_semicolon_and_aliases():
    areas = "District;Pop;Risk;Lat;Lon;Depot\nX;1000;0.5;18.5;73.8;yes\nY;2000;0.4;18.6;73.9;\n"
    roads = "source;target;km;cap\nX;Y;12;4\n"
    net = csv_import.parse(areas.replace("District", "id"), roads)
    assert set(net.areas) == {"X", "Y"} and net.warehouses == ["X"] and net.areas["X"].y == 18.5


# ------------------------------------------------------------------ new datasets
@pytest.mark.parametrize("dataset, n, islands", [("maharashtra_all_districts", 36, set()),
                                                 ("india_states", 36, {"AN", "LD"})])
def test_new_datasets(dataset, n, islands):
    net = Network.from_json(ROOT / "data" / f"{dataset}.json")
    assert len(net.areas) == n and net.geo
    comps = dfs_components(net)
    assert {c[0] for c in comps if len(c) == 1} == islands     # only islands are cut off
    assert max(len(c) for c in comps) == n - len(islands)
    res = client.post("/api/run", json={"dataset": dataset})
    assert res.status_code == 200


def test_india_population_close_to_census():
    net = Network.from_json(ROOT / "data" / "india_states.json")
    assert sum(a.population for a in net.areas.values()) == pytest.approx(1_210_854_977, rel=0.01)


# ------------------------------------------------------------------ report page
def test_report_page_served():
    assert client.get("/report").status_code == 200
    assert client.head("/report").status_code == 200
