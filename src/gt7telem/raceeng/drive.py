"""The driving half of the engineer: corner trainer, qualifying mode, target time, mistakes, overtakes, tyre life and
long races. It gets each finished lap from extras.py and speaks through the same radio.

Android has the same thing in Drive.kt. Nothing here reads a clock, file or network.
"""

from __future__ import annotations

import math

import numpy as np

from ..analysis import coach, corners, reviews
from . import model as M
from . import radio as R
from .live import _f, lap_words, tenths
from .mood import Mood

CLOSE_S = 0.3                # this near your best is worth another go
FLAT_LAPS = 3                # laps with no gain before it says to reset
MISTAKE_MIN_S = 0.5          # cheaper than this isn't worth a word
MISTAKE_MAX_S = 60.0
MISTAKE_AFTER_M = 500.0      # what a mistake costs is counted until this far after it
LOCK_S = 0.4                 # a locked front this long is a mistake, not ABS chatter
LOCK_SLIP = 0.6
PLACE_LAPS = 4               # name the laps places changed on, up to this many
SPIN_YAW = 1.4               # rad/s
SPIN_S = 0.3                 # turning that fast this long is a spin; a kerb or a tap on the wall does it for 0.15 s at most
STOPPED_KMH = 20.0
TYRES_DONE_S = 1.5           # tyres this much slower than new are finished
TYRE_CALLS = (5, 2)
ENDURANCE_MIN_S = 3600.0
BREAK_EVERY_S = 7200.0
GAP_S = 600.0                # ten minutes without driving is a break
OFF = set("DGSs")
QUESTIONS = ("tyre_life", "overtakes", "mistakes", "corner", "target", "mood")
COMMANDS = ("place_up", "place_down")


def wheels_off(v) -> int:
    """How many wheels are on dirt, grass, sand or snow, from GT7's surface letters."""
    return sum(1 for c in v if c in OFF) if isinstance(v, (str, tuple, list)) else 0


def laps_words(nums) -> str:
    nums = [str(n) for n in nums]
    return ("lap " if len(nums) == 1 else "laps ") + (nums[0] if len(nums) == 1 else ", ".join(nums[:-1]) + " and " + nums[-1])


