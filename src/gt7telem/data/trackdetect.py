"""Track auto-detect from the car's world position.

GT7's telemetry has no track ID, but a lap's start/finish point and the direction
you leave it in are a stable fingerprint of a layout (the same point to within a few
metres lap after lap). This module:

* learns that fingerprint whenever a lap is saved on a known layout (local file
  track_fingerprints.json in the settings folder, and optionally a shared table),
* matches a new lap's start point + heading against everything learned, and
* for layouts never seen, shortlists candidates from the lap's length using the
  course_ids.csv metadata.

It never decides silently: callers always show the guess for confirmation.
Pure logic, no Tk, so it can be tested headlessly.
"""
import csv
import json
import math
import threading
import urllib.parse
import urllib.request
from functools import lru_cache
from pathlib import Path

import numpy as np

from .. import config as _cfg
from . import trackshape

STORE_NAME = "track_fingerprints.json"
SHARED_NAME = "track_fingerprints_shared.json"

POS_TOL_M = 15.0          # start point within this of a learned one
SURVEY_TOL_M = 25.0       # ... and of a surveyed one, which was measured by someone else
HEADING_TOL_DEG = 30.0    # leaving the line within this of the learned heading
MIN_DRIVE_M = 20.0        # distance driven before the heading is trustworthy
LEN_TOL = 0.02            # lap length vs the metadata Length column (races read ~1.6% short)
LEARN_LEN_TOL = 0.05      # don't learn from a lap that is >5% off the layout length
MAX_STEP_M = 60.0         # further than this between two samples isn't driving
MAX_OBS = 8               # observations kept per layout
DEDUPE_M, DEDUPE_DEG = 5.0, 10.0

_COURSE_CSV = Path(__file__).parents[1] / "course_ids.csv"


# ── geometry ────────────────────────────────────────────────────────────────
def _xz(s):
    return float(s.get("world_x") or 0.0), float(s.get("world_z") or 0.0)


def angle_diff(a, b):
    """Smallest absolute difference between two headings, degrees."""
    return abs((a - b + 180.0) % 360.0 - 180.0)


def fingerprint_of(samples, min_drive_m=MIN_DRIVE_M):
    """{"x","z","heading"} for the start of a lap, or None when there isn't enough
    positional data yet (no coordinates, or the car hasn't moved min_drive_m)."""
    if len(samples) < 2:
        return None
    x0, z0 = _xz(samples[0])
    if x0 == 0.0 and z0 == 0.0:
        return None
    for s in samples[1:]:
        x, z = _xz(s)
        if math.hypot(x - x0, z - z0) >= min_drive_m:
            return {"x": round(x0, 1), "z": round(z0, 1),
                    "heading": round(math.degrees(math.atan2(z - z0, x - x0)) % 360.0, 1)}
    return None


def rollover_indexes(samples, limit=3):
    """Indexes where the lap counter ticks up: the car is crossing the start line
    there, which is what lets a race (grid start) be recognised too."""
    out, prev = [], None
    for i, s in enumerate(samples):
        try:
            lap = int(s.get("lap_number"))
        except (TypeError, ValueError):
            continue
        if prev is not None and lap > prev:
            out.append(i)
            if len(out) >= limit:
                break
        prev = lap
    return out


def race_fingerprints(samples):
    """Start-line fingerprints taken at the first two line crossings of a race (the
    first can be the green flag on the grid, so both are tried)."""
    out = []
    for i in rollover_indexes(samples, 2):
        fp = fingerprint_of(samples[i:i + 1500])
        if fp:
            out.append(fp)
    return out


def race_lap_lengths(samples):
    """Measured lengths of the full laps between consecutive line crossings."""
    idx = rollover_indexes(samples, 3)
    return [lap_length(samples[a:b]) for a, b in zip(idx, idx[1:])]


def by_shape(samples):
    """The layout a whole lap was driven on, from its shape, or None. Needs nothing learned and no internet."""
    if len(samples) < 50:
        return None
    x, z = zip(*(_xz(s) for s in samples))
    return trackshape.layout_of(x, z)


def race_by_shape(samples):
    """The same for a race, from its first full lap between two line crossings."""
    idx = rollover_indexes(samples, 3)
    return next((n for a, b in zip(idx, idx[1:]) if (n := by_shape(samples[a:b]))), None)


