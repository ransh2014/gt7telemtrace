"""The radio: what gets said, in what order, and when to keep quiet.

Calls wait in a priority queue. A call leaves it when nothing else is being spoken and the driver is on a straight
(urgent calls don't wait for that). A newer call with the same key replaces the old one and stale calls are dropped.
"""

from __future__ import annotations

from dataclasses import dataclass

URGENT, PIT, STRATEGY, INFO, COACH, CHAT = range(6)
LEVELS = {"quiet": STRATEGY, "normal": COACH, "chatty": CHAT}
CHARS_PER_S = 14.0
GAP_S = 0.6


@dataclass
class Call:
    text: str
    priority: int = INFO
    key: str = ""
    expires: float = 1e18      # engine time after which it is out of date
    created: float = 0.0


def speech_seconds(text: str) -> float:
    return 0.5 + len(text) / CHARS_PER_S


def quiet_zone(d: dict) -> bool:
    """Braking, turning or cornering hard: not the moment to talk."""
    def f(k):
        try:
            return float(d.get(k) or 0.0)
        except (TypeError, ValueError):
            return 0.0

    lat_g = abs(f("ang_y")) * f("speed_kmh") / 3.6 / 9.81
    return f("brake") > 0.1 or abs(f("steering")) > 0.18 or lat_g > 0.7


class Radio:
    def __init__(self, chattiness: str = "normal"):
        self.chattiness = chattiness
        self.muted = False
        self.queue: list[Call] = []
        self.busy_until = 0.0
        self.last: Call | None = None
        self.dropped = 0

    def clear(self):
        self.queue.clear()
        self.busy_until = 0.0

    def push(self, call: Call):
        if call.priority > PIT and call.priority > LEVELS.get(self.chattiness, COACH):
            return
        if call.key:
            self.queue = [c for c in self.queue if c.key != call.key]
        self.queue.append(call)
        self.queue.sort(key=lambda c: (c.priority, c.created))

    def cancel(self, key: str):
        self.queue = [c for c in self.queue if c.key != key]

    def repeat(self, now: float):
        if self.last is not None:
            self.busy_until = min(self.busy_until, now)
            self.push(Call(self.last.text, URGENT, "repeat", now + 10.0, now))

    def next(self, now: float, d: dict | None = None, speaking: bool = False) -> Call | None:
        """The call to start now, or None. `speaking` lets a real voice say it hasn't finished yet."""
        before = len(self.queue)
        self.queue = [c for c in self.queue if c.expires >= now]
        self.dropped += before - len(self.queue)
        if not self.queue or speaking or now < self.busy_until:
            return None
        head = self.queue[0]
        if head.priority != URGENT and d is not None and quiet_zone(d):
            return None
        self.queue.pop(0)
        self.busy_until = now + speech_seconds(head.text) + GAP_S
        self.last = head
        return head
