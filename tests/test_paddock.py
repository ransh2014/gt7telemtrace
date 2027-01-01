"""The Paddock: cheat sheets, challenges, last week, the hall of shame, money, colours. Plus the poster, the commentator and the demo."""
import gzip
import io
import json
import threading
import time
from datetime import date

import pytest

from gt7telem import config
from gt7telem.analysis import cheatsheet, race_charts, shame
from gt7telem.core import demo, udp
from gt7telem.laps import challenge, money, records, weekly
from gt7telem.look import poster, theme
from gt7telem.online import leaderboard
from gt7telem.raceeng.commentator import SAY, Commentator, spoken_time

TRACK = "Autumn Ring - Mini"


@pytest.fixture
def quick(tmp_path):
    """The quicker demo lap as a saved lap of yours."""
    p = tmp_path / "laps" / "autumn_ring_mini" / "corolla_20261231_123140.json"
    p.parent.mkdir(parents=True)
    p.write_text(json.dumps(demo.laps()[0]), encoding="utf-8")
    return p


def test_demo_laps_are_whole_real_laps():
    a, b = demo.laps()
    assert (a["lap_time_s"], b["lap_time_s"]) == (39.785, 41.323)
    for lap in (a, b):
        assert lap["track_display"] == TRACK and lap["total_samples"] == len(lap["samples"])
        assert abs(lap["samples"][-1]["t"] - lap["lap_time_s"]) < 0.2


def test_cheat_sheet_has_every_corner_and_a_page_to_print(quick):
    sheet, img = cheatsheet.make(quick)
    assert [r["number"] for r in sheet["rows"]] == list(range(1, 12))
    one = sheet["rows"][0]
    assert one["gear"] == 1 and round(one["slow_kmh"]) == 31 and one["brake_m"] == 70 and one["from_kmh"] > 150
    assert cheatsheet.brake_words(one) == "70 m before" and cheatsheet.brake_words(sheet["rows"][2]) == "no brakes"
    assert img.size == cheatsheet.A4
    pdf = io.BytesIO()
    img.save(pdf, "PDF", resolution=150.0)
    assert pdf.getvalue().startswith(b"%PDF")


def test_one_sheet_for_each_track_and_car(quick):
    other = {**demo.laps()[1], "car": "GT-R", "car_display": "GT-R"}
    (quick.parent / "gt_r_20261230_100000.json").write_text(json.dumps(other), encoding="utf-8")
    slower = demo.laps()[1]
    (quick.parent / "corolla_20261230_110000.json").write_text(json.dumps(slower), encoding="utf-8")
    rows = cheatsheet.sheets(quick.parents[1])
    assert [(r["car"], r["laps"], r["time_s"]) for r in rows] == [("GR Corolla MORIZO Edition '22", 2, 39.785), ("GT-R", 1, 41.323)]


def test_challenge_goes_there_and_back(quick):
    raw = challenge.pack(quick, "  Ransh\n ")
    assert len(raw) < 60_000
    lap = challenge.unpack(raw)
    assert (lap["challenge"], lap["lap_time_s"], lap["track_display"], len(lap["samples"])) == ("Ransh", 39.785, TRACK, 398)
    assert set(lap["samples"][0]) == set(challenge.KEEP)
    folder = quick.parents[1]
    f = folder.parent / "x.tracelap"
    f.write_bytes(raw)
    got = challenge.receive(f, folder)
    assert got.parent == quick.parent / "challenges"
    assert [r["time_s"] for r in records.scan_laps(folder)] == [39.785], "a friend's lap is not one of yours"
    assert "friend" in leaderboard.lap_submission_error(json.loads(got.read_text(encoding="utf-8")))
    with pytest.raises(ValueError, match="isn't yours"):
        challenge.pack(got, "me")
    assert [(t["who"], t["time_s"]) for t in challenge.targets(folder)] == [("Ransh", 39.785)]


@pytest.mark.parametrize("change", [
    lambda d: d.update(kind="x"), lambda d: d["samples"].pop("t"), lambda d: d["samples"]["t"].pop(), lambda d: d["samples"].update(speed_kmh=["x"] * 398),
    lambda d: d.update(lap_time_s=float("nan")), lambda d: d.update(lap_time_s=0.1), lambda d: d.update(samples=[]), lambda d: d.update(gear_ratios=[{}])])
