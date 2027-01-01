#!/usr/bin/env python3
"""Fixtures for the Kotlin copies of the driving features, reviews, setup lab, garage and driver level.

    python tools/gen_phone_fixtures.py

Whole made-up sessions go through the Python engineer with its extras; every snapshot, call and answer is recorded and the
Kotlin tests must say the same words at the same moment.
"""

import gzip
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT / "src", ROOT / "tests", ROOT / "tools"):
    sys.path.insert(0, str(p))
OUT = ROOT / "android/telemetry/src/test/resources/phone.json.gz"
KEYS = ("lap_number", "total_laps", "track_position", "speed_kmh", "throttle", "brake", "steering", "ang_y", "fuel_remaining", "fuel_capacity",
        "tyre_temp_fl", "tyre_temp_fr", "tyre_temp_rl", "tyre_temp_rr", "tyre_slip_fl", "tyre_slip_fr", "tyre_slip_rl", "tyre_slip_rr", "last_lap_ms",
        "current_position", "total_positions", "paused", "loading", "high_beams", "high_beam_count", "surface_type")


class Session:
    """Engineer, extras and drive together, as the controller runs them, writing down everything."""

    def __init__(self, name, setup=None, style="standard", mine=None, on=None, turn=0, target=0.0, race_laps=0, extras_only=False):
        from gt7telem.raceeng import personality
        from gt7telem.raceeng.drive import Drive
        from gt7telem.raceeng.extras import Extras
        from gt7telem.raceeng.live import Engineer, Setup
        self.setup = {"tyre_wear": False, **(setup or {})}
        self.e = Engineer(Setup(**self.setup))
        self.x = Extras(self.e)
        self.d = Drive(self.e, self.x)
        self.e.say.table, self.x.say.table = personality.tables(style, mine or {})
        self.on = on or {}
        for k, v in self.on.items():
            if k == "mood":
                self.d.mood.on = v
            else:
                (self.x.on if k in self.x.on else self.d.on)[k] = v
        self.d.set_turn(turn)
        self.d.set_target(target)
        self.meta = {"name": name, "setup": self.setup, "style": style, "mine": mine or {}, "on": self.on, "turn": turn, "target": target}
        self.rows, self.times, self.calls, self.events, self.deltas = [], [], [], [], []
        self.t, self.race_laps, self.last, self.beams = 0.0, race_laps, 0, 0

    def __getattr__(self, k):               # race_replayer looks at the engineer's plan, saving and box lap
        return getattr(self.__dict__["e"], k)

    def ask(self, what):
        from gt7telem.raceeng import drive as DR
        got = self.d.answer(what) if what in DR.QUESTIONS + DR.COMMANDS else self.e.answer(what)
        self.events.append([len(self.rows), what, got])

    def feed(self, snap, now):
        s = {k: snap.get(k) for k in KEYS if snap.get(k) is not None}
        s = {k: round(v, 4) if isinstance(v, float) else v for k, v in s.items()}
        now = round(now, 4)
        self.rows.append([("".join(v) if k == "surface_type" else v) if (v := s.get(k)) is not None else None for k in KEYS])
        self.times.append(now)
        self.e.feed(s, now)
        self.x.feed(s, now)
        self.d.feed(s, now)
        while self.x.commands:
            c = self.x.commands.pop(0)
            if c in ("box_now", "box", "fuel"):
                self.e.answer(c)
        if len(self.rows) % 50 == 0:
            self.deltas.append([len(self.rows) - 1, self.x.delta])

    def tick(self, now, d=None, speaking=False):
        c = self.e.tick(round(now, 4), {k: v for k, v in zip(KEYS, self.rows[-1]) if v is not None}, speaking)
        if c:
            self.calls.append([len(self.rows) - 1, c.text, c.priority])
        return c

    def snap(self, s):
        self.feed({"total_laps": self.race_laps, "last_lap_ms": self.last, "fuel_capacity": 100.0, **s}, self.t)
        self.tick(self.t)
        self.t = round(self.t + 0.1, 1)

    def lap(self, n, fuel=80.0, edit=None, **kw):
        import _track as T
        t0 = self.t
        for s in T.lap(lap_no=n, fuel=fuel, **kw)[0]:
            self.snap(edit(s) if edit else s)
        self.last = int((self.t - t0) * 1000)

    def done(self):
        return {**self.meta, "times": self.times, "frames": self.rows, "calls": self.calls, "events": self.events, "deltas": self.deltas,
                "debrief": self.e.debrief}


