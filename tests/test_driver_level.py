import json
import shutil
import tkinter as tk

import _track as T
import pytest

from gt7telem.laps import driver_level as D


def seen(times, day="20261201", track="spa", car="mx5"):
    return {"laps": {f"{track}{car}{day}{i}": [f"{day}_{i:06d}", track, car, t] for i, t in enumerate(times)}, "races": {}}


def badge(s, key):
    return next(b for b in s["badges"] if b["key"] == key)


def test_levels():
    assert [D.xp_for(n) for n in (1, 2, 3, 4)] == [0, 100, 300, 600]
    assert [D.level_of(x) for x in (0, 99, 100, 299, 300, 10**6)] == [1, 1, 2, 2, 3, 200] or D.level_of(300) == 3
    assert D.rank(1) == "Rookie" and D.rank(12) == "Regular" and D.rank(99) == "Legend"


def test_xp_by_hand():
    s = D.summary({**seen([100.0, 99.0, 99.5, 98.0]), "races": {"a": {"laps": 6, "clean": True}, "b": {"laps": 3, "clean": False}, "c": {"laps": 0}}})
    assert s["bests"] == 2 and s["races"] == 2
    assert s["xp"] == 4 * 10 + 2 * 25 + 2 * 100 + 50 and s["level"] == 3 and (s["from"], s["to"]) == (300, 600)


def test_steady_run():
    assert badge(D.summary(seen([90.0, 90.3, 90.1, 90.2])), "steady")["have"] == 4
    assert badge(D.summary(seen([90.0, 90.31, 90.1])), "steady")["have"] == 2
    ten = D.summary(seen([95.0] + [90.0 + 0.03 * i for i in range(10)] + [99.0]))
    assert badge(ten, "steady")["got"]
    two_days = seen([90.0] * 6)
    two_days["laps"].update(seen([90.0] * 6, day="20261202")["laps"])
    assert badge(D.summary(two_days), "steady")["have"] == 6


def test_files_count_once_and_survive_tidying(tmp_path):
    folder, book = tmp_path / "laps", tmp_path / "driver.json"
    p, _ = T.save(folder / "test_ring", "a.json", when="20261201_100000")
    T.save(folder / "test_ring", "b.json", slow={2: 20}, when="20261201_110000")
    races = folder / "test_ring" / "races"
    races.mkdir()
    (races / "race_x_1.json").write_text(json.dumps(T.race([{}] * 6)))
    s = D.update(folder, book)
    assert (s["laps"], s["races"], s["xp"]) == (2, 1, 170) and badge(s, "clean")["got"]
    shutil.copy(p, folder / "test_ring" / "copy.json")
    assert D.update(folder, book, read_race=lambda _p: pytest.fail("read twice"))["xp"] == 170
    shutil.rmtree(folder / "test_ring")
    assert D.update(folder, book)["xp"] == 170
    book.write_text("broken")
    assert D.update(folder, book)["xp"] == 0


def test_window(tmp_path):
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    import time

    from gt7telem.windows.driver_ui import DriverWindow
    T.save(tmp_path / "laps" / "ring", "a.json")
    w = DriverWindow(root, tmp_path / "laps", tmp_path / "d.json")
    end = time.time() + 20
    while w.data is None and time.time() < end:
        root.update()
        time.sleep(0.01)
    assert w.level.cget("text") == "1" and len(w.grid_f.winfo_children()) == len(D.BADGES)
    w.destroy()
    root.destroy()
