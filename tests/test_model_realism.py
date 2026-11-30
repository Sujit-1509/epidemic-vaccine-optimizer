import numpy as np
import pytest

from core import calibration, groups, hospital, uncertainty, vaccines
from core.epidemic import build_model, simulate
from core.logistics import delivery_profile, plan_campaign
from core.models import Area, Network, Road
from core.optimizer import baseline_policy
from core.scenario import Scenario
from core.service import default_seed


@pytest.fixture
def setup(maharashtra):
    sc = Scenario.from_dict({"seeds": [default_seed(maharashtra)]})
    model = build_model(maharashtra, sc)
    prof = delivery_profile(maharashtra, sc)
    alloc = baseline_policy("proportional", model, prof["depots"])["alloc"]
    ids = list(maharashtra.areas)
    camp = plan_campaign(maharashtra, sc, {ids[i]: float(v) for i, v in enumerate(alloc) if v > 0},
                         {}, sc.horizon, prof)
    return maharashtra, sc, model, prof, camp


# ------------------------------------------------------------------ Monte Carlo
def test_no_spread_no_noise_reproduces_deterministic_run(setup):
    net, sc, model, prof, camp = setup
    det = float(simulate(model, sc.horizon, schedule=camp["schedule"])["infections"][0])
    res = uncertainty.ensemble(model, {"x": camp["schedule"]}, sc.horizon, runs=5, spread=0.0, noise=False)
    for q in ("p10", "p50", "p90"):
        assert res["policies"]["x"]["infections"][q] == pytest.approx(det, rel=1e-9)


def test_noise_is_centred_on_expected_value(setup):
    net, sc, model, prof, camp = setup
    det = float(simulate(model, sc.horizon, schedule=camp["schedule"])["infections"][0])
    res = uncertainty.ensemble(model, {"x": camp["schedule"]}, sc.horizon, runs=40, spread=0.0, noise=True)
    assert res["policies"]["x"]["infections"]["p50"] == pytest.approx(det, rel=0.1)


def test_spread_widens_band_and_is_reproducible(setup):
    net, sc, model, prof, camp = setup
    a = uncertainty.ensemble(model, {"x": camp["schedule"]}, sc.horizon, runs=30, seed=3)
    b = uncertainty.ensemble(model, {"x": camp["schedule"]}, sc.horizon, runs=30, seed=3)
    inf = a["policies"]["x"]["infections"]
    assert inf["p10"] < inf["p50"] < inf["p90"]
    assert a == b


def test_common_random_numbers_identical_policies_tie(setup):
    net, sc, model, prof, camp = setup
    res = uncertainty.ensemble(model, {"optimized": camp["schedule"], "proportional": camp["schedule"]},
                               sc.horizon, runs=20)
    assert res["comparison"]["win_share"] == 0.0
    assert res["comparison"]["averted"]["p50"] == 0.0


# ------------------------------------------------------------------ hospital
def test_hospital_demand_impulse():
    p = hospital.HospitalParams(hosp_rate=0.1, onset_days=3, stay_days=4, icu_share=0.5)
    new = np.zeros((15, 1))
    new[0, 0] = 1000
    beds, icu = hospital.demand(new, p)
    assert list(beds[:, 0]) == [0, 0, 0, 100, 100, 100, 100] + [0] * 8
    assert icu[4, 0] == 50


def test_transfers_route_through_neighbours():
    areas = {a: Area(a, a, 1000, 0.5, 1) for a in "ABC"}
    net = Network(areas, [Road("A", "B", 100, 1), Road("B", "C", 100, 1)], ["A"])
    p = hospital.HospitalParams(transfer_km=150)
    res = hospital.transfers(net, {"A": 10}, {"B": 6, "C": 10}, p)
    assert res["moved"] == pytest.approx(10)
    p.transfer_km = 50
    assert hospital.transfers(net, {"A": 10}, {"B": 6, "C": 10}, p)["moved"] == 0


def test_hospital_analysis_capacity(setup):
    net, sc, model, prof, camp = setup
    res = simulate(model, sc.horizon, schedule=camp["schedule"], record=True)
    p = hospital.HospitalParams()
    out = hospital.analyse(net, model.pop, res["hist"]["new"], p)
    assert out["capacity"]["beds"] == pytest.approx(p.beds_per_1000 * model.pop.sum() / 1000)
    assert abs(out["peak_beds"] - max(out["curve"]["beds"])) < 1        # curve values are rounded
    beds, _ = hospital.demand(res["hist"]["new"], p)
    cap = p.beds_per_1000 * model.pop / 1000
    overflow = np.maximum(beds[out["peak_day"]] - cap, 0)
    tr = out["transfers_at_peak"]
    # every overflowing patient at the peak is either moved or reported unplaced (ignoring < 0.5)
    assert tr["moved"] + tr["unplaced"] == pytest.approx(overflow[overflow > 0.5].sum(), rel=1e-6, abs=1e-6)
    assert tr["moved"] <= np.maximum(cap - beds[out["peak_day"]], 0).sum() + 1e-6