def off_track(at, seconds, a):
    left = [int(seconds * 10)]

    def edit(s):
        if s["track_position"] >= at and left[0] > 0:
            for _ in range(left[0]):
                a.snap({**s, "speed_kmh": 40.0, "surface_type": "GGGT"})
            left[0] = 0
        return s
    return edit


def sessions():
    import _track as T
    from race_replayer import Race
    start = {"lap_number": 0, "speed_kmh": 60.0, "track_position": 0.0, "fuel_remaining": 80.0}
    quick = T.lap()[1]
    out = []

    a = Session("qualifying, target, low fuel", on={"quali": True}, target=round(quick + 0.3, 2))
    a.snap(start)
    for n, (fuel, slow) in enumerate(((30, {2: 20}), (13, {}), (10, {2: 3}), (7, {2: 30}), (4, {3: 25}), (1, {1: 20})), 1):
        a.lap(n, fuel=float(fuel), slow=slow)
        if n in (2, 5):
            a.ask("target")
            a.ask("mood")
    out.append(a.done())

    a = Session("trains turn 2, strict", style="strict", turn=2, target=round(quick - 5, 2))
    a.snap(start)
    for n, kw in enumerate((dict(slow={2: 15}), {}, dict(slow={2: 20}, early={2: 30}), dict(slow={3: 30}), {}, dict(slow={2: 10})), 1):
        a.lap(n, **kw)
        a.ask("corner")
    out.append(a.done())

    a = Session("race with mistakes and places, hype", style="hype", race_laps=8)
    a.snap(start)
    where = {1: 8, 2: 6, 3: 7, 4: 5}
    for n in (1, 2, 3):
        a.lap(n, slow={2: 5 * n}, edit=lambda s, n=n: {**s, "current_position": where[n]})
    a.lap(4, edit=off_track(1360.0, 4.0, a))
    a.ask("mistakes")
    a.lap(5, edit=lambda s: {**s, "ang_y": 2.0, "tyre_slip_fl": 0.4, "tyre_slip_fr": 0.4} if 2000 < s["track_position"] < 2090 else s, slow={3: 60})
    a.lap(6, slow={1: 40, 2: 40})
    for q in ("overtakes", "place_up", "place_down", "tyre_life", "mood", "nonsense"):
        a.ask(q)
    a.lap(7, slow={2: 30})
    a.lap(8)
    a.lap(9)
    a.ask("place_up")
    out.append(a.done())

    def beams(times):
        t0 = []

        def edit(s):
            t0.append(1)
            on = any(i <= len(t0) < i + 2 for i in times)
            if on and not getattr(a, "beam", False):
                a.beams += 1
            a.__dict__["beam"] = on
            return {**s, "high_beams": on, "high_beam_count": a.beams}
        return edit
    a = Session("flashes, chill, own lines", dict(tyre_wear=True, chattiness="chatty"), style="chill", race_laps=12,
                mine={"up": ["{d} to the good."], "down": ["{nope}"], "level": ["{{same}}"], "unknown": ["x"]})
    a.snap(start)
    for n, at in enumerate(((100, 104), (100, 104, 108), (100, 104, 108, 112), (60,), (200, 204, 208, 212, 216)), 1):
        a.lap(n, fuel=80.0 - 3 * n, edit=beams(at))
    out.append(a.done())

    for name, race, setup, kw in (
            ("stop with the pit helper", dict(laps=14, seed=23, refuel_rate=5.0), dict(tyre_wear=True, refuel_rate=5.0), dict(style="hype")),
            ("short on wear, timed", dict(minutes=14.0, seed=11, deg=0.3), dict(minutes=14.0, tyre_wear=True, refuel_rate=10.0), dict(style="chill")),
            ("misses the stop, spin, pause", dict(laps=12, seed=3, driver="miss", spin_lap=5, pause_lap=3), dict(refuel_rate=10.0, tyre_wear=True), {}),
            ("slow corner, push at the end", dict(laps=8, seed=5, burn=6.0, deg=0.0, corner_slow=4), dict(tyre_wear=False, refuel_rate=10.0), {}),
            ("restart, dropped packets", dict(laps=7, seed=9, restart_lap=3, drop=0.2, burn=5.0), dict(tyre_wear=True, refuel_rate=10.0), {})):
        s = Session(name, setup, **kw)
        Race(**race).run(s)
        for q in ("tyre_life", "overtakes", "mistakes", "mood"):
            s.ask(q)
        out.append(s.done())

    a = Session("three hours, break and hourly call", dict(minutes=200.0))
    a.e.now = 0.0
    for lap in range(1, 125):                  # one snapshot every ten seconds is enough for these two
        for k in range(9):
            a.feed({"lap_number": lap, "total_laps": 0, "speed_kmh": 150.0, "track_position": 400.0 * k, "fuel_remaining": 90.0, "last_lap_ms": 90000}, a.t)
            a.tick(a.t)
            a.t += 10.0
    out.append(a.done())
    return out


