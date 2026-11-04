import numpy as np
import pytest

from core.epidemic import build_model, simulate
from core.logistics import delivery_profile, plan_campaign
from core.optimizer import baseline_policy, budget_units, caps_units, optimize, waterfill
from core.scenario import Scenario


@pytest.fixture
def setup(maharashtra):
    sc = Scenario(seeds=["MUM"], r0=1.8, budget_pct=0.25)
    return maharashtra, sc, build_model(maharashtra, sc), delivery_profile(maharashtra, sc)


def test_waterfill_respects_caps_and_budget():
    a = waterfill(np.array([1.0, 1.0, 1.0]), np.array([1.0, 10.0, 10.0]), 9.0)
    assert a[0] == 1.0 and abs(a.sum() - 9.0) < 1e-9 and (a <= np.array([1, 10, 10])).all()


def test_policies_stay_within_budget_and_caps(setup):
    net, sc, m, prof = setup
    caps = caps_units(m)
    for kind in ("proportional", "risk_first", "burden_first"):
        p = baseline_policy(kind, m, prof["depots"])
        assert p["alloc"].sum() <= budget_units(m) + 1e-6
        assert (p["alloc"] <= caps + 1e-6).all()
    o = optimize(m, prof, sc.horizon)
    assert o["alloc"].sum() <= budget_units(m) + 1e-6
    assert (o["alloc"] <= caps + 1e-6).all()


def _final(net, sc, m, prof, p):
    ids = m.ids
    camp = plan_campaign(net, sc, {ids[i]: float(v) for i, v in enumerate(p["alloc"])},
                         {ids[i]: float(v) for i, v in enumerate(p["urgency"])}, sc.horizon, prof)
    return simulate(m, sc.horizon, schedule=camp["schedule"])["infections"][0]


def test_optimizer_beats_every_baseline_end_to_end(setup):
    net, sc, m, prof = setup
    opt = _final(net, sc, m, prof, optimize(m, prof, sc.horizon))
    for kind in ("proportional", "risk_first", "burden_first"):
        assert opt < _final(net, sc, m, prof, baseline_policy(kind, m, prof["depots"]))
    assert opt < 0.7 * simulate(m, sc.horizon)["infections"][0]


def test_campaign_respects_road_capacity_and_budget(setup):
    net, sc, m, prof = setup
    p = baseline_policy("proportional", m, prof["depots"])
    ids = m.ids
    targets = {ids[i]: float(v) for i, v in enumerate(p["alloc"]) if v > 0}
    camp = plan_campaign(net, sc, targets, {}, sc.horizon, prof)
    cap = {}
    for r in net.roads:
        cap[(r.u, r.v)] = cap[(r.v, r.u)] = r.capacity
    for ph in camp["phases"]:
        for f in ph["flows"]:
            assert f["flow"] <= cap[(f["from"], f["to"])] + 1e-6
    assert camp["schedule"].sum() / 1000 <= sum(targets.values()) + 1e-6
    assert not camp["undelivered"]


def test_unreachable_areas_get_no_doses(small_city):
    sc = Scenario(seeds=["A"], budget_pct=0.3)
    m = build_model(small_city, sc)
    prof = delivery_profile(small_city, sc)
    assert prof["lag"]["G"] is None
    o = optimize(m, prof, sc.horizon)
    assert o["alloc"][m.index["G"]] == 0 and o["alloc"][m.index["H"]] == 0
