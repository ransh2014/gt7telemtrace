"""Corner trainer, qualifying, target time, mistakes, overtakes, tyre life, long races, personalities and voices."""
import json
import re
import sys
import tkinter as tk
from pathlib import Path

import _track as T
import pytest

from gt7telem import config
from gt7telem.raceeng import controller as C
from gt7telem.raceeng import personality as P
from gt7telem.raceeng import voice_out as V
from gt7telem.raceeng.drive import Drive, wheels_off
from gt7telem.raceeng.extras import FLASH_CHOICES, Extras
from gt7telem.raceeng.live import QUESTIONS, Engineer, Setup

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from race_replayer import Race  # noqa: E402


class All:
    """Engineer, extras and drive together, as the controller runs them, on the made-up circuit of _track.py."""

    def __init__(self, race_laps=0, **setup):
        self.e = Engineer(Setup(**{"tyre_wear": False, **setup}))
        self.x = Extras(self.e)
        self.d = Drive(self.e, self.x)
        self.t, self.said, self.race_laps, self.last = 0.0, [], race_laps, 0
        self.snap({"lap_number": 0, "speed_kmh": 60.0, "track_position": 0.0, "fuel_remaining": 80.0})

    def snap(self, s):
        s = {"total_laps": self.race_laps, "last_lap_ms": self.last, "fuel_capacity": 100.0, **s}
        self.e.feed(s, self.t)
        self.x.feed(s, self.t)
        self.d.feed(s, self.t)
        c = self.e.tick(self.t, s)
        if c:
            self.said.append((s["lap_number"], round(s["track_position"]), c.text))
        self.t += 0.1

    def lap(self, n, fuel=80.0, edit=None, **kw):
        t0 = self.t
        for s in T.lap(lap_no=n, fuel=fuel, **kw)[0]:
            self.snap(edit(s) if edit else s)
        self.last = int((self.t - t0) * 1000)

    def texts(self, *words):
        return [(lap, c) for lap, _p, c in self.said if any(w in c for w in words)]


# -- qualifying ---------------------------------------------------------------------------------
def test_qualifying():
    a = All()
    a.d.on["quali"], a.x.on["delta"] = True, False
    a.lap(1, slow={2: 20})
    a.lap(2)
    a.lap(3, slow={2: 3})
    for n in (4, 5, 6):
        a.lap(n, slow={2: 30})
    a.lap(7)
    got = {lap: c for lap, c in a.texts("Go again", "Back off", "off your best", "New best")}
    # the time at the line is the lap that just ended
    assert "That's your banker" in got[2] and "New best, by" in got[3]
    assert "Close. Go again." in got[4] and "off your best." in got[5] and "Go again" not in got[5]
    assert "Back off for a lap" in got[6] or "Back off for a lap" in got[7]
    said = float(re.match(r"1 (\d+\.\d)", got[3]).group(1)) + 60
    assert said == pytest.approx(T.lap()[1], abs=0.15)


def test_qualifying_warns_about_fuel_and_out_lap():
    a = All()
    a.d.on["quali"] = True
    for n, fuel in ((1, 13.0), (2, 10.0), (3, 7.0), (4, 4.0), (5, 1.0)):
        a.lap(n, fuel=fuel)
    assert a.texts("Fuel for one more") and a.texts("out of fuel for another lap")
    assert all("Go again" not in c for _l, c in a.texts("out of fuel"))


def test_qualifying_is_off_until_you_switch_it_on_and_never_in_a_race():
    a = All()
    a.lap(1)
    a.lap(2)
    assert not a.texts("banker")
    r = All(race_laps=5)
    r.d.on["quali"] = True
    for n in (1, 2, 3):
        r.lap(n)
    assert not r.texts("banker", "New best, by")