def table(df):
    return {c: [round(float(v), 5) for v in df[c]] for c in df.columns if pd.api.types.is_numeric_dtype(df[c]) or df[c].dtype == bool}


def tidy(rows):
    return [{k: round(v, 5) if isinstance(v, float) else v for k, v in s.items()} for s in rows]


def review_out(r):
    return {"kind": r.kind, "big": r.big, "headline": r.headline, "line": r.line, "car": r.car, "track": r.track, "when": r.when, "good": r.good, "fix": r.fix,
            "spoken": r.spoken, "parts": len(r.map["parts"]) if r.map else None,
            "items": [{"title": i.title, "cost": i.cost, "text": i.text, "turn": i.turn, "span": list(i.span) if i.span else None} for i in r.items]}


def review_cases():
    import _track as T

    from gt7telem.analysis import reviews
    from gt7telem.analysis.lap_charts import load_lap_data
    from gt7telem.analysis.race_charts import load_race_data

    def lap(**kw):
        rows, t = T.lap(**kw)
        return T.lap_file(tidy(rows), round(t, 3))
    held = lap()
    for s in held["samples"]:
        s["t"] = round(s["t"] + 3.0 * min(1.0, max(0.0, (s["track_position"] - 1500.0) / 200.0)), 5)
    held["lap_time_s"] += 3.0
    files = [lap(), lap(slow={2: 25}, early={3: 40}), lap(slow={1: 20, 2: 20, 3: 20, 4: 20}), held, lap(early={1: 60}), lap(slow={4: 3})]
    loaded = [load_lap_data(f) for f in files]
    pairs = []
    for i, j, versus in ((1, 0, "your best"), (2, 0, "your best"), (3, 0, "your best"), (0, 1, "your best"), (0, 0, "your best"), (4, 0, "the leader"),
                         (5, 0, "your best"), (1, 2, "your best"), (0, None, "your best")):
        a, fa = loaded[i]
        b, fb = loaded[j] if j is not None else (None, None)
        r = reviews.lap_review(fa, a, fb, a["lap_time_s"], b["lap_time_s"] if b else 0.0, versus)
        view = None
        span = next((x.span for x in r.items if x.span), None)
        if span:
            v = reviews.corner_view(fa, fb, span)
            view = {"span": list(span), "map": bool(v["map"]), "from": v["from"], "to": v["to"], "end": [float(v["you"]["t"][-1]), float(v["best"]["t"][-1])],
                    "speed": [float(min(v["you"]["speed"])), float(min(v["best"]["speed"]))]}
        pairs.append({"a": i, "b": j, "versus": versus, "out": review_out(r), "view": view})
    perfect = []
    for group in ([1, 2], [0, 0], [1, 4, 5], [1]):
        p = reviews.perfect_lap([(str(i), loaded[i][1]) for i in group])
        perfect.append({"laps": group, "out": p and {k: p[k] for k in ("time_s", "gap_s", "turn", "turn_s", "text", "laps")}})
    fixed = [{"first": i, "best": j, "out": reviews.corners_fixed(loaded[i][1], loaded[j][1])} for i, j in ((2, 0), (1, 0), (0, 1))]
    slow2 = {"slow": {2: 12}}
    races = []
    for plans, stops in (([{}, {}, slow2, slow2, slow2, {"slow": {1: 40, 2: 40, 3: 40}}, {}, slow2, slow2], (4,)), ([{}, {}, slow2, slow2, slow2, slow2], ()),
                         ([{}] * 6, ()), ([{}, {}, {}, {}, {}, {}, {}, {}], (3, 6)), ([], ())):
        f = T.race(plans, stop_after=stops)
        f["samples"] = tidy(f["samples"])
        data, df = load_race_data(f)
        races.append({"file": f, "out": review_out(reviews.race_review(df, data))})
    return {"files": files, "pairs": pairs, "perfect": perfect, "fixed": [{**f, "out": [[t, round(s, 6)] for t, s in f["out"]]} for f in fixed], "races": races}


def row(car, track, t, when="20261201_100000", m=5000.0, **kw):
    return {"car": car, "track": track, "time_s": t, "recorded_at": when, "incomplete": False, "current_era": True, "distance_m": m, "path": "p", **kw}


