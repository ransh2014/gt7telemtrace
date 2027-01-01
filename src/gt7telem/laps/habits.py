"""habits.py: the goal for today, days in a row, and what you drove on this day. Counted from laps you really saved."""
from __future__ import annotations

import re
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

from . import driver_level, records

OFF_SHARE = 0.05             # the Lap Analyst's own line for "off the track" (validate.py)
_STAMP = re.compile(r"(\d{8})_\d{6}(?:\.json)?$")


def is_clean(samples) -> bool | None:
    """A lap that stayed on the road: two wheels or more on grass, dirt or sand for under 5% of it. None when GT7 didn't say
    what the wheels were on (older recordings)."""
    from ..analysis.validate import _sample_off
    seen, n = Counter(s.get("surface_type") or "" for s in samples), 0
    total = sum(seen.values()) - seen.pop("", 0)
    if not total:
        return None
    for surface, count in seen.items():
        n += count if _sample_off(surface) else 0
    return n / total <= OFF_SHARE


def goal_done(rows, today: date, clean_only: bool = True) -> int:
    """Full laps saved today. `rows`: records.scan_laps. A lap TRACE couldn't judge counts as clean."""
    day = today.strftime("%Y%m%d")
    return sum(1 for r in rows if r["recorded_at"].startswith(day) and not r["incomplete"] and not (clean_only and r.get("clean") is False))


def _book(path=None) -> dict:
    return driver_level._load(path or driver_level.store())


def driven_days(book: dict) -> set[date]:
    """Every day with a saved lap or race. The driver book remembers laps after their files are tidied away."""
    stamps = [str(v[0]) for v in book["laps"].values() if v]
    stamps += [m.group(1) for k in book["races"] for m in [_STAMP.search(k)] if m]
    return {d for d in map(_day, stamps) if d}


def _day(stamp):
    try:
        return date(int(stamp[:4]), int(stamp[4:6]), int(stamp[6:8]))
    except ValueError:
        return None


def streak(days: set[date], today: date) -> tuple[int, int]:
    """(days in a row now, the longest ever). Today not driven yet doesn't end it: there is still time."""
    one = timedelta(days=1)
    best = 0
    for d in days:
        if d - one not in days:
            n = 1
            while d + one * n in days:
                n += 1
            best = max(best, n)
    at = today if today in days else today - one
    now = 0
    while at - one * now in days:
        now += 1
    return now, best


def _months_back(today: date, n: int):
    y, m = divmod(today.year * 12 + today.month - 1 - n, 12)
    try:
        return date(y, m + 1, today.day)
    except ValueError:
        return None                  # there was no 31st that month


def on_this_day(laps, today: date) -> str:
    """One line about the laps you drove on this day years ago, or 6, 3 or 1 months ago. "" when there were none.
    `laps`: (recorded_at, track, car, seconds) for every lap."""
    by_day: dict = {}
    for at, track, car, t in laps:
        by_day.setdefault(str(at)[:8], []).append((track, car, float(t)))
    years = [(12 * n, "A year ago today" if n == 1 else f"{n} years ago today") for n in range(20, 0, -1)]
    for months, when in (*years, (6, "Six months ago today"), (3, "Three months ago today"), (1, "A month ago today")):
        d = _months_back(today, months)
        then = by_day.get(d.strftime("%Y%m%d")) if d else None
        if not then:
            continue
        (track, car), _n = Counter((t.casefold(), c.casefold()) for t, c, _s in then).most_common(1)[0]
        same = [e for e in then if (e[0].casefold(), e[1].casefold()) == (track, car)]
        old = min(same, key=lambda e: e[2])
        best = min(float(t) for _a, tr, c, t in laps if (tr.casefold(), c.casefold()) == (track, car))
        gain = old[2] - best
        end = (f"You're {gain:.1f} s faster there now." if gain >= 0.05 else "You're a touch faster there now." if gain > 0.0005 else "That's still your best there.")
        return f"{when} you did a {records._fmt(old[2])} at {old[0]} in the {old[1]}. {end}"
    return ""


def summary(folder, today: date | None = None, path=None) -> dict:
    """{streak, longest, driven_today, on_this_day}: counts new laps first, so it is right the moment you ask."""
    today = today or date.today()
    path = path or driver_level.store()
    driver_level.update(folder, path, read_race=None)
    book = _book(path)
    for f in Path(folder).glob("*/races/race_*.json"):          # a race TRACE hasn't read yet is still a day driven
        book["races"].setdefault(f.name, {})
    days = driven_days(book)
    now, best = streak(days, today)
    return {"streak": now, "longest": best, "driven_today": today in days, "on_this_day": on_this_day([tuple(v[:4]) for v in book["laps"].values() if len(v) >= 4], today)}
