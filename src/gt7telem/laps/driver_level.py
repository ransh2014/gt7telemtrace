"""Driver level and badges, worked out from the laps and races already on disk.

Everything counted is remembered by name in driver.json, so the same lap never pays twice (a duplicate file has the same
name) and tidying up old files never costs you anything. Nothing leaves this PC.
"""

from __future__ import annotations

import json
from pathlib import Path

from .. import config
from . import records

LAP_XP, BEST_XP, RACE_XP, CLEAN_RACE_XP = 10, 25, 100, 50
STEADY_S, STEADY_LAPS = 0.3, 10
RANKS = ((1, "Rookie"), (5, "Club racer"), (10, "Regular"), (15, "Quick"), (20, "Expert"), (30, "Pro"), (40, "Elite"), (50, "Legend"))
# key, name, what to do, how many
BADGES = (("first_lap", "First lap", "Save a full lap", 1), ("laps_100", "Century", "Save 100 laps", 100), ("laps_1000", "Lap machine", "Save 1000 laps", 1000),
          ("track_100", "Local", "100 laps at one track", 100), ("tracks_10", "Tourist", "Lap 10 different tracks", 10), ("cars_10", "Garage", "Lap 10 different cars", 10),
          ("steady", "Metronome", "10 laps in a row within 0.3 s", 10), ("bests_25", "Faster and faster", "Beat your own best 25 times", 25),
          ("race_1", "First finish", "Record a race", 1), ("races_25", "Racer", "Record 25 races", 25), ("clean", "Clean sheet", "A race of 5 laps or more with no big mistakes", 1),
          ("days_7", "All week", "Drive on 7 different days", 7))


def xp_for(level: int) -> int:
    """XP needed to reach a level: 0, 100, 300, 600, 1000 ..."""
    return 50 * level * (level - 1)


def level_of(xp: int) -> int:
    level = 1
    while xp >= xp_for(level + 1):
        level += 1
    return level


def rank(level: int) -> str:
    return [name for at, name in RANKS if level >= at][-1]


def store() -> Path:
    return config.data_dir() / "driver.json"


def _load(path) -> dict:
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return {"laps": dict(d.get("laps") or {}), "races": dict(d.get("races") or {})}
    except (OSError, ValueError, AttributeError, TypeError):
        return {"laps": {}, "races": {}}


def _lap_id(row) -> str:
    return f"{row['recorded_at']}|{row['track'].casefold()}|{row['car'].casefold()}|{row['time_s']:.3f}"


def _read_race(path) -> dict:
    from ..analysis import race_charts, reviews
    from ..raceeng.data import laps_from_samples
    try:
        data, df = race_charts.load_race(path)
        n = len(laps_from_samples(data.get("samples") or []))
        return {"laps": n, "clean": n >= 5 and not any(i.title == "Mistakes" for i in reviews.race_review(df, data).items)}
    except Exception:
        return {"laps": 0, "clean": False}


def update(folder, path=None, read_race=_read_race) -> dict:
    """Count anything new under the laps folder and return the summary. read_race=None leaves new races for later (reading one is slow)."""
    path = Path(path or store())
    seen = _load(path)
    before = len(seen["laps"]), len(seen["races"])
    for row in records.scan_laps(folder) if folder else []:
        if not row["incomplete"]:
            seen["laps"].setdefault(_lap_id(row), [row["recorded_at"], row["track"], row["car"], round(row["time_s"], 3)])
    for f in sorted(Path(folder).glob("*/races/race_*.json")) if folder else []:
        name = f"{f.parent.parent.name}/{f.name}"
        if name not in seen["races"] and read_race is not None:
            seen["races"][name] = read_race(f)
    if (len(seen["laps"]), len(seen["races"])) != before:
        try:
            tmp = path.with_name(path.name + ".part")
            tmp.write_text(json.dumps(seen, separators=(",", ":")), encoding="utf-8")
            tmp.replace(path)
        except OSError:
            pass                      # counted again next time
    return summary(seen)


def _steady(laps) -> int:
    """The longest run of laps in a row, same car, track and day, all within STEADY_S of each other."""
    best = 0
    groups: dict = {}
    for when, track, car, t in laps:
        groups.setdefault((when[:8], track, car), []).append(t)
    for times in groups.values():
        for i in range(len(times)):
            lo = hi = times[i]
            n = 0
            for t in times[i:]:
                lo, hi = min(lo, t), max(hi, t)
                if hi - lo > STEADY_S + 1e-9:
                    break
                n += 1
            best = max(best, n)
    return best


def summary(seen: dict) -> dict:
    laps = sorted(seen["laps"].values(), key=lambda x: x[0])
    best, improved, per_track = {}, 0, {}
    for _when, track, car, t in laps:
        key = (track.casefold(), car.casefold())
        if key in best and t < best[key]:
            improved += 1
        best[key] = min(t, best.get(key, t))
        per_track[key[0]] = per_track.get(key[0], 0) + 1
    races = [r for r in seen["races"].values() if r.get("laps", 0) >= 1]
    clean = sum(1 for r in races if r.get("clean"))
    xp = LAP_XP * len(laps) + BEST_XP * improved + RACE_XP * len(races) + CLEAN_RACE_XP * clean
    have = {"first_lap": len(laps), "laps_100": len(laps), "laps_1000": len(laps), "track_100": max(per_track.values(), default=0),
            "tracks_10": len(per_track), "cars_10": len({c for _t, c in best}), "steady": _steady(laps), "bests_25": improved, "race_1": len(races),
            "races_25": len(races), "clean": clean, "days_7": len({x[0][:8] for x in laps})}
    level = level_of(xp)
    return {"xp": xp, "level": level, "rank": rank(level), "from": xp_for(level), "to": xp_for(level + 1), "laps": len(laps), "races": len(races),
            "bests": improved, "badges": [{"key": k, "name": n, "what": w, "have": min(have[k], need), "need": need, "got": have[k] >= need}
                                          for k, n, w, need in BADGES]}
