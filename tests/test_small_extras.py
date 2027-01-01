"""The twelve small features: units, shift beep, new best sound, race screen on top, stars, deleted laps, dropped files, recent laps,
today's goal, days in a row, on this day and the clean screenshot."""
import json
import wave
from datetime import date, datetime

import pytest

from gt7telem import config
from gt7telem.core import recorder as rec
from gt7telem.core import udp
from gt7telem.laps import driver_level, habits, lapbook, records
from gt7telem.look import filedrop, screenshot, units
from gt7telem.online import leaderboard
from gt7telem.sound import sounds, voice

ERA = leaderboard.PHYSICS_ERA


@pytest.fixture
def home(tmp_path, monkeypatch):
    data = tmp_path / "data"
    data.mkdir()
    monkeypatch.setattr(config, "data_dir", lambda: data)
    monkeypatch.setattr(config, "save", lambda **kw: True)
    for k in ("UNITS", "SHIFT_BEEP", "SHIFT_RPM", "BEST_SOUND", "BEST_SOUND_FILE", "GOAL_LAPS", "GOAL_CLEAN", "RACE_ON_TOP"):
        monkeypatch.setattr(config, k, config._DEFAULTS[k])
    return tmp_path


def lap(folder, at, t, car="GT-R", track="Suzuka", **kw):
    p = folder / track / f"{car}_{at}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"recorded_at": at, "track": track, "car": car, "lap_time_s": t, "incomplete": False, "physics_era": ERA, **kw,
                             "samples": [{"t": 0, "speed_kmh": 1}]}))
    return p


# ── off until switched on ──
def test_nothing_makes_a_noise_until_you_ask():
    d = config._DEFAULTS
    assert d["SHIFT_BEEP"] is False and d["BEST_SOUND"] == "off" and d["GOAL_LAPS"] == 0 and d["UNITS"] == "metric" and d["RACE_ON_TOP"] is False


# ── units ──
def test_units(home, monkeypatch):
    s = "Carry 5 km/h more, top 250.5 km/h, tyres 85 °C"
    assert units.text(s) == s and units.speed(100) == 100 and units.stat("Avg Tyre °C", "80.0") == ("Avg Tyre °C", "80.0")
    monkeypatch.setattr(config, "UNITS", "imperial")
    assert units.text(s) == "Carry 3 mph more, top 155.7 mph, tyres 185 °F"
    assert units.text(" 3     120 km/h") == " 3      75 mph" and units.text("+12 km/h  -8 km/h") == "+7 mph  -5 mph"
    assert units.text("Gear  km/h/1000\n300 km/h") == "Gear  km/h/1000\n300 km/h"       # a table with its own km/h column stays whole
    assert units.stat("Avg Tyre °C", "80.0") == ("Avg Tyre °F", "176.0") and round(units.speed(100), 1) == 62.1 and units.temp(100) == 212


def test_charts_in_mph(home, monkeypatch):
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    def draw():
        fig = Figure()
        FigureCanvasAgg(fig)
        a, b, c = fig.subplots(1, 3)
        a.plot([0, 1], [0, 300])
        a.set_ylabel("km/h")
        b.plot([0, 1], [60, 100])
        b.set_title("Front Temps °C")
        im = c.scatter([0, 1], [0, 1], c=[0, 300])
        c.set_title("Speed (km/h)")
        cb = fig.colorbar(im, ax=c)
        units.convert_figure(fig)
        fig.canvas.draw()
        return a, b, c, cb
    a, b, c, cb = draw()
    assert a.get_ylabel() == "km/h" and c.get_title() == "Speed (km/h)"
    monkeypatch.setattr(config, "UNITS", "imperial")
    a, b, c, cb = draw()
    assert a.get_ylabel() == "mph" and b.get_title() == "Front Temps °F" and c.get_title() == "Speed (mph)"
    ticks = {t.get_text(): y for y, t in zip(a.get_yticks(), a.get_yticklabels())}
    assert ticks["100"] == pytest.approx(160.934, abs=0.01)                  # 100 mph sits at 160.9 km/h: the line itself never moved
    temps = {t.get_text(): y for y, t in zip(b.get_yticks(), b.get_yticklabels())}
    assert all(float(k) == pytest.approx(y * 1.8 + 32, abs=0.01) for k, y in temps.items() if k)
    bar = {t.get_text(): y for y, t in zip(cb.ax.get_yticks(), cb.ax.get_yticklabels())}
    assert all(float(k) == pytest.approx(y * units.MPH, abs=0.01) for k, y in bar.items() if k)


def test_the_voice_says_mph(home, monkeypatch):
    said = []
    monkeypatch.setattr(config, "UNITS", "imperial")
    voice.speak("Carry 10 km/h more", platform="linux", which=lambda n: "/usr/bin/" + n if n == "espeak-ng" else None,
                run=lambda cmd, *a, **k: said.append(" ".join(cmd)) or 0, fallback=lambda: None, threaded=False)
    assert said and "6 mph" in said[0]


