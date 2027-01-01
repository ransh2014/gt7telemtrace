"""Lap, race and progress reviews on a made-up circuit where the slow corners are known."""
import time
import tkinter as tk

import _track as T
import pytest

from gt7telem.analysis import reviews
from gt7telem.analysis.lap_charts import load_lap, load_lap_data
from gt7telem.analysis.race_charts import load_race_data
from gt7telem.laps import records
from gt7telem.look import share_card
from gt7telem.windows import review_ui as U


def frame(**kw):
    data, df = load_lap_data(T.lap_file(*T.lap(**kw)))
    return data, df


def review(mine, ref):
    (a, fa), (b, fb) = frame(**mine), frame(**ref)
    return reviews.lap_review(fa, a, fb, a["lap_time_s"], b["lap_time_s"]), a, b, fa, fb


def test_lap_review_names_the_right_corners():
    r, a, b, fa, fb = review(dict(slow={2: 25}, early={3: 40}), {})
    assert {i.turn for i in r.items} == {3, 2}
    assert r.headline == f"{a['lap_time_s'] - b['lap_time_s']:.1f} s off your best"
    assert r.line == "Most of it went in 2 places."
    # checked by hand: the clock from braking for turn 2 to braking for turn 3 on both laps
    turn2 = next(i for i in r.items if i.turn == 2)
    lo, hi = turn2.span[0], 1990.0

    def across(f):
        inside = f[(f.track_position >= lo) & (f.track_position <= hi)]
        return inside.t.iloc[-1] - inside.t.iloc[0]
    assert float(turn2.cost.split()[0]) == pytest.approx(across(fa) - across(fb), abs=0.25)
    assert r.fix in (r.items[0].text, r.items[1].text) and any("later at turn 3" in i.text for i in r.items) and "25 km/h more" in turn2.text
    assert r.good == "You matched your best in 2 of 4 corners."
    assert len(r.map["parts"]) == 2 and len(r.spoken) == 2


def test_lap_review_never_shows_more_than_three():
    r, *_ = review(dict(slow={1: 20, 2: 20, 3: 20, 4: 20}), {})
    assert len(r.items) == 3


def test_time_lost_between_corners_is_not_called_fine():
    data, df = frame()
    rows, t = T.lap()
    for s in rows:                                   # held up for three seconds after turn 2
        s["t"] += 3.0 * min(1.0, max(0.0, (s["track_position"] - 1500.0) / 200.0))
    slow, fs = load_lap_data(T.lap_file(rows, t + 3.0))
    r = reviews.lap_review(fs, slow, df, slow["lap_time_s"], data["lap_time_s"])
    assert [(i.title, i.cost) for i in r.items] == [("After turn 2", "3.0 s")]
    assert r.fix.startswith("Look at the run after turn 2")


def test_a_new_best_and_a_level_lap():
    r, a, b, *_ = review({}, dict(slow={2: 25}))
    assert r.headline.endswith("quicker than your best") and not r.items
    assert r.good.startswith("Turn 2 was") and r.fix == "Nothing big. Do that again."
    r, *_ = review({}, {})
    assert r.headline == "Level with your best" and not r.items


def test_first_lap_and_missing_time():
    data, df = frame()
    for r in (reviews.lap_review(df, data, None, 70.0), reviews.lap_review(df, data, df, 0.0, 70.0)):
        assert "first lap" in r.headline and not r.items and len(r.spoken) == 2


def test_perfect_lap_agrees_with_the_theoretical_tab():
    from gt7telem.analysis.theoretical import theoretical_best
    laps = [("a", frame(slow={2: 25})[1]), ("b", frame(slow={3: 20})[1])]
    p, t = reviews.perfect_lap(laps), theoretical_best(laps)
    assert p["time_s"] == t["theoretical"] and p["gap_s"] == t["gap"]
    assert p["turn"] in (2, 3) and f"Nail turn {p['turn']} first" in p["text"]
    assert reviews.perfect_lap(laps[:1]) is None
    same = frame()[1]
    assert "already holds" in reviews.perfect_lap([("a", same), ("b", same)])["text"]


def test_corner_view_runs_on_one_clock():
    r, _a, _b, fa, fb = review(dict(slow={2: 25}), {})
    v = reviews.corner_view(fa, fb, r.items[0].span)
    assert v["map"] and v["you"]["t"][0] == v["best"]["t"][0] == 0.0
    assert v["you"]["t"][-1] > v["best"]["t"][-1]
    assert min(v["best"]["speed"]) - min(v["you"]["speed"]) == pytest.approx(25, abs=1)
    end = reviews.at_time(v["best"], 999)
    assert end["pos"] == pytest.approx(v["to"], abs=1)
    assert reviews.corner_view(fa, fb[fb.track_position < 900], r.items[0].span) is None


def race(plans, **kw):
    data, df = load_race_data(T.race(plans, **kw))
    return reviews.race_review(df, data)


def test_race_review():
    slow2 = {"slow": {2: 12}}
    r = race([{}, {}, slow2, slow2, slow2, {"slow": {1: 40, 2: 40, 3: 40}}, {}, slow2, slow2], stop_after=(4,))
    assert [i.title for i in r.items] == ["Mistakes", "Turn 2"]
    assert "Lap 6 was well off" in r.items[0].text and r.fix == "Cut out the big mistakes."
    assert "1 stop cost" in r.line and r.headline == "Best lap, on lap 2 of 9"
    assert race([{}, {}, slow2, slow2, slow2, slow2]).fix.startswith("Work on turn 2. It cost about")


