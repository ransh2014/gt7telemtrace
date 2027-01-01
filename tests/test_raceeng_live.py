"""The live engineer, driven by tools/race_replayer.py (synthetic telemetry: no console was available)."""
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from race_replayer import CORNERS, Race  # noqa: E402

from gt7telem.raceeng import radio as R  # noqa: E402
from gt7telem.raceeng.corner_talk import corner_fn  # noqa: E402
from gt7telem.raceeng.live import Engineer, Setup  # noqa: E402

FUEL = re.compile(r"\bfuel\b|short shift|lift and coast", re.I)
TYRE = re.compile(r"tyre|compound|mediums|pace is", re.I)
PIT = re.compile(r"\bbox\b|pit |stop", re.I)


def go(fuel=True, wear=True, stops=0, setup=None, **kw):
    race = Race(burn=8.0 if fuel else 0.0, deg=0.25 if wear else 0.0, **kw)
    eng = Engineer(Setup(tyre_wear=wear, mandatory_stops=stops, refuel_rate=10.0, minutes=kw.get("minutes", 0.0),
                         **(setup or {})), corner_fn=corner_fn)
    race.run(eng)
    return race, eng


def box_calls(race):
    return [(lap, pos, c) for _t, lap, pos, c in race.said if c.key == "box_now"]


def check_radio_manners(race):
    for (t0, _l, _p, a), (t1, *_r) in zip(race.said, race.said[1:]):
        if t1 > t0 and a.priority != R.URGENT:
            assert t1 - t0 >= R.speech_seconds(a.text) - 0.15, f"talked over: {a.text}"
    for _t, _lap, pos, c in race.said:
        if c.priority != R.URGENT:
            assert not any(s - 120 <= pos < e for s, e, _v in CORNERS), f"spoke in a corner or braking zone: {c.text}"
    for c in race.texts():
        assert not re.search(r"\bgap\b|rival|ahead of you|behind you|they('ve| have) pitted", c, re.I)
    for a, b in zip(race.texts(), race.texts()[1:]):
        assert a != b, f"same wording twice running: {a}"


def test_both_off_says_so_once_and_stays_out_of_it():
    race, eng = go(fuel=False, wear=False)
    said = race.texts()
    assert said.count("No fuel or tyre worries today, just drive.") == 1
    rest = [t for t in said if not t.startswith("No fuel or tyre")]
    assert not [t for t in rest if FUEL.search(t) or TYRE.search(t) or PIT.search(t)]
    assert race.pits == []
    check_radio_manners(race)


def test_both_off_with_mandatory_stop_still_calls_the_stop():
    race, _eng = go(fuel=False, wear=False, stops=1)
    assert len(race.pits) == 1 and box_calls(race)
    assert not [t for t in race.texts() if re.search(r"fuel to|mediums|tyres are", t, re.I)]


def test_fuel_only_talks_fuel_not_tyres():
    race, eng = go(wear=False)
    assert eng.fuel_on and len(race.pits) == 1
    assert any("Fuel to" in t for t in race.texts())
    assert not [t for t in race.texts() if TYRE.search(t)]
    check_radio_manners(race)


def test_tyres_only_talks_tyres_not_fuel():
    race, eng = go(fuel=False, laps=30)
    assert eng.fuel_on is False and len(race.pits) >= 1
    calls = [t for t in race.texts() if not t.startswith("Fuel's not being used")]
    assert not [t for t in calls if FUEL.search(t)]
    check_radio_manners(race)


def test_both_on_obeyed_race():
    race, eng = go()
    assert race.pits == eng.actual_boxes == eng.planned_boxes and len(race.pits) == 1
    lap, pos, call = box_calls(race)[0]
    assert lap == race.pits[0] and pos < 100 and "Fuel to" in call.text
    assert not any("stayed out" in t or "missed" in t for t in race.texts())
    assert any("Last lap" in t or "Final lap" in t for t in race.texts())
    assert "Race debrief" in eng.debrief and "Every stop was on the planned lap" in eng.debrief
    check_radio_manners(race)