# ── shift beep ──
def pkt(rpm, gear=3, throttle=1.0, **kw):
    return {"rpm": rpm, "gear": gear, "throttle": throttle, "rpm_warning": 7000, "car_on_track": True, "gear_ratios": [3, 2, 1.5, 1.2, 1, 0], **kw}


def test_shift_beep_once_per_gear():
    s = sounds.ShiftBeep()
    assert [s.update(pkt(r), 0) for r in (6000, 6900, 7000, 7100, 6950, 7050)] == [False, False, True, False, False, False]
    assert not s.update(pkt(7050, gear=4), 0)            # still dropping after the shift
    assert not s.update(pkt(5200, gear=4), 0) and s.update(pkt(7001, gear=4), 0)
    assert s.update(pkt(5000), 5500) is False and s.update(pkt(5600), 5500) is True       # your own rpm wins


@pytest.mark.parametrize("odd", [{"gear": 5}, {"gear": 0}, {"throttle": 0.0}, {"car_on_track": False}, {"paused": True}, {"loading": True}, {"rpm_warning": 0}])
def test_shift_beep_stays_quiet(odd):
    s = sounds.ShiftBeep()
    assert not s.update({**pkt(3000), **odd}, 0) and not s.update({**pkt(8000), **odd}, 0)


def test_each_car_keeps_its_own_rpm(home):
    sounds.set_shift_rpm("GT-R", 6800)
    assert sounds.shift_rpm(" gt-r ") == 6800 and sounds.shift_rpm("Supra") == 0
    sounds.set_shift_rpm("GT-R", 0)
    assert sounds.shift_rpm("GT-R") == 0 and config._DEFAULTS["SHIFT_RPM"] == {}


# ── sounds ──
def test_best_sound(home, monkeypatch):
    played = []
    monkeypatch.setattr(sounds, "play", lambda p, failed=None: played.append(p))
    assert sounds.new_best() is False and not played
    monkeypatch.setattr(config, "BEST_SOUND", "cheer")
    assert sounds.new_best() and played == [sounds.CHEER]
    with wave.open(str(sounds.CHEER)) as w:
        assert 2 < w.getnframes() / w.getframerate() < 5
    monkeypatch.setattr(config, "BEST_SOUND", "file")
    assert sounds.new_best() is False                     # nothing picked yet
    monkeypatch.setattr(config, "BEST_SOUND_FILE", str(home / "horn.mp3"))
    assert sounds.new_best() and played[-1].name == "horn.mp3"


def test_players_on_mac_and_linux():
    have = {"paplay", "mpg123"}
    which = lambda n: n if n in have else None            # noqa: E731
    assert sounds.player("a.wav", "linux", which) == ["paplay", "a.wav"] and sounds.player("a.mp3", "linux", which) == ["mpg123", "-q", "a.mp3"]
    assert sounds.player("a.mp3", "linux", lambda n: None) is None and sounds.player("a.mp3", "darwin", lambda n: n) == ["afplay", "a.mp3"]


# ── stars and recent laps ──
def test_stars(home):
    laps = home / "laps"
    p = lap(laps, "20260101_120000", 100.0)
    row = records.scan_laps(laps)[0]
    lid = lapbook.lap_id(row)
    assert lid == lapbook.lap_id(json.loads(p.read_text())) == driver_level._lap_id(row)
    assert lapbook.set_star(laps, lid, True) and lapbook.stars(laps) == {lid}
    assert len(records.scan_laps(laps)) == 1              # stars.json is not a lap
    assert lapbook.set_star(laps, lid, False) and lapbook.stars(laps) == set()


def test_recent_laps(home):
    laps = home / "laps"
    ps = [lap(laps, f"20260101_1200{i:02d}", 100 + i) for i in range(12)]
    for p in [*ps, ps[3]]:
        lapbook.add_recent(p)
    got = lapbook.recent()
    assert len(got) == 10 and got[0]["path"] == str(ps[3]) and got[1]["path"] == str(ps[11]) and "Suzuka" in got[0]["label"]
    ps[3].unlink()
    assert lapbook.recent()[0]["path"] == str(ps[11])


# ── deleted laps ──
def test_delete_and_put_back(home):
    laps = home / "laps"
    p, before = lap(laps, "20260101_120000", 100.0), None
    before = p.read_bytes()
    slot = lapbook.delete(p, laps, now=1000.0)
    assert not p.exists() and records.scan_laps(laps) == [] and lapbook.deleted(now=1000.0 + 86400 * 2.5)[0]["days"] == 28
    p.write_text("{}")                                    # something new took the name
    back = lapbook.restore(slot)
    assert back.name == "GT-R_20260101_120000_2.json" and back.read_bytes() == before and p.read_text() == "{}" and lapbook.deleted() == []


