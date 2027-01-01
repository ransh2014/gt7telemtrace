"""Build src/gt7telem/data/track_shapes.json.gz: the road edges, the way round and the corners of GT7's layouts.

The measurements come from https://github.com/jbhoorasingh/gt7-datalogger-track-data (CC0 1.0), surveyed by its
contributors. Run it again when that data is updated:

    git clone https://github.com/jbhoorasingh/gt7-datalogger
    git clone https://github.com/jbhoorasingh/gt7-datalogger-track-data
    python tools/build_track_shapes.py gt7-datalogger gt7-datalogger-track-data

The first repository (MIT) is only used here, to turn the survey's loose points into lines. Corner names are ours, in
tools/corner_names.json, with the corners of the layouts the survey has none for. Everything is in GT7's own coordinates.

File: {"layouts": {name: {"path": [x, z, ...], "corners": [[number, x, z], ...], "names": {"13": "Spoon"},
"edges": [[x, z, ...], ...] or the name of the layout that has the same road}}}
path is in driving order from the finish line, a point every 20 m, in metres. Edges are in decimetres, each point after
the first as the step from the one before.
"""
import csv
import gzip
import json
import math
import sys
import unicodedata
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
OUT = REPO / "src" / "gt7telem" / "data" / "track_shapes.json.gz"
SPECIAL = {"Circuit de Barcelona-Catalunya GP Layout": "Circuit de Barcelona-Catalunya Grand Prix Layout",
           "Circuit de Barcelona-Catalunya National Layout": "Circuit de Barcelona-Catalunya National",
           "Circuit de Barcelona-Catalunya Rallycross Layout": "Circuit de Barcelona-Catalunya Rallycross",
           "Nürburgring Nordschleife Tourist": "Nurburgring Nordschleife Tourist Layout",
           "Trial Mountain Circuit (Reverse)": "Trial Mountain Circuit - Reverse"}
STEP_M = 20.0
ENOUGH = 0.7                # a layout needs this share of its corners marked, or its corners are counted as before
CORNER_TO_PATH_M = 30.0     # an apex further than this from the driven line belongs somewhere else


def our_name(name, ours):
    """TRACE's name (course_ids.csv) for one of theirs, or None."""
    name = SPECIAL.get(name, name)
    if name in ours:
        return name
    plain = unicodedata.normalize("NFKD", name.replace(" (Reverse)", " Reverse")).encode("ascii", "ignore").decode()
    return plain if plain in ours else None


def resample(points, step):
    """Points every `step` metres along a closed line."""
    loop = [*points, points[0]]
    out, left = [], 0.0
    for (ax, az), (bx, bz) in zip(loop, loop[1:]):
        d = math.hypot(bx - ax, bz - az)
        at = left
        while at < d:
            out.append((ax + (bx - ax) * at / d, az + (bz - az) * at / d))
            at += step
        left = at - d
    return out


def path_from_road(doc, survey):
    """The way round from the road's middle, for a layout with no recorded lap: only when it is one unbroken loop."""
    line = [(p[0], p[1]) for part in doc["centerline"][:1] for p in part]
    if len(doc["centerline"]) != 1 or len(line) < 20 or math.dist(line[0], line[-1]) > 40:
        return None
    cross = survey["finish_crossings"][0]
    k = min(range(len(line)), key=lambda i: math.dist(line[i], (cross["x"], cross["z"])))
    line = line[k:] + line[:k]
    ahead = (line[3][0] - line[0][0]) * cross["hx"] + (line[3][1] - line[0][1]) * cross["hz"]
    return resample(line if ahead > 0 else [line[0], *line[:0:-1]], STEP_M)


def along(path, x, z):
    """(metres along the path, metres off it) of the closest point."""
    best = (0.0, 1e9)
    for i, (ax, az) in enumerate(path):
        bx, bz = path[(i + 1) % len(path)]
        dx, dz = bx - ax, bz - az
        n = dx * dx + dz * dz or 1.0
        t = min(1.0, max(0.0, ((x - ax) * dx + (z - az) * dz) / n))
        off = math.hypot(ax + dx * t - x, az + dz * t - z)
        if off < best[1]:
            best = ((i + t) * STEP_M, off)
    return best


def pack_line(line):
    out, px, pz = [], 0, 0
    for p in line:
        x, z = round(p[0] * 10), round(p[1] * 10)
        out += [x - px, z - pz]
        px, pz = x, z
    return out


def tightest(path, metres):
    """The point of the path that bends most within 60 m of `metres` along it: where a corner we number ourselves is."""
    n = len(path)

    def bend(i):
        (ax, az), (bx, bz), (cx, cz) = path[(i - 1) % n], path[i % n], path[(i + 1) % n]
        return math.hypot((ax + cx) / 2 - bx, (az + cz) / 2 - bz)
    k = round(metres / STEP_M)
    return path[max(range(k - 3, k + 4), key=bend) % n]