def test_no_tyre_talk_when_pace_is_not_dropping():
    race = Race(burn=8.0, deg=0.0)
    eng = Engineer(Setup(tyre_wear=True, refuel_rate=10.0))
    race.run(eng)
    assert not [t for t in race.texts() if re.search(r"going off|dropping", t)]


def test_missed_stop_is_noticed_and_replanned():
    race, eng = go(driver="miss")
    assert race.pits == []
    assert any(re.search("stayed out|missed that one", t) for t in race.texts())
    assert len(box_calls(race)) >= 2


def test_early_stop_replans():
    race, eng = go(early_lap=4)
    assert race.pits[0] == 4 and eng.actual_boxes[0] == 4
    assert any("early" in t.lower() for t in race.texts()) or eng.planned_boxes


@pytest.mark.parametrize("kw", [{"drop": 0.3}, {"pause_lap": 5}, {"restart_lap": 6},
                                {"drop": 0.5, "pause_lap": 3, "restart_lap": 9}])
def test_faults_do_not_derail_it(kw):
    race, eng = go(**kw)
    assert eng.finished and len(race.pits) == 1
    assert eng.fuel_per_lap() == pytest.approx(8.0, abs=0.4)


def test_timed_race_finishes_with_flag():
    race, eng = go(minutes=20)
    assert eng.finished and any("flag" in t.lower() for t in race.texts())


@pytest.mark.parametrize("seed", [1, 2, 3, 4])
def test_noise_does_not_make_it_flip_flop(seed):
    race, _eng = go(seed=seed, laps=24)
    changes = [t for t in race.texts() if "Change of plan" in t or "New numbers" in t]
    assert len(changes) <= 2, changes


def test_repeated_lockups_are_called_but_one_offs_are_not():
    race, _eng = go(lockups=True)
    n = sum("lock" in t.lower() for t in race.texts())
    assert 1 <= n <= 5
    race, _eng = go()
    assert not [t for t in race.texts() if "lock" in t.lower()]


def test_slow_corner_is_named():
    race, _eng = go(wear=False, corner_slow=6)
    assert any("turn 2" in t.lower() for t in race.texts()), race.texts()


def test_quiet_keeps_urgent_and_pit_calls_only_plus_strategy():
    race, _eng = go(setup={"chattiness": "quiet"})
    assert all(c.priority <= R.STRATEGY for *_x, c in race.said)
    assert box_calls(race)


def test_radio_priority_expiry_repeat():
    r = R.Radio()
    r.push(R.Call("coaching", R.COACH, "lap", expires=5, created=0))
    r.push(R.Call("box box", R.URGENT, "box", expires=50, created=1))
    assert r.next(1.0).text == "box box"
    assert r.next(1.1) is None                        # still speaking
    assert r.next(9.0) is None and r.dropped == 1     # the coaching went stale
    r.push(R.Call("halfway", R.INFO, "h", expires=60, created=9))
    assert r.next(10.0, {"brake": 0.9}) is None
    assert r.next(10.0, {"brake": 0.0}).text == "halfway"
    r.repeat(10.1)
    assert r.next(10.2).text == "halfway"


def test_answers_and_wear_question():
    eng = Engineer(Setup())
    eng.feed({"lap_number": 1, "total_laps": 10, "fuel_remaining": 100, "fuel_capacity": 100}, 0.0)
    assert any(c.key == "ask_wear" for c in eng.radio.queue)
    assert "full lap" in eng.answer("fuel")
    assert eng.answer("laps").startswith("10 laps")
    assert "plan" in eng.answer("box")
    eng.set_wear(False)
    assert eng.wear is False and not any(c.key == "ask_wear" for c in eng.radio.queue)


def test_required_tyres_with_no_recorded_laps_still_get_a_call():
    race, eng = go(setup={"required": ("Medium", "Hard")})
    first = box_calls(race)[0][2].text
    assert "hards" in first and eng.fuel > 0 and len(race.pits) == 1
    assert any("Low confidence" in t for t in race.texts())


