"""Chassis events: where on a lap the car locked a wheel, spun the rears, touched the ground or hit a kerb.

setup_advisor.py reduces these to one percentage per lap; this finds each one as a place on the track, so you can see
*where* it happens and fix the corner rather than the whole setup. Pure Python on a lap frame (the same one the
charts use), no GUI. It reads only what GT7 sends: tyre slip ratios, throttle, brake, ride height and the per-wheel
surface letters. Thresholds are the setup advisor's, so the two always agree on what counts.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np

from ..core.lazyimport import lazy
from .setup_advisor import BOTTOM_MM, LOCK, SPIN

if TYPE_CHECKING:
    import pandas as pd
else:
    pd = lazy("pandas")

MIN_SPEED_KMH = 30.0
MERGE_GAP_M = 8.0           # two bursts closer than this along the track are one event
MIN_SAMPLES = 2             # a single stray sample is noise, not an event

KINDS = ("lockup", "wheelspin", "bottoming", "kerb")
LABELS = {"lockup": "Front lock-up", "wheelspin": "Rear wheelspin", "bottoming": "Bottoming out", "kerb": "Kerb strike"}


@dataclass
class Event:
    kind: str           # one of KINDS
    start_m: float      # track position where it starts
    end_m: float
    t_s: float          # lap time at the start (0 when the frame has no time column)
    peak: float         # worst reading: slip ratio, ride height in mm, or number of kerb wheels

    @property
    def label(self) -> str:
        return LABELS[self.kind]

    def text(self) -> str:
        where = f"{self.start_m:.0f} m" if self.end_m - self.start_m < 5 else f"{self.start_m:.0f}-{self.end_m:.0f} m"
        return f"{self.label} at {where}"


def _col(df, name, default):
    if name in df.columns:
        return pd.to_numeric(df[name], errors="coerce").fillna(default).to_numpy(dtype=float)
    return np.full(len(df), default)


def _runs(mask, pos, t, values, kind, worst):
    """Turn a boolean mask into events: runs of True, merged when nearby along the track, noise dropped."""
    idx = np.flatnonzero(mask)
    if idx.size == 0:
        return []
    groups, cur = [], [idx[0]]
    for i in idx[1:]:
        if pos[i] - pos[cur[-1]] <= MERGE_GAP_M and i - cur[-1] <= 5:
            cur.append(i)
        else:
            groups.append(cur)
            cur = [i]
    groups.append(cur)
    out = []
    for g in groups:
        if len(g) < MIN_SAMPLES:
            continue
        out.append(Event(kind, float(pos[g[0]]), float(pos[g[-1]]), float(t[g[0]]), float(worst(values[g]))))
    return out


def detect_events(df: pd.DataFrame) -> list[Event]:
    """All chassis events on one lap, in track order. A lap without the needed columns just yields fewer kinds."""
    if df is None or "track_position" not in df.columns or len(df) < 20:
        return []
    pos = np.maximum.accumulate(np.nan_to_num(df["track_position"].to_numpy(dtype=float)))
    t = _col(df, "t", 0.0)
    moving = _col(df, "speed_kmh", 0.0) > MIN_SPEED_KMH
    thr, brk = _col(df, "throttle", 0.0), _col(df, "brake", 0.0)
    slip = {k: _col(df, f"tyre_slip_{k}", 1.0) for k in ("fl", "fr", "rl", "rr")}
    events: list[Event] = []

    front_min = np.minimum(slip["fl"], slip["fr"])
    events += _runs(moving & (brk > 0.3) & (front_min < LOCK), pos, t, front_min, "lockup", np.min)
    rear_max = np.maximum(slip["rl"], slip["rr"])
    events += _runs(moving & (thr > 0.6) & (brk < 0.05) & (rear_max > SPIN), pos, t, rear_max, "wheelspin", np.max)
    if "ride_height_mm" in df.columns:
        rh = _col(df, "ride_height_mm", 999.0)
        events += _runs(moving & (rh < BOTTOM_MM), pos, t, rh, "bottoming", np.min)
    if "surface_type" in df.columns:
        wheels = df["surface_type"].astype(str).map(lambda s: s.count("C")).to_numpy(dtype=float)
        events += _runs(moving & (wheels > 0), pos, t, wheels, "kerb", np.max)
    events.sort(key=lambda e: e.start_m)
    return events


def summarise(events: list[Event]) -> dict:
    """Counts per kind plus the corner-sized spots with the most events: {"counts", "hotspots"}."""
    counts = {k: sum(1 for e in events if e.kind == k) for k in KINDS}
    spots: dict[int, int] = {}
    for e in events:
        spots[int(e.start_m // 100)] = spots.get(int(e.start_m // 100), 0) + 1
    hot = sorted(spots.items(), key=lambda kv: -kv[1])[:3]
    return {"counts": counts, "hotspots": [{"start": b * 100, "end": b * 100 + 100, "events": n} for b, n in hot]}