def test_two_deletes_in_the_same_second(home):
    laps = home / "laps"
    a, b = lap(laps, "20260101_120000", 100.0), lap(laps, "20260101_120500", 101.0)
    sa, sb = lapbook.delete(a, laps, now=5.0), lapbook.delete(b, laps, now=5.0)
    assert sa != sb and lapbook.restore(sa) == a and len(lapbook.deleted()) == 1


def test_really_gone_after_30_days(home):
    laps = home / "laps"
    lapbook.delete(lap(laps, "20260101_120000", 100.0), laps, now=0.0)
    assert lapbook.purge(now=86400 * 30 - 1) == 0 and lapbook.purge(now=86400 * 30) == 1 and lapbook.deleted() == []


def test_the_best_time_follows(home):
    laps = home / "laps"
    fast, slow = lap(laps, "20260101_120000", 95.0), lap(laps, "20260102_120000", 99.0)
    lap(laps, "20260103_120000", 90.0, incomplete=True)
    lap(laps, "20260104_120000", 91.0, car="Supra")
    folder, gtr = laps / "Suzuka", udp.sanitize("GT-R")
    book, ref = folder / "personal_bests.json", folder / f"reference_{gtr}.json"
    book.write_text(json.dumps({gtr: {"lap_time_s": 95.0, "recorded_at": "20260101_120000", "physics_era": ERA}, "Supra": {"lap_time_s": 91.0}}))
    ref.write_bytes(fast.read_bytes())
    slot = lapbook.delete(fast, laps)
    got = json.loads(book.read_text())
    assert got[gtr]["lap_time_s"] == 99.0 and got["Supra"] == {"lap_time_s": 91.0} and ref.read_bytes() == slow.read_bytes()
    lapbook.restore(slot)
    assert json.loads(book.read_text())[gtr]["lap_time_s"] == 95.0 and ref.read_bytes() == fast.read_bytes()
    lapbook.delete(slow, laps)                            # not the best: nothing else changes
    assert json.loads(book.read_text())[gtr]["lap_time_s"] == 95.0
    lapbook.delete(fast, laps)                            # the last one: no best and no reference left
    assert gtr not in json.loads(book.read_text()) and not ref.exists()


def test_a_reference_copy_is_not_deleted(home):
    ref = home / "reference_GT-R.json"
    ref.write_text("{}")
    assert lapbook.can_delete(ref) and lapbook.can_delete(home / "gone.json") and lapbook.can_delete(lap(home / "laps", "20260101_120000", 9.0)) is None


# ── goal, streak, on this day ──
def test_clean_laps():
    road = [{"surface_type": "TTTT"}] * 95
    assert habits.is_clean(road + [{"surface_type": "TTGG"}] * 5) is True and habits.is_clean(road + [{"surface_type": "TTGG"}] * 6) is False
    assert habits.is_clean([{"surface_type": ""}] * 50) is None and habits.is_clean([{"t": 1}]) is None


def test_goal(home):
    laps = home / "laps"
    lap(laps, "20260105_100000", 100, clean=True)
    lap(laps, "20260105_100200", 100, clean=False)
    lap(laps, "20260105_100400", 100)
    lap(laps, "20260105_100600", 100, incomplete=True)
    lap(laps, "20260104_100000", 100, clean=True)
    rows, day = records.scan_laps(laps), date(2026, 1, 5)
    assert habits.goal_done(rows, day, True) == 2 and habits.goal_done(rows, day, False) == 3 and habits.goal_done(rows, date(2026, 1, 6), False) == 0


def test_streak():
    d = lambda *n: {date(2026, 3, x) for x in n}          # noqa: E731
    assert habits.streak(d(1, 2, 3), date(2026, 3, 3)) == (3, 3) and habits.streak(d(1, 2, 3), date(2026, 3, 4)) == (3, 3)
    assert habits.streak(d(1, 2, 3, 6), date(2026, 3, 8)) == (0, 3) and habits.streak(set(), date(2026, 3, 8)) == (0, 0)
    assert habits.streak({date(2025, 12, 31), date(2026, 1, 1)}, date(2026, 1, 1)) == (2, 2)


def test_on_this_day():
    year = ("20250310_180000", "Suzuka", "GT-R", 102.31)
    month = ("20260210_180000", "Monza", "GT-R", 110.0)
    now = ("20260301_180000", "suzuka", "GT-R", 99.3)
    say, today = habits.on_this_day, date(2026, 3, 10)
    assert say([year, month, now], today) == "A year ago today you did a 1:42.310 at Suzuka in the GT-R. You're 3.0 s faster there now."
    assert say([month], today) == "A month ago today you did a 1:50.000 at Monza in the GT-R. That's still your best there."
    assert say([("20240310_180000", *year[1:])], today).startswith("2 years ago today") and say([now], today) == "" and say([], date(2026, 3, 31)) == ""


