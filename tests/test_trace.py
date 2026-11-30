import pytest
from fastapi.testclient import TestClient

from core.knapsack_dp import knapsack_dp
from core.max_flow import vaccine_max_flow
from core.models import Network
from core.trace import ALGORITHMS, build_trace
from server import app

client = TestClient(app)


@pytest.mark.parametrize("algorithm", list(ALGORITHMS))
@pytest.mark.parametrize("dataset", ["small_city", "maharashtra_districts", "kerala_districts"])
def test_every_trace_builds(algorithm, dataset):
    res = client.post("/api/trace", json={"dataset": dataset, "algorithm": algorithm})
    assert res.status_code == 200
    body = res.json()
    assert len(body["steps"]) >= 2 and all(s["text"] for s in body["steps"])
    if body["kind"] == "graph":
        ids = {n["id"] for n in body["nodes"]}
        for s in body["steps"]:
            assert set(s["nodes"]) <= ids
            assert all(0 <= int(k) < len(body["edges"]) for k in s["edges"])


def test_bfs_trace_ends_with_true_levels(small_city):
    t = build_trace(small_city, "bfs", "WH")
    assert t["steps"][-1]["labels"] == {"WH": "0", "A": "1", "C": "1", "E": "1", "B": "2", "D": "2", "F": "2"}
    assert t["steps"][-1]["nodes"]["G"] == "unreached"


def test_max_flow_trace_total_matches_solver(maharashtra):
    t = build_trace(maharashtra, "max_flow")
    delivered = sum(float(v.split("/")[0]) for v in t["steps"][-1]["labels"].values())
    assert delivered == pytest.approx(vaccine_max_flow(maharashtra)["value"])


def test_knapsack_trace_table_is_the_dp(small_city):
    t = build_trace(small_city, "knapsack")
    from core.models import Item
    items = [Item(r["id"], r["weight"], r["value"]) for r in t["rows"]]
    assert t["table"][-1][-1] == round(knapsack_dp(items, t["capacity"]).value)
    assert len([s for s in t["steps"] if s["cell"]]) == len(items) * t["cols"] + 1


def test_bad_trace_requests_rejected():
    assert client.post("/api/trace", json={"algorithm": "quicksort"}).status_code == 400
    assert client.post("/api/trace", json={"algorithm": "bfs", "start": "nowhere"}).status_code == 400


def test_trace_on_network_without_roads():
    net = Network.from_dict({"areas": [{"id": "A", "name": "A", "population": 10, "risk": 0.5, "doses_required": 1},
                                       {"id": "B", "name": "B", "population": 10, "risk": 0.5, "doses_required": 1}],
                             "roads": [], "warehouses": ["A"]})
    for algorithm in ALGORITHMS:
        assert build_trace(net, algorithm)["steps"]
