"""Build android/telemetry/src/test/resources/paddock.json.gz: what Python says about the same laps, roads and numbers, for PaddockGoldenTest.kt.

Run it after changing cheatsheet, shame, challenge, weekly, money, commentator, demo or trackdetect.Follow:   python tools/gen_paddock_fixtures.py"""
import base64
import gzip
import json
import random
import sys
import tempfile
from datetime import date
from itertools import islice
from pathlib import Path
from threading import Event

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "android" / "telemetry" / "src" / "test" / "resources" / "paddock.json.gz"
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]
ROADS = ("Autumn Ring", "Autumn Ring - Mini Reverse", "Autumn Ring - GP", "Nurburgring GP", "Nurburgring Sprint", "Circuit Gilles-Villeneuve", "Suzuka Circuit", "Spa 24h Layout",
         "Alsace - Village Reverse", "Kyoto Driving Park - Yamagiwa+Miyabi", "Tokyo Expressway - East Clockwise", "Brands Hatch Indy Circuit")


def roads():
    from gt7telem.data import trackdetect as td
    rnd, out = random.Random(5), []
    for name in ROADS:
        way = td._ring(name)
        at, off, f, points, said = rnd.randrange(len(way)), 0.0, td.Follow(), [], []
        way = np.vstack([way[at:], way[:at]])[:320]
        for a, b in zip(way, way[1:]):
            step = (b - a) / (np.hypot(*(b - a)) or 1.0)
            off = 0.9 * off + rnd.gauss(0, 2)
            x, z = (round(float(v), 1) for v in a + np.array([-step[1], step[0]]) * off)
            points += [x, z]
            got = f.feed(x, z)
            if got and (not said or said[-1][1] != got):
                said.append([len(points) // 2 - 1, got])
        out.append({"name": name, "points": points, "said": said, "twin": td.has_unmapped_twin(name)})
    return out


def shame_cases():
    from test_paddock import _drive

    from gt7telem.analysis import shame
    from gt7telem.core import demo
    cases = [_drive([250 - 7 * i for i in range(30)] + [40] * 20), _drive([200] * 20 + [90] * 20), _drive([100] * 100, surface_type=lambda i: "GGTT" if 20 < i < 40 else "TTTT"),
             _drive([100] * 100, ang_y=lambda i: 2.0 if 20 < i < 30 else 0.0), _drive([100] * 100, ang_y=lambda i: 2.0 if i == 20 else 0.0)]
    keep = ("t", "speed_kmh", "world_x", "world_z", "ang_y", "surface_type")
    cases += [[{k: s[k] for k in keep if k in s} for s in lap["samples"]] for lap in demo.laps()]
    return [{"samples": c, "moments": [[k, round(x, 3), round(z, 3)] for k, x, z in shame.moments(c)]} for c in cases]


def commentary():
    from gt7telem.core import demo
    from gt7telem.raceeng.commentator import Commentator, spoken_time
    said = []

    class Told(Commentator):
        def line(self, key, now, loud=False, **kw):
            text = super().line(key, now, loud, **kw)
            if text:
                said.append([key, round(now, 2)])
            return text
    c, t = Told(1), 0.0
    fast, slow = demo.laps()
    for n, lap in enumerate((slow, fast, slow), 1):
        for s in lap["samples"]:
            c.feed({**s, "lap_number": n, "last_lap_ms": (0, 0, 41323, 39785)[n]}, "", round(t + s["t"], 3))
        t += lap["lap_time_s"]
    return {"said": said, "times": [[ms, spoken_time(ms)] for ms in (41323, 101323, 60000, 185960)]}


def build():
    from test_paddock import _lap

    from gt7telem.analysis import cheatsheet
    from gt7telem.analysis.lap_charts import load_lap
    from gt7telem.core import demo
    from gt7telem.laps import challenge, money, weekly
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "a.json"
        p.write_text(json.dumps(demo.laps()[0]), encoding="utf-8")
        raw = challenge.pack(p, " Ransh\n x ")
        data, df = load_lap(p)
        sheet = cheatsheet.build(df, data)
    lap = challenge.unpack(raw)
    lap.pop("recorded_at")
    rows = [_lap(10, 110.0), _lap(15, 108.0), _lap(21, 107.0), _lap(22, 106.5), _lap(23, 90.0, "Spa"), _lap(24, 80.0, incomplete=True), _lap(28, 100.0)]
    weeks = []
    for day in (date(2026, 12, 14), date(2026, 12, 21), date(2026, 12, 28), date(2026, 11, 2)):
        r = weekly.recap(rows, day)
        weeks.append({"start": day.isoformat(), "lines": weekly.lines(r), "faster": [[f["track"], f["old_s"], f["time_s"]] for f in r["faster"]], "monday": weekly.monday_line(rows, day)})
    races = [{"track": "Monza", "times": [100.0, 100.0]}, {"track": "Monza", "times": [110.0, 90.0]}, {"track": "Spa", "times": [150.0]}, {"track": "Spa", "times": []}]
    packets = [{k: v for k, v in d.items() if k in ("lap_number", "world_x", "speed_kmh", "gear", "current_lap_ms", "last_lap_ms", "best_lap_ms", "surface_type")}
               for d in _packets(demo)]
    return {
        "roads": roads(), "shame": shame_cases(), "commentary": commentary(),
        "sheet": {"track": sheet["track"], "rows": [[r["number"], r["name"], r["gear"], r["brake_m"], r["from_kmh"], r["slow_kmh"], cheatsheet.brake_words(r)] for r in sheet["rows"]]},
        "challenge": {"file": base64.b64encode(raw).decode(), "lap": lap, "results": [[s, w, t, challenge.result(s, {"who": w, "time_s": t})] for s, w, t in ((39.5, "Arjun", 39.785), (40.0, "Replay", 39.785), (39.785, "Arjun", 39.785))]},
        "weekly": {"rows": rows, "weeks": weeks},
        "money": {"numbers": [[t, money.number(t)] for t in ("825,000", "825k", "1.2m", "Cr. 500", "", "abc", "-5", "nan", "inf", "k", "12 000")],
                  "credits": [[n, money.credits(n)] for n in (1_800_000, 825000, 999.6)], "races": races,
                  "grinds": [[r["track"], r["laps"], r["races"], r["avg_s"], r["per_hour"], r["earned"]] for r in money.grinds(races, {money.key("monza ", 2): 100_000})]},
        "demo": packets}


def _packets(demo):
    """Every 40th packet of two laps and a bit, without waiting for them."""
    class Now(Event):
        def wait(self, _timeout=None):
            return False
    return islice(demo._packets(demo.laps(), Now()), 0, 2600, 40)


if __name__ == "__main__":
    with open(OUT, "wb") as f, gzip.GzipFile(fileobj=f, mode="wb", mtime=0, filename="") as z:
        z.write(json.dumps(build(), separators=(",", ":")).encode())
    print(f"{OUT.name}: {OUT.stat().st_size:,} bytes")
