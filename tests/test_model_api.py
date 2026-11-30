import pytest
from fastapi.testclient import TestClient

from server import app

client = TestClient(app)


def test_model_endpoint_returns_every_section():
    res = client.post("/api/model", json={"dataset": "kerala_districts", "model": {"runs": 20}})
    assert res.status_code == 200
    body = res.json()
    assert set(body) >= {"uncertainty", "hospital", "groups", "vaccines", "supply"}
    assert body["uncertainty"]["runs"] == 20
    ids = {p["id"] for p in body["policies"]}
    assert set(body["uncertainty"]["policies"]) == ids == set(body["hospital"]["policies"])
    assert len(body["supply"]["rows"]) == 5
    # slower production can only delay the campaign
    days = [r["campaign_days"] for r in body["supply"]["rows"]]
    assert days == sorted(days)


@pytest.mark.parametrize("model", [{"runs": "many"}, {"hospital": {"beds_per_1000": "x"}}, {"spread": "wide"}])
def test_model_endpoint_rejects_bad_params(model):
    assert client.post("/api/model", json={"dataset": "small_city", "model": model}).status_code == 400


def test_calibrate_demo_recovers_truth():
    res = client.post("/api/calibrate", json={"dataset": "maharashtra_districts", "demo": {"r0": 2.4, "rho": 0.2}})
    assert res.status_code == 200
    body = res.json()
    assert body["r0"] == pytest.approx(2.4, abs=0.1)
    assert body["truth"] == {"r0": 2.4, "rho": 0.2}
    assert len(body["fitted"]) == len(body["cases"]) == body["days"]


def test_calibrate_with_uploaded_cases():
    demo = client.post("/api/calibrate", json={"dataset": "small_city", "demo": True}).json()
    res = client.post("/api/calibrate", json={"dataset": "small_city", "cases": demo["cases"]})
    assert res.status_code == 200
    assert res.json()["r0"] == pytest.approx(demo["r0"], abs=1e-6)


@pytest.mark.parametrize("payload", [{}, {"cases": "1,2,3"}, {"cases": [1, 2]}, {"cases": ["a"] * 10}])
def test_calibrate_rejects_bad_input(payload):
    assert client.post("/api/calibrate", json={"dataset": "small_city", **payload}).status_code == 400