def garage_cases():
    from gt7telem.analysis import reviews
    from gt7telem.laps import garage as G
    rows = [row("Supra", "Spa", 150.0), row("supra ", "Spa", 148.0, "20261203_100000"), row("Supra", "Fuji", 100.0, "20261203_110000"),
            row("Supra", "Spa", 90.0, incomplete=True, m=1000.0), row("GT-R", "Spa", 149.0), row("GT-R", "Spa", 120.0, current_era=False)]
    races = [{"car": "Supra", "track": "Spa", "when": "20261205_100000", "times": [148.0, 151.0, 152.0], "lap_m": 7000.0}]
    rng = np.random.default_rng(3)
    base = {f"Track {i}": 80.0 + 9 * i for i in range(6)}
    speed = {f"Car {i}": 0.95 + 0.02 * i for i in range(6)}
    many = [row(c, t, round(base[t] * speed[c] * (1 + rng.normal(0, 0.004)), 3), f"202612{1 + int(rng.integers(20)):02d}_1000{k:02d}")
            for t in base for c in speed if rng.random() < 0.55 for k in range(int(rng.integers(1, 7)))]
    out = []
    for r, ra in ((rows, races), (many, []), ([], [])):
        out.append({"rows": r, "races": ra, "cars": G.cars(r, ra), "finder": G.finder(r),
                    "progress": [{**{k: p[k] for k in ("car", "track", "laps", "gain")}, "days": p["days"], "words": reviews.progress_words(p)}
                                 for p in reviews.progress_list(r)]})
    return out


def lab_cases():
    from test_setup_lab import frame

    from gt7telem.analysis import setup_lab as S
    frames = []
    for kw, driven in (({"under": True}, "rear"), ({"spin": "one"}, "rear"), ({"spin": "both"}, "rear"), ({"spin": "both", "driven": "front"}, "front"),
                       ({"spin": "one"}, "all"), ({}, "rear")):
        df = frame(**kw)
        frames.append({"cols": table(df), "driven": driven, "guess": S.guess_driven(df), "out": S.measure(df, driven)})
    rng = np.random.default_rng(8)
    runs = []
    for k in range(12):                                        # whole sessions with laps that help, hurt or do nothing
        driven, parts = ("rear", "front", "all")[k % 3], [["susp", "lsd", "aero"], ["susp"], []][k % 4 % 3]
        lab = S.Lab("Car", "Track", driven, parts, since="20261224_100000")
        pace, steps, n = 90.0, [], 0
        shares = {p: round(float(rng.random() * 0.4), 4) for p in rng.permutation(list(S.PROBLEMS))[:3]}
        while lab.stage != "done" and n < 80:
            if lab.stage in ("change", "back"):
                if lab.stage == "change" and rng.random() < 0.15:
                    lab.skip()
                    steps.append({"do": "skip"})
                else:
                    if lab.stage == "change":
                        pace += float(rng.choice([-0.4, 0.0, 0.4, -0.1]))
                    lab.changed("20261224_100000")
                    steps.append({"do": "changed"})
            else:
                t = round(pace + float(rng.normal(0, 0.12)) + (4.0 if rng.random() < 0.1 else 0.0), 3)
                m = {p: round(max(0.0, v + float(rng.normal(0, 0.05))), 4) for p, v in shares.items()}
                steps.append({"do": "lap", "t": t, "m": m, "said": lab.add_lap(f"{n}.json", t, m)})
            n += 1
            idea = lab.idea or {}
            steps[-1].update(stage=lab.stage, now=list(lab.laps_now()), setting=idea.get("setting"), way=idea.get("way"))
        runs.append({"driven": driven, "parts": parts, "steps": steps, "kept": [list(x) for x in lab.kept()], "total": lab.total(), "words": lab.total_text()})
    return {"frames": frames, "runs": runs}


