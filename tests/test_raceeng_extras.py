"""High beam questions, pit box helper, push mode, lap delta and corner heads-up, driven through made-up races."""
import sys
import tkinter as tk
from pathlib import Path

import pytest

from gt7telem import config
from gt7telem.core.udp import BeamCounter
from gt7telem.raceeng import controller as C
from gt7telem.raceeng.extras import Extras, spare_words
from gt7telem.raceeng.live import Engineer, Setup

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from race_replayer import CORNERS, Race  # noqa: E402


class Both:
    """The engineer with its extras, as the controller runs them."""

    def __init__(self, **setup):
        self.__dict__["eng"] = Engineer(Setup(**setup))
        self.__dict__["x"] = Extras(self.eng)
        self.__dict__["fuel_at"] = {}

    def __getattr__(self, k):
        return getattr(self.eng, k)

    def feed(self, d, now):
        self.eng.feed(d, now)
        self.x.feed(d, now)

    def tick(self, now, d=None, speaking=False):
        call = self.eng.tick(now, d, speaking)
        if call and d:
            self.fuel_at.setdefault(call.text, (d["fuel_remaining"], d["lap_number"], now))
        return call


def run(race, **setup):
    both = Both(**{"tyre_wear": True, "refuel_rate": 5.0, **setup})
    r = Race(**{"refuel_rate": 5.0, **race})
    r.run(both)
    return both, r


def said(r, *starts):
    return [(lap, pos, c) for _t, lap, pos, c in r.said if c.text.startswith(starts)]


GO = ("That's enough fuel", "Fuel's in.")
COLD = ("New tyres", "Cold tyres")
PUSH = ("You've got", "A lap of", "Most of a lap", "1.5", "2 laps", "2.5", "3")


# -- flashes ------------------------------------------------------------------------------------
def flash(x, times, start=100.0, counted=True, step=0.1, until=3.0):
    beam, t, i = BeamCounter(), start, 0
    got = []
    while t < start + until:
        on = any(a <= t - start < b for a, b in times)
        d = {"lap_number": 2, "track_position": 10.0, "speed_kmh": 100.0, "high_beams": on}
        if counted:
            d["high_beam_count"] = beam.feed(on)
        x.feed(d, t)
        got += x.commands
        x.commands.clear()
        t += step
        i += 1
    return got


def racing():
    e = Engineer(Setup())
    e.lap = 2
    return Extras(e)


@pytest.mark.parametrize("n, want", [(1, []), (2, ["box_now"]), (3, ["box"]), (4, ["new_tyres"]), (5, ["boxing"])])
def test_flash_counts(n, want):
    x = racing()
    assert flash(x, [(0.3 + 0.4 * i, 0.5 + 0.4 * i) for i in range(n)]) == want
    assert x.last_flashes == n


def test_slow_flashes_are_not_a_question():
    assert flash(racing(), [(0.2, 0.4), (1.6, 1.8)]) == []


def test_flashes_between_two_looks_still_count():
    """Both flashes fall between Dashboard looks; the packet counter saw them."""
    x = racing()
    base = {"lap_number": 2, "speed_kmh": 100.0, "high_beams": False}
    x.feed({**base, "high_beam_count": 5}, 0.0)
    x.feed({**base, "high_beam_count": 7}, 0.1)
    x.feed({**base, "high_beam_count": 7}, 1.0)
    assert x.commands == ["box_now"]


def test_flashes_can_be_changed_or_switched_off():
    x = racing()
    x.flash_does[2] = "none"
    two = [(0.2, 0.4), (0.6, 0.8)]
    assert flash(x, two) == []
    x.flash_does[2], x.on["flash"] = "repeat", False
    assert flash(x, two, 200.0) == []
    x.on["flash"] = True
    assert flash(x, two, 300.0) == ["repeat"]
    x.e.finished = True
    assert flash(x, two, 400.0) == []


def test_beam_counter_ignores_a_held_beam():
    b = BeamCounter()
    assert [b.feed(v) for v in (False, True, True, True, False, True)] == [0, 1, 1, 1, 1, 2]