class Drive:
    def __init__(self, engineer, extras):
        self.e, self.x = engineer, extras
        extras.on_lap = self.lap
        self.mood = Mood(engineer, extras.call)
        self.on = {"quali": False, "overtakes": True, "tyre_life": True, "mistakes": True, "endurance": True}
        self.turn = 0                # corner being trained; 0: none
        self.target = 0.0            # lap time to hit; 0: none
        self.driving_since = None    # for the break reminder: survives races and menus
        self.seen_at = None
        self.breaks = 0
        self.reset()

    def reset(self):
        """A new track or car."""
        self.recent: list = []       # last frames, for "where is the time"
        self.flat = 0
        self.pushed = False
        self.burn = None
        self.fuel_at = None
        self.told_unreachable = False
        self.ref = None              # frame the trained corner's number comes from
        self.span = None
        self.corner_best = None      # (seconds, frame)
        self.corner_last = None
        self.cue = coach.LiveCoach()
        self.lap_len = 0.0
        self.mood.reset()
        self.new_race()

    def new_race(self):
        self.race_lap = 0
        self.places: list = []       # (lap, +1 gained / -1 lost)
        self.start_pos = self.pos = 0
        self.waiting: list = []      # places changed while standing: a pit stop, or just bad luck?
        self.moved = False           # the game keeps the position live
        self.pit_places = 0          # won (+) or lost (-) around the stops
        self.events: list = []       # this lap: (metres, kind)
        self.mistakes: list = []     # (lap, kind, turn or None, seconds)
        self.locked = self.spinning = None
        self.told_tyres: set = set()
        self.stint = 0
        self.hours = 0
        self.done = False

    def set_turn(self, n: int):
        if n != self.turn:
            self.turn, self.ref, self.span, self.corner_best, self.corner_last = n, None, None, None, None
            self.cue.set_tips([])

    def set_target(self, s: float):
        if s != self.target:
            self.target, self.told_unreachable = s, False

    def say(self, parts, priority=R.COACH, key="lap_end", ttl=20.0):
        text = " ".join(p for p in parts if p)
        if text:
            self.e.raw_call(text, priority, key, ttl)

    # -- every snapshot -------------------------------------------------------------------------
    def feed(self, d: dict, now: float):
        """Call after Extras.feed with the same snapshot."""
        if not d or d.get("loading") or d.get("paused"):
            return
        e = self.e
        if e.lap and e.lap < self.race_lap:          # restarted
            if not self.done:
                self.mood.restarted(now)
            self.new_race()
        if e.finished:
            if not self.done and self.race_lap:
                self.done = True
                self.recap()
            return
        if e.lap and self.done:
            self.new_race()
        speed, pos = _f(d, "speed_kmh"), _f(d, "track_position")
        self.break_time(speed, now)
        if e.lap:
            self.race_lap = e.lap
            self.watch_places(d)
            self.watch_mistakes(d, speed, pos, now)
            if e.stops != self.stint:
                self.stint, self.told_tyres = e.stops, set()
        else:
            self.fuel_now = _f(d, "fuel_remaining")
            self.watch_mistakes(d, speed, pos, now)
            if self.on["quali"] and not self.pushed and self.lap_len and pos > 0.85 * self.lap_len and self.x.best_s is None:
                self.pushed = True
                self.say(["Get ready. Push from the line."], key="quali", ttl=8.0)
        cue = self.cue.update(pos, speed)
        if cue and e.saving is None:
            e.raw_call(cue + ".", R.COACH, "heads_up", 1.5)

    def break_time(self, speed, now):
        if speed < 5.0:
            return
        if self.seen_at is None or now - self.seen_at > GAP_S:
            self.driving_since, self.breaks = now, 0
        self.seen_at = now
        n = int((now - self.driving_since) // BREAK_EVERY_S)
        if self.on["endurance"] and n > self.breaks:
            self.breaks = n
            self.say([f"You've been driving for {2 * n} hours. Take a break "
                      + ("when it's safe." if not self.e.lap else "at the next stop if you can.")], R.INFO, "break", 120.0)

    # -- places ---------------------------------------------------------------------------------
    def watch_places(self, d):
        """Some races send only your grid slot, so places can also be tapped in (place_up / place_down)."""
        pos = int(_f(d, "current_position"))
        if pos <= 0:
            return
        if self.start_pos == 0:
            self.start_pos = pos
        elif self.pos and pos != self.pos:
            self.moved = True
            self.waiting += [(self.e.lap, 1 if pos < self.pos else -1)] * abs(self.pos - pos)
        self.pos = pos
        if self.waiting and self.e.stop_places:
            self.pit_places += sum(s for _l, s in self.waiting)
            self.waiting = []
        elif self.waiting and not self.e.standing:
            self.places += self.waiting
            self.waiting = []

    def tap_place(self, step: int) -> str:
        if not self.e.lap or self.e.finished:
            return "Tell me about places during a race."
        self.places.append((self.e.lap, step))
        net = sum(s for _l, s in self.places)
        where = f" P{max(1, self.start_pos - net)}." if self.start_pos and not self.pos_is_live() else ""
        return ("Place gained." if step > 0 else "Place lost.") + where

    def pos_is_live(self) -> bool:
        return self.pos != self.start_pos

    def overtakes(self) -> str:
        up, down = [n for n, s in self.places if s > 0], [n for n, s in self.places if s < 0]
        if not up and not down and not self.moved:
            return "No places gained or lost that I know of. GT7 may not send them: tap plus or minus one place."
        net = self.start_pos - self.pos if self.moved else len(up) - len(down)
        text = f"Up {net}" if net > 0 else f"Down {-net}" if net < 0 else "Level"
        text += f" place{'s' if abs(net) != 1 else ''} overall." if net else " on places overall."
        if self.start_pos:
            text = f"Started P{self.start_pos}, now P{max(1, self.start_pos - net)}. " + text

        def on(nums):
            nums = sorted(set(nums))
            return f" on {laps_words(nums)}" if len(nums) <= PLACE_LAPS else ""
        if up:
            text += f" Gained {len(up)}{on(up)}."
        if down:
            text += f" Lost {len(down)}{on(down)}."
        if self.pit_places:
            n = abs(self.pit_places)
            text += f" Pit stops {'cost' if self.pit_places < 0 else 'gained'} you {n} place{'s' if n != 1 else ''}."
        return text

    # -- mistakes -------------------------------------------------------------------------------
    def watch_mistakes(self, d, speed, pos, now):
        def add(kind):
            if not any(k == kind and pos - at <= 150.0 for at, k in self.events[-3:]):
                self.events.append((pos, kind))
        if self.e.reset_at == now and self.e.lap:
            self.events.append((pos, "reset"))
            self.cue.set_tips([])
        if wheels_off(d.get("surface_type")) >= 2 and speed > 30:
            add("off")
        if abs(_f(d, "ang_y")) > SPIN_YAW and speed > 15:
            self.spinning = now if self.spinning is None else self.spinning
            if now - self.spinning >= SPIN_S:
                add("spin")
        else:
            self.spinning = None
        if _f(d, "brake") > 0.3 and speed > 40 and min(_f(d, "tyre_slip_fl", 1.0), _f(d, "tyre_slip_fr", 1.0)) < LOCK_SLIP:
            self.locked = now if self.locked is None else self.locked
            if now - self.locked >= LOCK_S:
                add("lock-up")
        else:
            self.locked = None

    def price_mistakes(self, lap, samples):
        """What each moment cost against your best lap; None when there is nothing to compare with or a stop was made."""
        events, self.events = self.events, []
        line = self.x.best_line
        stopped = any(b in (lap, lap - 1) for b in self.e.actual_boxes)
        if not events or line is None or stopped or lap <= 1 or len(samples) < 20:
            return None
        pos = np.maximum.accumulate([s["track_position"] for s in samples])
        t = np.array([s["t"] for s in samples])

        back = [at for at, kind in events if kind == "reset"]
        if back:                     # metres driven are out of step with the track from there: the whole lap is the price
            cost = float(t[-1]) - float(line[1][-1])
            if cost < MISTAKE_MIN_S:
                return None
            self.mistakes.append((lap, "reset", self.turn_at(back[0]), cost))
            return self.mistakes[-1]

        def behind(p):
            return float(np.interp(p, pos, t) - np.interp(p, line[0], line[1]))
        found, until = [], -1.0
        rank = {"spin": 0, "off": 1, "lock-up": 2}
        for i, (at, kind) in enumerate(events):
            if at < until:
                continue             # the same moment
            until = at + MISTAKE_AFTER_M
            kind = min((k for a, k in events[i:] if a < until), key=rank.get)
            cost = behind(min(until, pos[-1])) - behind(max(0.0, at - 30.0))
            if MISTAKE_MIN_S <= cost <= MISTAKE_MAX_S:
                found.append((lap, kind, self.turn_at(at), cost))
        self.mistakes += found
        return max(found, key=lambda m: m[3], default=None)

    def turn_at(self, pos):
        if self.x.best_samples is None:
            return None
        frame = corners.frame_from_samples(self.x.best_samples)
        for c in corners.detect_corners(frame) if frame is not None else ():
            if (c.brake_pos if c.brake_pos is not None else c.start) - 30.0 <= pos <= c.end + 100.0:
                return c.number
        return None

    def mistakes_words(self) -> str:
        if not self.mistakes:
            return "No costly mistakes so far."
        total = sum(m[3] for m in self.mistakes)
        n = len(self.mistakes)
        lap, kind, turn, cost = max(self.mistakes, key=lambda m: m[3])
        return (f"{n} mistake{'s' if n != 1 else ''} cost about {total:.1f} seconds. The biggest was the {kind} on lap {lap}"
                f"{f' at turn {turn}' if turn else ''}, {cost:.1f} seconds.")

    # -- a lap is over --------------------------------------------------------------------------
    def lap(self, lap: int, seconds: float, samples: list, clean: bool, best_before):
        """From Extras, before it updates the best lap. `best_before`: best lap time until now, or None."""
        racing = self.e.lap > 0
        parts = []
        self.mood.lap(seconds, samples, clean, len(self.events))
        if samples:
            self.lap_len = max(self.lap_len, samples[-1]["track_position"])
        if racing and self.on["mistakes"]:
            m = self.price_mistakes(lap, samples)
            if m:
                parts.append(f"That {m[1]}{f' at turn {m[2]}' if m[2] else ''} cost about {m[3]:.1f} seconds.")
        else:
            self.events = []
        frame = corners.frame_from_samples(samples) if clean and samples else None
        if not clean:
            self.cue.set_tips([])
        else:
            if not racing and self.on["quali"]:
                parts.append(self.quali(seconds, best_before))
            if self.target > 0 and (not racing or lap % 3 == 0):
                parts.append(self.versus_target(seconds, frame))
            if self.turn:
                parts.append(self.train(frame))
            if frame is not None:
                self.recent = [*self.recent, frame][-6:]
        self.say(parts)
        if racing:
            if self.on["tyre_life"]:
                self.tyre_call()
            if self.on["endurance"]:
                self.hourly()

    # -- qualifying -----------------------------------------------------------------------------
    def quali(self, s, best) -> str:
        fuel, was = getattr(self, "fuel_now", 0.0), self.fuel_at
        self.fuel_at = fuel
        if was is not None and was - fuel > 0.05:
            self.burn = was - fuel
        laps = fuel / self.burn if self.burn else math.inf
        text = f"{lap_words(s)}."
        if best is None:
            text += " That's your banker. Go again."
        elif s < best - 0.001:
            self.flat = 0
            text += f" New best, by {tenths(best - s)}. Go again."
        else:
            self.flat += 1
            text += f" {tenths(s - best).capitalize()} off your best."
            if self.flat >= FLAT_LAPS:
                text += " You're not getting quicker. Back off for a lap, then go again."
                self.flat = 0
            elif s - best <= CLOSE_S:
                text += " Close. Go again."
        if laps < 1.05:
            text = text.replace(" Go again.", "") + " You're out of fuel for another lap."
        elif laps < 2.05:
            text += " Fuel for one more."
        return text

    # -- target ---------------------------------------------------------------------------------
    def versus_target(self, s, frame) -> str:
        off = s - self.target
        if off <= 0.0005:
            return f"That's your target, by {tenths(-off)}." if off < -0.05 else "That's your target."
        text = f"{tenths(off).capitalize()} off your target."
        p = reviews.perfect_lap([(str(i), f) for i, f in enumerate([*self.recent, frame]) if f is not None])
        if p and p["time_s"] > self.target + 0.05 and len(self.recent) >= 3:
            if not self.told_unreachable:
                self.told_unreachable = True
                text += f" Your best corners add up to {lap_words(p['time_s'])}, so you'll need something new for it."
        elif p and p["turn"] and p["turn_s"] >= 0.1:
            text += f" Turn {p['turn']} has the most in it."
        return text

    # -- one corner -----------------------------------------------------------------------------
    def train(self, frame) -> str:
        if frame is None:
            return ""
        if self.ref is None:
            c = next((c for c in corners.detect_corners(frame) if c.number == self.turn), None)
            if c is None:
                return f"I can't find turn {self.turn} on this track."
            self.ref, self.span = frame, reviews._span(c)
        d = corners._prepare(frame)
        if d is None or float(d["track_position"].max()) < self.span[1]:
            return ""
        s = corners._time_between(d, *self.span)
        self.corner_last = s
        best, name = self.corner_best, f"Turn {self.turn}"
        tip = None
        if best is not None:
            mid = sum(self.span) / 2
            near = [t for t in coach.analyse(frame, best[1], max_tips=99) if abs(t.apex - mid) <= max(150.0, self.span[1] - mid)]
            tip = min(near, key=lambda t: abs(t.apex - mid), default=None)
            if tip is not None:
                tip.cue = tip.cue.replace(f"Turn {tip.corner}.", f"Turn {self.turn}.")
        self.cue.set_tips([tip] if tip else [])
        if best is None or s < best[0]:
            self.corner_best = (s, frame)
        if best is None:
            return f"{name}, {s:.1f} seconds. That's the one to beat."
        off = s - best[0]
        if off <= -0.05:
            return f"{name}, best yet by {tenths(-off)}."
        if off < 0.05:
            return f"{name}, same as your best."
        advice = f" {tip.cue.split('. ', 1)[1]}." if tip and ". " in tip.cue else ""
        return f"{name}, {tenths(off)} off your best there.{advice}"

    # -- tyres ----------------------------------------------------------------------------------
    def good_laps(self):
        """About how many good laps these tyres have left, or None. Only from laps on this compound that show real wear."""
        e = self.e
        if e.wear is False or not e.lap:
            return None
        m = e.build_model()
        c = e.compound
        if m is None or m.deg.get(c, 0.0) < 0.01 or m.n_laps.get(c, 0) < 6:
            return None
        return max(0, int(round(TYRES_DONE_S / m.deg[c])) - e.age)

    def tyre_life(self) -> str:
        if self.e.wear is False:
            return "Tyre wear is off."
        n = self.good_laps()
        if n is None:
            return "I can't tell yet. I need more laps on these tyres."
        return "These tyres are about done." if n == 0 else f"About {n} good lap{'s' if n != 1 else ''} left in these tyres, going by your pace."

    def tyre_call(self):
        n, left = self.good_laps(), self.e.laps_left()
        if n is None or left is None or n >= left:
            return
        for mark in sorted(TYRE_CALLS):
            if n <= mark:
                if mark not in self.told_tyres:
                    self.told_tyres.update(m for m in TYRE_CALLS if m >= mark)
                    self.say([self.tyre_life()], R.INFO, "tyre_life", 40.0)
                return

    # -- long races -----------------------------------------------------------------------------
    def long_race(self) -> bool:
        e = self.e
        if e.timed():
            return e.setup.minutes * 60.0 >= ENDURANCE_MIN_S
        times = [lp["time_s"] for lp in e.live_laps if M.usable(lp)]
        return bool(times) and e.total * M.median(times) >= ENDURANCE_MIN_S

    def hourly(self):
        e = self.e
        n = int(e.elapsed() // 3600.0)
        if n <= self.hours or not self.long_race():
            return
        self.hours = n
        left = e.laps_left()
        if not left or left <= 2:
            return
        parts = [f"{n} hour{'s' if n != 1 else ''} done, about {left} laps to go."]
        times = [lp["time_s"] for lp in e.live_laps[-15:] if M.usable(lp)]
        if times:
            parts.append(f"You're lapping in {lap_words(M.median(times))}.")
        parts.append(f"Next stop, lap {e.box_lap}." if e.box_lap else "No more stops." if e.plan else "")
        self.say(parts, R.INFO, "hour", 90.0)

    # -- the end --------------------------------------------------------------------------------
    def recap(self):
        e, lines = self.e, []
        if (self.places or self.moved) and self.on["overtakes"]:
            lines.append(self.overtakes().replace(", now P", ", finished P"))
        if self.mistakes and self.on["mistakes"]:
            lines.append(self.mistakes_words())
        if lines:
            e.debrief += "\n" + "\n".join(lines)
            self.say(lines, R.INFO, "recap", 90.0)

    def answer(self, q: str) -> str:
        if q == "tyre_life":
            text = self.tyre_life()
        elif q == "overtakes":
            text = self.overtakes()
        elif q == "mistakes":
            text = self.mistakes_words()
        elif q == "corner":
            if not self.turn:
                text = "Pick a corner to train in engineer setup first."
            elif self.corner_best is None:
                text = f"No clean lap through turn {self.turn} yet."
            else:
                off = self.corner_last - self.corner_best[0]
                text = f"Turn {self.turn}, " + ("last time was your best." if off < 0.05 else f"{tenths(off)} off your best last time.")
        elif q == "target":
            best = self.x.best_s
            text = "No target set." if self.target <= 0 else f"Target {lap_words(self.target)}." + (
                "" if best is None else " You've done it." if best <= self.target else f" You're {tenths(best - self.target)} away.")
        elif q == "mood":
            text = self.mood.words_now()
        elif q in COMMANDS:
            text = self.tap_place(1 if q == "place_up" else -1)
        else:
            text = "Say again?"
        self.e.radio.busy_until = min(self.e.radio.busy_until, self.e.now)
        self.e.radio.push(R.Call(text, R.URGENT, "answer", self.e.now + 15.0, self.e.now))
        return text
