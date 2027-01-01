"""Real corner numbers and names, the road's edges, the layout from a lap's shape, and laps recorded from replays."""
import json

import numpy as np
import pandas as pd
import pytest

from gt7telem.analysis import coach, corners, reviews
from gt7telem.core import recorder as rec
from gt7telem.data import trackdetect, tracks, trackshape
from gt7telem.laps import records
from gt7telem.online import leaderboard, sharelink


def drive(name, grip=16.0, top=75.0, wide=0.0):
    """One lap of a layout by a simple car: as fast as the bends allow, `wide` metres off the middle."""
    way = trackshape.path(name)
    loop = np.vstack([way, way[:1]])
    d = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(loop, axis=0).T))])
    s = np.arange(0.0, d[-1], 2.0)

    def smooth(v):
        for _ in range(2):
            v = np.convolve(np.pad(v, 7, mode="wrap"), np.ones(15) / 15, "valid")
        return v
    x, z = smooth(np.interp(s, d, loop[:, 0])), smooth(np.interp(s, d, loop[:, 1]))
    dx, dz = np.gradient(x, 2.0), np.gradient(z, 2.0)
    n = np.hypot(dx, dz)
    bend = (dx * np.gradient(dz, 2.0) - dz * np.gradient(dx, 2.0)) / n ** 3
    v = np.minimum(np.sqrt(grip / np.maximum(np.abs(bend), 1e-5)), top)
    for _ in range(2):
        for i in range(len(v)):
            v[i] = min(v[i], np.sqrt(v[i - 1] ** 2 + 24.0))
        for i in range(len(v) - 1, -1, -1):
            v[i] = min(v[i], np.sqrt(v[(i + 1) % len(v)] ** 2 + 56.0))
    a = np.gradient(v, 2.0) * v
    return pd.DataFrame({"track_position": s, "speed_kmh": v * 3.6, "throttle": (a > -0.5).astype(float), "brake": np.clip(-a / 14.0, 0, 1),
                         "steering": bend, "ang_y": bend * v, "lat_g": bend * v * v / 9.81, "t": np.concatenate([[0.0], np.cumsum(2.0 / v[:-1])]),
                         "world_x": x - dz / n * wide, "world_z": z + dx / n * wide, "lap_number": 1})


def test_every_layout_is_one_trace_knows():
    shapes = trackshape.shapes()
    assert len(shapes) >= 125 and set(shapes) <= set(tracks.all_track_names())
    for name, row in shapes.items():
        numbers = [n for n, _x, _z in trackshape.corners(name)]
        assert numbers == sorted(set(numbers)), name
        assert set(trackshape.names(name)) <= set(numbers), name
        assert all(". " not in v and v.strip() == v for v in trackshape.names(name).values()), name


@pytest.mark.parametrize("name", sorted(n for n in trackshape.shapes() if trackshape.path(n) is not None))
def test_a_lap_says_which_layout_it_was(name):
    lap = drive(name, wide=2.0)
    assert trackshape.same_road(trackshape.layout_of(lap["world_x"], lap["world_z"]), name)
    offered = trackdetect.FingerprintStore("nothing", "nothing").match(trackdetect.fingerprint_of(lap.to_dict("records")))
    assert [n for n, _d in offered] in ([], [trackshape.SAME_ROAD.get(name, name)])       # at the start line it only speaks up when it can only be this one


