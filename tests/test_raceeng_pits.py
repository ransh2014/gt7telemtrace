"""Timed pit stops, their file, and the practice plan."""
import pytest
from _race_sim import laps

from gt7telem.raceeng import controller, voice_in
from gt7telem.raceeng.live import QUESTIONS, Setup
from gt7telem.raceeng.pits import PitStore, StopWatch, measure, typical
from gt7telem.raceeng.practice import practice_plan


def stop(lane=80.0, tyres=5.0, rate=4.0, add=40.0, stand_extra=0.0):
    w, t, fuel = StopWatch(), 0.0, 30.0
    for _ in range(30):
        w.feed(t, lane, fuel)
        t += 0.1
    for i in range(int((tyres + add / rate + stand_extra) * 10) + 1):
        if tyres * 10 <= i and fuel < 30.0 + add:
            fuel = min(30.0 + add, fuel + rate * 0.1)
        w.feed(t, 0.0, fuel)
        t += 0.1
    return w.result()


def test_stopwatch_splits_tyres_and_fuel():
    r = stop()
    assert r["rate"] == pytest.approx(4.0, abs=0.05) and r["added"] == pytest.approx(40.0) and r["lane"] == 80.0
    assert r["stand"] == pytest.approx(15.0, abs=0.2) and r["fuel_s"] == pytest.approx(10.0, abs=0.2)
    m = measure(r, 40.0, True)                      # 40 s lost, 15 of them standing
    assert m["pit_loss_s"] == pytest.approx(25.0, abs=0.2) and m["tyre_change_s"] == pytest.approx(5.0, abs=0.3)
    assert "tyre_change_s" not in measure(r, 40.0, None)      # unknown: not guessed
    assert "pit_loss_s" not in measure(r, None, True)
    assert set(measure(r, 500.0, True)) == {"refuel_rate", "limiter_kmh"}      # nonsense is dropped, tyres with it


def test_no_fuel_no_rate():
    r = stop(add=0.0, stand_extra=1.0)
    assert r["rate"] is None and r["fuel_s"] == 0.0 and "refuel_rate" not in measure(r, 30.0, True)


def test_store_is_per_track_and_survives_rubbish(tmp_path):
    s = PitStore(tmp_path / "a" / "pits.json")
    assert s.learned("Spa") == {}
    for v in (20.0, 21.0, 60.0):
        s.add("Spa", {"pit_loss_s": v})
    s.add("Fuji", {"refuel_rate": 3.0})
    assert s.learned("Spa") == {"pit_loss_s": 21.0} and s.learned("Fuji") == {"refuel_rate": 3.0}
    for v in range(10):
        s.add("Spa", {"pit_loss_s": 30.0 + v})
    assert len(s.stops("Spa")) == 5
    s.path.write_text('{"Spa": [{"pit_loss_s": "x"}, 3, {"pit_loss_s": -4}], "Fuji": 7}')
    assert s.learned("Spa") == {} and s.learned("Fuji") == {}
    s.path.write_text("{broken")
    assert s.learned("Spa") == {}
    assert typical([]) == {}


def test_practice_plan_asks_for_what_is_missing():
    data = laps(n=36, stint=12, compounds=("Medium",))
    steps = practice_plan(data, ["Hard", "Medium"], True, {"Medium": 20, "Hard": 14}, False)
    assert steps[0].startswith("Hard: 14 laps") and any("Medium: one run of 20 laps" in s for s in steps)
    assert any("pit stop" in s for s in steps)
    few = practice_plan(data[:8], ["Medium"], True, {}, True)
    assert few[0].startswith("Medium: 5 more laps")
    varied = laps(n=48, stint=12, loads=(100.0, 60.0, 80.0, 45.0))
    assert practice_plan(varied, ["Medium"], True, {"Medium": 12}, True) == ["Nothing missing. You're ready to race."]


def test_every_voice_question_is_answerable():
    cmds = set(voice_in.PHRASES.values()) - {"repeat", "mute", "unmute", "yes", "no", "pitted", "new_tyres", "boxing"}
    assert cmds == set(QUESTIONS)


def test_controller_loads_and_saves_per_track(tmp_path):
    class Quiet:
        speaking = False
        def say(self, _t): pass
        def close(self): pass
    store = PitStore(tmp_path / "p.json")
    store.add("Spa", {"pit_loss_s": 33.0})
    c = controller.Controller(setup=Setup(), speaker=Quiet(), listener=voice_in.Listener(lambda _c: None), pit_store=store)
    c._frame({}, (str(tmp_path), "Spa", "car"))
    assert c.engineer.pit("pit_loss_s") == 33.0
    c.engineer.measured.append({"refuel_rate": 6.5})
    c._frame({}, (str(tmp_path), "Spa", "car"))
    assert store.learned("Spa") == {"pit_loss_s": 33.0, "refuel_rate": 6.5}
    c._frame({}, (str(tmp_path), "Fuji", "car"))
    assert c.engineer.pit("pit_loss_s") == Setup().pit_loss_s
    c.close()