def test_hospital_params_validated():
    with pytest.raises(ValueError):
        hospital.HospitalParams.from_dict({"hosp_rate": "lots"})
    assert hospital.HospitalParams.from_dict({"hosp_rate": 5}).hosp_rate == 1.0


# ------------------------------------------------------------------ priority groups
def test_groups_preserve_infections_and_baseline_ifr():
    pop = np.array([100_000.0, 50_000.0])
    inf = np.array([30_000.0, 10_000.0])
    rows = groups.compare(pop, inf, np.zeros(2), 0.9, 0.01, 0.85)
    for r in rows:
        assert sum(g["infections"] for g in r["groups"]) == pytest.approx(inf.sum())
        assert r["deaths"] == pytest.approx(0.01 * inf.sum())       # no vaccine: average IFR


def test_elderly_first_saves_most_lives_workers_first_protects_workers():
    pop = np.array([100_000.0])
    inf = np.array([30_000.0])
    vax = np.array([5_000.0])           # less than the 60+ group, so priorities matter
    rows = {r["strategy"]: r for r in groups.compare(pop, inf, vax, 0.9, 0.01, 0.85)}
    assert rows["elderly_first"]["deaths"] < rows["proportional"]["deaths"]
    worker_inf = {k: next(g["infections"] for g in r["groups"] if g["key"] == "workers") for k, r in rows.items()}
    assert worker_inf["workers_first"] < worker_inf["elderly_first"]


# ------------------------------------------------------------------ vaccine products
def test_ideal_single_dose_matches_default_simulation(setup):
    net, sc, model, prof, camp = setup
    ideal = vaccines.Product("ideal", "Ideal", 1, 0, sc.efficacy, sc.efficacy, 0.0, 10**6)
    a = vaccines.apply_product(camp["schedule"], [prof["lag"][i] for i in model.ids], ideal)
    got = simulate(model, sc.horizon, schedule=a["first"], efficacy=a["efficacy"])["infections"][0]
    assert got == pytest.approx(simulate(model, sc.horizon, schedule=camp["schedule"])["infections"][0])


def test_two_dose_reaches_half_as_many_people_and_cold_chain_spoils_remote(setup):
    net, sc, model, prof, camp = setup
    lag = [prof["lag"][i] for i in model.ids]
    mrna = next(p for p in vaccines.PRODUCTS if p.key == "two_mrna")
    a = vaccines.apply_product(camp["schedule"], lag, mrna)
    usable = camp["schedule"].sum() * (1 - mrna.wastage)
    assert a["people"] == pytest.approx((usable - a["spoiled"]) / 2)
    if any(lv is not None and lv > mrna.max_transit_days for lv in lag):
        assert a["spoiled"] > 0
    rows = vaccines.compare(model, camp["schedule"], lag, sc.horizon)
    assert all(r["averted"] >= -1e-6 for r in rows)


# ------------------------------------------------------------------ calibration
def test_calibration_recovers_known_r0(setup):
    net, sc, model, prof, camp = setup
    cases = calibration.synthetic_cases(model, r0=2.2, rho=0.3, days=70)
    fit = calibration.calibrate(model, cases)
    assert fit["r0"] == pytest.approx(2.2, abs=0.08)
    assert fit["rho"] == pytest.approx(0.3, abs=0.05)
    assert fit["evaluations"] < 30
    best_grid = min(fit["profile"], key=lambda r: r["sse"])["r0"]
    assert abs(best_grid - fit["r0"]) < (calibration.R0_RANGE[1] - calibration.R0_RANGE[0]) / 27 + 1e-9


@pytest.mark.parametrize("cases", [[1, 2, 3], [1, 2, -3, 4, 5, 6, 7], [1, 2, float("nan"), 4, 5, 6, 7]])
def test_calibration_rejects_bad_data(setup, cases):
    net, sc, model, prof, camp = setup
    with pytest.raises(ValueError):
        calibration.calibrate(model, cases)


# ------------------------------------------------------------------ manufacturer supply
def test_production_limits_cumulative_delivery():
    areas = {a: Area(a, a, 1_000_000, 0.5, 1) for a in "WBC"}
    net = Network(areas, [Road("W", "B", 1, 1000), Road("W", "C", 1, 1000)], ["W"])
    sc = Scenario(seeds=["B"], speed_kmpd=2000)                  # same-day delivery
    prof = delivery_profile(net, sc)
    targets = {"B": 200.0, "C": 200.0}
    full = plan_campaign(net, sc, targets, {}, 160, prof)
    slow = plan_campaign(net, sc, targets, {}, 160, prof, production=5.0, initial_stock=20.0)
    cum = np.cumsum(slow["schedule"].sum(axis=1)) / 1000.0
    assert all(cum[t] <= 20.0 + 5.0 * (t + 1) + 1e-6 for t in range(160))
    assert max(slow["last_day"].values()) > max(full["last_day"].values())
    assert slow["undelivered"] == {}