def test_summary_counts_laps_and_races(home):
    laps = home / "laps"
    lap(laps, "20260309_100000", 100)
    races = laps / "Suzuka" / "races"
    races.mkdir()
    (races / "race_GT-R_20260310_100000.json").write_text("{}")
    got = habits.summary(laps, date(2026, 3, 10), home / "driver.json")
    assert got == {"streak": 2, "longest": 2, "driven_today": True, "on_this_day": ""}
    assert json.loads((home / "driver.json").read_text())["races"] == {}        # left for the Driver window, which reads it properly


# ── windows ──
@pytest.fixture
def tk_root():
    import tkinter as tk
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    yield root
    root.destroy()


def test_race_screen_on_top(home, tk_root, monkeypatch):
    from gt7telem.windows import race_screen
    w = race_screen.RaceScreen(tk_root, full=False)
    assert w.top_btn.cget("text").endswith("OFF")
    w._toggle_top()
    assert config.RACE_ON_TOP is True and w.top_btn.cget("text").endswith("ON")


def test_more_window(home, tk_root):
    from gt7telem.windows import extras_ui
    n = []
    w = extras_ui.ExtrasWindow(tk_root, lambda: "GT-R", lambda: n.append(1), rec.Session())
    w.goal.set("10")
    w.rpm.set("6800")
    w.imperial.set(True)
    w._save(UNITS="imperial")
    assert config.GOAL_LAPS == 10 and sounds.shift_rpm("gt-r") == 6800 and len(n) >= 3
    w.goal.set("abc")
    assert config.GOAL_LAPS == 0


def test_dropping_files(tk_root):
    import tkinter as tk
    pytest.importorskip("tkinterdnd2")
    body = tk.Frame(tk_root)
    inner = tk.Label(body, text="x")
    body.pack()
    inner.pack()
    got = []
    if not filedrop.accept(tk_root, body, got.extend):
        pytest.skip("tkdnd doesn't load here")
    tk_root.update()
    found = tk_root.tk.eval(f"::tkdnd::generic::FindWindowWithCommonTypes {inner} {{text/uri-list}}")
    assert str(body) in found                             # dropping on anything inside counts
    cmd = tk_root.tk.eval(f"bind {body} <<Drop>>")
    assert cmd


def test_no_dropping_without_the_library(monkeypatch):
    monkeypatch.setitem(__import__("sys").modules, "tkinterdnd2", None)
    assert filedrop.accept(None, None, None) is False


def test_screenshot_leaves_the_private_parts_out(home):
    from PIL import Image
    img = Image.new("RGB", (800, 400), "#123456")
    img.paste("#ff0000", (0, 0, 800, 100))                # the header, with the address
    img.paste("#00ff00", (600, 300, 800, 400))            # the log
    out = screenshot.compose(img, 100, [(600, 300, 800, 400)], "GT-R", "28 Dec 2026")
    colours = {c for _n, c in out.getcolors(1 << 20)}
    assert (255, 0, 0) not in colours and (0, 255, 0) not in colours and (0x12, 0x34, 0x56) in colours


def test_screenshot_is_saved(home, tk_root):
    import tkinter as tk

    from PIL import Image
    a, b = tk.Frame(tk_root, height=40, width=300), tk.Frame(tk_root, height=80, width=300)
    a.pack()
    b.pack()
    p = screenshot.save(tk_root, b, [], "GT-R", home / "pics", lambda w: Image.new("RGB", (w.winfo_width(), w.winfo_height())), datetime(2026, 12, 28, 9, 5, 1))
    assert p.name == "TRACE_20261228_090501.png" and Image.open(p).size[0] == tk_root.winfo_width()


def test_screenshot_on_an_enlarged_screen(home, tk_root):
    """At 125% the picture has more pixels than Tk counts: the header and the log must still be cut in the right place."""
    import tkinter as tk

    from PIL import Image
    a, b, c = (tk.Frame(tk_root, height=h, width=400) for h in (40, 80, 40))
    for f in (a, b, c):
        f.pack()

    def grab(w):
        n = Image.new("RGB", (w.winfo_width(), w.winfo_height()), "#123456")
        n.paste("#ff0000", (0, 0, n.width, 40))
        n.paste("#00ff00", (0, 120, n.width, 160))
        return n.resize((n.width * 2, n.height * 2), Image.NEAREST)
    p = screenshot.save(tk_root, b, [c], "", home / "pics", grab)
    colours = {x for _n, x in Image.open(p).getcolors(1 << 20)}
    assert (255, 0, 0) not in colours and (0, 255, 0) not in colours and (0x12, 0x34, 0x56) in colours
