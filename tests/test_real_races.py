"""Things real console recordings do that the made-up races didn't: stops across the line, short loading screens, rolling
starts past the line. The numbers in here come from recorded races."""
import pytest

from gt7telem.analysis import race_charts as rch
from gt7telem.analysis import reviews
from gt7telem.core import udp
from gt7telem.raceeng.data import laps_from_samples
from gt7telem.raceeng.drive import Drive
from gt7telem.raceeng.extras import Extras
from gt7telem.raceeng.live import Engineer, Setup


def race(laps, hz=5):
    """laps: (seconds, start metres, stop=None | (when, still seconds, fuel to)); the box is just past the line when `when` is small."""
    out, t, fuel, last = [], 0.0, 100.0, -1
    for n, (secs, start, stop) in enumerate(laps, 1):
        for i in range(int(secs * hz)):
            at = i / hz
            speed = 180.0
            if stop and stop[0] <= at < stop[0] + stop[1]:
                speed, fuel = 0.0, min(stop[2], fuel + 10.0 / hz) if at > stop[0] + 4 else fuel
            else:
                fuel -= 8.0 / (90 * hz)
            out.append({"lap_number": n, "t": round(t, 3), "speed_kmh": speed, "fuel_remaining": fuel, "last_lap_ms": last,
                        "track_position": start + at / secs * (4400 - start) if start == 0 else at / secs * (4400 - start)})
            t += 1 / hz
        last = int(secs * 1000)
    out.append({**out[-1], "lap_number": len(laps) + 1, "t": round(t, 3), "last_lap_ms": last, "track_position": 0.0})
    return out


def test_a_stop_just_past_the_line_is_one_stop_and_spoils_the_way_in():
    laps = laps_from_samples(race([(90, 0, None), (90, 0, None), (103, 0, None), (108, 0, (5, 14, 90)), (90, 0, None), (90, 0, None)]))
    assert [lp.pit for lp in laps] == [False, False, False, True, False, False]
    assert [lp.inlap for lp in laps] == [False, False, True, False, False, False]
    assert [(lp.stint, lp.age) for lp in laps[2:5]] == [(0, 2), (1, 0), (1, 1)]


def test_standing_before_and_after_the_line_is_still_one_stop():
    laps = laps_from_samples(race([(90, 0, None), (90, 0, None), (103, 0, (99, 4, 0)), (108, 0, (5, 14, 90)), (90, 0, None)]))
    assert sum(lp.pit for lp in laps) == 1 and laps[2].inlap and laps[-1].stint == 1


def test_a_stop_before_the_line_is_as_before():
    laps = laps_from_samples(race([(90, 0, None), (110, 0, (90, 12, 95)), (92, 0, None), (90, 0, None)]))
    assert [lp.pit for lp in laps] == [False, True, False, False] and laps[2].out and not any(lp.inlap for lp in laps)


def test_a_rolling_start_lap_is_never_the_best_lap():
    _d, df = rch.load_race_data({"samples": race([(85, 400, None), (90, 0, None), (91, 0, None)])})
    stats = rch.build_stats({}, df)
    assert [s["full"] for s in rch.lap_split_stats(df)] == [False, True, True]
    assert stats["Best Lap"] == "1:30.000" and stats["Laps"] == "3" and rch.race_card_spec({}, df)["chart"]["best"] == 1
    assert [n for n, _t, _f in rch.race_lap_frames(df)] == [2, 3]


def test_the_race_review_counts_one_stop():
    data = {"samples": race([(90, 0, None), (90, 0, None), (103, 0, None), (108, 0, (5, 14, 90)), (90, 0, None), (90, 0, None)])}
    r = reviews.race_review(rch.load_race_data(data)[1], data)
    assert "1 stop cost 31 s" in r.line and not r.items


@pytest.mark.parametrize("after", [
    [(0, 0, True), (0, 0, False)],              # quit: 0.5 s of loading, then the menu
    [(-1, -1, False)],                          # straight to the menu
    [(0, 5, True), (0, 5, False)],              # restart
])
def test_quitting_and_restarting_end_the_race(monkeypatch, after):
    now = [100.0]
    monkeypatch.setattr(udp.time, "time", lambda: now[0])
    monkeypatch.setattr(udp, "_event_callbacks", {})
    for k, v in (("_race_active", False), ("_speed_hold_start", None), ("_prev_loading", False), ("_prev_paused", False),
                 ("_loading_since", None), ("_grid_start_armed_until", 0.0), ("_race_left_since", None)):
        monkeypatch.setattr(udp, k, v)
    got = []
    udp.register_event("race_start", lambda p: got.append("start"))
    udp.register_event("race_end", lambda p: got.append("quit" if p.get("race_abandoned") else "end"))

    def feed(lap, total, loading, secs, speed=150.0):
        for _ in range(int(secs * 60)):
            udp._check_events({"lap_number": lap, "total_laps": total, "loading": loading, "speed_kmh": speed, "car_on_track": True})
            now[0] += 1 / 60
    feed(1, 5, False, 5)
    feed(2, 5, True, 0.02)                      # the blink of loading at a pit box is not a quit
    feed(2, 5, False, 5)
    assert got == ["start"]
    for lap, total, loading in after:
        feed(lap, total, loading, 0.5, 0.0)
    assert got == ["start", "quit"] + (["start"] if after[0][1] == 5 else [])


def engineer(laps, **kw):
    e = Engineer(Setup(tyre_wear=False, chattiness="chatty", **kw))
    x = Extras(e)
    d, said = Drive(e, x), []
    for s in laps:
        for part in (e, x, d):
            part.feed(s, s["t"])
        c = e.tick(s["t"], s)
        if c:
            said.append(c.text)
    return e, x, d, said


def test_a_hair_short_of_fuel_saves_instead_of_stopping():
    rows, t, fuel = [], 0.0, 100.0
    for lap in range(1, 7):
        for i in range(600):
            rows.append({"lap_number": lap, "total_laps": 6, "t": round(t, 1), "speed_kmh": 180.0, "fuel_remaining": fuel, "track_position": i * 4.0,
                         "last_lap_ms": 60000 if lap > 1 else -1})
            t, fuel = t + 0.1, fuel - (16.9 if lap < 3 else 16.4) / 600
    e, _x, _d, said = engineer(rows)
    assert not e.planned_boxes and not any("box" in s.lower() for s in said), said
    assert any("fuel" in s.lower() for s in said)


def test_places_around_a_stop_are_not_shouted_out():
    rows = race([(90, 0, None), (90, 0, None), (103, 0, None), (108, 0, (5, 14, 90)), (90, 0, None)])
    for s in rows:
        lap, at = s["lap_number"], s["track_position"]
        s["total_laps"] = 5
        s["current_position"] = 8 if lap == 1 else 6 if lap < 4 else 6 if at < 260 else 15 if lap == 4 else 12
    e, _x, d, said = engineer(rows)
    assert e.actual_boxes == [3] and not any("P15" in s for s in said), said
    assert d.pit_places == -9 and "Pit stops cost you 9 places." in e.debrief and "finished P12" in e.debrief
    assert "Slow laps" not in e.debrief
