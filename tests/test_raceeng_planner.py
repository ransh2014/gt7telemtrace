import itertools
import json
import time

import pytest
from _race_sim import laps

from gt7telem.raceeng import data, model, planner
from gt7telem.raceeng.planner import Rules


def make_model(comps, deg, fpl=4.0, kf=0.03, sigma=0.3):
    base = {"Medium": 90.0, "Soft": 89.0, "Hard": 91.0}
    names = [f"base:{c}" for c in comps] + [f"deg:{c}" for c in comps] + ["fuel"]
    cov = [[(0.02 if i == j else 0.0) * (1 if i < len(comps) else 0.01) for j in range(len(names))] for i in range(len(names))]
    return model.Model(sorted(comps), {c: base[c] for c in comps}, dict(zip(comps, deg)), kf if fpl else 0.0, fpl, sigma,
                       names, cov, {c: 20 for c in comps}, {c: 15 for c in comps})


def brute(m, r, n):
    """Least time over every split into stints and compounds."""
    best = None
    burn, start = m.fuel_per_lap, r.capacity if r.start_fuel is None else r.start_fuel
    res = r.reserve_laps * burn
    for k in range(1, n + 1):
        for cuts in itertools.combinations(range(1, n), k - 1):
            edges = (0, *cuts, n)
            lens = [b - a for a, b in zip(edges, edges[1:])]
            if k - 1 < r.mandatory_stops:
                continue
            for comps in itertools.product(m.compounds, repeat=k):
                if not set(r.required) <= set(comps):
                    continue
                total, fuel, age, ok = 0.0, start, 0, True
                for i, (c, L) in enumerate(zip(comps, lens)):
                    if i:
                        keep = comps[i - 1] == c and m.deg[c] == 0
                        load = max(fuel, burn * L + res) if burn else 0.0
                        total += r.pit_loss_s + (0 if keep else r.tyre_change_s)
                        if burn:
                            total += (load - fuel) / r.refuel_rate
                            fuel = load
                        age = 0
                    if burn and (fuel < burn * L + res - 1e-9 or fuel > r.capacity + 1e-9):
                        ok = False
                        break
                    for lap in range(L):
                        total += m.predict(c, age + lap, fuel - burn * (lap + 0.5) if burn else 0.0)
                    if burn:
                        fuel -= burn * L
                if ok and (best is None or total < best):
                    best = total
    return best


@pytest.mark.parametrize("comps,deg,fpl,mand,req,n,cap", [
    (["Medium"], [0.6], 12.0, 0, (), 10, 60),
    (["Medium"], [0.0], 12.0, 1, (), 9, 100),
    (["Medium"], [0.9], 0.0, 0, (), 10, 100),
    (["Medium"], [0.0], 0.0, 2, (), 8, 100),
    (["Hard", "Medium"], [0.2, 0.7], 14.0, 1, ("Hard", "Medium"), 8, 70),
    (["Hard", "Medium", "Soft"], [0.0, 0.0, 0.5], 9.0, 0, ("Soft",), 7, 40),
])
def test_search_matches_brute_force(comps, deg, fpl, mand, req, n, cap):
    m = make_model(comps, deg, fpl=fpl)
    r = Rules(laps=n, pit_loss_s=6.0, refuel_rate=8.0, tyre_change_s=2.0, mandatory_stops=mand, required=req,
              capacity=cap)
    p = planner.plan(m, r, sims=50)
    assert p.ok, p.msg
    assert p.strategies[0].total_s == pytest.approx(brute(m, r, n), abs=1e-4)
    for s in p.strategies:
        assert sum(x.laps for x in s.stints) == n and s.stops >= mand
        assert set(req) <= {x.compound for x in s.stints}


def test_fit_recovers_known_truth_and_separates_fuel():
    d = laps(n=60, stint=10, compounds=("Medium",), noise=0.1, loads=[100, 40, 70, 55, 90, 35])
    m = model.fit(d)
    assert m.fuel_separable
    assert m.deg["Medium"] == pytest.approx(0.08, abs=0.02)
    assert m.fuel_coef == pytest.approx(0.03, abs=0.006)
    assert m.fuel_per_lap == pytest.approx(3.0, abs=0.1)


def test_collinear_fuel_is_reported_not_invented():
    m = model.fit(laps(n=36, stint=12))
    assert not m.fuel_separable and m.fuel_coef == 0.0
    assert any("can't be separated" in n for n in m.notes)


