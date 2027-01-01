"""commentator.py: calls a GT7 replay out loud, like the TV does. It only says what the live data shows: speeds, corners, mistakes, lap times."""
from __future__ import annotations

import math
import random

from ..data import trackshape
from ..look import units
from .drive import SPIN_S, SPIN_YAW, wheels_off

GAP_S = 3.5                  # quiet for at least this long after a line
NEAR_M = 45.0
FAST_KMH = 180.0
BIG_STOP_KMH = 90.0
FLAT_S = 5.0
SAY = {
    "start": ("And here we go! Lap {lap} is under way at {track}.", "Across the line, and we start lap {lap}.", "Lap {lap}, and the pace is on straight away."),
    "corner": ("Here comes {corner}.", "Into {corner} now.", "{corner} next. Watch the line.", "This is {corner}, taken at {speed}."),
    "brake": ("Huge stop! {top} down to {speed}.", "Hard on the brakes, {top} to {speed}!", "Late on the brakes, and it holds. {speed} at the slowest."),
    "flat": ("Flat out! {speed} and still climbing.", "Foot to the floor, {speed}!", "Look at that speed, {speed}!"),
    "off": ("Oh! Wheels on the grass!", "That's wide, that's very wide!", "Off the road for a moment there!"),
    "spin": ("It's gone! It's all the way round!", "Oh no, a spin!", "The back has let go!"),
    "lap": ("That's the lap: {time}.", "Across the line in {time}.", "{time} on the clock!"),
    "faster": ("{time}! That's quicker, by {gap}!", "Purple all the way! {time}, better by {gap}.", "Oh, that's a lap! {time}, {gap} faster!"),
}


def spoken_time(ms: float) -> str:
    total = int(round(ms / 100.0))
    m, tenths = divmod(total, 600)
    sec = f"{tenths // 10} point {tenths % 10}"
    return f"{m} minute{'' if m == 1 else 's'} {sec}" if m else sec + " seconds"


def _f(d, k) -> float:
    try:
        v = float(d.get(k) or 0)
        return v if math.isfinite(v) else 0.0
    except (TypeError, ValueError):
        return 0.0


class Commentator:
    """Feed it every snapshot. It returns a line to say now, or ""."""

    def __init__(self, seed=None):
        self.rng = random.Random(seed)
        self.last_words: dict = {}
        self.reset()

    def reset(self):
        self.track, self.marks, self.lap, self.best_ms, self.quiet_until = "", [], None, 0.0, 0.0
        self.corner = self.spinning = self.flat_since = self.top = None
        self.was_off = self.told_flat = False

    def line(self, key, now, loud=False, **kw) -> str:
        """`loud` interrupts the quiet after the last line: a spin can't wait."""
        if now < self.quiet_until and not loud:
            return ""
        choices = [i for i in range(len(SAY[key])) if i != self.last_words.get(key)]
        self.last_words[key] = i = self.rng.choice(choices)
        self.quiet_until = now + GAP_S
        return SAY[key][i].format(**kw)

    def feed(self, d: dict, track: str, now: float) -> str:
        if not d or d.get("paused") or d.get("loading"):
            return ""
        if track != self.track:
            self.reset()
            self.track = track
            names = trackshape.names(track)
            self.marks = [(names.get(n) or f"turn {n}", x, z, n in names) for n, x, z in trackshape.corners(track)]
        speed, x, z = _f(d, "speed_kmh"), _f(d, "world_x"), _f(d, "world_z")

        def say(v):
            return f"{units.speed(v):.0f}"
        # a mistake comes before anything else
        if abs(_f(d, "ang_y")) > SPIN_YAW and speed > 15:
            self.spinning = now if self.spinning is None else self.spinning
            if self.spinning >= 0 and now - self.spinning >= SPIN_S:
                self.spinning = float("-inf")
                return self.line("spin", now, loud=True)
        else:
            self.spinning = None
        off = wheels_off(d.get("surface_type")) >= 3 and speed > 30
        if off and not self.was_off:
            self.was_off = True
            return self.line("off", now, loud=True)
        self.was_off = off
        lap = int(_f(d, "lap_number"))
        if lap != self.lap:
            crossed, self.lap = self.lap is not None and lap == self.lap + 1, lap
            ms = _f(d, "last_lap_ms")
            if crossed and ms > 0 and lap > 1:
                old, self.best_ms = self.best_ms, min(self.best_ms or ms, ms)
                if old and ms < old:
                    return self.line("faster", now, loud=True, time=spoken_time(ms), gap=f"{(old - ms) / 1000:.1f} seconds" if old - ms >= 100 else "a whisker")
                return self.line("lap", now, loud=True, time=spoken_time(ms))
            if lap > 0:
                return self.line("start", now, loud=True, lap=lap, track=track or "the circuit")
        # braking: remember the speed it started from, and speak at the slowest point
        if _f(d, "brake") > 0.3 and self.top is None and speed > 60:
            self.top = (speed, speed)
        elif self.top is not None:
            top, low = self.top
            if speed > low + 3:
                self.top = None
                if top - low >= BIG_STOP_KMH and (text := self.line("brake", now, top=say(top), speed=say(low))):
                    return text
            else:
                self.top = (max(top, speed), min(low, speed))
        # corners: named ones always, the numbered ones only now and then
        near = min(((math.hypot(mx - x, mz - z), name, named) for name, mx, mz, named in self.marks), default=None)
        if near and near[0] < NEAR_M:
            if near[1] != self.corner:
                self.corner = near[1]
                if (near[2] or self.rng.random() < 0.25) and (text := self.line("corner", now, corner=near[1], speed=say(speed))):
                    return text[0].upper() + text[1:]
        elif near and near[0] > 2 * NEAR_M:
            self.corner = None
        if _f(d, "throttle") > 0.95 and speed > FAST_KMH:
            self.flat_since = now if self.flat_since is None else self.flat_since
            if now - self.flat_since > FLAT_S and not self.told_flat and (text := self.line("flat", now, speed=say(speed))):
                self.told_flat = True
                return text
        else:
            self.flat_since, self.told_flat = None, False
        return ""
