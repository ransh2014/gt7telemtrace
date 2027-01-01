"""weekly.py: what you drove last week and what got faster. Monday to Sunday, counted from saved laps."""
from __future__ import annotations

from collections import Counter
from datetime import date, datetime, timedelta


def monday(d: date) -> date:
    return d - timedelta(days=d.weekday())


def _when(row):
    try:
        return datetime.strptime(row["recorded_at"][:15], "%Y%m%d_%H%M%S")
    except ValueError:
        return None


def recap(rows: list[dict], start: date) -> dict:
    """The seven days from `start`. `rows`: records.scan_laps, every lap there is. Incomplete laps don't count."""
    end = start + timedelta(days=7)
    laps = sorted(((w, r) for r in rows if not r["incomplete"] and (w := _when(r))), key=lambda x: x[0])
    week = [(w, r) for w, r in laps if start <= w.date() < end]
    before = sum(start - timedelta(days=7) <= w.date() < start for w, _r in laps)
    best: dict = {}
    faster = {}
    for w, r in laps:
        if w.date() >= end:
            break
        key = (r["track"].casefold(), r["car"].casefold(), r["current_era"])
        old = best.get(key)
        if old is None or r["time_s"] < old:
            best[key] = r["time_s"]
            if w.date() >= start:
                first = faster[key]["old_s"] if key in faster else old
                faster[key] = {"track": r["track"], "car": r["car"], "time_s": r["time_s"], "old_s": first}
    gains = sorted((f for f in faster.values() if f["old_s"] is not None), key=lambda f: f["time_s"] - f["old_s"])
    combo = Counter((r["track"], r["car"]) for _w, r in week).most_common(1)
    return {"start": start, "laps": len(week), "before": before, "days": len({w.date() for w, _r in week}), "km": sum(r["distance_m"] for _w, r in week) / 1000.0,
            "faster": gains, "new": sum(f["old_s"] is None for f in faster.values()), "most": (*combo[0][0], combo[0][1]) if combo else None}


def last_week(rows, today: date | None = None) -> dict:
    return recap(rows, monday(today or date.today()) - timedelta(days=7))


def lines(r: dict) -> list[str]:
    """The recap in plain sentences."""
    if not r["laps"]:
        return ["No laps saved that week."]

    def n(count, word):
        return f"{count} {word}{'' if count == 1 else 's'}"
    diff = r["laps"] - r["before"]
    out = [f"{n(r['laps'], 'lap')} on {n(r['days'], 'day')}, {r['km']:.0f} km." + ("" if not r["before"] else f" {diff} more than the week before." if diff > 0 else f" {-diff} fewer than the week before." if diff < 0
           else " The same as the week before.")]
    if r["most"]:
        track, car, count = r["most"]
        out.append(f"Most driven: {track} in the {car}, {n(count, 'lap')}.")
    if r["new"]:
        out.append(f"First time in {n(r['new'], 'car and track pair')}.")
    if not r["faster"]:
        out.append("No old best was beaten.")
    return out


def monday_line(rows, today: date | None = None) -> str:
    """One line for the menu, only on a Monday after a week with laps."""
    today = today or date.today()
    if today.weekday():
        return ""
    r = last_week(rows, today)
    if not r["laps"]:
        return ""
    n = len(r["faster"])
    return f"Last week: {r['laps']} lap{'' if r['laps'] == 1 else 's'}" + (f", {n} best{'' if n == 1 else 's'} beaten." if n else ".")