# -- target -------------------------------------------------------------------------------------
def test_target_time():
    a = All()
    quick = T.lap()[1]
    a.d.set_target(quick + 0.3)
    a.x.on["delta"] = False
    a.lap(1, slow={3: 25})
    a.lap(2, slow={3: 25})
    a.lap(3)
    a.lap(4)
    got = dict(a.texts("target"))
    assert "off your target" in got[2] and got[4].startswith("That's your target, by")
    assert "You've done it" in a.d.answer("target")


def test_target_out_of_reach_is_said_once():
    a = All()
    a.d.set_target(T.lap()[1] - 5.0)
    for n in range(1, 8):
        a.lap(n, slow={2: n % 3})
    assert len(a.texts("something new")) == 1


# -- corner trainer -----------------------------------------------------------------------------
def test_corner_trainer_follows_one_corner():
    a = All()
    a.d.set_turn(2)
    a.x.on["delta"] = False
    a.lap(1, slow={2: 15})
    a.lap(2)
    a.lap(3, slow={2: 20})
    a.lap(4, slow={3: 30})                 # another corner: none of our business
    a.lap(5)
    got = dict(a.texts("Turn 2, "))
    assert "That's the one to beat" in got[2] and "best yet by" in got[3]
    assert "off your best there" in got[4] and "same as your best" in got[5]
    cues = [(lap, pos) for lap, pos, c in a.said if c.startswith("Turn 2. ")]
    assert cues and all(lap == 4 and T.CORNERS[1][0] - 500 < pos < T.CORNERS[1][0] for lap, pos in cues)
    a.d.set_turn(9)
    a.lap(6)
    a.lap(7)
    assert a.texts("can't find turn 9")


# -- mistakes -----------------------------------------------------------------------------------
def off_track(start, seconds, a):
    """Four seconds lost on the grass after `start` metres."""
    state = {"done": False}

    def edit(s):
        if s["track_position"] >= start and not state["done"]:
            state["done"] = True
            for _ in range(int(seconds * 10)):
                a.snap({**s, "speed_kmh": 40.0, "surface_type": ("G", "G", "T", "T")})
        return s
    return edit


def test_going_off_is_priced():
    a = All(race_laps=8)
    for n in (1, 2, 3):
        a.lap(n)
    a.lap(4, edit=off_track(1360.0, 4.0, a))
    a.lap(5)
    [(lap, text)] = a.texts("That off")
    assert lap == 5 and "at turn 2" in text
    assert float(re.search(r"about (\d+\.\d)", text).group(1)) == pytest.approx(4.0, abs=0.3)
    assert a.d.mistakes_words().startswith("1 mistake cost about")


def test_pit_stops_and_kerbs_are_not_mistakes():
    a = All(race_laps=8)
    for n in (1, 2, 3):
        a.lap(n)
    a.lap(4, edit=lambda s: {**s, "surface_type": ("C", "C", "T", "T")})
    a.e.actual_boxes.append(5)
    a.lap(5, edit=off_track(3300.0, 20.0, a))
    a.lap(6)
    assert not a.d.mistakes and not a.texts("That off")
    assert wheels_off("TTGG") == 2 and wheels_off(("T", "C", "T", "T")) == 0 and wheels_off(None) == 0 and wheels_off(3) == 0


def test_a_knock_is_not_a_spin():
    """On a real console a tap on the wall at 160 km/h reads over 1.4 rad/s for up to 0.15 s, still pointing forwards."""
    def jerk(seconds):
        a = All(race_laps=5)
        a.lap(1)
        for i in range(int(seconds * 60) + 1):
            a.d.watch_mistakes({"ang_y": -1.6}, 160.0, 2900.0 + i, 500.0 + i / 60)
        return [k for _at, k in a.d.events if k == "spin"]
    assert not jerk(0.15) and jerk(0.6) == ["spin"]


