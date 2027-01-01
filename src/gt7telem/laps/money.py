"""money.py: credits per hour. You type once what a race pays; the time comes from the races TRACE recorded.

GT7 doesn't send credits, so nothing here is read from the game."""
from __future__ import annotations

import json
import os
from pathlib import Path

from .. import config

MAX_PAY = 100_000_000


def store() -> Path:
    return config.data_dir() / "payouts.json"


def key(track: str, laps: int) -> str:
    return f"{' '.join(str(track).split()).casefold()}|{int(laps)}"


def pays(path=None) -> dict:
    try:
        d = json.loads(Path(path or store()).read_text(encoding="utf-8"))
        return {k: v for k, v in d.items() if isinstance(v, int) and not isinstance(v, bool) and 0 < v <= MAX_PAY} if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def number(text) -> int:
    """'825,000', '825k' and '1.2m' all work. 0 when there is no number."""
    t = str(text).strip().casefold().replace(",", "").replace(" ", "").removeprefix("cr.").removeprefix("cr")
    times = {"k": 1_000, "m": 1_000_000}.get(t[-1:], 1)
    try:
        return max(0, min(MAX_PAY, round(float(t[:-1] if times > 1 else t) * times)))
    except (ValueError, OverflowError):
        return 0


def set_pay(track: str, laps: int, credits: int, path=None) -> dict:
    path = Path(path or store())
    now = pays(path)
    if credits > 0:
        now[key(track, laps)] = min(int(credits), MAX_PAY)
    else:
        now.pop(key(track, laps), None)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".part")
    tmp.write_text(json.dumps(now, indent=1), encoding="utf-8")
    os.replace(tmp, path)
    return now


def grinds(races: list[dict], paid: dict) -> list[dict]:
    """One row per track and number of laps, best paid per hour first, then the ones with no pay typed in yet.
    `races`: garage.load_races. The time is your average, the start and the pit stops included, menus not."""
    groups: dict = {}
    for r in races:
        times = [float(t) for t in r.get("times") or [] if t and float(t) > 0]
        if times and r.get("track"):
            g = groups.setdefault(key(r["track"], len(times)), {"track": r["track"], "laps": len(times), "secs": []})
            g["secs"].append(sum(times))
    out = []
    for k, g in groups.items():
        avg, pay = sum(g["secs"]) / len(g["secs"]), paid.get(k, 0)
        out.append({"track": g["track"], "laps": g["laps"], "races": len(g["secs"]), "avg_s": avg, "pay": pay, "per_hour": pay * 3600.0 / avg if pay else 0.0, "earned": pay * len(g["secs"])})
    return sorted(out, key=lambda r: (-r["per_hour"], -r["races"], r["track"].casefold()))


def credits(n: float) -> str:
    return f"Cr. {n / 1e6:.2f}M" if n >= 1e6 else f"Cr. {n:,.0f}"
