"""Pit stops timed from the driver's own races, so the planner stops relying on typed-in guesses.

StopWatch sees every snapshot and times one stop. PitStore keeps the last few measurements per track.
"""

from __future__ import annotations

import json
import math
import os
from pathlib import Path

from ..core import udp as telem
from .model import median

STOP_KMH = 5.0
HOLD_TOL_KMH = 1.5
HOLD_S = 2.0
AUTO_TOL_KMH = 0.4             # GT7 drives the car down the pit lane itself: no pedals, and dead on 60 or 80
AUTO_HOLD_S = 0.6              # so a short lane (Gilles-Villeneuve: 1.5 s at 60) is known at once
LANE_KMH = (40.0, 120.0)       # a limiter outside this is something else
LANE_TO_BOX_S = 5.0
MIN_FUEL = 0.5
RATE_MIN_S = 0.7               # a fill shorter than this is too short to time
KEEP = 5                       # stops remembered per track
KEYS = ("pit_loss_s", "refuel_rate", "tyre_change_s", "limiter_kmh")
LIMITS = {"pit_loss_s": (3.0, 90.0), "refuel_rate": (0.1, 100.0), "tyre_change_s": (0.5, 30.0),
          "limiter_kmh": LANE_KMH}


class StopWatch:
    def __init__(self):
        self.hold_v = self.hold_t = self.steady_v = self.steady_t = None
        self.auto_v = self.auto_t = self.lane_at = None      # lane_at: last moment GT7 was driving down the pit lane
        self.clear()

    def clear(self):
        """Forget the stop (it is over, or a pause spoilt it), not the pit lane."""
        self.t0 = self.t1 = self.lane = self.rise0 = self.rise1 = None
        self.f0 = self.top = 0.0

    def feed(self, now, speed, fuel, hands_off=False):
        if self.hold_v is None or abs(speed - self.hold_v) > HOLD_TOL_KMH:
            self.hold_v, self.hold_t = speed, now
        elif now - self.hold_t >= HOLD_S and LANE_KMH[0] <= self.hold_v <= LANE_KMH[1]:
            self.steady_v, self.steady_t = self.hold_v, now
        limit = math.floor(speed / 10.0 + 0.5) * 10.0
        if not hands_off or abs(speed - limit) > AUTO_TOL_KMH or not LANE_KMH[0] <= limit <= LANE_KMH[1]:
            self.auto_v = None
        elif self.auto_v != limit:
            self.auto_v, self.auto_t = limit, now
        elif now - self.auto_t >= AUTO_HOLD_S:
            self.steady_v, self.steady_t, self.lane_at = limit, now, now
        if speed >= STOP_KMH:
            return
        if self.t0 is None:
            self.t0, self.f0, self.top = now, fuel, fuel
            if self.steady_t is not None and now - self.steady_t <= LANE_TO_BOX_S:
                self.lane = self.steady_v
        self.t1 = now
        if fuel > self.top + 0.001:
            if self.rise0 is None:
                self.rise0 = (now, fuel)
            self.rise1 = (now, fuel)
            self.top = fuel

    def result(self):
        """{stand, added, rate, fuel_s, lane}; rate and fuel_s are None when they could not be timed."""
        if self.t0 is None:
            return None
        added, rate, fuel_s = self.top - self.f0, None, None
        if added < MIN_FUEL:
            fuel_s = 0.0
        elif self.rise1[0] - self.rise0[0] >= RATE_MIN_S and self.rise1[1] - self.rise0[1] >= 2.0:
            rate = (self.rise1[1] - self.rise0[1]) / (self.rise1[0] - self.rise0[0])
            fuel_s = added / rate
        return {"stand": self.t1 - self.t0, "added": added, "rate": rate, "fuel_s": fuel_s, "lane": self.lane}


def measure(stop: dict, lost_s, tyres) -> dict:
    """What one stop says about the planner's inputs. `lost_s`: time lost against a normal lap, or None.
    `tyres`: were they changed (None: unknown)? Anything implausible is left out, never adjusted."""
    out = {}
    if stop["rate"] is not None:
        out["refuel_rate"] = stop["rate"]
        if stop["lane"] is not None:
            out["limiter_kmh"] = math.floor(stop["lane"] + 0.5) * 1.0
    rest = None if stop["fuel_s"] is None else max(0.0, stop["stand"] - stop["fuel_s"])
    if tyres and rest is not None:
        out["tyre_change_s"] = rest
    if lost_s is not None:
        out["pit_loss_s"] = lost_s - stop["stand"] + (rest if tyres is False and rest is not None else 0.0)
    out = {k: v for k, v in out.items() if LIMITS[k][0] <= v <= LIMITS[k][1]}
    if "pit_loss_s" not in out:
        out.pop("tyre_change_s", None)     # the two share one stretch of time: half of the split would count some twice
    return out


def typical(measured: list) -> dict:
    """Median of each value over the last few stops."""
    out = {}
    for k in KEYS:
        got = [m[k] for m in measured if k in m][-KEEP:]
        if got:
            out[k] = median(got)
    return out


class PitStore:
    """{track: [measurement, ...]} in one small JSON file."""

    def __init__(self, path):
        self.path = Path(path)

    def _load(self) -> dict:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def stops(self, track: str) -> list:
        rows = self._load().get(telem.sanitize(track or ""), [])
        ok = []
        for r in rows if isinstance(rows, list) else []:
            if isinstance(r, dict):
                ok.append({k: float(r[k]) for k in KEYS if isinstance(r.get(k), (int, float)) and
                           LIMITS[k][0] <= r[k] <= LIMITS[k][1]})
        return ok

    def learned(self, track: str) -> dict:
        return typical(self.stops(track))

    def add(self, track: str, measured: dict):
        if not track or not measured:
            return
        data = self._load()
        data[telem.sanitize(track)] = [*self.stops(track), {k: round(v, 3) for k, v in measured.items()}][-KEEP:]
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_name(self.path.name + ".tmp")
            tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
            os.replace(tmp, self.path)
        except OSError:
            pass                      # a read-only disk costs the memory, not the race