# -- pit box ------------------------------------------------------------------------------------
def test_go_comes_when_the_planned_fuel_is_in():
    both, r = run(dict(laps=20, burn=8.0, deg=0.1))
    go = said(r, *GO)
    assert len(go) == len(r.pits) >= 1
    want = next(int(c.text.split("Fuel to ")[1].split(",")[0].rstrip(".")) for *_x, c in r.said if "Fuel to " in c.text and "Box" in c.text)
    fuel, _lap, _t = both.fuel_at[go[0][2].text]
    assert want - 0.1 <= fuel <= want + 1.0
    assert said(r, "Five seconds", "Nearly there")
    assert len(said(r, *COLD)) == len(r.pits)


def test_early_stop_asks_for_more_fuel():
    """Stopping on lap 5 instead of the planned lap leaves more laps to cover after it."""
    seen = {}

    class Watch(Both):
        def feed(self, d, now):
            super().feed(d, now)
            if self.x.want and "want" not in seen:
                seen.update(want=self.x.want, box=self.x.plan_box, load=self.x.plan.strategies[0].stints[1].fuel_load)

    both = Watch(tyre_wear=True, refuel_rate=5.0)
    Race(laps=16, burn=8.0, deg=0.0, early_lap=5, refuel_rate=5.0).run(both)
    assert seen["box"] > 5
    assert seen["want"] == pytest.approx(min(100.0, seen["load"] + 8.0 * (seen["box"] - 5)), abs=1.5)


def test_no_go_without_fuel_or_when_off():
    both, r = run(dict(laps=16, burn=0.0, deg=0.4), mandatory_stops=1)
    assert r.pits and not said(r, *GO)
    both = Both(tyre_wear=True, refuel_rate=5.0)
    both.x.on["pit"] = False
    r = Race(laps=20, refuel_rate=5.0)
    r.run(both)
    assert r.pits and not said(r, *GO, *COLD)


# -- push mode ----------------------------------------------------------------------------------
def test_push_mode_needs_spare_fuel():
    _b, r = run(dict(laps=10, burn=8.0, deg=0.0), tyre_wear=False)       # 100 fuel, 80 needed
    push = said(r, *PUSH)
    assert len(push) == 1 and "2.5 laps" in push[0][2].text and 10 - push[0][0] + 1 <= 5
    _b, r = run(dict(laps=10, burn=9.9, deg=0.0), tyre_wear=False)
    assert not said(r, *PUSH)
    _b, r = run(dict(laps=10, burn=8.0, deg=0.0, driver="miss"), tyre_wear=False, mandatory_stops=1)
    assert not said(r, *PUSH)                                             # a stop is still owed


def test_spare_words():
    assert [spare_words(x) for x in (0.75, 0.9, 1.0, 1.6, 2.5, 3.2)] == ["most of a lap", "most of a lap", "a lap", "1.5 laps", "2.5 laps", "3 laps"]


# -- practice laps ------------------------------------------------------------------------------
def drive(x, lap_speeds, on_call, laps_total=0, stop_on=None):
    """Laps at a constant speed (m/s), with no race running."""
    t = 0.0
    x.e.feed({"lap_number": 0, "total_laps": 0, "speed_kmh": 50.0, "track_position": 0.0}, t)
    x.feed({"lap_number": 0, "total_laps": 0, "speed_kmh": 50.0, "track_position": 0.0}, t)
    last = 0
    for lap, v in enumerate(lap_speeds, 1):
        pos, t0 = 0.0, t
        while pos < 4000.0:
            t += 0.1
            pos += v * 0.1
            moving = not (stop_on == lap and 2000 < pos < 2010)
            d = {"lap_number": lap, "total_laps": 0, "speed_kmh": v * 3.6 if moving else 0.0, "track_position": min(pos, 4000.0),
                 "throttle": 1.0, "last_lap_ms": last}
            x.e.feed(d, t)
            x.feed(d, t)
            c = x.e.tick(t, d)
            if c:
                on_call.append((lap, round(pos), c.text))
        last = int((t - t0) * 1000)


def test_lap_delta_in_practice():
    calls = []
    x = Extras(Engineer(Setup()))
    drive(x, [50.0, 50.5, 50.5, 49.5], calls)
    # lap 2 is quicker than lap 1 (80.0 s against 79.2 s): a third in, 0.26 s; two thirds in, 0.53 s
    assert [c for c in calls if c[0] == 2] == [(2, calls[0][1], "3 tenths up."), (2, calls[1][1], "You're 5 tenths up.")]
    assert 1330 <= calls[0][1] <= 1360 and 2660 <= calls[1][1] <= 2700
    assert [c[2] for c in calls if c[0] == 3] == ["Level with your best."] * 2
    assert [c[2] for c in calls if c[0] == 4] == ["5 tenths down.", "You're 1.1 seconds down."]