def test_no_layout_for_part_of_a_lap_or_somewhere_else():
    lap = drive("Suzuka Circuit")
    half = lap[: len(lap) // 2]
    assert trackshape.layout_of(half["world_x"], half["world_z"]) is None
    assert trackshape.layout_of(lap["world_x"] + 400.0, lap["world_z"]) is None
    assert trackshape.layout_of(lap["world_x"] * 0.0, lap["world_z"] * 0.0) is None


def test_corners_have_their_real_numbers():
    lap = drive("Suzuka Circuit")
    numbers = [c.number for c in corners.detect_corners(lap)]
    assert numbers == sorted(numbers) and {2, 3, 4, 5, 6, 7, 12, 16} <= set(numbers)       # the esses are not one corner
    flat = lap.drop(columns=["world_x", "world_z"])
    assert [c.number for c in corners.detect_corners(flat)] == list(range(1, len(corners.detect_corners(flat)) + 1))


def test_reviews_and_cues_say_the_name():
    ref, lap = drive("Autodromo Nazionale Monza", 18.0), drive("Autodromo Nazionale Monza", 16.0, wide=1.7)
    r = reviews.lap_review(lap, {}, ref, float(lap["t"].iloc[-1]), float(ref["t"].iloc[-1]))
    assert "Parabolica" in [i.title for i in r.items] and "The first chicane" in [i.title for i in r.items]
    assert not any("urn 11" in t for t in (r.fix, *r.spoken))
    assert any("m wider at the slowest point" in i.text for i in r.items)
    cues = [t.cue for t in coach.named(coach.analyse(lap, ref, 99), lap)]
    assert any(c.startswith("Parabolica. ") for c in cues)
    view = reviews.corner_view(lap, ref, r.items[0].span)
    assert view["road"] and all(len(p) == 2 for line in view["road"] for p in line)


@pytest.mark.parametrize("text, said", [("Turn 12 cost 0.2 s.", "The hairpin cost 0.2 s."), ("into turn 16.", "into 130R."),
                                        ("turn 13 is next", "turn 13 is next"), ("T12 +0.20s", "T12 +0.20s")])
def test_names_in_a_sentence(text, said):
    assert trackshape.with_names(text, "Suzuka Circuit") == said
    assert trackshape.with_names(text, None) == text


def recorder(tmp_path):
    hooks = rec.Hooks()
    hooks.laps_folder, hooks.track, hooks.car = (lambda: str(tmp_path)), (lambda: "Suzuka Circuit"), (lambda: "GT-R")
    return rec.Recorder(hooks, rec.Session())


@pytest.mark.parametrize("cut, whole", [(0, True), (300, False)])
def test_a_replay_that_stops_at_the_line(tmp_path, monkeypatch, cut, whole):
    monkeypatch.setattr(rec.telem, "get_int", lambda _k: 0)
    r = recorder(tmp_path)
    r.s.replay = True
    samples = drive("Suzuka Circuit").to_dict("records")
    r.save_lap(samples[: len(samples) - cut], None, incomplete=True)
    files = list((tmp_path / "suzuka_circuit" / "replays").glob("*.json"))
    assert len(files) == 1 and list(tmp_path.rglob("*.json")) == files            # no best, no reference lap
    lap = json.loads(files[0].read_text(encoding="utf-8"))
    assert lap["replay"] is True and lap["incomplete"] is not whole
    assert not whole or abs(lap["lap_time_s"] - samples[-1]["t"]) < 0.01
    assert records.scan_laps(tmp_path) == []
    assert "replay" in leaderboard.lap_submission_error(lap)


def test_auto_lap_follows_a_replay(monkeypatch):
    s, st = rec.Session(), rec.AutoLapState()
    d = {"loading": False, "car_on_track": False, "speed_kmh": 200.0, "total_laps": 5}
    assert rec.auto_lap_decide(s, st, d, 0.0, False) is None
    s.replay = True
    assert rec.auto_lap_decide(s, st, d, 1.0, False) is None
    assert rec.auto_lap_decide(s, st, d, 3.0, False) == ("arm",)
    assert rec.auto_lap_decide(s, st, {**d, "loading": True}, 4.0, False) is None
    assert rec.auto_lap_decide(s, st, {**d, "loading": True}, 8.0, False) == ("disarm", "session ended")


def test_an_ordinary_lap_is_untouched(tmp_path, monkeypatch):
    r = recorder(tmp_path)
    r.save_lap(drive("Suzuka Circuit").to_dict("records"), 119_000)
    assert len(records.scan_laps(tmp_path)) == 1 and "replay" not in json.loads(next((tmp_path / "suzuka_circuit").glob("gt_r_*.json")).read_text())
    assert sharelink.sharing_problem({"replay": True, "samples": [{}, {}], "lap_time_s": 90}) is None      # a link to a replay is fine


def test_live_label_only_redraws_changes_and_scrolling_catches_up():
    import tkinter as tk

    import pytest

    from gt7telem.look import uiscroll

    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    try:
        lbl, sent = uiscroll.LiveLabel(root, text="1", fg="red"), []
        real = root.tk.call
        lbl._configure = lambda cmd, cnf, kw: sent.append({**(cnf or {}), **(kw or {})}) or tk.Misc._configure(lbl, cmd, cnf, kw)
        for text in ("2", "2", "3"):
            lbl.config(text=text, fg="red")
        assert [s.get("text") for s in sent] == ["2", "3"] and real
        assert lbl.cget("text") == "3"
        lbl["text"] = "4"
        assert lbl.cget("text") == "4"

        cv = tk.Canvas(root, width=50, height=50, highlightthickness=0, scrollregion=(0, 0, 50, 1000), yscrollincrement=10)
        cv.pack()
        root.update()
        wheel, bar = uiscroll.steady_scroll(cv, wait_ms=1)
        moves, real_scroll = [], cv.yview_scroll
        cv.yview_scroll = lambda n, what: moves.append(n) or real_scroll(n, what)
        for _ in range(5):
            wheel(1)
        root.after(30, root.quit)
        root.mainloop()
        assert moves == [5] and cv.canvasy(0) == 50
        bar("moveto", "0.5")
        root.after(30, root.quit)
        root.mainloop()
        assert cv.canvasy(0) == 500
    finally:
        root.destroy()