def by_length(samples, chosen):
    """A layout with no surveyed shape (Nurburgring Sprint): the only one at the same venue as long as this lap, or None."""
    lay = layouts().get(chosen)
    if not lay or not lay["base"]:
        return None
    pts = [_xz(s) for s in samples]
    if any(math.dist(a, b) > MAX_STEP_M for a, b in zip(pts, pts[1:])):
        return None                       # put back on the track, or missing packets: the length says nothing
    n = lap_length(samples)
    if abs(n - lay["length"]) / lay["length"] <= LEARN_LEN_TOL:
        return None
    hits = [k for k, o in layouts().items() if o["base"] == lay["base"] and o["reverse"] == lay["reverse"] and abs(o["length"] - n) / o["length"] <= LEN_TOL]
    return hits[0] if len(hits) == 1 else None


def layout_of_lap(samples, chosen):
    return by_shape(samples) or by_length(samples, chosen)


def layout_of_race(samples, chosen):
    idx = rollover_indexes(samples, 4)
    laps = [samples[a:b] for a, b in zip(idx, idx[1:])]
    return next((n for lap in laps if (n := by_shape(lap))), None) or next((n for lap in laps if (n := by_length(lap, chosen))), None)


@lru_cache(maxsize=None)
def has_unmapped_twin(name):
    """Another layout here goes the same way and was never surveyed: only a whole lap can tell the two apart.
    One as long as a surveyed layout is that road under a second name (Route X 400, Nordschleife Tourist), so it doesn't count."""
    me = layouts()[name]
    here = {n: o for n, o in layouts().items() if o["base"] == me["base"] and o["reverse"] == me["reverse"]}
    mapped = [o["length"] for n, o in here.items() if trackshape.path(n) is not None]
    return any(trackshape.path(n) is None and all(abs(o["length"] - m) > 0.01 * m for m in mapped) for n, o in here.items())


@lru_cache(maxsize=None)
def _ring(name):
    """trackshape.path as a closed loop with even steps: some surveys skip a few hundred metres near the finish line."""
    way = trackshape.path(name)
    way = np.vstack([way, way[:1]])
    d = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(way, axis=0).T))])
    at = np.arange(0.0, d[-1] - Follow.STEP_M / 2, Follow.STEP_M)
    return np.column_stack([np.interp(at, d, way[:, 0]), np.interp(at, d, way[:, 1])])


class Follow:
    """Tells the layout from the road you take. Every layout whose road runs under the car is a candidate, and a turn it doesn't have
    crosses it out. Many layouts share a start line, so that alone can't say which one it is."""
    NEAR_M, STEP_M, SURE_M, MOVE_M, LAG = 40.0, 20.0, 400.0, 10.0, 4.0     # STEP_M: the spacing of trackshape.path

    def __init__(self):
        self.reset()

    def reset(self):
        self.at, self.alive, self.driven, self.alone, self.alone_m = None, None, 0.0, None, 0.0

    @staticmethod
    @lru_cache(maxsize=1)
    def _roads():
        names = [n for n in layouts() if trackshape.path(n) is not None and n not in trackshape.SAME_ROAD]
        ways = [_ring(n) for n in names]
        return names, np.concatenate(ways), np.concatenate([np.full(len(w), i) for i, w in enumerate(ways)]), np.concatenate([np.arange(len(w)) for w in ways])

    def feed(self, x, z):
        """The layout, once only one is left; else None. Call with every look at the car."""
        if x == 0.0 and z == 0.0:
            return None
        if self.at is None or math.dist(self.at, (x, z)) > 3 * MAX_STEP_M:
            self.reset()                                    # first look, or moved by the game
            self.at = (x, z)
            return None
        moved = math.dist(self.at, (x, z))
        if moved < self.MOVE_M:
            return None
        self.at = (x, z)
        if not self.alive:
            names, pts, layout, index = self._roads()
            near = np.nonzero(((pts - (x, z)) ** 2).sum(axis=1) <= self.NEAR_M ** 2)[0]
            self.alive = {(names[layout[i]], int(index[i])): 0.0 for i in near}
            self.driven, self.alone, self.alone_m = 0.0, None, 0.0
            return None
        self.driven += moved
        ahead = int(math.ceil(moved / self.STEP_M)) + 1
        still = {}
        for (name, i), lag in self.alive.items():
            way = _ring(name)
            where = [(i + k) % len(way) for k in range(-1, ahead + 1)]
            off = [math.dist(way[j], (x, z)) for j in where]
            best = min(range(len(off)), key=off.__getitem__)
            # driving the other way, or standing on a road that only crosses this one: it doesn't move along at your speed
            lag = lag * 0.98 + (best - 1) - moved / self.STEP_M
            if off[best] <= self.NEAR_M and abs(lag) <= self.LAG:
                key = (name, where[best])
                still[key] = lag if key not in still else min(lag, still[key], key=abs)
        self.alive = still
        left = {n for n, _i in still}
        one = next(iter(left)) if len(left) == 1 else None
        self.alone_m = self.alone_m + moved if one and one == self.alone else 0.0
        self.alone = one
        if one and self.driven >= self.SURE_M and self.alone_m >= self.SURE_M / 4 and not has_unmapped_twin(one):
            return one
        return None


