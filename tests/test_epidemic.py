import numpy as np

from core.epidemic import build_model, simulate
from core.scenario import Scenario


def model(net, **kw):
    sc = Scenario(seeds=[next(a for a in net.areas if a not in net.warehouses)], **kw)
    return build_model(net, sc)


def test_people_are_conserved(small_city):
    m = model(small_city, r0=2.0)
    h = simulate(m, 120, record=True)["hist"]
    assert (h["cum"][-1] <= m.pop + 1e-6).all()
    assert (h["I"] >= -1e-9).all() and (h["E"] >= -1e-9).all()


def test_no_seed_no_epidemic(small_city):
    m = build_model(small_city, Scenario(seeds=[]))
    assert simulate(m, 60)["infections"][0] == 0


def test_higher_r0_means_more_infections(small_city):
    low = simulate(model(small_city, r0=1.2), 160)["infections"][0]
    high = simulate(model(small_city, r0=3.0), 160)["infections"][0]
    assert high > low


def test_early_vaccination_reduces_infections(small_city):
    m = model(small_city, r0=1.8)
    V = len(m.ids)
    base = simulate(m, 160)["infections"][0]
    targets = (0.5 * m.pop)[None, :]
    got = simulate(m, 160, targets=targets, start=np.zeros(V), rate=0.1 * m.pop)["infections"][0]
    assert got < 0.7 * base


def test_late_vaccination_wastes_doses(small_city):
    m = model(small_city, r0=2.5)
    V = len(m.ids)
    targets = (0.5 * m.pop)[None, :]
    late = simulate(m, 160, targets=targets, start=np.full(V, 90), rate=0.1 * m.pop)
    early = simulate(m, 160, targets=targets, start=np.zeros(V), rate=0.1 * m.pop)
    assert late["wasted"][0] > early["wasted"][0]
    assert late["infections"][0] > early["infections"][0]


def test_batch_matches_single(small_city):
    m = model(small_city)
    V = len(m.ids)
    t = np.stack([np.zeros(V), 0.3 * m.pop])
    kw = dict(start=np.zeros(V), rate=0.05 * m.pop)
    both = simulate(m, 100, targets=t, **kw)["infections"]
    one = simulate(m, 100, targets=t[1:2], **kw)["infections"]
    assert np.isclose(both[1], one[0])


def test_closing_all_roads_stops_spread_between_areas(small_city):
    m = model(small_city, r0=2.0)
    iso = m.with_closures({(r.u, r.v) for r in small_city.roads})
    res = simulate(iso, 160, record=True)
    seed = int(np.argmax(m.I0))
    assert np.delete(res["hist"]["cum"][-1], seed).sum() == 0
