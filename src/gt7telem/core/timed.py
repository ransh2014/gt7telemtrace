"""A race on time. GT7 sends no race length for one, so you say how long it is: then it starts and ends by itself."""
import re

PRESETS = (30, 60)                # minutes, one click each
SHORTEST, LONGEST = 1, 24 * 60
LATE_S = 2.0                      # GT7's own timer starts a moment before the first lap does
ASK_S, LEFT_S, LOADING_S = 1.0, 0.15, 1.0
MOST_SAMPLES = 380_000            # what a race recording may hold


def minutes_of(text):
    """90, 1:30, 1h30 or 24h as minutes, or None when it isn't a length from 1 minute to 24 hours."""
    m = re.fullmatch(r"(?:(\d+)\s*(?:h|:)\s*)?(?:(\d+)\s*(?:m|min|mins|minutes)?)?", str(text).strip().lower())
    if not m or not (m[1] or m[2]):
        return None
    n = int(m[1] or 0) * 60 + int(m[2] or 0)
    return n if SHORTEST <= n <= LONGEST else None


def rate(hz, minutes):
    """Samples a second for a race this long: fewer for one of many hours, so all of it fits in the recording."""
    return min(hz, max(1, int(MOST_SAMPLES / (minutes * 60.0)))) if minutes > 0 else hz


class TimedRace:
    """Fed with every packet. Knows when to ask for the length, whether this is a race on time, and when it is over."""

    def __init__(self):
        self.minutes = 0.0        # the length, 0 when nobody said
        self.leave()

    def leave(self):
        """Out of the session, or started again."""
        self.answered = self.skipped = self.done = self.finished = False
        self.t0, self.paused_at, self.lap, self.left_since, self.ask_since = None, None, 0, None, None

    def answer(self, minutes):
        self.minutes, self.answered, self.skipped = float(minutes), True, False

    def skip(self):
        """It isn't a race on time."""
        self.skipped = True

    def rate(self, hz, p):
        """Samples a second to record now."""
        return rate(hz, self.minutes) if self.racing(p) else hz

    @staticmethod
    def _n(p, key):
        return p.get(key, 0) or 0

    def _here(self, p):
        return self._n(p, "total_laps") == 0 and p.get("car_on_track", False) and not p.get("loading", False) and self._n(p, "lap_number") >= 0

    def racing(self, p):
        """This is a race on time of a known length. A place in the field tells it from a time trial."""
        return self._here(p) and self.minutes > 0 and not self.done and not self.skipped and (self.answered or self._n(p, "current_position") > 0)

    def ask(self, p, now):
        """Nobody said how long this race is, and GT7 doesn't know either."""
        want = self._here(p) and self.minutes <= 0 and not (self.done or self.skipped) and self._n(p, "current_position") > 0
        if not want:
            self.ask_since = None
            return False
        if self.ask_since is None:
            self.ask_since = now
        return now - self.ask_since >= ASK_S

    def feed(self, p, now):
        """Call once per packet. `finished` is True for the one that crosses the line after time is up."""
        self.finished = False
        lap, paused = self._n(p, "lap_number"), p.get("paused", False)
        loading = p.get("loading", False)
        if self._n(p, "total_laps") > 0 or lap < 0 or lap < self.lap or loading:
            if self.left_since is None:
                self.left_since = now
            elif now - self.left_since >= (LOADING_S if loading and lap >= self.lap else LEFT_S):
                self.leave()
            return
        self.left_since = None
        if paused:
            if self.paused_at is None:
                self.paused_at = now
            return
        if self.paused_at is not None:
            if self.t0 is not None:
                self.t0 += now - self.paused_at
            self.paused_at = None
        if lap >= 1 and self.t0 is None and p.get("car_on_track", False):
            self.t0 = now
        crossed = lap > self.lap >= 1
        self.lap = lap
        if crossed and self.racing(p) and self.t0 is not None and now - self.t0 >= self.minutes * 60.0 + LATE_S:
            self.done = self.finished = True