def test_no_plan_still_warns_before_the_tank_is_empty():
    race = Race(laps=16, burn=8.0, deg=0.25, driver="miss")
    eng = Engineer(Setup(tyre_wear=True, refuel_rate=0.0))          # nothing can be planned at this rate
    low = []
    tick = eng.tick
    eng.tick = lambda now, d=None, speaking=False: (lambda c: (low.append(eng.fuel) if c and c.priority == R.URGENT else None, c)[1])(
        tick(now, d, speaking))
    race.run(eng)
    assert eng.plan is None and low and low[0] >= 8.0              # at least one lap left when it speaks up


def test_filling_to_the_called_number_does_not_earn_another_stop():
    for burn in (7.0, 7.5, 8.0, 8.5, 9.0):
        race = Race(laps=14, burn=burn, deg=0.1, refuel_rate=5.0)
        race.run(Engineer(Setup(tyre_wear=True, refuel_rate=5.0)))
        assert len(race.pits) == (0 if burn == 7.0 else 1), (burn, race.pits)     # 14 laps at 7 just fit in the tank


@pytest.mark.parametrize("fuel", [True, False])
def test_a_spin_is_not_a_pit_stop(fuel):
    for lap in range(2, 12):                                       # planned box lap included
        race, eng = go(fuel=fuel, spin_lap=lap)
        assert eng.actual_boxes == race.pits, lap
        assert not any("early stop" in t.lower() for t in race.texts())


def test_limiter_then_stationary_is_a_stop_even_with_no_fuel_added():
    race, eng = go(fuel=False, laps=30)
    assert race.pits and eng.actual_boxes == race.pits


@pytest.mark.parametrize("lap", [2, 5, 7, 8, 12])
def test_one_late_packet_does_not_restart_the_race(lap):
    clean, _ = go()
    race, eng = go(late_packet_lap=lap)
    assert race.pits == clean.pits == eng.actual_boxes and eng.fuel_on and eng.fuel > 0
    assert sum("Radio check" in t for t in race.texts()) <= 1


def test_real_restart_still_starts_over():
    race, eng = go(restart_lap=6)
    assert eng.finished and eng.actual_boxes == race.pits and len(race.pits) == 1


# -- learned pit stops, what-ifs, targets, debrief ---------------------------------------------------
def ask_at(lap, questions, **kw):
    """Drive a race; at the start of `lap` ask each question. {question: answer}, race, engineer."""
    setup = kw.pop("setup", {})
    race = Race(burn=kw.pop("burn", 8.0), deg=kw.pop("deg", 0.25), **kw)
    eng = Engineer(Setup(tyre_wear=True, refuel_rate=10.0, **setup), corner_fn=corner_fn)
    got, feed = {}, eng.feed

    def fed(d, now):
        feed(d, now)
        if eng.lap == lap and not got and d["track_position"] > 1000:
            before = (eng.fuel, eng.box_lap, eng.plan)
            got.update({q: eng.answer(q) for q in questions})
            assert before == (eng.fuel, eng.box_lap, eng.plan)          # asking changes nothing
    eng.feed = fed
    race.run(eng)
    return got, race, eng


def test_a_stop_is_timed():
    _got, race, eng = ask_at(3, ["fuel"], refuel_rate=6.0, tyre_s=5.0)
    assert len(eng.measured) == len(race.pits) == 1
    m = eng.measured[0]
    assert m["refuel_rate"] == pytest.approx(6.0, abs=0.3) and m["tyre_change_s"] == pytest.approx(5.0, abs=0.4)
    assert m["limiter_kmh"] == 80.0
    assert eng.rules(5).refuel_rate == m["refuel_rate"]


def test_tyre_only_stops_count_at_another_limiter():
    race = Race(laps=30, burn=0.0, deg=0.25, limiter=60.0)
    eng = Engineer(Setup(tyre_wear=True))
    race.run(eng)
    assert race.pits and eng.actual_boxes == race.pits                  # stopped when called: noticed at any limiter

    def early(learned):
        race = Race(laps=12, burn=0.0, deg=0.05, limiter=60.0, driver="miss", early_lap=4)
        eng = Engineer(Setup(tyre_wear=True))
        eng.learned = learned
        race.run(eng)
        return eng.actual_boxes
    assert early({"limiter_kmh": 60.0}) == [4] and early({}) == []      # an uncalled one with a pedal down needs the learned speed