def test_a_broken_challenge_is_refused(quick, change):
    d = json.loads(gzip.decompress(challenge.pack(quick, "me")))
    change(d)
    with pytest.raises(ValueError, match="TRACE challenge file"):
        challenge.unpack(gzip.compress(json.dumps(d).encode()))


def test_odd_files_are_refused_and_names_cant_leave_the_folder(quick, tmp_path):
    for raw in (b"", b"hello", gzip.compress(b"[]"), gzip.compress(b"[" * 100_000), gzip.compress(b"0" * (challenge.MAX_OPEN + 10))):
        with pytest.raises(ValueError, match="TRACE challenge file"):
            challenge.unpack(raw)
    d = json.loads(gzip.decompress(challenge.pack(quick, "me")))
    d.update({"track_display": "../../evil", "from": "../../../x"})
    f = tmp_path / "e.tracelap"
    f.write_bytes(gzip.compress(json.dumps(d).encode()))
    folder = tmp_path / "laps"
    assert challenge.receive(f, folder).resolve().is_relative_to(folder.resolve())


def test_chasing(quick, monkeypatch):
    saved = {}
    monkeypatch.setattr(config, "save", lambda **kw: saved.update(kw) or True)
    monkeypatch.setattr(config, "CHASE", {})
    assert challenge.chasing() is None
    t = {"path": str(quick), "who": "Arjun", "time_s": 39.785, "track": TRACK, "car": "x", "at": "", "current_era": True}
    challenge.chase(t)
    assert saved["CHASE"]["who"] == "Arjun"
    assert challenge.chasing("autumn_ring_mini")["who"] == "Arjun" and challenge.chasing("monza") is None and challenge.chasing("") is None
    assert challenge.result(39.5, t) == "You beat Arjun by 0.285 s!"
    assert challenge.result(40.0, {**t, "who": "Replay"}) == "0.215 s off the replay."
    assert challenge.result(39.785, t) == "Exactly the same time as Arjun!"
    quick.unlink()
    assert challenge.chasing() is None
    challenge.chase(None)
    assert config.CHASE == {}


def _lap(day, t, track="Monza", car="GT-R", incomplete=False):
    return {"recorded_at": f"202612{day:02d}_120000", "track": track, "car": car, "time_s": t, "incomplete": incomplete, "distance_m": 5000.0, "current_era": True}


def test_last_week():
    rows = [_lap(10, 110.0), _lap(15, 108.0), _lap(21, 107.0), _lap(22, 106.5), _lap(23, 90.0, "Spa"), _lap(24, 80.0, incomplete=True), _lap(28, 100.0)]
    r = weekly.last_week(rows, date(2026, 12, 28))
    assert (r["start"], r["laps"], r["before"], r["days"], r["km"], r["new"]) == (date(2026, 12, 21), 3, 1, 3, 15.0, 1)
    assert [(f["track"], f["old_s"], f["time_s"]) for f in r["faster"]] == [("Monza", 108.0, 106.5)]
    assert weekly.lines(r)[0] == "3 laps on 3 days, 15 km. 2 more than the week before."
    assert weekly.monday_line(rows, date(2026, 12, 28)) == "Last week: 3 laps, 1 best beaten."
    assert weekly.monday_line(rows, date(2026, 12, 29)) == "" and weekly.monday_line([], date(2026, 12, 28)) == ""
    assert weekly.lines(weekly.recap(rows, date(2026, 11, 2))) == ["No laps saved that week."]


def _drive(speeds, dt=0.1, **at):
    x, out = 0.0, []
    for i, v in enumerate(speeds):
        x += v / 3.6 * dt
        out.append({"t": i * dt, "speed_kmh": v, "world_x": x, "world_z": 0.0, "ang_y": 0.0, "surface_type": "TTTT", **{k: f(i) for k, f in at.items()}})
    return out