def test_race_review_with_nothing_to_fix_or_no_laps():
    r = race([{}] * 6)
    assert not r.items and r.fix == "Nothing big. Do that again." and r.good.startswith("Steady")
    data, df = load_race_data({**T.race([{}]), "samples": T.lap(lap_no=1)[0]})
    assert reviews.race_review(df, data).headline == "No full laps in this recording"


def test_best_stint():
    r = race([{}, *[{"slow": {2: 5}}] * 4, {}, {}, {}, {}, {}], stop_after=(5,))
    assert r.good.startswith("Best stint: laps 7 to 10")


@pytest.fixture
def folder(tmp_path):
    d = tmp_path / "test_ring"
    T.save(d, "a.json", slow={1: 20, 2: 20}, when="20261201_100000")
    T.save(d, "b.json", slow={2: 20}, when="20261208_100000")
    T.save(d, "c.json", when="20261208_110000")
    p, _ = T.save(d, "d.json", slow={3: 20}, when="20261215_100000")
    return tmp_path, p


def test_progress(folder):
    [p] = reviews.progress_list(records.scan_laps(folder[0]))
    assert [d for d, _t in p["days"]] == ["20261201", "20261208", "20261215"] and p["laps"] == 4
    assert p["gain"] == pytest.approx(p["first"] - p["best"]) and p["gain"] > 1
    assert reviews.progress_words(p) == f"{p['gain']:.1f} s quicker than your first day here, over 3 days and 4 laps."
    fixed = reviews.corners_fixed(load_lap(p["first_path"])[1], load_lap(p["best_path"])[1])
    assert {n for n, _s in fixed} == {1, 2}
    assert "one day" in reviews.progress_words({**p, "days": p["days"][:1], "laps": 1})


def test_old_physics_and_partial_laps_are_left_out():
    row = {"car": "a", "track": "b", "time_s": 60.0, "recorded_at": "20261201_1", "path": "x"}
    assert not reviews.progress_list([{**row, "incomplete": True}, {**row, "current_era": False}, {**row, "time_s": 0}])


def test_pictures():
    r, *_ = review(dict(slow={2: 25, 1: 20}, early={3: 40}), {})
    for x in (r, race([{}] * 5), reviews.Review("LAP", "1:00.0", "Your first lap")):
        assert share_card.render_review(x).startswith(b"\x89PNG")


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


def until(root, ready, seconds=20):
    end = time.time() + seconds
    while not ready() and time.time() < end:
        root.update()
        time.sleep(0.01)
    assert ready()


def test_lap_window_and_slow_motion(root, folder, tmp_path):
    said = []
    w = U.LapReviewWindow(root, folder[1], folder[0], said.append)
    until(root, lambda: w.pane.review is not None)
    r = w.pane.review
    assert r.items[0].turn == 3 and r.perfect and "off your best" in r.headline
    w.pane.write_picture(tmp_path / "x.png")
    assert (tmp_path / "x.png").stat().st_size > 5000
    c = w.pane.watch(r.items[0])
    root.update()
    c.t = 1.0
    c.place()
    assert c.you.cget("text").startswith("YOU") and "YOUR BEST" in c.best.cget("text")
    c.toggle()
    assert c.play_btn.cget("text") == "PLAY"
    c.destroy()
    w.destroy()


def test_race_pane(root):
    data, df = load_race_data(T.race([{}, {}, *[{"slow": {2: 12}}] * 4]))
    pane = U.RaceReviewPane(root)
    pane.load_race(data, df)
    until(root, lambda: pane.review is not None)
    c = pane.watch(next(i for i in pane.review.items if i.turn == 2))
    assert c is not None and c.versus.startswith("lap ")
    c.destroy()
    pane.destroy()


def test_unreadable_lap_says_so(root, tmp_path):
    bad = tmp_path / "x.json"
    bad.write_text("{}")
    w = U.LapReviewWindow(root, bad, tmp_path)
    assert w.pane.review is None and "Couldn't open" in w.pane.winfo_children()[0].cget("text")
    w.destroy()


def test_progress_window(root, folder):
    w = U.ProgressWindow(root, folder[0])
    until(root, lambda: w.todo.cget("text"))
    assert w.big.cget("text").startswith("-") and "Fixed since day one: turn" in w.fixed.cget("text")
    w.destroy()


def test_newest_job_wins(root):
    got, wk = [], U.Worker(root)
    wk.run(lambda: time.sleep(0.2) or 1, lambda v, e: got.append(v))
    wk.run(lambda: 2, lambda v, e: got.append(v))
    until(root, lambda: got)
    time.sleep(0.3)
    root.update()
    assert got == [2]


def test_spoken_review_waits_for_a_race_to_end(monkeypatch):
    from types import SimpleNamespace

    from gt7telem import config
    from gt7telem.windows.dashboard import App
    said = []
    ctl = SimpleNamespace(racing=False, talking=False, announce=said.append)
    app = SimpleNamespace(_engineer_ctl=ctl)
    monkeypatch.setattr(config, "VOICE_ENABLED", True)
    monkeypatch.setattr(config, "load", lambda: {})
    _r, a, b, fa, fb = review(dict(slow={2: 25}), {})
    App._speak_review(app, fa, fb, a["lap_time_s"], b["lap_time_s"])
    assert len(said) == 1 and "Next lap:" in said[0]
    ctl.racing = True
    App._speak_review(app, fa, fb, a["lap_time_s"], b["lap_time_s"])
    assert len(said) == 1
