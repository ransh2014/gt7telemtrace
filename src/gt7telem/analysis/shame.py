"""shame.py: the hall of shame. Spins, crashes and trips to the grass from every lap and race on this PC, and your most cursed corner.

Counted once per file and kept in shame.json, because race files are big."""
from __future__ import annotations

import json
import math
from collections import Counter
from pathlib import Path

from .. import config
from ..data import trackshape
from ..raceeng.drive import SPIN_S, SPIN_YAW, wheels_off

HIT_KMH, HIT_S = 50.0, 0.25              # losing this much speed this fast needs a wall: the best brakes take three times as long
AGAIN_S = 4.0                            # the same moment
NEAR_M = 150.0                           # a corner gets the blame from this close
KINDS = ("spin", "crash", "grass")


def moments(samples) -> list[tuple[str, float, float]]:
    """(kind, world x, world z) for everything that went wrong in one recording, in order."""
    out, last, spinning = [], {}, None
    ring: list = []
    for s in samples:
        try:
            t, v = float(s["t"]), float(s.get("speed_kmh") or 0)
            x, z, yaw = float(s.get("world_x") or 0), float(s.get("world_z") or 0), float(s.get("ang_y") or 0)
        except (KeyError, TypeError, ValueError):
            continue
        ring = [p for p in ring if 0 <= t - p[0] <= HIT_S]

        def add(kind, t=t, x=x, z=z):
            if t - last.get(kind, -1e9) > AGAIN_S:
                out.append((kind, x, z))
            last[kind] = t
        # a jump in position is a restart or a reset to the track, not a wall
        if any(p[1] - v >= HIT_KMH and math.hypot(p[2] - x, p[3] - z) < p[1] / 3.6 * HIT_S * 1.5 + 3 for p in ring):
            add("crash")
        ring.append((t, v, x, z))
        if wheels_off(s.get("surface_type")) >= 2 and v > 30:
            add("grass")
        if abs(yaw) > SPIN_YAW and v > 15:
            spinning = t if spinning is None else spinning
            if t - spinning >= SPIN_S:
                add("spin")
        else:
            spinning = None
    return out


def store() -> Path:
    return config.data_dir() / "shame.json"


def read(path) -> dict:
    """{track, layout, laps, moments: [[kind, x, z], ...]} for one file; {} when it can't be read or isn't yours."""
    try:
        d = json.loads(Path(path).read_text(encoding="utf-8-sig"))
        if d.get("replay") or d.get("challenge"):
            return {}
        s = d.get("samples") or []
        return {"track": str(d.get("track_display") or d.get("track") or "Unknown track"), "km": round(_km(s), 2),
                "moments": [[k, round(x, 1), round(z, 1)] for k, x, z in moments(s)]}
    except (OSError, ValueError, AttributeError, TypeError):
        return {}


def _km(samples) -> float:
    total, old = 0.0, None
    for s in samples:
        now = (float(s.get("world_x") or 0), float(s.get("world_z") or 0))
        if old is not None and (d := math.dist(old, now)) < 60:
            total += d
        old = now
    return total / 1000.0


def load(folder, path=None) -> list[dict]:
    path = Path(path or store())
    try:
        seen = json.loads(path.read_text(encoding="utf-8"))
        seen = seen if isinstance(seen, dict) else {}
    except (OSError, ValueError):
        seen = {}
    new = False
    for f in [*Path(folder).glob("*/*.json"), *Path(folder).glob("*/races/race_*.json")] if folder else []:
        if f.name.startswith("reference_") or f.name == "personal_bests.json" or f.parent.name == "_session":
            continue
        key = f"{f.parent.parent.name if f.parent.name == 'races' else f.parent.name}/{f.name}"
        if key not in seen:
            seen[key], new = read(f), True
    if new:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(path.name + ".part")
            tmp.write_text(json.dumps(seen, separators=(",", ":")), encoding="utf-8")
            tmp.replace(path)
        except OSError:
            pass
    return [r for r in seen.values() if isinstance(r, dict) and r.get("moments") is not None]


def _corner(track: str, x: float, z: float) -> str:
    near = min(((math.hypot(cx - x, cz - z), n) for n, cx, cz in trackshape.corners(track)), default=None)
    if near is None or near[0] > NEAR_M:
        return ""
    return trackshape.names(track).get(near[1]) or f"Turn {near[1]}"


def summary(files: list[dict]) -> dict:
    count = Counter(m[0] for f in files for m in f["moments"])
    where = Counter((f["track"], c) for f in files for _k, x, z in f["moments"] if (c := _corner(f["track"], x, z)))
    tracks = Counter({f["track"]: 0 for f in files})
    for f in files:
        tracks[f["track"]] += len(f["moments"])
    km = sum(float(f.get("km") or 0) for f in files)
    total = sum(count.values())
    worst = where.most_common(1)
    return {**{k: count[k] for k in KINDS}, "total": total, "km": km, "every_km": km / total if total else None,
            "cursed": (*worst[0][0], worst[0][1]) if worst else None, "corners": [(*k, n) for k, n in where.most_common(8)], "tracks": [(t, n) for t, n in tracks.most_common(5) if n]}


def verdict(s: dict) -> str:
    if not s["km"]:
        return "Nothing here yet. Save some laps first."
    if not s["total"]:
        return "Not one mistake on record. Suspicious."
    every = s["every_km"]
    if every < 3:
        return "The walls know you by name."
    return "The grass is getting some use." if every < 12 else "Mostly on the road. Mostly." if every < 40 else "Annoyingly tidy."
