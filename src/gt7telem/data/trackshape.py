"""What GT7's layouts look like: the road's edges, the way round, and where each numbered corner is.

track_shapes.json.gz is built by tools/build_track_shapes.py from laps other people surveyed (CC0, see NOTICE). It is in
GT7's own coordinates, the same ones a recorded lap has, so a lap says by itself which layout it was driven on. Nothing here
guesses: a lap that fits no layout, or a corner that isn't where a known one is, simply stays without a real number.
"""
from __future__ import annotations

import gzip
import json
import re
from functools import lru_cache
from pathlib import Path

import numpy as np

_FILE = Path(__file__).with_name("track_shapes.json.gz")
SAME_ROAD = {"Spa 24h Layout": "Circuit de Spa-Francorchamps"}      # same road and finish line, another pit lane: a lap can't say which of the two
STEP_M = 20.0            # the path has a point every 20 m
FIT_POINTS = 240         # points of a lap that are compared with a layout
FIT_MEAN_M = 12.0        # a lap is on a layout when it is this close to it on average...
FIT_FAR_M = 30.0         # ...and never further off than this (2% of the points may be: a spin, a run-off)
LENGTH_TOL = 0.06
BEND_M = 15.0            # how far either side of a point the line is looked at to see which way it bends
EDGE_FAR_M = 25.0        # an edge further off than this isn't the one beside the car
_TURN = re.compile(r"\b([Tt])urn (\d+)\b")
CORNER_REACH_M = 60.0    # a detected corner is a known one when they are this close along the lap


@lru_cache(maxsize=1)
def shapes() -> dict:
    try:
        with gzip.open(_FILE, "rt", encoding="utf-8") as f:
            return json.load(f)["layouts"]
    except (OSError, ValueError, KeyError):
        return {}


@lru_cache(maxsize=None)
def path(name: str) -> np.ndarray | None:
    """The way round, [[x, z], ...] every 20 m from the finish line in driving order."""
    p = shapes().get(name, {}).get("path")
    return np.asarray(p, dtype=float).reshape(-1, 2) if p else None


@lru_cache(maxsize=1)
def starts() -> list[tuple[str, float, float, float]]:
    """[(layout, x, z, heading in degrees)] of every layout's finish line."""
    out = []
    for name in shapes():
        way = path(name)
        if way is not None and name not in SAME_ROAD:
            (x, z), (nx, nz) = way[0], way[1]
            out.append((name, float(x), float(z), float(np.degrees(np.arctan2(nz - z, nx - x)) % 360.0)))
    return out


def _lap_points(x, z) -> np.ndarray | None:
    x, z = np.asarray(x, dtype=float), np.asarray(z, dtype=float)
    if len(x) < 50 or not np.any(np.abs(x) > 1):
        return None
    d = np.concatenate([[0.0], np.cumsum(np.hypot(np.diff(x), np.diff(z)))])
    if not np.isfinite(d[-1]) or d[-1] < 300:
        return None
    at = np.linspace(0.0, d[-1], FIT_POINTS)
    return np.column_stack([np.interp(at, d, x), np.interp(at, d, z), at])