def test_no_fuel_use_and_no_drop_off():
    m = model.fit(laps(n=30, stint=30, burn=0.0, deg={"Medium": 0.0}))
    assert m.fuel_per_lap == 0 and m.deg["Medium"] == 0.0
    p = planner.plan(m, Rules(laps=20))
    assert p.strategies[0].stops == 0 and len(p.strategies) == 1


def test_outliers_and_pit_laps_are_ignored():
    d = laps(n=40, stint=20, burn=0.0)
    for i in (7, 15, 30):
        d[i]["time_s"] += 25.0
    m = model.fit(d)
    assert m.deg["Medium"] == pytest.approx(0.08, abs=0.03)
    assert m.rejected >= 4


def test_required_compound_without_data_is_refused():
    p = planner.plan(model.fit(laps()), Rules(laps=20, required=("Soft",)))
    assert not p.ok and "Soft" in p.msg


def test_no_data_is_refused():
    assert not planner.plan(model.fit([]), Rules(laps=10)).ok


def test_timed_race_and_fixed_seed():
    m = model.fit(laps(n=48, stint=12, compounds=("Medium", "Hard", "Soft")))
    r = Rules(minutes=45, required=("Hard", "Medium"))
    a, b = planner.plan(m, r), planner.plan(m, r)
    assert a.ok and [s.win_prob for s in a.strategies] == [s.win_prob for s in b.strategies]
    assert sum(s.win_prob for s in a.strategies) == pytest.approx(1.0)
    best = a.strategies[0]
    assert best.total_s - best.stints[-1].lap_times[-1] < 45 * 60 + 2
    assert best.total_s > 45 * 60 - 1
    assert a.why


@pytest.mark.parametrize("burn,wear", [(3.0, True), (0.0, True), (3.0, False), (0.0, False)])
def test_24_hour_race_plans_in_under_two_seconds(burn, wear):
    d = laps(n=48, stint=12, compounds=("Medium", "Hard", "Soft"), burn=burn)
    m = model.fit(d, tyre_wear=wear)
    t0 = time.perf_counter()
    p = planner.plan(m, Rules(minutes=24 * 60, mandatory_stops=2, required=("Medium", "Hard")))
    took = time.perf_counter() - t0
    assert p.ok, p.msg
    assert took < 2.0, took
    assert p.strategies[0].laps > 800


def test_replan_keeps_current_tyres():
    m = model.fit(laps(n=48, stint=12, compounds=("Medium", "Hard")))
    p = planner.plan(m, Rules(laps=20, start_fuel=18.0), planner.State(compound="Hard", age=9))
    first = p.strategies[0].stints[0]
    assert first.compound == "Hard" and first.start_age == 9 and first.laps <= 5


def test_race_file_parsing_finds_pit_and_stints():
    samples, t, fuel = [], 0.0, 100.0
    for lap in range(1, 8):
        for i in range(100):
            stop = lap == 3 and i >= 80
            if stop:
                fuel = min(100.0, fuel + 2.0)
            else:
                fuel -= 0.04
            samples.append({"lap_number": lap, "t": t, "fuel_remaining": fuel, "speed_kmh": 0 if stop else 200})
            t += 0.9
    got = data.laps_from_race(json.loads(json.dumps({"samples": samples})), ["Soft", "Hard"])
    assert [lp.lap for lp in got] == [1, 2, 3, 4, 5, 6]
    assert [lp.pit for lp in got] == [False, False, True, False, False, False]
    assert got[3].out and got[3].compound == "Hard" and got[3].age == 0
    assert got[1].time_s == pytest.approx(90.0)


def test_out_lap_loss_is_measured_and_charged_per_tyre_change():
    m = model.fit(laps(n=48, noise=0.02, loads=(100.0, 70.0, 85.0, 60.0)))
    assert m.out_lap_s == pytest.approx(3.0, abs=0.1)              # _race_sim adds 3 s to every out-lap
    p = planner.plan(m, Rules(laps=40, mandatory_stops=2), sims=0).strategies[0]
    assert p.breakdown["cold tyres"] == pytest.approx(m.out_lap_s * p.stops)
    assert model.fit([lp for lp in laps(n=48) if not lp["out"]]).out_lap_s == 0.0      # never seen: never guessed
