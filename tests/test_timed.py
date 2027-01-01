"""Races on time: GT7 gives no length, so TRACE asks, then records from the start to the flag by itself."""
from types import SimpleNamespace

import pytest

from gt7telem.core import recorder, timed, udp


@pytest.mark.parametrize("text, minutes", [("30", 30), ("90 min", 90), ("1:30", 90), ("1h30", 90), ("24h", 1440), ("1440", 1440), ("1", 1),
                                           ("0", None), ("1441", None), ("24:01", None), ("", None), ("abc", None), ("-5", None), ("1.5", None), ("0:00", None)])
def test_what_you_can_type(text, minutes):
    assert timed.minutes_of(text) == minutes


def test_a_day_long_race_fits_in_the_recording():
    assert timed.rate(60, 60) == 60 and timed.rate(60, 0) == 60
    for m in (1, 30, 60, 120, 360, 1440):
        assert timed.rate(60, m) * m * 60 < recorder.RACE_SAMPLE_MAX


@pytest.fixture
def game(monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(udp, "time", SimpleNamespace(time=lambda: clock[0]))
    for name, value in {"_race_active": False, "_race_timed": False, "_speed_hold_start": None, "_prev_paused": False, "_prev_loading": False,
                        "_grid_start_armed_until": 0.0, "_event_callbacks": {}, "_debug_prev_state": {}, "_loading_since": None,
                        "_race_left_since": None, "_race_top_lap": 0, "timed": timed.TimedRace()}.items():
        monkeypatch.setattr(udp, name, value)
    fired = []
    for event in ("race_start", "race_end"):
        udp.register_event(event, lambda p, event=event: fired.append((event, p["lap_number"], bool(p.get("race_abandoned")))))

    def drive(lap, seconds, speed=180.0, pos=20, total=0, hz=10, **kw):
        p = {"paused": False, "car_on_track": True, "loading": False, "speed_kmh": speed, "lap_number": lap, "total_laps": total, "current_position": pos, **kw}
        for _ in range(round(seconds * hz)):
            udp._check_events(p)
            clock[0] += 1 / hz
        return p
    return SimpleNamespace(drive=drive, fired=fired, t=udp.timed, clock=clock)


def race(g, laps, lap_s=140):
    for lap in range(1, laps + 1):
        g.drive(lap, lap_s)


def test_starts_and_ends_by_itself(game):
    game.drive(0, 1, loading=True)
    p = game.drive(0, 10)
    assert game.t.ask(p, game.clock[0]) or game.t.ask(p, game.clock[0] + 2)
    assert game.fired == []                       # not before you said how long
    game.t.answer(60)
    game.drive(0, 5)
    assert game.fired == [("race_start", 0, False)]
    race(game, 25)                                # 25 laps are 58:20, so the flag is at the end of lap 26
    assert len(game.fired) == 1
    game.drive(26, 140)
    game.drive(27, 60)                            # the cool down lap starts nothing new and asks nothing
    assert game.fired[1:] == [("race_end", 27, False)]
    assert not game.t.ask(p, game.clock[0]) and not game.t.ask(p, game.clock[0] + 5)


def test_a_pause_does_not_count(game):
    game.t.answer(5)
    game.drive(1, 150)
    game.drive(1, 600, paused=True)
    game.drive(2, 140)
    assert [e for e, *_ in game.fired] == ["race_start"]
    game.drive(3, 140)
    game.drive(4, 5)
    assert game.fired[-1] == ("race_end", 4, False)


def test_time_trials_and_counted_races_are_left_alone(game):
    game.t.minutes = 60.0                          # still set from the last race
    game.drive(1, 200, pos=-1)
    assert game.fired == []
    p = game.drive(1, 5, pos=-1)
    game.t.minutes = 0.0
    assert not game.t.ask(p, 0.0) and not game.t.ask(p, 99.0)
    game.t.minutes = 1.0
    game.drive(-1, 1)
    for lap in (1, 2, 3, 4):
        game.drive(lap, 90, total=3)
    assert game.fired == [("race_start", 1, False), ("race_end", 4, False)]


@pytest.mark.parametrize("leave", [dict(lap=-1, seconds=0.5), dict(lap=3, seconds=2, loading=True), dict(lap=1, seconds=3)])
def test_quit_or_restart_ends_it_and_keeps_the_length(game, leave):
    game.t.answer(30)
    race(game, 3)
    game.drive(**leave)
    assert game.fired[1][0] == "race_end" and game.fired[1][2]
    assert game.t.minutes == 30 and not game.t.done
    game.drive(1, 5)
    assert game.fired[-1][0] == "race_start"


def test_not_on_time_is_asked_once(game):
    p = game.drive(1, 2)
    game.t.skip()
    assert not game.t.ask(p, 0.0) and not game.t.ask(p, 99.0)
    game.drive(-1, 1)                             # another session: ask again
    game.drive(1, 1)
    assert not game.t.ask(p, 100.0) and game.t.ask(p, 102.0)


def test_engineer_ignores_old_minutes_in_a_race_with_laps():
    from gt7telem.raceeng.live import Engineer, Setup
    e = Engineer(Setup(minutes=60.0))
    assert e.timed()
    e.feed({"lap_number": 1, "total_laps": 10, "fuel_remaining": 90.0, "car_on_track": True, "speed_kmh": 100.0}, 1.0)
    assert not e.timed() and e.laps_left() == 10