def test_shame_counts_walls_not_brakes():
    braking = [250 - 7 * i for i in range(30)] + [40] * 20               # about 2 g: the best road cars and more
    assert shame.moments(_drive(braking)) == []
    assert [m[0] for m in shame.moments(_drive([200] * 20 + [90] * 20))] == ["crash"]
    reset = _drive([200] * 20) + [{**s, "t": s["t"] + 2.0, "world_x": s["world_x"] + 900} for s in _drive([0] * 20)]
    assert shame.moments(reset) == [], "being put back on the track isn't a crash"
    assert [m[0] for m in shame.moments(_drive([100] * 100, surface_type=lambda i: "GGTT" if 20 < i < 40 else "TTTT"))] == ["grass"]
    assert [m[0] for m in shame.moments(_drive([100] * 100, ang_y=lambda i: 2.0 if 20 < i < 30 else 0.0))] == ["spin"]
    assert shame.moments(_drive([100] * 100, ang_y=lambda i: 2.0 if i == 20 else 0.0)) == []


def test_shame_summary_names_the_cursed_corner(quick, tmp_path):
    lap = json.loads(quick.read_text(encoding="utf-8"))
    for s in lap["samples"][100:110]:
        s["surface_type"] = "GGGG"
    quick.write_text(json.dumps(lap), encoding="utf-8")
    (quick.parent / "replays").mkdir()
    (quick.parent / "replays" / "r_20261231_000000.json").write_text(json.dumps({**lap, "replay": True}), encoding="utf-8")
    store = tmp_path / "shame.json"
    files = shame.load(quick.parents[1], store)
    s = shame.summary(files)
    assert len(files) == 1 and s["grass"] >= 1 and s["cursed"][0] == TRACK and s["cursed"][1].startswith("Turn")
    assert store.is_file() and shame.load(quick.parents[1], store) == files
    assert shame.verdict(s) and shame.verdict(shame.summary([])) == "Nothing here yet. Save some laps first."


def test_money(tmp_path):
    assert [money.number(t) for t in ("825,000", "825k", "1.2m", "Cr. 500", "", "abc", "-5", "nan", "inf")] == [825000, 825000, 1200000, 500, 0, 0, 0, 0, 0]
    p = tmp_path / "payouts.json"
    races = [{"track": "Monza", "times": [100.0, 100.0]}, {"track": "Monza", "times": [110.0, 90.0]}, {"track": "Spa", "times": [150.0]}, {"track": "Spa", "times": []}]
    paid = money.set_pay("monza ", 2, 100_000, p)
    rows = money.grinds(races, paid)
    assert [(r["track"], r["laps"], r["races"], round(r["per_hour"]), r["earned"]) for r in rows] == [("Monza", 2, 2, 1_800_000, 200_000), ("Spa", 1, 1, 0, 0)]
    assert money.credits(1_800_000) == "Cr. 1.80M" and money.credits(825000) == "Cr. 825,000"
    assert money.set_pay("Monza", 2, 0, p) == {} == money.pays(p)
    p.write_text("[1]", encoding="utf-8")
    assert money.pays(p) == {}


def test_your_own_colour_leaves_warnings_red(monkeypatch):
    for name in theme.ACCENTS:
        monkeypatch.setattr(config, "ACCENT", name)
        assert theme._accent() == theme.ACCENTS[name]
    monkeypatch.setattr(config, "ACCENT", "nonsense")
    assert theme._accent() == theme.ACCENTS["red"]
    assert theme.BAD == theme.ACCENTS["red"][2]


def test_race_poster(quick):
    from PIL import Image
    samples, t0 = [], 0.0
    for n, lap in enumerate((demo.laps()[1], demo.laps()[0], demo.laps()[1]), 1):
        samples += [{**s, "t": s["t"] + t0, "lap_number": n, "last_lap_ms": 0} for s in lap["samples"]]
        t0 += lap["lap_time_s"]
    data = {"recorded_at": "20261231_123150", "track": "autumn_ring_mini", "car": "x" * 90, "track_display": TRACK, "car_display": "A very long car name " * 5, "samples": samples}
    d, df = race_charts.load_race_data(data)
    png = poster.render(race_charts.race_card_spec(d, df))
    assert Image.open(io.BytesIO(png)).size == poster.SIZE
    empty = {"track": "", "car": "", "headline": {"big_label": "BEST LAP", "big_value": "--", "tiles": [("LAPS", "0")]}, "chart": {"y": [], "best": None}, "map": None}
    assert poster.render(empty).startswith(b"\x89PNG")


