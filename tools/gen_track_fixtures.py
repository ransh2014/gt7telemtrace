#!/usr/bin/env python3
"""Fixtures for TrackShape.kt: what the Python side makes of laps on real layouts. The phone must say exactly the same.

    python tools/gen_track_fixtures.py
"""
import gzip
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT / "src", ROOT / "tests"):
    sys.path.insert(0, str(p))
OUT = ROOT / "android/telemetry/src/test/resources/tracks.json.gz"
LAYOUTS = ("Suzuka Circuit", "Autodromo Nazionale Monza", "WeatherTech Raceway Laguna Seca", "Deep Forest Raceway Reverse", "Fuji International Speedway",
           "Brands Hatch Grand Prix Circuit")
COLUMNS = ("track_position", "speed_kmh", "throttle", "brake", "steering", "ang_y", "lat_g", "t", "world_x", "world_z")


def build() -> dict:
    from test_trackshape import drive

    from gt7telem.analysis import coach, corners, reviews
    from gt7telem.data import trackshape

    def table(df):
        d = df[::2].reset_index(drop=True)[list(COLUMNS)].round(4)
        return d

    out = []
    for name in LAYOUTS:
        ref, lap = table(drive(name, 18.0)), table(drive(name, 16.0, wide=1.7))
        lap_s, ref_s = float(lap["t"].iloc[-1]), float(ref["t"].iloc[-1])
        r = reviews.lap_review(lap, {}, ref, lap_s, ref_s)
        span = next((i.span for i in r.items if i.span), None)
        view = reviews.corner_view(lap, ref, span) if span else None
        d = corners._prepare(lap)
        found = corners.detect_corners(lap)
        out.append({"layout": trackshape.layout_of(lap["world_x"], lap["world_z"]), "lap": {c: lap[c].tolist() for c in COLUMNS},
                    "ref": {c: ref[c].tolist() for c in COLUMNS}, "lap_s": lap_s, "ref_s": ref_s,
                    "corners": [[c.number, c.start, c.apex, c.end] for c in found],
                    "inside": [trackshape.inside_edge_m(name, d["world_x"], d["world_z"], d["track_position"], c.apex) for c in found],
                    "items": [[i.title, i.cost, i.text] for i in r.items], "good": r.good, "fix": r.fix, "spoken": r.spoken,
                    "cues": [t.cue for t in coach.named(coach.analyse(lap, ref, 99), lap)],
                    "road": [len(line) for line in view["road"]] if view else []})
    return {"laps": out}


def main():
    with open(OUT, "wb") as f, gzip.GzipFile(fileobj=f, mode="wb", mtime=0, filename="") as z:
        z.write(json.dumps(build(), separators=(",", ":")).encode())
    print(f"{OUT.name}: {OUT.stat().st_size:,} bytes")


if __name__ == "__main__":
    main()