# -- overtakes ----------------------------------------------------------------------------------
def test_overtakes_from_the_game():
    a = All(race_laps=4)
    where = {1: 8, 2: 6, 3: 7, 4: 5}
    for n in (1, 2, 3, 4):
        a.lap(n, edit=lambda s, n=n: {**s, "current_position": where[n]})
    assert a.d.answer("overtakes") == "Started P8, now P5. Up 3 places overall. Gained 4 on laps 2 and 4. Lost 1 on lap 3."
    a.lap(5)
    assert a.e.finished and "finished P5" in a.e.debrief


def test_overtakes_tapped_in_when_the_game_sends_nothing():
    a = All(race_laps=3)
    assert "tap plus or minus" in a.d.overtakes()
    a.lap(1, edit=lambda s: {**s, "current_position": 9 if s["track_position"] < 50 else -1})
    assert a.d.answer("place_up") == "Place gained. P8."
    a.lap(2)
    a.d.answer("place_up")
    assert a.d.answer("place_down") == "Place lost. P8."
    assert a.d.overtakes() == "Started P9, now P8. Up 1 place overall. Gained 2 on laps 1 and 2. Lost 1 on lap 2."


# -- tyres and long races -----------------------------------------------------------------------
class Replay:
    """The race replayer with everything on."""

    def __init__(self, **setup):
        self.__dict__["eng"] = Engineer(Setup(**setup))
        self.__dict__["x"] = Extras(self.eng)
        self.__dict__["d"] = Drive(self.eng, self.x)

    def __getattr__(self, k):
        return getattr(self.eng, k)

    def feed(self, d, now):
        self.eng.feed(d, now)
        self.x.feed(d, now)
        self.d.feed(d, now)


def test_tyre_life_matches_the_wear_put_in():
    r = Race(laps=24, burn=0.0, deg=0.1, driver="miss", seed=2)
    both = Replay(tyre_wear=True)
    r.run(both)
    calls = [(lap, c.text) for _t, lap, _p, c in r.said if "good lap" in c.text or "about done" in c.text]
    assert 1 <= len(calls) <= 2                                # five to go, then two
    lap, text = calls[0]
    left = int(re.search(r"About (\d+)", text).group(1))
    assert (lap - 1) + left == pytest.approx(15, abs=4)        # 0.1 s a lap: 1.5 s slower after 15 laps


def test_tyre_life_stays_quiet_without_data():
    e = Engineer(Setup(tyre_wear=True))
    d = Drive(e, Extras(e))
    assert "can't tell yet" in d.tyre_life()
    e.wear = False
    assert d.tyre_life() == "Tyre wear is off."


def test_endurance():
    r = Race(minutes=250.0, burn=6.0, deg=0.05, seed=3, refuel_rate=10.0)
    both = Replay(minutes=250.0, tyre_wear=True, refuel_rate=10.0)
    r.run(both)
    hours = [c.text for *_x, c in r.said if re.match(r"\d+ hours? done", c.text)]
    assert [h.split(" done")[0] for h in hours] == ["1 hour", "2 hours", "3 hours", "4 hours"]
    assert "lapping in" in hours[0] and ("Next stop, lap" in hours[0] or "No more stops" in hours[0])
    assert len([1 for *_x, c in r.said if "Take a break" in c.text]) == 2
    short = Race(laps=10, burn=0.0, deg=0.0)
    both = Replay(tyre_wear=False)
    short.run(both)
    assert not [1 for *_x, c in short.said if "hour" in c.text]


def test_ten_minutes_away_counts_as_a_break():
    e = Engineer(Setup())
    d = Drive(e, Extras(e))
    d.break_time(100.0, 0.0)
    for t in range(0, 7000, 10):
        d.break_time(100.0, float(t))
    d.break_time(100.0, 8000.0)
    assert d.driving_since == 8000.0 and d.breaks == 0


# -- personalities and your own lines -----------------------------------------------------------
def test_every_style_keeps_the_facts():
    for name, lines in P.STYLES.items():
        for key, options in lines.items():
            must = set.intersection(*(P.fields(x) for x in P.original(key)))
            for line in options:
                assert P.problem(key, line) == "", (name, key, line)
                assert must <= P.fields(line), (name, key, line)
    assert set(P.TITLES) <= {**P.MAIN, **P.EXTRA}.keys()


