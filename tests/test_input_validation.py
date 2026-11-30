"""Bad input must get a 400 with a clear message, never a hang, a crash or nonsense results."""
import pytest
from fastapi.testclient import TestClient

from core.epidemic import build_model
from core.logistics import delivery_profile, plan_campaign
from core.models import Area, Network, Road
from core.scenario import Scenario
from server import app

client = TestClient(app)


def area(aid, population=100_000, risk=0.5, doses_required=5):
    return {"id": aid, "name": aid, "population": population, "risk": risk,
            "doses_required": doses_required, "x": 0, "y": 0}


def road(u, v, distance_km=10, capacity=5):
    return {"u": u, "v": v, "distance_km": distance_km, "capacity": capacity}


def network(areas=None, roads=None, warehouses=("W",)):
    return {"name": "t", "warehouses": list(warehouses),
            "areas": areas or [area("W"), area("B"), area("C")],
            "roads": roads if roads is not None else [road("W", "B"), road("B", "C")]}


def run(net, scenario=None):
    return client.post("/api/run", json={"network": net, "scenario": scenario or {}})


@pytest.mark.parametrize("bad_road", [road("W", "B", distance_km=-1), road("W", "B", capacity=-3)])
def test_negative_road_values_rejected(bad_road):
    # a negative distance used to be a negative cycle: Dijkstra and min-cost flow never finished
    res = run(network(roads=[bad_road, road("B", "C")]))
    assert res.status_code == 400


@pytest.mark.parametrize("field, value", [
    ("population", 0), ("population", -5000), ("population", "100"),
    ("risk", 1.5), ("risk", -0.1), ("doses_required", -1),
])
def test_bad_area_values_rejected(field, value):
    res = run(network(areas=[area("W"), area("B", **{field: value}), area("C")]))
    assert res.status_code == 400
    assert field in res.json()["detail"]


def test_road_count_capped():
    res = run(network(roads=[road("W", "B")] * 1000))
    assert res.status_code == 400


def test_seed_never_exceeds_population():
    areas = {"W": Area("W", "W", 100_000, 0.5, 1), "B": Area("B", "B", 10, 0.5, 1)}
    net = Network(areas, [Road("W", "B", 10, 5)], ["W"])
    model = build_model(net, Scenario(seeds=["B"]))
    assert (model.I0 <= model.pop).all()


def test_string_seed_is_one_area_not_characters():
    areas = [area("A"), area("B"), area("AB")]
    res = run(network(areas, [road("A", "B"), road("B", "AB")], ["A"]), {"seeds": "AB"})
    assert res.status_code == 200
    assert res.json()["scenario"]["seeds"] == ["AB"]


@pytest.mark.parametrize("seeds", [5, [["B"]], [1, 2]])
def test_bad_seeds_rejected(seeds):
    assert run(network(), {"seeds": seeds}).status_code == 400


def test_depot_vaccinates_locally_without_using_road_capacity():
    # depot W has one narrow road; its own doses should not wait behind that road's capacity
    areas = {"W": Area("W", "W", 2_000_000, 0.5, 1), "B": Area("B", "B", 100_000, 0.5, 1)}
    net = Network(areas, [Road("W", "B", 10, 1)], ["W"])
    sc = Scenario(seeds=["B"])
    prof = delivery_profile(net, sc)          # W can vaccinate 24 units/day itself
    camp = plan_campaign(net, sc, {"W": 50.0}, {"W": 1.0}, 160, prof)
    assert camp["undelivered"] == {}
    assert camp["last_day"]["W"] <= 3


def test_doses_arriving_after_horizon_are_undelivered():
    areas = {"W": Area("W", "W", 100_000, 0.5, 1), "B": Area("B", "B", 100_000, 0.5, 1)}
    net = Network(areas, [Road("W", "B", 400, 2)], ["W"])
    sc = Scenario(seeds=["B"], speed_kmpd=20, horizon=30)   # 20-day drive
    camp = plan_campaign(net, sc, {"B": 30.0}, {"B": 1.0}, 30, delivery_profile(net, sc))
    assert all(d < 30 for d in camp["last_day"].values())
    given = camp["schedule"].sum() / 1000.0
    assert given + camp["undelivered"].get("B", 0.0) == pytest.approx(30.0)


@pytest.mark.parametrize("supply", [10**9, -5])
def test_lab_supply_clamped(supply):
    res = client.post("/api/lab", json={"dataset": "small_city", "lab": {"supply": supply}})
    assert res.status_code == 200
    body = res.json()
    assert 1 <= body["supply"] <= body["total_need"]


@pytest.mark.parametrize("lab", [{"seed": "nope"}, {"max_areas": "x"}, {"supply": "lots"}])
def test_bad_lab_params_rejected(lab):
    assert client.post("/api/lab", json={"dataset": "small_city", "lab": lab}).status_code == 400


def test_bad_benchmark_sizes_rejected():
    assert client.post("/api/benchmark", json={"sizes": ["x"]}).status_code == 400