def pit_box(eng, lane_s=1.5, still_s=9.0, pedals=0.0, pos=4000.0):
    """Gilles-Villeneuve as recorded on a PS4: 130, then 60 for a moment, then the box. Returns when the stop was noticed."""
    t, noticed = 500.0, None
    plan = [(2.0, 130.0, 0.4)] + [(lane_s, 60.0, pedals)] + [(1.5, 30.0, 0.0)] + [(still_s, 0.0, 0.0)]
    for secs, v, thr in plan:
        for _ in range(int(round(secs * 10))):
            eng.feed({"lap_number": 6, "total_laps": 15, "track_position": pos, "speed_kmh": v, "throttle": thr, "brake": 0.0, "fuel_remaining": 40.0, "fuel_capacity": 100.0}, t)
            if v == 0.0 and noticed is None and eng.in_stop:
                noticed = t
            t = round(t + 0.1, 3)
    return None if noticed is None else round(noticed - 500.0 - sum(p[0] for p in plan[:3]), 1)


def on_lap_six():
    eng = Engineer(Setup(tyre_wear=True))
    for i in range(60):
        eng.feed({"lap_number": 6, "total_laps": 15, "track_position": 100.0 + i, "speed_kmh": 150.0, "throttle": 1.0, "fuel_remaining": 41.0, "fuel_capacity": 100.0}, 400.0 + i)
    return eng


def test_a_short_pit_lane_is_noticed_before_the_fuel_goes_in():
    assert pit_box(on_lap_six()) == 2.0
    assert pit_box(on_lap_six(), pedals=0.5) is None                       # driving at 60 and then stopping is not a pit stop
    eng = on_lap_six()
    eng.box_lap = 6
    assert pit_box(eng, lane_s=0.2) == 4.0                                  # called in, and standing still: no lane needed


def test_new_tyres_counts_a_missed_stop_once():
    eng = on_lap_six()
    eng.age = 5
    eng.new_tyres()
    assert (eng.stops, eng.age, eng.actual_boxes, eng.tyre_sets) == (1, 0, [6], 1)
    eng.new_tyres()
    assert eng.stops == 1 and eng.tyre_sets == 2
    seen = on_lap_six()
    pit_box(seen)
    seen.new_tyres()
    assert seen.stops == 1 and seen.age == 0


def test_fuel_stop_teaches_another_limiter():
    race = Race(burn=8.0, limiter=60.0)
    eng = Engineer(Setup(tyre_wear=True, refuel_rate=10.0))
    race.run(eng)
    assert eng.learned["limiter_kmh"] == 60.0


def test_what_if_matches_the_planner():
    got, _race, eng = ask_at(5, ["box_now", "stretch1", "stretch3", "stretch2", "stay_out"], laps=14, driver="miss")
    assert re.search(r"Boxing now (costs|is fine)", got["box_now"]) and "Fuel to" in got["box_now"]
    assert "more lap" in got["stretch1"]
    assert got["stay_out"].startswith("No. We've got fuel for")          # 8 a lap, 14 laps, 100 in the tank


def test_what_if_respects_rules_and_last_lap():
    got, *_ = ask_at(4, ["stay_out"], burn=0.0, setup={"mandatory_stops": 1})
    assert "rules still need a stop" in got["stay_out"]
    got, *_ = ask_at(14, ["box_now"])
    assert "last lap" in got["box_now"]
    assert "racing" in Engineer(Setup()).answer("box_now")


def test_facts():
    got, _race, eng = ask_at(6, ["last", "best", "position", "tyres", "pace", "practice", "nonsense"])
    assert re.match(r"Last lap 1 1\d\.\d, ", got["last"]) and re.match(r"Best is 1 1\d\.\d, on lap \d\.", got["best"])
    assert "isn't sending" in got["position"]                            # GT7 sends -1 once racing
    assert "Fronts" in got["tyres"] and "laps" in got["tyres"] and got["nonsense"] == "Say again?"


