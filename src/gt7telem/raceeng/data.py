"""Turn recorded race files into one row per lap.

A TRACE race file holds telemetry samples; laps are split on GT7's lap counter. GT7 sends no compound and no pit-lane
flag, so compounds are supplied by the caller (one per stint) and a stop is recognised by fuel going up or by the car
standing still in the middle of a race.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import asdict, dataclass

STOP_KMH = 5.0
STOP_MIN_S = 1.5
REFUEL_MIN_JUMP = 0.5
DEFAULT_COMPOUND = "Medium"


@dataclass
class Lap:
    lap: int                 # GT7 lap number
    time_s: float
    fuel_start: float
    fuel_used: float         # 0 when fuel went up (pit lap)
    compound: str
    age: int                 # laps since these tyres went on (0 = first lap of the stint)
    stint: int
    first: bool = False      # race start lap
    pit: bool = False        # contains a stop
    out: bool = False        # lap after a stop
    inlap: bool = False      # ended in the pit lane: the box was just past the line

    def as_dict(self) -> dict:
        return asdict(self)


def _f(s, k) -> float:
    try:
        return float(s.get(k) or 0.0)
    except (TypeError, ValueError):
        return 0.0


LATE_STOP = 0.25             # a stop this early in the lap belongs to the way in on the lap before


def _stop(rows, after):
    """("fuel" | "still", when) if fuel rose (up to and including `after`, the first sample of the next lap) or the car
    stood still, else None."""
    low = _f(rows[0], "fuel_remaining")
    still_since = first_still = None
    for s in rows:
        fuel = _f(s, "fuel_remaining")
        low = min(low, fuel)
        if fuel - low >= REFUEL_MIN_JUMP:
            return "fuel", _f(s, "t")
        if _f(s, "speed_kmh") < STOP_KMH:
            if still_since is None:
                still_since = _f(s, "t")
            elif _f(s, "t") - still_since >= STOP_MIN_S and first_still is None:
                first_still = still_since
        else:
            still_since = None
    if _f(after, "fuel_remaining") - low >= REFUEL_MIN_JUMP:
        return "fuel", _f(after, "t")
    return None if first_still is None else ("still", first_still)


def laps_from_samples(samples, compounds=None) -> list[Lap]:
    """Complete laps only (a lap counts when the next one started). `compounds[i]` is what stint i ran on; the last
    entry is reused for later stints."""
    compounds = [c for c in (compounds or []) if c] or [DEFAULT_COMPOUND]
    groups: list[list] = []
    nums: list[int] = []
    for s in samples:
        if not isinstance(s, Mapping):
            continue
        n = int(_f(s, "lap_number"))
        if not nums or n != nums[-1]:
            nums.append(n)
            groups.append([])
        groups[-1].append(s)
    out: list[Lap] = []
    stint = age = 0
    after_stop = False
    kind = None
    for i in range(len(groups) - 1):
        n, rows = nums[i], groups[i]
        if n < 1 or nums[i + 1] != n + 1:
            continue
        dur = _f(groups[i + 1][0], "t") - _f(rows[0], "t")
        if dur <= 0:
            continue
        if _f(groups[i + 1][0], "last_lap_ms") > 0:          # GT7's own time; older files don't have it
            dur = _f(groups[i + 1][0], "last_lap_ms") / 1000.0
        span = _f(groups[i + 1][0], "t") - _f(rows[0], "t")
        before, kind = kind, None
        found = _stop(rows, groups[i + 1][0]) if n > 1 else None
        if found:
            kind = found[0]
        stop = found is not None
        late = stop and found[1] - _f(rows[0], "t") < LATE_STOP * span and bool(out) and out[-1].lap == n - 1
        if late:
            if out[-1].pit and before == "still":       # rolling through the pit lane reads as standing: one stop, not two
                out[-1].pit = False
            else:
                stint += 1
            age, after_stop, out[-1].inlap = 0, False, True
        fuel0 = _f(rows[0], "fuel_remaining")
        used = fuel0 - _f(groups[i + 1][0], "fuel_remaining")
        out.append(Lap(n, round(dur, 3), round(fuel0, 4), round(max(0.0, used), 4),
                       compounds[min(stint, len(compounds) - 1)], age, stint,
                       first=n == 1, pit=stop, out=after_stop))
        age += 1
        after_stop = stop and not late
        if after_stop:
            stint += 1
            age = 0
    return out


def laps_from_race(data, compounds=None) -> list[Lap]:
    if not isinstance(data, dict):
        raise ValueError("Not a TRACE race file")
    return laps_from_samples(data.get("samples") or [], compounds)


_LAP_KEYS = ("t", "lap_number", "fuel_remaining", "speed_kmh", "last_lap_ms")


def _slim(pairs):
    """json hook: keep only what laps_from_samples reads, so the engineer's look at old races stays small."""
    d = dict(pairs)
    return d if "samples" in d or "lap_number" not in d else {k: d[k] for k in _LAP_KEYS if k in d}


def load_race_file(path, compounds=None) -> list[Lap]:
    with open(path, encoding="utf-8-sig") as f:
        return laps_from_race(json.load(f, object_pairs_hook=_slim), compounds)


def stint_count(samples) -> int:
    laps = laps_from_samples(samples)
    return (laps[-1].stint + 1) if laps else 0