class Stray:
    """Notices that the car isn't on the chosen track any more (the box still says last race's track)."""
    FAR_M, CHECKS, EVERY_S = 100.0, 5, 1.0      # further from the road than any run-off area or pit lane, five seconds long

    def __init__(self):
        self.name, self.count, self.at = None, 0, 0.0

    def feed(self, name, x, z, speed, now):
        if name != self.name:
            self.name, self.count = name, 0
        if speed < 30.0 or (x == 0.0 and z == 0.0) or now - self.at < self.EVERY_S:
            return False
        self.at = now
        way = trackshape.path(name)
        if way is None:
            return False
        far = float(((way - (x, z)) ** 2).sum(axis=1).min()) > self.FAR_M ** 2
        self.count = self.count + 1 if far else 0
        return self.count >= self.CHECKS


def lap_length(samples):
    """Driven distance in metres from the world coordinates (0.0 if unavailable)."""
    if len(samples) < 2:
        return 0.0
    total = 0.0
    px, pz = _xz(samples[0])
    for s in samples[1:]:
        x, z = _xz(s)
        total += math.hypot(x - px, z - pz)
        px, pz = x, z
    return total


# ── layout metadata (course_ids.csv) ────────────────────────────────────────
_layouts_cache = None


def layouts():
    """{name: {"id","length","reverse","base"}} from course_ids.csv."""
    global _layouts_cache
    if _layouts_cache is not None:
        return _layouts_cache
    out = {}
    try:
        with open(_COURSE_CSV, newline="", encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                name = (row.get("Name") or "").strip()
                try:
                    length = float(row.get("Length"))
                except (TypeError, ValueError):
                    continue
                if not name or length <= 0:
                    continue
                try:
                    cid = int(row.get("ID"))
                except (TypeError, ValueError):
                    cid = None
                out[name] = {"id": cid, "length": length,
                             "reverse": (row.get("IsReverse") or "").strip() == "1",
                             "base": (row.get("Base") or "").strip()}
    except (OSError, csv.Error, UnicodeDecodeError):
        out = {}
    _layouts_cache = out
    return out


def reverse_twin(name):
    """The one layout that is `name` driven the other way (same venue and length,
    opposite direction), or None when there isn't exactly one."""
    lay = layouts().get(name)
    if not lay or not lay["base"]:
        return None
    twins = [n for n, o in layouts().items()
             if n != name and o["base"] == lay["base"] and o["reverse"] != lay["reverse"]
             and abs(o["length"] - lay["length"]) <= 0.005 * lay["length"]]
    return twins[0] if len(twins) == 1 else None


def shortlist_by_length(length_m, tol=LEN_TOL, limit=6):
    """Layout names whose official length is within tol of the measured lap,
    closest first. Works for layouts nobody has driven yet."""
    if length_m <= 0:
        return []
    hits = [(abs(o["length"] - length_m) / o["length"], n) for n, o in layouts().items()
            if abs(o["length"] - length_m) / o["length"] <= tol]
    return [n for _d, n in sorted(hits)][:limit]


# ── learned fingerprints ─────────────────────────────────────────────────────
def _base_dir():
    return _cfg._base_dir()


def _near(a, b):
    return (math.hypot(a["x"] - b["x"], a["z"] - b["z"]) <= DEDUPE_M
            and angle_diff(a["heading"], b["heading"]) <= DEDUPE_DEG)


class FingerprintStore:
    """{layout name: [observations]} saved as JSON. Thread-safe."""

    def __init__(self, path=None, shared_path=None):
        self.path = Path(path) if path else _base_dir() / STORE_NAME
        self.shared_path = Path(shared_path) if shared_path else _base_dir() / SHARED_NAME
        self._lock = threading.Lock()
        self.local = self._read(self.path)
        self.shared = self._read(self.shared_path)

    @staticmethod
    def _read(p):
        try:
            with open(p, encoding="utf-8-sig") as f:
                d = json.load(f)
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    @staticmethod
    def _write(p, data):
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            tmp = p.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
            tmp.replace(p)
            return True
        except OSError:
            return False

    def add(self, name, fp):
        """Remember one start fingerprint for a layout. True when it was new."""
        with self._lock:
            obs = self.local.setdefault(name, [])
            if any(_near(o, fp) for o in obs):
                return False
            obs.append({"x": fp["x"], "z": fp["z"], "heading": fp["heading"]})
            del obs[:-MAX_OBS]
            self._write(self.path, self.local)
            return True

    def set_shared(self, rows):
        """rows: [{"layout_name","x","z","heading"}] from the shared table."""
        shared = {}
        for r in rows or []:
            try:
                shared.setdefault(str(r["layout_name"]), []).append(
                    {"x": float(r["x"]), "z": float(r["z"]), "heading": float(r["heading"])})
            except (KeyError, TypeError, ValueError):
                continue
        with self._lock:
            self.shared = shared
            self._write(self.shared_path, shared)

    def _all(self):
        """(name, obs) pairs, local + shared, plus the reverse-direction twin of each."""
        with self._lock:   # copy: add() can run on a save thread while the UI thread matches
            sources = [{n: list(o) for n, o in src.items()} for src in (self.local, self.shared)]
        for src in sources:
            for name, obs in src.items():
                for o in obs:
                    yield name, o
                    twin = reverse_twin(name)
                    if twin:
                        yield twin, {"x": o["x"], "z": o["z"], "heading": (o["heading"] + 180.0) % 360.0}

    def match(self, fp):
        """[(layout name, distance m)] whose learned start matches fp, best first."""
        if not fp:
            return []
        best = {}
        for name, o in self._all():
            d = math.hypot(o["x"] - fp["x"], o["z"] - fp["z"])
            if d <= POS_TOL_M and angle_diff(o["heading"], fp["heading"]) <= HEADING_TOL_DEG:
                if name not in best or d < best[name]:
                    best[name] = d
        if not best:             # never driven here: the surveyed finish lines, when only one layout starts like this
            known = [(name, math.hypot(x - fp["x"], z - fp["z"])) for name, x, z, heading in trackshape.starts()
                     if math.hypot(x - fp["x"], z - fp["z"]) <= SURVEY_TOL_M and angle_diff(heading, fp["heading"]) <= HEADING_TOL_DEG]
            best = dict(known) if len(known) == 1 else {}
        return sorted(best.items(), key=lambda kv: kv[1])

    def only(self, fp):
        """The one layout that starts here, or None when several do (they often share a line, and people have only taught TRACE some of them)."""
        if not fp:
            return None
        names = {n for n, _d in self.match(fp)}
        names |= {n for n, x, z, heading in trackshape.starts()
                  if math.hypot(x - fp["x"], z - fp["z"]) <= SURVEY_TOL_M and angle_diff(heading, fp["heading"]) <= HEADING_TOL_DEG}
        one = names.pop() if len(names) == 1 else None
        return one if one and not (one in layouts() and has_unmapped_twin(one)) else None

    def known_layouts(self):
        return sorted(set(self.local) | set(self.shared))


def can_learn(name, samples):
    """A lap may teach TRACE its layout only when the layout is a real one and the
    lap's length agrees with the official length (guards against a wrong pick)."""
    lay = layouts().get(name)
    if not lay:
        return False
    n = lap_length(samples)
    return n > 0 and abs(n - lay["length"]) / lay["length"] <= LEARN_LEN_TOL


# ── shared table (Supabase) ──────────────────────────────────────────────────
_URL = "https://hignsvyojdqsjoidgkud.supabase.co"
_KEY = "sb_publishable_OdzGvcypa0GI7TVxxUkusQ_KJ_Apa8i"


def _headers():
    return {"apikey": _KEY, "Authorization": f"Bearer {_KEY}", "Content-Type": "application/json"}


def fetch_shared(timeout=6.0):
    """All shared fingerprints, or None when offline / the table isn't there."""
    try:
        q = urllib.parse.urlencode({"select": "layout_name,x,z,heading", "limit": "5000"})
        req = urllib.request.Request(f"{_URL}/rest/v1/track_fingerprints?{q}", headers=_headers())
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return data if isinstance(data, list) else None
    except Exception:
        return None


def submit_shared(name, fp, length_m, timeout=6.0):
    """Share one confirmed start fingerprint (layout name, start x/z, heading, length).
    No personal data. True on success; never raises."""
    try:
        lay = layouts().get(name) or {}
        body = json.dumps({"p_name": name, "p_course_id": lay.get("id"), "p_x": fp["x"],
                           "p_z": fp["z"], "p_heading": fp["heading"],
                           "p_length": round(float(length_m), 1)}).encode("utf-8")
        req = urllib.request.Request(f"{_URL}/rest/v1/rpc/submit_track_fingerprint",
                                     data=body, headers=_headers(), method="POST")
        with urllib.request.urlopen(req, timeout=timeout):
            return True
    except Exception:
        return False