def test_target_is_said_once_a_stint_and_not_when_nothing_matters():
    race, eng = go(laps=30)
    assert 1 <= sum("Target" in t or "number" in t for t in race.texts()) <= len(race.pits) + 1
    race, _ = go(fuel=False, wear=False, laps=20)
    assert not [t for t in race.texts() if "Target" in t or "plan" in t.lower()]


def test_debrief_prices_missed_stops_and_ignores_worn_tyres():
    race, eng = go(driver="miss")
    assert eng.pits_lost > 0.5 and "Fix next race: box on the lap I call" in eng.debrief
    race, eng = go(fuel=False, laps=30)
    assert "Slow laps" not in eng.debrief


def test_debrief_names_the_worst_corner():
    eng = Engineer(Setup())
    eng.turn_loss = {4: (3, 1.2), 9: (6, 2.1)}
    assert eng.one_fix([], 0.0, 0.0) == "turn 9. It cost about 2.1s over 6 laps."
    eng.turn_loss = {}
    assert eng.one_fix([], 0.0, 0.0).startswith("nothing big")
    eng.counts = {"lockup": 0, "spin": 99}
    assert eng.one_fix([], 0.0, 0.0).startswith("easier on the throttle")
    eng.counts = {"lockup": 99, "spin": 0}
    assert eng.one_fix([], 0.0, 0.0).startswith("brake a touch earlier")


def test_no_alerts_after_the_flag():
    from gt7telem.core.live import RaceOver
    r = RaceOver()
    assert [r.update(*x) for x in ((15, 15), (16, 15), (0, 0), (0, 5), (1, 5), (3, 0))] == [False, True, True, True, False, False]


def test_im_boxing_brings_the_stop_forward_and_can_be_taken_back():
    race = Race(burn=8.0, deg=0.25)
    eng = Engineer(Setup(tyre_wear=True, refuel_rate=10.0))
    feed, seen = eng.feed, []

    def fed(d, now):
        feed(d, now)
        if eng.lap == 4 and not seen and d["track_position"] > 1000:
            before = (eng.box_lap, eng.plan)
            eng.boxing()
            seen.append((before, eng.box_lap, eng.service()))
            eng.boxing()
            seen.append((eng.box_lap, eng.plan))
            eng.boxing()
    eng.feed = fed
    race.run(eng)
    before, lap, service = seen[0]
    assert before[0] != 4 and lap == 4 and service.startswith("Fuel to ")
    assert seen[1] == before
    said = race.texts()
    assert any(t.startswith("Copy, box this lap. Fuel to") for t in said) or any("in this lap. Fuel to" in t for t in said)
    eng2 = on_lap_six()
    eng2.boxing()
    pit_box(eng2)
    assert eng2.actual_boxes == [6] and eng2.box_lap is None and not eng2.pits_lost


def test_being_put_back_on_the_track_is_not_a_pit_stop():
    """Autumn Ring as recorded on a PS4: off the road, moved 236 m, standing for two seconds, P1 to P5, no stop."""
    from gt7telem.raceeng.drive import Drive
    from gt7telem.raceeng.extras import Extras
    def go_off(called):
        e = Engineer(Setup(tyre_wear=True))
        x = Extras(e)
        dr, t = Drive(e, x), 0.0
        def feed(secs, v, pos, wx):
            nonlocal t
            for _ in range(int(secs * 10)):
                d = {"lap_number": 3, "total_laps": 6, "track_position": 600.0, "speed_kmh": v, "throttle": 0.0, "brake": 0.0, "fuel_remaining": 80.0,
                     "fuel_capacity": 100.0, "current_position": pos, "total_positions": 16, "world_x": wx, "world_z": 0.0}
                for part in (e, x, dr):
                    part.feed(d, t)
                t = round(t + 0.1, 3)
        feed(40, 120.0, 1, 0.0)
        if called:
            e.box_lap = 3
        feed(6, 0.0, 5, 236.0)
        feed(3, 80.0, 5, 236.0)
        return e, dr
    for called in (False, True):
        e, dr = go_off(called)
        assert e.actual_boxes == [] and e.reset_at == 40.0 and not e.lap_clean
        assert dr.pit_places == 0 and sum(s for _l, s in dr.places) == -4 and "Pit stops" not in dr.overtakes()
        assert [k for _p, k in dr.events] == ["reset"]


