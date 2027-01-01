import json
import os

import numpy as np
import pandas as pd
import pytest

from gt7telem.analysis import setup_lab as S


def frame(under=False, spin=None, n=400, driven="rear"):
    """A lap that is half cornering on the throttle and half straight."""
    d = {"speed_kmh": np.full(n, 120.0), "throttle": np.full(n, 1.0), "brake": np.zeros(n), "wheel_base": np.full(n, 2.6)}
    ang = np.where(np.arange(n) < n // 2, 0.06, 0.0)
    expect = 120 / 3.6 * np.tan(ang) / 2.6
    d["wheel_steering_angle_l"] = d["wheel_steering_angle_r"] = ang
    d["ang_y"] = expect * (0.5 if under else 1.0)
    for k in ("fl", "fr", "rl", "rr"):
        d[f"tyre_slip_{k}"] = np.full(n, 1.0)
    e = "f" if driven == "front" else "r"
    if spin in ("one", "both"):
        d[f"tyre_slip_{e}l"] = np.where(np.arange(n) < n // 4, 1.3, 1.03)
        d[f"tyre_slip_{e}r"] = np.where(np.arange(n) < n // 4, 1.3 if spin == "both" else 1.02, 1.03)
    return pd.DataFrame(d)


def laps(times, **m):
    return [{"t": t, "m": m} for t in times]


def test_measures_what_the_car_does():
    assert S.measure(frame(under=True))["under_exit"] == 1.0
    one, both = S.measure(frame(spin="one")), S.measure(frame(spin="both"))
    assert one["spin_one"] == 0.25 and one["spin_both"] == 0 and both["spin_both"] == 0.25 and both["spin_one"] == 0
    assert S.measure(frame(spin="one", driven="front"), "front")["spin_one"] == 0.25 and S.measure(frame(spin="one", driven="front"))["spin_one"] == 0
    assert S.measure(frame().head(20)) == {}


def test_guesses_the_driven_wheels():
    assert S.guess_driven(frame(spin="both")) == "rear" and S.guess_driven(frame(spin="both", driven="front")) == "front"
    both = frame(spin="both")
    both["tyre_slip_fl"] = both["tyre_slip_fr"] = both["tyre_slip_rl"]
    assert S.guess_driven(both) == "all" and S.guess_driven(frame()) == "rear"


def test_every_cure_is_a_real_setting():
    for problem, cures in S.CURES.items():
        assert problem == "speed" or problem in S.PROBLEMS
        for raw, way, why in cures:
            for driven in ("front", "rear", "all"):
                assert S._resolve(raw, driven) in S.SETTINGS and way in (1, -1) and why.endswith(".")
    assert "rear" in S.words("bb", 1) and "minus is front" in S.SETTINGS["bb"].menu         # GT7: -5 front, +5 rear


def test_choosing():
    parts = ["susp", "lsd", "aero"]
    first = S.choose({"under_mid": 0.3, "lockup": 0.1}, [], "rear", parts)
    assert (first["problem"], first["setting"], first["way"]) == ("under_mid", "arb_f", -1)
    # put back: never again, nor its opposite. Kept: again, up to three times
    drop = [{"setting": "arb_f", "way": -1, "result": "drop"}]
    assert S.choose({"under_mid": 0.3}, drop, "rear", parts)["setting"] == "arb_r"
    keep = [{"setting": "arb_f", "way": -1, "result": "keep"}]
    assert S.choose({"under_mid": 0.3}, keep, "rear", parts)["setting"] == "arb_f" and S.choose({"under_mid": 0.3}, keep * 3, "rear", parts)["setting"] == "arb_r"
    assert S.choose({"over_mid": 0.3}, [{"setting": "arb_r", "way": 1, "result": "keep"}], "rear", parts)["setting"] == "aero_r"
    # only what the car has
    assert S.choose({"under_mid": 0.3}, [], "rear", [])["setting"] == "bb"
    assert S.choose({"spin_one": 0.3}, [], "front", ["susp"])["setting"] == "arb_f"
    everything = [{"setting": s, "way": w, "result": "drop"} for s in S.SETTINGS for w in (1, -1)]
    assert S.choose({"under_mid": 0.3}, everything, "rear", parts) is None


def test_verdicts():
    a = laps([90.0, 90.1, 90.2])
    assert S.verdict(a, laps([89.0, 89.1]), "x")["result"] == "more"
    v = S.verdict(a, laps([89.0, 89.1, 89.2]), "x")
    assert v["result"] == "keep" and v["sure"] and v["delta"] == pytest.approx(-1.0) and "1.00 s a lap quicker" in v["text"]
    assert S.verdict(a, laps([91.0, 91.1, 91.2]), "x")["result"] == "drop"
    assert "2 more laps" in S.verdict(a, laps([90.0, 90.1, 90.2]), "x")["text"]
    assert S.verdict(a, laps([90.0, 90.1, 90.2, 90.1, 90.1]), "x")["result"] == "drop"
    calmer = S.verdict(laps([90.0, 90.1, 90.2], over_mid=0.3), laps([90.0, 90.1, 90.2, 90.1, 90.1], over_mid=0.1), "over_mid")
    assert calmer["result"] == "keep" and "behaves better" in calmer["text"]
    # one spin doesn't decide it
    assert S.verdict(a, laps([89.0, 89.1, 99.0]), "x")["result"] == "more"


def test_luck_rarely_wins():
    """Laps that vary by 0.25 s: a change that does nothing is mostly put back, half a second is nearly always found."""
    rng = np.random.default_rng(4)

    def kept(effect, n=400):
        won = 0
        for _ in range(n):
            a, b = 90 + rng.normal(0, 0.25, 3), 90 - effect + rng.normal(0, 0.25, 5)
            v = S.verdict(laps(a), laps(b[:3]), "x")
            if v["result"] == "more":
                v = S.verdict(laps(a), laps(b), "x")
            won += v["result"] == "keep"
        return won / n
    assert kept(0.0) < 0.2 and kept(0.6) > 0.9 and kept(-0.6) < 0.01


def test_a_whole_session(tmp_path):
    f = tmp_path / "lab.json"
    lab = S.Lab("Mazda", "Spa", "rear", ["susp"], since="20261224_100000")
    n = iter(range(99))

    def drive(times, **m):
        return [lab.add_lap(f"{next(n)}.json", t, m) for t in times][-1]
    assert lab.laps_now() == (0, 3) and drive([90.0, 99.0, 90.2], under_mid=0.3) == ""          # the slow one doesn't count
    assert drive([90.1], under_mid=0.3) == "Front anti-roll bar: 1 softer." and lab.stage == "change"
    assert drive([80.0]) == "" and lab.stage == "change"                                        # not changed yet: ignored
    lab.changed("20261224_101000")
    S.save(lab, f)
    lab = S.load("mazda", "SPA", f)                                                             # closed and opened again
    assert lab.stage == "test" and lab.since == "20261224_101000"
    said = drive([89.5, 89.6, 89.4], under_mid=0.2)
    assert said.startswith("Keep it. 0.60 s") and said.endswith("Front anti-roll bar: 1 softer.")
    lab.changed("x")
    said = drive([90.5, 90.6, 90.4], under_mid=0.2)
    assert said.startswith("Put it back.") and said.endswith("back to where it was.") and lab.stage == "back"
    assert lab.kept() == [("Front anti-roll bar", "1 softer")] and lab.total() == pytest.approx(0.6)
    lab.changed("y")
    assert lab.stage == "change" and lab.idea["setting"] == "arb_r"
    lab.skip()
    assert lab.idea["setting"] == "camber_f"
    lab.finish()
    assert lab.total_text() == "You're 0.60 s a lap quicker than when you started."
    json.dumps(lab.as_dict())


def test_only_laps_started_after_the_change_count():
    lab = S.Lab("Mazda", "Spa", since="20261224_100000")
    row = {"car": "mazda", "track": "Spa", "incomplete": False, "time_s": 90.0, "path": "a.json", "recorded_at": "20261224_100100"}
    assert not lab.matches(row) and lab.matches({**row, "recorded_at": "20261224_100130"})
    assert not lab.matches({**row, "recorded_at": "20261224_100230", "track": "Fuji"}) and not lab.matches({**row, "recorded_at": "odd"})


def test_files_that_are_broken(tmp_path):
    f = tmp_path / "lab.json"
    f.write_text("[1")
    assert S.load("a", "b", f) is None and S.load_all(f) == {}


@pytest.mark.skipif(os.name != "nt" and not os.environ.get("DISPLAY"), reason="no display")
def test_the_window(tmp_path):
    import time
    import tkinter as tk

    import _track

    from gt7telem.windows import setup_lab_ui as U
    root = tk.Tk()
    root.withdraw()
    said, clock = [], ["20261220_120500"]
    try:
        _track.save(tmp_path / "ring", "old.json")
        w = U.SetupLabWindow(root, tmp_path, said.append, tmp_path / "lab.json", now=lambda: clock[0])

        def wait(cond):
            end = time.time() + 20
            while not cond() and time.time() < end:
                root.update()
                time.sleep(0.01)
            assert cond()
        wait(lambda: w.pairs)
        w.begin()
        for i in range(3):
            _track.save(tmp_path / "ring", f"new{i}.json", when=f"20261220_12{10 + 3 * i}00", slow={1: i * 0.2})
        w.poll()
        wait(lambda: w.lab.stage == "change")
        assert len(said) == 1 and len(w.lab.used) == 3
        w.changed()
        assert w.lab.stage == "test"
        w.start_page(w.pairs)
        assert w.resume.winfo_manager()
        w.carry_on()
        assert w.lab.stage == "test"
        w.finish()
        assert w.lab.stage == "done"
        w.destroy()
    finally:
        root.destroy()