def test_same_race_same_facts_in_every_personality():
    seen = {}
    for name in P.NAMES:
        r = Race(laps=20, burn=8.0, deg=0.15, refuel_rate=5.0, seed=4)
        both = Replay(tyre_wear=True, refuel_rate=5.0)
        both.eng.say.table, both.x.say.table = P.tables(name)
        r.run(both)
        seen[name] = (r.pits, sorted(set(re.findall(r"[Ff]uel to \d+", " ".join(r.texts())))))
    assert len({str(v) for v in seen.values()}) == 1
    assert any("Come on in" in x or "bring it in" in x for x in P.STYLES["chill"]["box_now"])


def test_own_lines_fall_back_when_broken(tmp_path):
    f = tmp_path / "lines.json"
    f.write_text(json.dumps({"purple": ["Bas, best lap!", "{oops}", "{"], "corner": ["{turn!r}"], "gain": "nope", "zzz": ["x"]}), encoding="utf-8")
    main, extra = P.tables("hype", P.load_mine(f))
    assert main["purple"] == ["Bas, best lap!"]
    assert main["corner"] == P.STYLES["hype"]["corner"] and main["gain"] == P.STYLES["hype"]["gain"] and "zzz" not in main
    assert extra["go"] == P.STYLES["hype"]["go"]
    f.write_text("not json")
    assert P.load_mine(f) == {} and P.tables("nobody")[0] == P.MAIN
    assert "You can use {tenths}, {turn}" in P.problem("corner", "{speed}") and P.problem("purple", "{x}").endswith("no numbers.")
    P.save_mine(f, {"flag": ["Done, dude."], "purple": ["{bad}"]})
    assert P.load_mine(f) == {"flag": ["Done, dude."]}


# -- voice --------------------------------------------------------------------------------------
def test_voice_settings_reach_the_voice():
    env = V.voice_env("Mark", 9.0, -1.0)
    assert env["TRACE_VOICE"] == "Mark" and env["TRACE_RATE"] == "2.00" and env["TRACE_VOLUME"] == "0.00"
    opened = []

    class Fake:
        name = "fake"

        def say(self, t):
            opened[-1].append(t)

        def close(self):
            opened[-1].append("closed")

    s = V.Speaker(backend_factory=lambda: opened.append([]) or Fake())
    s.say("one")
    s.set_voice("Mark", 1.2, 0.5)
    s.set_voice("Mark", 1.2, 0.5)
    s.say("two")
    s.close()
    assert opened == [["one", "closed"], ["two", "closed"]]


def test_clicking_test_again_and_again_says_it_once():
    import threading
    said, started, go = [], threading.Semaphore(0), threading.Semaphore(0)

    class Slow:
        name = "slow"

        def say(self, t):
            said.append(t)
            started.release()
            assert go.acquire(timeout=5)

        def close(self):
            pass

    s = V.Speaker(backend_factory=Slow)
    for _ in range(8):
        s.preview("box", "Mark")
    assert started.acquire(timeout=5)
    for _ in range(8):
        s.preview("box", "Mark")
    for text in ("chill", "hype", "hype", "strict", "strict"):       # trying others: only the last one is worth hearing
        s.preview(text, "Mark")
    go.release()
    assert started.acquire(timeout=5) and said == ["box", "strict"]
    go.release()
    for _ in range(500):
        if not s.speaking:
            break
        threading.Event().wait(0.01)
    s.preview("box", "Mark")                                         # finished, so it can be heard again
    go.release()
    s.close()
    assert said == ["box", "strict", "box"] and not s.speaking


