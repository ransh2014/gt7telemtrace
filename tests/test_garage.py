import json
import os
import time

import _track
import pytest

from gt7telem.laps import garage as G


def row(car, track, t, when="20261201_100000", m=5000.0, **kw):
    return {"car": car, "track": track, "time_s": t, "recorded_at": when, "incomplete": False, "current_era": True, "distance_m": m, "path": "p", **kw}


def test_cars_add_up():
    rows = [row("Supra", "Spa", 150.0), row("supra ", "Spa", 148.0, "20261203_100000"), row("Supra", "Fuji", 100.0, "20261203_110000"),
            row("Supra", "Spa", 90.0, incomplete=True, m=1000.0), row("GT-R", "Spa", 149.0)]
    races = [{"car": "Supra", "track": "Spa", "when": "20261205_100000", "times": [148.0, 151.0, 152.0], "lap_m": 7000.0}]
    a, b = G.cars(rows, races)
    assert a["car"] == "Supra" and a["laps"] == 5 and a["races"] == 1                # the race lap that was also saved counts once
    assert a["km"] == pytest.approx(5 * 3 + 1 + 7 * 2) and len(a["days"]) == 3
    assert a["tracks"][0]["track"] == "Spa" and a["tracks"][0]["best"] == 148.0 and a["quickest"] == ["Spa"] and b["quickest"] == []
    assert a["story"] == ("First drive 1 Dec 2026, 3 days behind the wheel since. Home is Spa: 4 laps there and 1 other track. "
                          "You've found 2.0 s at Spa. It's your quickest car at Spa.")
    assert G.cars([], []) == [] and [G.tier(x) for x in (0, 100, 999, 1000, 9999)] == ["New", "Broken in", "Trusted", "Old friend", "Legend"]


def test_old_physics_laps_count_for_distance_not_for_times():
    c = G.cars([row("Supra", "Spa", 140.0, current_era=False), row("Supra", "Spa", 150.0)], [])[0]
    assert c["laps"] == 2 and c["tracks"][0]["best"] == 150.0


def test_finder_ranks_and_guesses():
    base = {"Spa": 150.0, "Fuji": 100.0, "Monza": 110.0}
    speed = {"A": 1.0, "B": 0.97, "C": 1.03}
    rows = [row(c, t, base[t] * speed[c]) for c in "ABC" for t in base if (c, t) != ("B", "Monza") for _ in range(2)]
    got = {t["track"]: t for t in G.finder(rows)}
    assert [c["car"] for c in got["Spa"]["cars"]] == ["B", "A", "C"] and got["Spa"]["cars"][1]["gap"] == pytest.approx(4.5)
    assert not got["Spa"]["cars"][0]["sure"] and got["Spa"]["ideas"] == []
    assert got["Monza"]["cars"][0]["car"] == "A" and got["Monza"]["ideas"] == [{"car": "B", "time": pytest.approx(106.7)}]


def test_finder_never_guesses_from_nothing():
    lone = [row("A", "Spa", 150.0), row("A", "Spa", 150.0), row("B", "Fuji", 90.0), row("B", "Fuji", 90.0)]
    assert all(t["ideas"] == [] for t in G.finder(lone))
    two = [row(c, t, s) for c, t, s in (("A", "Spa", 150.0), ("B", "Spa", 140.0), ("C", "Fuji", 90.0), ("D", "Fuji", 91.0), ("A", "Monza", 99.0)) for _ in range(2)]
    assert all(t["ideas"] == [] for t in G.finder(two))            # one shared track per car isn't enough to compare


def test_races_are_read_once(tmp_path):
    d = tmp_path / "laps" / "ring" / "races"
    d.mkdir(parents=True)
    (d / "race_a.json").write_text(json.dumps(_track.race([{}, {}, {}])), encoding="utf-8")
    (d / "race_b.json").write_text("{broken", encoding="utf-8")
    store = tmp_path / "garage.json"
    r, = G.load_races(tmp_path / "laps", store)
    assert r["car"] == "Test Car" and len(r["times"]) == 3 and r["lap_m"] == pytest.approx(_track.LAP_M, abs=40)

    def never(_p):
        raise AssertionError("read again")
    assert G.load_races(tmp_path / "laps", store, never) == [r]


def test_photos_and_card(tmp_path):
    from PIL import Image
    src = tmp_path / "x.jpg"
    Image.new("RGB", (400, 900), (200, 30, 30)).save(src)
    out = G.set_photo("Toyota GR Supra '20", src, tmp_path / "g")
    assert out.name == "toyota_gr_supra_20.png" and Image.open(out).size == G.PHOTO_PX
    assert G.thumb("Toyota GR Supra '20", (90, 50), tmp_path / "g")[:4] == b"\x89PNG" and G.thumb("Other", (90, 50), tmp_path / "g") is None
    c = G.cars([row("Toyota GR Supra '20", "Spa", 150.0)], [])[0]
    assert all(G.render_card(c, w)[:4] == b"\x89PNG" for w in (tmp_path / "g", tmp_path / "none"))
    with pytest.raises(OSError):
        G.set_photo("X", __file__, tmp_path / "g")


@pytest.mark.skipif(os.name != "nt" and not os.environ.get("DISPLAY"), reason="no display")
def test_the_window(tmp_path):
    import tkinter as tk

    from PIL import Image

    from gt7telem.windows import garage_ui as U
    root = tk.Tk()
    root.withdraw()
    try:
        _track.save(tmp_path / "laps" / "ring", "a.json")
        w = U.GarageWindow(root, tmp_path / "laps", tmp_path / "g.json", tmp_path / "photos")
        end = time.time() + 20
        while w.data is None and time.time() < end:
            root.update()
            time.sleep(0.01)
        w.show_car(w.data["cars"][0])
        w.use_photo(__file__)
        assert "Couldn't open" in w.status.cget("text")
        Image.new("RGB", (300, 300)).save(tmp_path / "p.png")
        w.use_photo(tmp_path / "p.png")
        assert len(w.images) == 1
        w.write_card(tmp_path / "card.png")
        assert (tmp_path / "card.png").stat().st_size > 5000
        w.show_finder()
        w.show_wall()
        w.destroy()
    finally:
        root.destroy()