def _fit(points: np.ndarray, name: str) -> float | None:
    """Mean metres between a whole lap and a layout, None when it isn't that layout or was driven the other way."""
    way = path(name)
    length = len(way) * STEP_M
    if abs(points[-1, 2] - length) > LENGTH_TOL * length + STEP_M:
        return None
    lo, hi = way.min(axis=0) - FIT_FAR_M, way.max(axis=0) + FIT_FAR_M
    if ((points[:, :2] < lo) | (points[:, :2] > hi)).any(axis=1).mean() > 0.02:
        return None
    a, step = way, np.roll(way, -1, axis=0) - way
    rel = points[:, None, :2] - a[None]
    t = np.clip((rel * step).sum(axis=2) / np.maximum((step * step).sum(axis=1), 1e-9), 0.0, 1.0)
    off = np.linalg.norm(rel - t[:, :, None] * step[None], axis=2)
    near = off.argmin(axis=1)
    off = off[np.arange(len(points)), near]
    if off.mean() > FIT_MEAN_M or (off > FIT_FAR_M).mean() > 0.02:
        return None
    ahead = (np.diff(near) + len(way) // 2) % len(way) - len(way) // 2
    return float(off.mean()) if (ahead > 0).sum() > 4 * (ahead < 0).sum() else None


@lru_cache(maxsize=64)
def _which(key: bytes) -> str | None:
    points = np.frombuffer(key, dtype=float).reshape(-1, 3)
    fits = [(f, n) for n in shapes() if n not in SAME_ROAD and path(n) is not None and (f := _fit(points, n)) is not None]
    return min(fits)[1] if fits else None


def same_road(a, b) -> bool:
    """Two names for what a driven lap can't tell apart."""
    return SAME_ROAD.get(a, a) == SAME_ROAD.get(b, b)



def layout_of(x, z) -> str | None:
    """The layout a whole lap was driven on, from its shape alone. None when it fits none."""
    points = _lap_points(x, z)
    return _which(points.tobytes()) if points is not None else None


def corners(name: str | None) -> list[tuple[int, float, float]]:
    """[(number, x, z)] of a layout's corners, in driving order."""
    return [tuple(c) for c in shapes().get(name or "", {}).get("corners", ())]


def names(name: str | None) -> dict[int, str]:
    """{number: what people call the corner}, as it reads in the middle of a sentence."""
    return {int(k): v for k, v in shapes().get(name or "", {}).get("names", {}).items()}


@lru_cache(maxsize=8)
def edges(name: str | None) -> list[np.ndarray]:
    """[[[x, z], ...], ...]: the road's surveyed edges, in pieces where the survey has holes."""
    row = shapes().get(name or "", {}).get("edges", ())
    if isinstance(row, str):
        row = shapes().get(row, {}).get("edges", ())
    return [np.cumsum(np.asarray(line, dtype=float).reshape(-1, 2), axis=0) / 10.0 for line in row]


def road_near(name: str | None, x0: float, x1: float, z0: float, z1: float) -> list[np.ndarray]:
    """The road's edges inside a box, cut where they leave it."""
    out = []
    for line in edges(name):
        a, b = line[:-1], line[1:]
        lo, hi = np.minimum(a, b), np.maximum(a, b)
        keep = np.flatnonzero((lo[:, 0] <= x1) & (hi[:, 0] >= x0) & (lo[:, 1] <= z1) & (hi[:, 1] >= z0))
        for run in np.split(keep, np.flatnonzero(np.diff(keep) > 1) + 1) if len(keep) else ():
            out.append(line[run[0]:run[-1] + 2])
    return out


def inside_edge_m(name: str | None, x, z, pos, at: float) -> float | None:
    """Metres from the middle of the car to the road's edge on the inside of the corner, where the lap was `at` metres in.
    None without a surveyed edge there, or where the line is straight."""
    lines = edges(name)
    if not lines:
        return None
    here, before, after = (np.array([np.interp(p, pos, x), np.interp(p, pos, z)]) for p in (at, at - BEND_M, at + BEND_M))
    inward = (before + after) / 2.0 - here
    bend = float(np.linalg.norm(inward))
    if bend < 0.4:
        return None
    best = None
    for line in lines:
        a, step = line[:-1], np.diff(line, axis=0)
        t = np.clip(((here - a) * step).sum(axis=1) / np.maximum((step * step).sum(axis=1), 1e-9), 0.0, 1.0)
        to = a + t[:, None] * step - here
        off = np.linalg.norm(to, axis=1)
        off = off[(to @ inward) / bend > 0.7 * off]
        if len(off) and (best is None or off.min() < best):
            best = float(off.min())
    return best if best is not None and best <= EDGE_FAR_M else None


def with_names(text: str, name: str | None) -> str:
    """"Turn 13" as the corner's own name, for text people read or hear. Without a name it stays a number."""
    known = names(name)

    def put(m):
        called = known.get(int(m[2]))
        return m[0] if called is None else called[0].upper() + called[1:] if m[1] == "T" else called
    return _TURN.sub(put, text) if known else text


def corners_on(lap_pos, lap_x, lap_z) -> list[tuple[float, int, str]]:
    """[(metres into this lap, number, name or "")] of every corner of the layout the lap was driven on, in order. Empty when it
    fits no layout TRACE knows the corners of."""
    layout = layout_of(lap_x, lap_z)
    known, called = corners(layout), names(layout)
    if not known:
        return []
    pos, x, z = (np.asarray(v, dtype=float) for v in (lap_pos, lap_x, lap_z))
    return [(float(pos[np.argmin((x - cx) ** 2 + (z - cz) ** 2)]), n, called.get(n, "")) for n, cx, cz in known]


def number_corners(found: list[tuple[float, float, float]], known: list[tuple[float, int, str]]) -> list[int] | None:
    """Real corner numbers for the corners found in a lap ([(start, apex, end)] in metres, in order), 0 for a bend that isn't
    one of the numbered corners. `known`: corners_on(). None when most of them don't fit: then they are just counted."""
    out, used = [], set()
    for start, apex, end in found:
        near = sorted((abs(p - apex), n) for p, n, _name in known if n not in used and (
            start - CORNER_REACH_M / 2 <= p <= end + CORNER_REACH_M / 2 or abs(p - apex) <= CORNER_REACH_M))
        out.append(near[0][1] if near else 0)
        used.add(out[-1])
    fitted = sum(n > 0 for n in out)
    return out if fitted and 2 * fitted >= min(len(known), len(found)) else None