def test_the_pit_menu_and_the_box_are_one_stop():
    """Spa as recorded on a PS4: standing at the pit menu, moved, over the finish line down the pit lane, moved again, then the box."""
    e = Engineer(Setup(tyre_wear=True, minutes=60.0))
    said, call = [], e.call
    e.call = lambda key, *a, **k: (said.append(key), call(key, *a, **k))
    t, fuel = 0.0, 90.0

    def feed(secs, v, lap, pos, x, up=0.0, thr=0.0):
        nonlocal t, fuel
        for _ in range(int(secs * 10)):
            fuel = min(100.0, fuel + up / 10)
            e.feed({"lap_number": lap, "total_laps": 0, "track_position": pos, "speed_kmh": v, "throttle": thr, "brake": 0.0, "fuel_remaining": fuel,
                    "fuel_capacity": 100.0, "current_position": 1, "total_positions": 20, "world_x": x, "world_z": 0.0}, t)
            e.tick(t)
            t = round(t + 0.1, 3)
    for lap in range(1, 6):
        feed(120, 200.0, lap, 6000.0, 0.0, thr=1.0)
        fuel -= 8.0
    e.box_lap = 5
    feed(7, 0.0, 5, 6930.0, 0.0)                 # the pit menu
    assert e.in_stop
    feed(8, 50.0, 6, 50.0, 350.0)
    feed(0.5, 1.5, 6, 100.0, 450.0)
    feed(8, 60.0, 6, 200.0, 600.0)
    feed(2.2, 0.0, 6, 250.0, 900.0)
    feed(5, 60.0, 6, 300.0, 620.0)
    feed(12, 0.0, 6, 328.0, 700.0, up=5.0)       # the box
    assert e.in_stop
    feed(6, 60.0, 6, 400.0, 720.0)
    assert not e.in_stop
    feed(110, 200.0, 6, 6000.0, 1000.0, thr=1.0)
    feed(5, 200.0, 7, 100.0, 1000.0, thr=1.0)
    assert e.stops == 1 and e.actual_boxes == [5]
    assert said.count("stopped") == 1 and not {"early", "missed"} & set(said)
    assert [round(m["refuel_rate"]) for m in e.measured] == [5]


def test_new_tyres_are_seen_in_the_box_and_nowhere_else():
    """A new set is 60.0 degrees on all four (Spa on a PS4). The same jump on the grid, while driving or after a reset means nothing."""
    def go(still, temps=(60.0,) * 4, lap=4, reset=False):
        e, t = Engineer(Setup(tyre_wear=True)), 0.0

        def feed(secs, v, tyres, n, x=0.0):
            nonlocal t
            for _ in range(int(secs * 10)):
                e.feed({"lap_number": n, "total_laps": 9, "track_position": 3000.0, "speed_kmh": v, "throttle": 0.5, "brake": 0.0, "fuel_remaining": 50.0,
                        "fuel_capacity": 100.0, "world_x": x, "world_z": 0.0,
                        **dict(zip(("tyre_temp_fl", "tyre_temp_fr", "tyre_temp_rl", "tyre_temp_rr"), tyres))}, t)
                t = round(t + 0.1, 3)
        used = (80.3, 78.5, 76.0, 75.8)
        for n in range(1, lap):
            feed(90, 200.0, used, n)
        feed(20 if lap > 1 else 1, 200.0 if lap > 1 else 0.0, used, lap)
        feed(3, 0.0 if still else 150.0, used, lap, 300.0 if reset else 0.0)
        feed(3, 0.0 if still else 150.0, temps, lap, 300.0 if reset else 0.0)
        return e
    e = go(True)
    assert (e.tyre_sets, e.stops, e.age, e.stop_tyres, e.in_stop) == (1, 1, 0, True, True)
    for other in (go(False), go(True, temps=(70.0, 69.0, 66.0, 66.0)), go(True, lap=1), go(True, reset=True)):
        assert other.tyre_sets == 0 and other.stops == 0
