"""The mood engineer: notices when your driving gets ragged and helps instead of nagging.

It only looks at the driving: mistakes, laps that suddenly vary, sawing at the wheel and pedals, and one restart after
another. It never claims to know how you feel. When it steps in it says one calm thing, then keeps the driving tips to
itself for a couple of laps. Android has the same thing in Mood.kt. Nothing here reads a clock, file or network.
"""

from __future__ import annotations

import math

import numpy as np

from . import radio as R

MESSY = 0.5                  # score that gets the first word
BAD = 0.8                    # ... and the suggestion to stop for a bit
OFF_PACE = 1.015             # this much slower than your usual lap counts as a lost lap
SAWING = 1.5                 # this many times your usual corrections
QUIET_LAPS = 2
GAP_LAPS = 3                 # laps between two words
RESTARTS = 3
RESTART_WINDOW_S = 600.0
MIN_LAPS = 3                 # laps before it knows what is usual for you


def corrections(samples) -> float:
    """Changes of direction on the wheel and pedals per kilometre: how much you're fighting the car."""
    if len(samples) < 20:
        return 0.0
    km = (samples[-1]["track_position"] - samples[0]["track_position"]) / 1000.0
    if km <= 0.2:
        return 0.0
    n = 0
    for key, step in (("steering", 0.08), ("throttle", 0.25), ("brake", 0.25)):
        turn, way = samples[0].get(key, 0.0), 0
        for s in samples:
            v = s.get(key, 0.0)
            if abs(v - turn) >= step and (way == 0 or (v > turn) != (way > 0)):
                n, way, turn = n + 1, 1 if v > turn else -1, v
            elif (v > turn) == (way > 0):
                turn = v
    return n / km


class Mood:
    def __init__(self, engineer, say):
        self.e, self.say = engineer, say          # say: Extras.call
        self.on = True
        self.reset()

    def reset(self):
        """A new car or track."""
        self.unhush()
        self.laps: list = []                      # (seconds, clean, mistakes, corrections)
        self.starts: list = []                    # when you restarted
        self.total = 0
        self.told = -GAP_LAPS                     # lap count when it last spoke
        self.words = 0                            # since you were last settled

    # -- keeping quiet --------------------------------------------------------------------------
    def hush(self):
        self.left = QUIET_LAPS
        self.e.radio.chattiness = "quiet"

    def unhush(self):
        self.left = 0
        self.e.radio.chattiness = self.e.setup.chattiness

    # -- what it sees ---------------------------------------------------------------------------
    def usual(self) -> tuple:
        """(lap time, corrections) that are normal for you here: the middle of your clean laps, not counting the last two."""
        clean = [x for x in self.laps[:-2] if x[1] and not x[2]][-12:]
        if len(clean) < MIN_LAPS:
            return None, None
        return float(np.median([x[0] for x in clean])), float(np.median([x[3] for x in clean]))

    def score(self) -> float:
        """0 is calm, 1 is very ragged, from the last two laps and the restarts."""
        last = self.laps[-2:]
        pace, saw = self.usual()
        points = min(0.6, 0.2 * sum(x[2] for x in last))
        if pace is not None:
            points += 0.2 * sum(1 for x in last if x[0] > OFF_PACE * pace)
            if saw and all(x[3] > SAWING * saw for x in last):
                points += 0.3
        return min(1.0, points)

    def lap(self, seconds: float, samples: list, clean: bool, mistakes: int):
        self.total += 1
        self.laps = [*self.laps, (seconds, clean, mistakes, corrections(samples))][-40:]
        if self.left:
            self.left -= 1
            if not self.left:
                self.unhush()
        if not self.on or len(self.laps) < 2:
            return
        s = self.score()
        if s >= MESSY and self.total - self.told >= GAP_LAPS:
            self.words += 1
            again = self.words > 1 or s >= BAD
            self.speak("take_break" if again and (self.words > 1 or not self.e.lap) else "calm")
        elif self.words and s < 0.2:
            self.words = 0
            self.unhush()
            self.say("settled", R.INFO, 20.0, "mood")

    def speak(self, key):
        self.told = self.total
        self.say(key, R.INFO, 25.0, "mood")
        self.hush()

    def restarted(self, now: float):
        """The lap count went back before you finished: once is a bad start, three times in ten minutes is frustration."""
        self.starts = [t for t in self.starts if now - t < RESTART_WINDOW_S] + [now]
        if self.on and len(self.starts) >= RESTARTS:
            self.starts = []
            self.speak("restarts")

    def words_now(self) -> str:
        """For "how am I doing?"."""
        if len(self.laps) < 2:
            return "Too early to say. Give me a couple of laps."
        s = self.score()
        n = sum(x[2] for x in self.laps[-2:])
        times = [x[0] for x in self.laps[-6:] if x[1]]
        spread = max(times) - min(times) if len(times) >= 3 else math.inf
        if s >= MESSY:
            return f"It's been messy. {n} moment{'s' if n != 1 else ''} in two laps. Slow in, tidy out, and it comes back." if n else \
                "You're off your usual pace. Breathe, hit your marks, and it comes back."
        if spread <= 0.5:
            return f"Really tidy. Your last {len(times)} clean laps are within {max(0.1, spread):.1f} seconds."
        return "You're doing fine. Nice and clean."
