from itertools import combinations

from fastapi.testclient import TestClient

from core.containment import cordon
from core.models import Area, Network, Road
from core.scenario import Scenario
from server import app


def test_cordon_equals_brute_force_min_cut():
    areas = {c: Area(c, c, 10_000 * (i + 1), 0.5, 1) for i, c in enumerate("SABCDE")}
    roads = [Road("S", "A", 1, 7), Road("S", "B", 1, 3), Road("A", "C", 1, 4), Road("B", "C", 1, 6),
             Road("C", "D", 1, 5), Road("D", "E", 1, 2), Road("B", "E", 1, 9)]
    net = Network(areas, roads, ["S"])
    sc = Scenario(seeds=["S"], protect_value=1.0)
    res = cordon(net, sc, ["S"])

    mean_pop = sum(a.population for a in areas.values()) / len(areas)
    caps = sorted(r.capacity for r in roads)
    typical = caps[len(caps) // 2]
    value = {a: typical * areas[a].population / mean_pop * (0.5 + areas[a].risk) for a in areas}

    def cost(side):
        c = sum(r.capacity for r in roads if (r.u in side) != (r.v in side))
        return c + sum(value[a] for a in side if a != "S")   # sacrificed areas lose their protection value

    others = [a for a in areas if a != "S"]
    best = min(cost({"S", *sub}) for k in range(len(others) + 1) for sub in combinations(others, k))
    assert abs(res["cut_value"] - best) < 1e-6
    assert abs(cost(set(res["contained"])) - best) < 1e-6


client = TestClient(app)


def test_api_datasets_and_run():
    ds = client.get("/api/datasets").json()
    assert {d["id"] for d in ds} >= {"small_city", "maharashtra_districts", "large_region"}
    r = client.post("/api/run", json={"dataset": "small_city", "scenario": {"seeds": ["A"], "budget_pct": 0.25}})
    assert r.status_code == 200
    out = r.json()
    assert [p["id"] for p in out["policies"]] == ["none", "proportional", "risk_first", "burden_first", "optimized"]
    assert out["policies"][-1]["metrics"]["infections"] < out["policies"][0]["metrics"]["infections"]
    assert len(out["policies"][0]["frames"]["infected"][0]) == len(out["areas"])


def test_api_rejects_bad_input():
    assert client.post("/api/run", json={"dataset": "nope"}).status_code == 404
    bad = {"network": {"areas": [{"id": "a", "name": "a", "population": 1, "risk": 0.1, "doses_required": 1}],
                       "roads": []}}
    assert client.post("/api/run", json=bad).status_code == 400


def test_api_lab_and_generate():
    lab = client.post("/api/lab", json={"dataset": "small_city", "lab": {"supply_ratio": 0.5}}).json()
    dp = next(a for a in lab["allocation"] if "Dynamic" in a["method"])
    greedy = next(a for a in lab["allocation"] if a["method"] == "Greedy (0/1)")
    assert dp["value"] >= greedy["value"]
    gen = client.post("/api/run", json={"generate": {"n": 20, "seed": 3}, "scenario": {}})
    assert gen.status_code == 200 and len(gen.json()["areas"]) == 20
