"""What rides along with the race engineer: high beam questions, the pit box helper, push mode, the live lap delta and
the corner heads-up.

It watches the same snapshots right after the engineer does and speaks through the same radio, so nothing talks over
anything else. Like the engineer it reads no clock, file or network. The Android app has the same thing in Extras.kt.
"""

from __future__ import annotations

import math

import numpy as np

from ..analysis import coach, corners
from . import radio as R
from .live import CORNER_LOSS_S, _f, tenths
from .phrases import Phraser

FLASH_GAP_S = 0.7            # flashes further apart than this are separate
FLASH_CHOICES = ("box_now", "box", "fuel", "laps", "position", "last", "tyres", "pace", "stay_out", "tyre_life", "mistakes",
                 "overtakes", "mood", "target", "corner", "place_up", "place_down", "new_tyres", "boxing", "repeat", "mute", "none")
FLASH_DEFAULTS = {2: "box_now", 3: "box", 4: "new_tyres", 5: "boxing"}
COUNTDOWN_S = 5.0            # "five seconds" before the fuel is in
COUNTDOWN_MIN_S = 8.0        # but not for a splash and dash
PUSH_LAPS = 5                # "near the end"
ROLLING_START_M = 150.0      # a lap that began this far from where it ended is short
PUSH_SPARE_LAPS = 0.75       # more than the half lap every plan keeps back anyway
PUSH_SPARE_ONE_LAP = 3.0     # with only the start lap to go on, its burn is a poor guide
DELTA_MAX_S = 5.0            # further off than this is a spin, not a lap
LEVEL_S = 0.05
SAME_CORNER_M = 60.0
RESERVE_LAPS = 0.5          # same spare as the planner keeps
KEYS = ("track_position", "speed_kmh", "throttle", "brake", "steering", "ang_y")

PHRASES = {
    "fill": ["You're in the box. Fuel to {n}.", "That's the box. Fuel to {n}."],
    "five_s": ["Five seconds.", "Nearly there. Five seconds."],
    "go": ["That's enough fuel. Go, go, go.", "Fuel's in. Go, go, go."],
    "cold": ["New tyres are cold. Easy for the first two corners.", "Cold tyres. Give them a couple of corners."],
    "push": ["You've got {n} of fuel to spare. Send it.", "{n} of fuel spare. Push to the flag."],
    "up": ["{d} up.", "You're {d} up."],
    "down": ["{d} down.", "You're {d} down."],
    "level": ["Level with your best."],
    "calm": ["Couple of messy ones there. Breathe. Just hit the next apex.", "Forget those last two. Slow in, tidy out.",
             "Drive at nine tenths for a lap. The pace comes back by itself."],
    "take_break": ["You're fighting it a bit. Five minutes off will find you more time than five more laps.",
                   "Let's reset. Have some water, then come back to it."],
    "restarts": ["That's a few restarts. Let the next one run, even if the first lap isn't perfect."],
    "settled": ["There you go. That's you again.", "Nice, that's settled down. Keep that rhythm."],
}


def spare_words(laps: float) -> str:
    if laps < 0.95:
        return "most of a lap"
    return "a lap" if laps < 1.25 else f"{math.floor(laps * 2 + 0.05) / 2:g} laps"