def test_commentator_calls_a_replay():
    c, said, t = Commentator(1), [], 0.0
    fast, slow = demo.laps()
    for n, lap in enumerate((slow, fast, slow), 1):
        for s in lap["samples"]:
            text = c.feed({**s, "lap_number": n, "last_lap_ms": (0, 0, 41323, 39785)[n]}, TRACK, t + s["t"])
            if text:
                said.append((t + s["t"], text))
        t += lap["lap_time_s"]
    text = " ".join(x for _t, x in said)
    assert "lap 1" in text.lower() and "41 point 3 seconds" in text and "39 point 8 seconds" in text and "1.5 seconds" in text
    assert 8 <= len(said) <= 30 and "{" not in text
    assert c.feed({"paused": True}, TRACK, t) == "" and c.feed({}, TRACK, t) == "" and c.feed({"speed_kmh": None}, "", t + 9) is not None
    assert spoken_time(101323) == "1 minute 41 point 3" and all(len(v) >= 3 for v in SAY.values())


def test_demo_plays_like_a_console_and_cleans_up(monkeypatch):
    units = config.UNITS
    before = (config.LAPS_FOLDER, config.AUTO_LAP_ENABLED, config.load()["LAPS_FOLDER"])
    got, two = [], threading.Event()
    udp.set_packet_tap(lambda d, mono: (got.append(d), two.set() if len(got) > 5 else None))
    files = demo.start()
    folder = files[0].parents[1]
    try:
        assert demo.active() and config.load()["LAPS_FOLDER"] == config.LAPS_FOLDER == str(folder) and config.AUTO_LAP_ENABLED
        assert len(records.scan_laps(folder)) == 2
        before_file = config._SETTINGS_FILE.read_bytes() if config._SETTINGS_FILE.is_file() else None
        assert config.save(UNITS="mph", LAPS_FOLDER=str(folder)) and config.load()["UNITS"] == "mph"
        assert (config._SETTINGS_FILE.read_bytes() if config._SETTINGS_FILE.is_file() else None) == before_file
        config.UNITS = "mph"
        assert money.store().is_relative_to(folder.parent) and "demo" in leaderboard.lap_submission_error(demo.laps()[0])
        demo.feed()
        assert two.wait(5) and udp.is_connected()
        d = udp.get_snapshot()
        assert d["lap_number"] == 1 and d["car_id"] and d["total_laps"] == 0 and not d["loading"]
        assert got[5]["track_position"] > got[0]["track_position"]
    finally:
        demo.stop()
        udp.set_packet_tap(None)
    assert config.UNITS == units and not money.store().is_relative_to(folder.parent)
    assert not demo.active() and not folder.parent.exists() and not udp.is_connected() and udp.get_snapshot() == {}
    assert (config.LAPS_FOLDER, config.AUTO_LAP_ENABLED, config.load()["LAPS_FOLDER"]) == before
    n = len(got)
    time.sleep(0.15)
    assert len(got) == n


def test_paddock_window_opens_every_tab(quick, monkeypatch, tmp_path):
    import tkinter as tk
    monkeypatch.setattr(config, "data_dir", lambda: tmp_path)
    monkeypatch.setattr(config, "CHASE", {})
    from gt7telem.windows import paddock_ui
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    try:
        root.withdraw()
        for tab in paddock_ui.TABS:
            w = paddock_ui.PaddockWindow(root, quick.parents[1], tab)
            end = time.time() + 1.0
            while time.time() < end:
                root.update()
                time.sleep(0.01)
            text = " ".join(str(c.cget("text")) for c in _all(w) if isinstance(c, (tk.Label, tk.Button)))
            assert "didn't work" not in text and "couldn't be read" not in text, (tab, text)
            w.destroy()
    finally:
        root.destroy()


def _all(w):
    for c in w.winfo_children():
        yield c
        yield from _all(c)