def level_cases():
    from gt7telem.laps import driver_level as L
    rng = np.random.default_rng(5)
    out = []
    for n in (0, 1, 30, 400):
        laps = {str(i): [f"202612{1 + i // 40:02d}_{i:06d}", f"t{int(rng.integers(12))}" if i % 30 > 14 else "home", f"c{int(rng.integers(3))}",
                         round(90 + float(rng.normal(0, 0.12)), 3)] for i in range(n)}
        races = {str(i): {"laps": int(rng.integers(0, 9)), "clean": bool(rng.random() < 0.4)} for i in range(n // 12)}
        out.append({"laps": list(laps.values()), "races": list(races.values()), "out": L.summary({"laps": laps, "races": races})})
    return out


def line_cases():
    from gt7telem.raceeng import personality as P
    return [[k, line, P.problem(k, line)] for k, line in (("up", "{d} up"), ("up", "{n} up"), ("up", "{d"), ("up", "x}"), ("up", "{{d}}"), ("go", "{d}"),
                                                          ("go", "x" * 201), ("box_now", "Box {n}"), ("go", "fine"))
            if k in P.TITLES]


def tool_cases():
    """Lap spread, chassis events, the MoTeC file and fuel advice."""
    import base64

    import _track as T

    from gt7telem.analysis import chassis_events, engineer, motec, theoretical
    from gt7telem.analysis.lap_charts import load_lap_data
    files = []
    for k, kw in enumerate((dict(slow={2: 12}), dict(slow={3: 6}, early={1: 20}), {}, dict(slow={1: 9, 4: 4}))):
        rows, t = T.lap(**kw)
        for i, s in enumerate(rows):
            s["ride_height_mm"] = 3.0 if 300 + 40 * k < s["track_position"] < 330 + 40 * k else 60.0
            s["surface_type"] = "TCTC" if 640 < s["track_position"] < 660 + 5 * k else "TTTT"
            s["tyre_slip_fl"] = 0.6 if s["brake"] > 0.5 and i % 3 else 1.0
            s["tyre_slip_rr"] = 1.3 if 1450 < s["track_position"] < 1600 else 1.0
        files.append(T.lap_file(tidy(rows), round(t, 3)))
    loaded = [load_lap_data(f) for f in files]
    spreads = []
    for group in ([0, 1, 2, 3], [0, 1, 2], [0, 1]):
        r = theoretical.lap_spread([(str(i), loaded[i][1]) for i in group])
        spreads.append({"laps": group, "out": r and {k: [round(float(x), 6) for x in r[k]] for k in ("pos", "speed_med", "speed_lo", "speed_hi", "speed_std", "brake_std")}
                        | {"zones": r["zones"], "n": r["n_laps"], "skipped": r["skipped"]}})
    events = [[[e.kind, e.start_m, e.end_m, e.t_s, e.peak] for e in chassis_events.detect_events(df)] for _d, df in loaded]
    lds = []
    for d, df in loaded[:2]:
        blob, rep = motec.build(df, d, "Ransh")
        lds.append({"b64": base64.b64encode(blob).decode(), "text": rep.text()})
    fuel = [[a, b, engineer.fuel_map_advice(a, b)["save_pct"], engineer.fuel_map_advice(a, b)["text"]] for a, b in ((None, 5), (1.0, 0), (2.0, 5), (-1.0, 5), (0.2, 8), (-9.0, 8))]
    return {"files": files, "spreads": spreads, "events": events, "motec": lds, "fuel": fuel}


def track_cases():
    """Start-line matches against a book of learned starts, with the reverse layouts it works out itself."""
    import tempfile

    from gt7telem.data import trackdetect as D
    names = [n for n in D.layouts() if D.reverse_twin(n)][:8] + [n for n in D.layouts() if not D.reverse_twin(n)][:4]
    rng = np.random.default_rng(11)
    book = {n: [{"x": round(float(rng.uniform(-900, 900)), 1), "z": round(float(rng.uniform(-900, 900)), 1), "heading": round(float(rng.uniform(0, 360)), 1)}] for n in names}
    with tempfile.TemporaryDirectory() as t:
        store = D.FingerprintStore(Path(t) / "a.json", Path(t) / "b.json")
        store.local = book
        asks = []
        for n in names:
            o = book[n][0]
            for dx, turn in ((0, 0), (8, 20), (3, 180), (30, 0), (0, 90)):
                fp = {"x": round(o["x"] + dx, 1), "z": o["z"], "heading": round((o["heading"] + turn) % 360, 1)}
                asks.append([fp["x"], fp["z"], fp["heading"], [m for m, _d in store.match(fp)]])
    walk = [{"world_x": 100.0 + 3.0 * i, "world_z": 50.0 - 4.0 * i} for i in range(9)]
    return {"book": book, "asks": asks, "walk": walk, "print": D.fingerprint_of(walk), "length": D.lap_length(walk),
            "lengths": [[m, D.shortlist_by_length(m)] for m in (5807.0, 4000.0, 1285.0, 20000.0, 99.0, 0.0)]}


def build() -> dict:
    return {"keys": list(KEYS), "sessions": sessions(), "reviews": review_cases(), "garage": garage_cases(), "lab": lab_cases(), "level": level_cases(),
            "lines": line_cases(), "tools": tool_cases(), "tracks": track_cases()}


if __name__ == "__main__":
    text = json.dumps(build(), separators=(",", ":"), default=float)
    OUT.write_bytes(gzip.compress(text.encode("utf-8"), mtime=0))
    print("wrote", OUT.relative_to(ROOT), OUT.stat().st_size, "bytes")