class Extras:
    def __init__(self, engineer):
        self.e = engineer
        self.on = {"flash": True, "pit": True, "push": True, "delta": True, "heads_up": True}
        self.flash_does = dict(FLASH_DEFAULTS)
        self.say = Phraser(PHRASES)
        self.commands: list = []         # flashes turned into questions, for the controller to run
        self.beam_on = False
        self.beam_count = None
        self.flashes = 0
        self.flash_at = 0.0
        self.on_lap = None               # drive.Drive.lap: gets every full lap
        self.delta = None                # seconds against your best at this spot, for the race screen
        self.last_flashes = 0            # shown on the setup window
        self.reset()

    def reset(self):
        """A new race, track or car."""
        self.race = None
        self.lap = None
        self.lap_t0 = 0.0
        self.samples: list = []
        self.full = False                # this lap started at the line
        self.spoilt = False              # stopped on it
        self.line_at = None              # where this lap began
        self.best_s = None
        self.best_samples = None
        self.best_line = None            # (positions, times) of the best lap
        self.told: set = set()
        self.slow: list = []             # per lap: [coach.Tip] of corners that cost real time
        self.cues = coach.LiveCoach()
        self.cued_lap = -9
        self.plan = None
        self.plan_box = None
        self.in_stop = False
        self.want = None                 # fuel to leave the pits with
        self.fuel0 = self.rise_at = None
        self.told_five = False
        self.pushed = False
        self.paused_at = None

    def forget_best(self):
        self.best_s = self.best_samples = self.best_line = None
        self.slow = []
        self.cues.set_tips([])

    def call(self, key, priority, ttl, radio_key="", **kw):
        text = self.say.say(key, **kw)
        self.e.raw_call(text[0].upper() + text[1:], priority, radio_key or key, ttl)

    # -- input ----------------------------------------------------------------------------------
    def feed(self, d: dict, now: float):
        """Call after Engineer.feed with the same snapshot."""
        if not d or d.get("loading"):
            return
        self.watch_flashes(d, now)
        if d.get("paused"):
            if self.paused_at is None:
                self.paused_at = now
            return
        if self.paused_at is not None:
            self.lap_t0 += now - self.paused_at
            self.paused_at = None
        racing = self.e.lap > 0 and not self.e.finished
        if racing != self.race:          # a race and a practice lap are not compared: different fuel, different traffic
            if self.race is not None:
                self.forget_best()
                self.full = False
            self.race, self.pushed = racing, False
        self.watch_lap(d, now)
        if racing:
            self.watch_pits(now)
            self.heads_up(d)
        self.live_delta(d, now)

    # -- high beams -----------------------------------------------------------------------------
    def watch_flashes(self, d, now):
        """`high_beam_count` is counted on every packet (udp.py): a quick flash can fall between two snapshots."""
        on = bool(d.get("high_beams"))
        count = d.get("high_beam_count")
        if count is None:
            new = 1 if on and not self.beam_on else 0
        else:
            new = 0 if self.beam_count is None else max(0, int(count) - self.beam_count)
            self.beam_count = int(count)
        self.beam_on = on
        if new:
            if now - self.flash_at > FLASH_GAP_S:
                self.flashes = 0
            self.flashes += new
            self.flash_at = now
        elif self.flashes and now - self.flash_at > FLASH_GAP_S:
            n, self.flashes = self.flashes, 0
            self.last_flashes = n
            does = self.flash_does.get(n, "none")
            if self.on["flash"] and does != "none" and self.e.lap > 0 and not self.e.finished:
                self.commands.append(does)

    # -- laps -----------------------------------------------------------------------------------
    def watch_lap(self, d, now):
        lap = int(_f(d, "lap_number"))
        if lap != self.lap:
            crossed = self.lap is not None and lap == self.lap + 1
            here = (_f(d, "world_x"), _f(d, "world_z"))
            if self.lap == 1 and self.line_at and math.dist(here, self.line_at) > ROLLING_START_M:
                self.spoilt = True           # a rolling start goes green past the line: not a whole lap
            self.line_at = here
            if self.lap is not None and lap < self.lap:
                self.pushed = False          # restarted
            if crossed and self.full:
                last_ms = _f(d, "last_lap_ms")
                seconds = last_ms / 1000.0 if last_ms > 0 else now - self.lap_t0
                if self.on_lap is not None:
                    clean = not self.spoilt and len(self.samples) >= 50 and seconds > 0
                    self.on_lap(self.lap, seconds, self.samples, clean, self.best_s)
                self.lap_done(seconds)
            self.lap, self.lap_t0, self.samples = lap, now, []
            self.full = crossed and lap > 0
            self.spoilt = False
            self.told = set()
            if crossed and self.race:
                self.push_mode()
        if _f(d, "speed_kmh") < 5.0:
            self.spoilt = True
        if self.e.reset_at == now:
            self.cues.set_tips([])           # GT7 counts metres driven: after a jump they no longer say where the corners are
        t = now - self.lap_t0
        if not self.samples or t - self.samples[-1]["t"] >= 0.095:
            self.samples.append({**{k: _f(d, k) for k in KEYS}, "t": t})

    def lap_done(self, seconds):
        samples = self.samples
        if self.spoilt or len(samples) < 50 or seconds <= 0:
            self.slow = [*self.slow, []][-3:]
            self.cues.set_tips([])
            return
        if self.race:
            self.find_slow_corner(samples)
        if self.best_s is None or seconds < self.best_s:
            pos = np.maximum.accumulate([s["track_position"] for s in samples])
            self.best_s, self.best_samples = seconds, samples
            self.best_line = (pos, np.array([s["t"] for s in samples]))

    def find_slow_corner(self, samples):
        """The corner that cost time on this lap and at least one of the two before it."""
        tips = []
        if self.best_samples is not None:
            lap, ref = corners.frame_from_samples(samples), corners.frame_from_samples(self.best_samples)
            if lap is not None and ref is not None:
                tips = [t for t in coach.analyse(lap, ref, max_tips=5) if t.time_s >= CORNER_LOSS_S]
        again = [t for t in tips if any(abs(o.apex - t.apex) <= SAME_CORNER_M for old in self.slow[-2:] for o in old)]
        self.slow = [*self.slow, tips][-3:]
        lap_now = self.e.lap
        quiet = self.e.saving is not None or self.e.box_lap == lap_now or lap_now - self.cued_lap < 2
        self.cues.set_tips([] if quiet or not self.on["heads_up"] else again[:1])

    def heads_up(self, d):
        cue = self.cues.update(_f(d, "track_position"), _f(d, "speed_kmh"))
        if cue and self.e.saving is None:
            self.cued_lap = self.e.lap
            self.e.raw_call(cue + ".", R.COACH, "heads_up", 1.5)      # useless once you are in the corner

    def live_delta(self, d, now):
        """Twice a lap in practice, once in a race (and only when chatty)."""
        self.delta = None
        if self.best_line is None or not self.full or self.spoilt:
            return
        pos, times = self.best_line
        at = _f(d, "track_position") / pos[-1] if pos[-1] > 0 else 0.0
        here = (now - self.lap_t0) - float(np.interp(_f(d, "track_position"), pos, times))
        self.delta = here if abs(here) < 60.0 else None
        for mark in () if not self.on["delta"] else (0.5,) if self.race else (1 / 3, 2 / 3):
            if mark in self.told or not mark <= at < mark + 0.1:
                continue
            self.told.add(mark)
            off = (now - self.lap_t0) - float(np.interp(at * pos[-1], pos, times))
            if abs(off) <= DELTA_MAX_S:
                key = "level" if abs(off) < LEVEL_S else "down" if off > 0 else "up"
                self.call(key, R.CHAT if self.race else R.COACH, 5.0, "delta", d=tenths(abs(off)))

    # -- fuel and pits --------------------------------------------------------------------------
    def push_mode(self):
        e = self.e
        # what flat-out laps burn: laps spent saving would make the tank look fuller than it is
        hard = [lp["fuel_used"] for lp in e.live_laps if not lp["pit"] and not lp["out"] and lp["lap"] not in e.save_laps]
        left, burn = e.laps_left(), max([e.fuel_per_lap(), *hard])
        if (not self.on["push"] or self.pushed or not e.fuel_on or burn <= 0 or left is None or not 2 <= left <= PUSH_LAPS
                or e.box_lap is not None or e.saving is not None or e.stops < e.setup.mandatory_stops
                or not set(e.setup.required) <= e.used):
            return
        spare = e.fuel / burn - left
        if spare >= (PUSH_SPARE_LAPS if len(hard) > 1 else PUSH_SPARE_ONE_LAP):
            self.pushed = e.spare_told = True
            e.radio.cancel("fuel_ok")
            self.call("push", R.STRATEGY, 40.0, n=spare_words(spare))

    def watch_pits(self, now):
        e = self.e
        if not e.in_stop:
            if self.in_stop:
                self.in_stop = False
                e.radio.cancel("five_s")
                e.radio.cancel("go")
                if self.on["pit"] and e.wear is not False and e.stop_tyres:
                    self.call("cold", R.INFO, 15.0)
            self.plan, self.plan_box = e.plan, e.box_lap       # pitted() clears these the moment it sees the stop
            return
        if not self.in_stop:
            self.in_stop, self.pushed = True, False
            self.fuel0, self.rise_at, self.told_five = e.stop_fuel, None, False
            self.want = self.fuel_wanted()
            if self.want is not None and self.on["pit"]:
                self.call("fill", R.URGENT, 5.0, n=f"{self.want:.0f}")
        if self.want is None or not self.on["pit"]:
            return
        if self.rise_at is None:
            if e.fuel > self.fuel0 + 0.01:
                self.rise_at, self.fuel0 = now, e.fuel
            return
        if e.fuel >= self.want - 0.05:
            self.want = None
            e.radio.cancel("five_s")
            self.call("go", R.URGENT, 4.0)
        elif now - self.rise_at >= 1.0 and not self.told_five:
            rate = (e.fuel - self.fuel0) / (now - self.rise_at)
            left_s = (self.want - e.fuel) / rate if rate > 0 else math.inf
            if left_s <= COUNTDOWN_S:
                self.told_five = True
                if left_s > COUNTDOWN_S - 1.5 and (self.want - self.fuel0) / rate >= COUNTDOWN_MIN_S:
                    self.call("five_s", R.URGENT, 1.5)

    def fuel_wanted(self):
        """The planned fill; more if the stop came early, and enough for the flag if there was no plan."""
        e, burn = self.e, self.e.fuel_per_lap()
        if not e.fuel_on or burn <= 0:
            return None
        stints = self.plan.strategies[0].stints if self.plan else ()
        if len(stints) > 1:
            load = stints[1].fuel_load
            if self.plan_box and e.actual_boxes and e.actual_boxes[-1] < self.plan_box:
                load += burn * (self.plan_box - e.actual_boxes[-1])
        else:
            left = e.laps_left()
            if left is None:
                return None
            load = burn * (left - (0 if e.late_stop else 1) + RESERVE_LAPS)
        want = min(e.capacity, math.ceil(load))
        return want if want > e.stop_fuel + 0.5 else None