def test_a_stopped_lap_is_no_benchmark():
    calls = []
    x = Extras(Engineer(Setup()))
    drive(x, [50.0, 60.0, 50.0], calls, stop_on=2)
    assert x.best_s == pytest.approx(80.0, abs=0.2)
    assert all("up" not in c[2] for c in calls if c[0] == 3)


def test_delta_stays_out_of_a_race_unless_chatty():
    words = ("Level with", "You're a tenth", "A tenth")
    _b, r = run(dict(laps=8, burn=0.0, deg=0.0), tyre_wear=False)
    assert not said(r, *words)
    _b, r = run(dict(laps=8, burn=0.0, deg=0.0), tyre_wear=False, chattiness="chatty")
    assert said(r, *words)


# -- corner heads-up ----------------------------------------------------------------------------
class SlowCorner(Race):
    """Loses time in the second corner on the laps listed."""
    slow_laps = ()

    def _snap(self, lap, pos, *a, **k):
        self.corner_slow = lap if lap in self.slow_laps else None
        return super()._snap(lap, pos, *a, **k)


def test_heads_up_only_for_a_corner_that_keeps_costing():
    for laps, expect in (((4,), 0), ((4, 5), 1)):
        both = Both(tyre_wear=False)
        r = SlowCorner(laps=9, burn=0.0, deg=0.0, seed=1)
        r.slow_laps = laps
        r.run(both)
        got = [x for x in said(r, "Turn ") if "costing" not in x[2].text]
        assert len(got) == expect, [c.text for *_x, c in r.said]
        for lap, pos, _c in got:
            assert lap == 6 and CORNERS[1][0] - 400 <= pos < CORNERS[1][0]


def test_long_race_with_everything_on():
    both, r = run(dict(minutes=60.0, burn=6.0, deg=0.05), minutes=60.0)
    assert both.debrief and len(r.pits) >= 2
    assert len(said(r, *GO)) == len(r.pits)


# -- controller and window ----------------------------------------------------------------------
class Quiet:
    speaking, name = False, "test"

    def __init__(self):
        self.lines = []

    def say(self, t):
        self.lines.append(t)

    def close(self):
        pass


def test_controller_answers_flashes(monkeypatch, tmp_path):
    clock = [0.0]
    monkeypatch.setattr(C.config, "load", lambda: {"ENGINEER_FLASH_2": "laps", "ENGINEER_DELTA": False})
    voice = Quiet()
    ctl = C.Controller(setup=Setup(tyre_wear=False), speaker=voice, clock=lambda: clock[0], pit_store=C.PitStore(tmp_path / "p.json"))
    ctl._thread_stop = None
    try:
        count = 0
        for i in range(60):
            clock[0] = i * 0.1
            count += i in (20, 23)
            d = {"lap_number": 1, "total_laps": 9, "track_position": i * 5.0, "speed_kmh": 180.0, "fuel_remaining": 90.0,
                 "high_beam_count": count}
            ctl._frame(d, ("", "", ""))
            ctl._speak()
        assert "9 laps to go, counting this one." in voice.lines
        assert ctl.flash_state()["last"] == 2 and ctl.extras.on["delta"] is False
    finally:
        ctl.close()


def test_setup_window(monkeypatch):
    saved = {}
    monkeypatch.setattr(config, "save", lambda **k: saved.update(k) or True)
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    from gt7telem.raceeng.extras import FLASH_CHOICES
    from gt7telem.windows.engineer_setup import ACTIONS, EngineerSetup
    assert {c for _t, c in ACTIONS} == set(FLASH_CHOICES)
    state = {"on": False, "now": 0, "last": 3}
    w = EngineerSetup(root, lambda: state)
    assert w.seen.cget("text") == "Saw 3 flashes"
    w.choice[4].set("Mute / unmute")
    w.set_flash(4)
    w.vars["ENGINEER_PUSH"].set(False)
    w.set_switch("ENGINEER_PUSH")
    assert saved == {"ENGINEER_FLASH_4": "mute", "ENGINEER_PUSH": False}
    w.destroy()
    root.destroy()