def test_quieter_halves_a_wav(tmp_path):
    import wave
    p = str(tmp_path / "a.wav")
    with wave.open(p, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(b"\x10\x27" * 10)
    V.quieter(p, 0.5)
    with wave.open(p) as w:
        assert int.from_bytes(w.readframes(1), "little") == 5000 and w.getnframes() == 10


# -- controller ---------------------------------------------------------------------------------
class Quiet:
    speaking, name = False, "test"

    def __init__(self):
        self.lines, self.how = [], None

    def say(self, t):
        self.lines.append(t)

    def set_voice(self, *how):
        self.how = how

    def close(self):
        pass


def test_race_rules_are_picked_up_while_it_runs(monkeypatch, tmp_path):
    clock, cfg = [0.0], {}
    monkeypatch.setattr(C.config, "load", lambda: cfg)
    monkeypatch.setattr(C, "lines_file", lambda: tmp_path / "lines.json")
    ctl = C.Controller(speaker=Quiet(), clock=lambda: clock[0], pit_store=C.PitStore(tmp_path / "p.json"))
    e = ctl.engineer
    d = {"lap_number": 0, "total_laps": 0, "track_position": 5.0, "speed_kmh": 180.0, "fuel_remaining": 90.0, "last_lap_ms": 90000}

    def frame(t, **changed):
        clock[0] = t
        ctl._frame({**d, **changed}, ("", "", ""))

    try:
        frame(0.0)
        assert not e.timed()
        cfg.update(ENGINEER_RACE_MINUTES=60.0, ENGINEER_COMPOUND="hard", ENGINEER_TYRE_WEAR="on", ENGINEER_CHATTINESS="quiet")
        frame(3.0)                                              # before the start: everything counts
        assert e.timed() and e.compound == "Hard" and e.used == {"Hard"} and e.wear is True and e.radio.chattiness == "quiet"
        frame(4.0, lap_number=1)
        for n in range(2, 6):
            frame(4.0 + 90 * (n - 1), lap_number=n, fuel_remaining=90.0 - 8 * (n - 1))
        assert e.lap == 5 and e.laps_left() == 36 and e.plan is not None
        done, laps = e.elapsed(), len(e.live_laps)
        cfg.update(ENGINEER_RACE_MINUTES=30.0, ENGINEER_MANDATORY_STOPS=2, ENGINEER_COMPOUND="soft")
        frame(370.0, lap_number=5, fuel_remaining=57.0)         # in the race: new rules and a new plan, nothing lost
        assert e.laps_left() == 16 and e.plan.strategies[0].stops >= 2
        assert e.lap == 5 and len(e.live_laps) == laps and e.elapsed() >= done and e.compound == "Hard"
    finally:
        ctl.close()


def test_controller_uses_the_settings(monkeypatch, tmp_path):
    clock, cfg = [0.0], {"ENGINEER_TRAIN_TURN": 5, "ENGINEER_TARGET_S": 91.5, "ENGINEER_QUALI": True, "ENGINEER_PERSONALITY": "strict",
                         "ENGINEER_VOICE": "Mark", "ENGINEER_VOICE_SPEED": 1.3}
    monkeypatch.setattr(C.config, "load", lambda: cfg)
    monkeypatch.setattr(C, "lines_file", lambda: tmp_path / "lines.json")
    P.save_mine(tmp_path / "lines.json", {"flag": ["Shabash!"]})
    voice = Quiet()
    ctl = C.Controller(setup=Setup(tyre_wear=False), speaker=voice, clock=lambda: clock[0], pit_store=C.PitStore(tmp_path / "p.json"))
    try:
        d = {"lap_number": 1, "total_laps": 9, "track_position": 5.0, "speed_kmh": 180.0, "fuel_remaining": 90.0}
        ctl._frame(d, ("", "", ""))
        assert ctl.drive.turn == 5 and ctl.drive.target == 91.5 and ctl.drive.on["quali"] and voice.how == ("Mark", 1.3, 1.0)
        assert ctl.engineer.say.table["flag"] == ["Shabash!"] and ctl.engineer.say.table["purple"] == ["Best lap. Do it again."]
        clock[0] = 1.0
        ctl._command("place_up")
        ctl._speak()
        assert voice.lines[-1] == "Place gained."
        s = ctl.state()
        assert s["laps_left"] == 9 and s["fuel_laps"] is None and s["last_call"] == "Place gained."
        for cmd in FLASH_CHOICES:
            assert cmd in (*QUESTIONS, *C.DR.QUESTIONS, *C.DR.COMMANDS, "repeat", "mute", "new_tyres", "boxing", "none")
    finally:
        ctl.close()


# -- windows ------------------------------------------------------------------------------------
@pytest.fixture
def root():
    try:
        r = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    r.withdraw()
    yield r
    r.destroy()


def test_race_screen(root):
    from gt7telem.windows.race_screen import RaceScreen
    w = RaceScreen(root, full=False)
    w.show({"lap": 4, "box": 5, "racing": True, "fuel_laps": 6.24, "laps_left": 9, "delta": -0.31, "text": "Box next lap.", "urgent": False})
    assert [w.cells[k].cget("text") for k in ("box", "fuel", "delta", "laps")] == ["NEXT LAP", "6.2 LAPS", "-0.3", "9"]
    assert w.call.cget("text") == "Box next lap."
    w.show({"lap": 0, "box": None, "racing": False})
    assert [w.cells[k].cget("text") for k in ("box", "fuel", "delta", "laps")] == ["--"] * 4
    w.destroy()


def test_setup_window(root, monkeypatch, tmp_path):
    from gt7telem.windows import engineer_setup as S
    saved, heard = {}, []
    monkeypatch.setattr(config, "save", lambda **k: saved.update(k) or True)
    monkeypatch.setattr(S, "lines_file", lambda: tmp_path / "lines.json")
    w = S.EngineerSetup(root, lambda: {"on": False, "now": 0, "last": 0}, lambda *a: heard.append(a), list_voices=lambda: ["Microsoft Mark"])
    w.set_turn("5")
    w.set_target("1:31.5")
    assert saved["ENGINEER_TRAIN_TURN"] == 5 and saved["ENGINEER_TARGET_S"] == 91.5
    w.set_target("abc")
    assert "1:31.5" in w.status.cget("text") and saved["ENGINEER_TARGET_S"] == 91.5
    w.set_turn("x")
    assert "turn number" in w.status.cget("text")
    w.set_style("hype")
    w.voice.set("Microsoft Mark")
    w.scales["ENGINEER_VOICE_SPEED"].set(120)
    w.test_voice()
    assert heard[-1] == (P.STYLES["hype"]["box_now"][0].format(service="Fuel to 62, mediums."), "Microsoft Mark", 1.2, 1.0)
    w.when.set("Best lap")
    w.show_lines()
    w.lines.delete("1.0", "end")
    w.lines.insert("1.0", "Shabash {turn}")
    w.save_lines()
    assert "isn't available" in w.status.cget("text") and P.load_mine(tmp_path / "lines.json") == {}
    w.lines.delete("1.0", "end")
    w.lines.insert("1.0", "Shabash!\nMast lap!")
    w.save_lines()
    assert P.load_mine(tmp_path / "lines.json") == {"purple": ["Shabash!", "Mast lap!"]}
    w.hear_line()
    assert heard[-1][0] == "Shabash!"
    for title in w.titles:                       # every situation can be heard as it comes
        w.when.set(title)
        w.show_lines()
        w.hear_line()
    w.when.set("Best lap")
    w.reset_lines()
    assert P.load_mine(tmp_path / "lines.json") == {}
    w.destroy()


@pytest.mark.parametrize("text, want", [("1:31.5", 91.5), ("91.5", 91.5), ("1:31,5", 91.5), ("", 0.0), ("1:75", None), ("5", None), ("fast", None), ("12:01", 721.0)])
def test_lap_times_typed(text, want):
    from gt7telem.windows.engineer_setup import parse_time, show_time
    assert parse_time(text) == want
    if want:
        assert parse_time(show_time(want)) == want