def same_roads(layouts):
    """Layouts that differ only in their pit lane get the path of the other one: the Spa 24h survey starts past the finish line and misses 740 m."""
    sys.path.insert(0, str(REPO / "src"))
    from gt7telem.data.trackshape import SAME_ROAD
    for name, other in SAME_ROAD.items():
        layouts[name] = {"path": layouts[other]["path"], "edges": other}


def build(app, data):
    sys.path.insert(0, str(app / "backend"))
    from app.processing import track_compile

    with open(REPO / "src" / "gt7telem" / "course_ids.csv", newline="", encoding="utf-8-sig") as f:
        ours = {row["Name"].strip() for row in csv.DictReader(f)}
    own = json.loads((REPO / "tools" / "corner_names.json").read_text(encoding="utf-8"))
    names = own["names"]
    signatures = json.loads((data / "signatures.json").read_text(encoding="utf-8"))["signatures"]
    paths = {}
    for s in signatures:
        path = [tuple(p) for p in s.get("path") or []]
        if path:
            paths[s["official_name"]] = path
            if s["reverse"]:
                paths[s["reverse"]["official_name"]] = [path[0], *path[:0:-1]]
    layouts, notes = {}, []
    for conf in json.loads((data / "index.json").read_text(encoding="utf-8"))["configurations"]:
        name = our_name(conf["official_name"], ours)
        if not name:
            notes.append(f"not in course_ids.csv: {conf['official_name']}")
            continue
        row, file = {}, data / "tracks" / f"{conf['slug']}.json"
        path = paths.get(conf["official_name"])
        if conf.get("bundle") and file.is_file():
            survey = json.loads(file.read_text(encoding="utf-8"))
            fix = data / "corrections" / file.name
            doc = track_compile.compile_bundle(survey, corrections=json.loads(fix.read_text(encoding="utf-8")) if fix.is_file() else None)
            path = path or path_from_road(doc, survey)
            row["edges"] = [pack_line(line) for side in "LR" for line in doc["borders"][side] if len(line) > 1]
            if path:
                at = [(c["n"], c["apex"]["x"], c["apex"]["z"], *along(path, c["apex"]["x"], c["apex"]["z"]))
                      for c in survey["corners"]]
                far = [c for c in at if c[4] > CORNER_TO_PATH_M]
                order = [c[3] for c in at]
                falls = sum(b < a for a, b in zip(order, order[1:]))
                if far or falls:
                    notes.append(f"{name}: corners left out, {len(far)} off the line, {falls} out of order, of {len(at)}")
                elif len(at) < ENOUGH * conf["turns"]:
                    notes.append(f"{name}: only {len(at)} of {conf['turns']} corners marked")
                elif at:
                    row["corners"] = [[c[0], round(c[1]), round(c[2])] for c in at]
        if path:
            row["path"] = [round(v) for p in path for v in p]
        if path and "corners" not in row and name in own["corners"]:
            row["corners"] = [[int(n), *map(round, tightest(path, m))] for n, m in own["corners"][name].items()]
        found = names.get(name) or {}
        unknown = set(found) - {str(c[0]) for c in row.get("corners", ())}
        if unknown:
            sys.exit(f"{name}: names for corners that aren't there: {sorted(unknown)}")
        if found:
            row["names"] = found
        if row:
            layouts[name] = row
    for name, row in json.loads((REPO / "tools" / "own_paths.json").read_text(encoding="utf-8")).items():      # laps of our own, for layouts nobody surveyed
        if "path" not in layouts.get(name, {}):
            layouts[name] = {"path": row["path"], "edges": row["edges_of"]}
    same_roads(layouts)
    for name, row in layouts.items():      # a layout driven the other way is the same road: keep it once
        twin = name.removesuffix(" Reverse").removesuffix(" -")
        if twin != name and isinstance(layouts.get(twin, {}).get("edges"), list) and "edges" in row:
            row["edges"] = twin
    return layouts, notes


def main():
    layouts, notes = build(Path(sys.argv[1]), Path(sys.argv[2]))
    text = json.dumps({"source": "gt7-datalogger-track-data (CC0 1.0)", "layouts": layouts}, separators=(",", ":"), sort_keys=True)
    with open(OUT, "wb") as f, gzip.GzipFile(fileobj=f, mode="wb", mtime=0, filename="") as z:
        z.write(text.encode())
    print("\n".join(notes))
    rows = layouts.values()
    print(f"{len(layouts)} layouts: {sum('path' in r for r in rows)} with the way round, {sum('edges' in r for r in rows)} with edges, "
          f"{sum('corners' in r for r in rows)} with {sum(len(r.get('corners', ())) for r in rows)} corners, "
          f"{sum(len(r.get('names', ())) for r in rows)} names; {len(text):,} bytes, {OUT.stat().st_size:,} packed")


if __name__ == "__main__":
    main()
