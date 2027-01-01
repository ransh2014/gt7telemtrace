"""Lap, race and progress reviews: the answer first, in plain words.

Pure functions on the frames the analysts already build; review_ui.py draws the result and share_card.py turns it into a
picture. A review never shows more than three things that cost time and one thing to do about it.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace

import numpy as np

from ..data import trackshape
from ..look import share_card
from . import coach, corners, theoretical

SHOW_S = 0.05            # a corner has to cost this much to be mentioned
MATCHED_S = 0.03
MAX_ITEMS = 3
SLOW_LAP_S = 1.0         # a race lap this far off your usual pace was a mistake (same line as the race debrief)
WIDE_M = 1.0             # this much further from the inside edge than on the reference is worth saying
FIXED_S = 0.1


@dataclass
class Item:
    title: str           # "Turn 5"
    cost: str            # "0.3 s"
    text: str            # one sentence
    turn: int | None = None
    span: tuple | None = None        # (from, to) metres, for the slow-motion view


@dataclass
class Review:
    kind: str                        # "LAP" / "RACE"
    big: str                         # "1:32.4"
    headline: str                    # "0.6 s off your best"
    line: str = ""
    car: str = ""
    track: str = ""
    when: str = ""
    items: list = field(default_factory=list)
    good: str = ""
    fix: str = ""
    perfect: str = ""
    map: dict | None = None          # {"x", "z", "marks": [(x, z, rank)]}
    spoken: list = field(default_factory=list)


def secs(s: float) -> str:
    """0.28 -> "0.3 s"; small ones keep two decimals so they never read as zero."""
    return f"{s:.1f} s" if s >= 0.095 else f"{s:.2f} s"


def short_time(t: float) -> str:
    return share_card.fmt_time(t, 1)


def _about(data: dict) -> dict:
    from datetime import datetime

    when = ""
    try:
        when = datetime.strptime(str(data.get("recorded_at"))[:15], "%Y%m%d_%H%M%S").strftime("%d %b %Y")
    except (TypeError, ValueError):
        pass
    return {"car": str(data.get("car_display") or data.get("car") or "Unknown car"), "when": when,
            "track": str(data.get("track_display") or str(data.get("track") or "Unknown track").replace("_", " ").title())}


def _map(df, spans) -> dict | None:
    if "world_x" not in df.columns or len(df) < 3 or float(df["world_x"].std()) < 1 or float(df["world_z"].std()) < 1:
        return None
    pos = df["track_position"].to_numpy(dtype=float)
    x, z = df["world_x"].to_numpy(dtype=float), df["world_z"].to_numpy(dtype=float)
    parts = [np.nonzero((pos >= a) & (pos <= b))[0] for a, b in spans]
    return {"x": x.tolist(), "z": z.tolist(), "parts": [{"x": x[i].tolist(), "z": z[i].tolist()} for i in parts if len(i) > 1]}


def _span(c) -> tuple:
    return (min(p for p in (c.brake_pos, c.start) if p is not None), max(p for p in (c.throttle_pos, c.end) if p is not None))


def lap_review(df, data: dict, ref=None, lap_s: float = 0.0, ref_s: float = 0.0, versus: str = "your best") -> Review:
    """`df` against `ref` (frames from lap_charts.load_lap). Without a reference it says what to do to get one."""
    r = Review("LAP", short_time(lap_s), "", **_about(data))
    r.map = _map(df, [])
    if ref is None or lap_s <= 0 or ref_s <= 0:
        r.headline = "Your first lap here in this car"
        r.line = "Drive one more and I can show you where the time is."
        r.spoken = [f"{r.headline}.", r.line]
        return r
    off = lap_s - ref_s
    r.headline = f"{secs(off)} off {versus}" if off >= 0.005 else f"{secs(-off)} quicker than {versus}" if off <= -0.005 else f"Level with {versus}"
    mine, theirs, deltas = corners.match_corners(df, ref)
    by_turn = {c.number: c for c in mine}
    tips = {t.corner: t for t in coach.analyse(df, ref, max_tips=99)}
    timed = [d for d in deltas if d.time_s is not None and math.isfinite(d.time_s)]
    where_ = corners.layout(df)
    found = []                       # (seconds, Item, what to do or None)
    for d in timed:
        tip = tips.get(d.number)
        todo = tip.text.replace(f"T{d.number}", f"turn {d.number}") if tip else None
        found.append((d.time_s, Item(f"Turn {d.number}", secs(d.time_s), (todo or "Slower all the way through, with no single cause.") + _wide(df, ref, by_turn[d.number], next(c for c in theirs if c.number == d.ref_number), where_, versus),
                                     d.number, _span(by_turn[d.number])), todo))
    for lost_s, item, todo, after in _between(df, ref, [(d.number, _span(next(c for c in theirs if c.number == d.ref_number))) for d in timed]):
        k = next((k for k, (t, i, _todo) in enumerate(found) if i.turn == after and t >= SHOW_S), None)
        if k is None:
            found.append((lost_s, item, todo))
        else:                        # a slow corner costs you all the way down the next straight: that belongs to the corner
            total = found[k][0] + lost_s
            found[k] = (total, replace(found[k][1], cost=secs(total)), found[k][2])
    lost = sorted((x for x in found if x[0] >= SHOW_S), key=lambda x: -x[0])[:MAX_ITEMS]
    r.items = [item for _s, item, _t in lost]
    if off >= SHOW_S:
        if lost and sum(x[0] for x in lost) >= 0.5 * off:
            r.line = f"Most of it went in {len(lost)} place{'s' if len(lost) > 1 else ''}."
        else:
            r.line = "It was spread around the lap."
    elif lost:
        r.line = "There's still a bit more in it."
    gained = min(timed, key=lambda d: d.time_s, default=None)
    matched = sum(1 for d in timed if abs(d.time_s) <= MATCHED_S)
    if gained is not None and gained.time_s <= -SHOW_S:
        r.good = f"Turn {gained.number} was {secs(-gained.time_s)} quicker than {versus}."
    elif matched:
        r.good = f"You matched {versus} in {matched} of {len(timed)} corners."
    r.fix = next((todo for _s, _i, todo in lost if todo), "") or ("" if lost or off >= SLOW_LAP_S else "Nothing big. Do that again.")
    r.map = _map(df, [i.span for i in r.items])
    where = f" {r.items[0].title} cost the most, {r.items[0].cost.replace(' s', ' seconds')}." if r.items else ""
    r.spoken = [f"{short_time_words(lap_s)}. {r.headline.replace(' s ', ' seconds ')}.{where}"]
    if r.fix:
        r.spoken.append(f"Next lap: {r.fix[0].lower() + r.fix[1:]}")
    return _named(r, where_)


def _named(r: Review, layout: str | None) -> Review:
    """Corners by their own names instead of their numbers, where they have one."""
    def say(text):
        return trackshape.with_names(text, layout)
    r.line, r.good, r.fix, r.spoken = say(r.line), say(r.good), say(r.fix), [say(s) for s in r.spoken]
    r.items = [replace(i, title=say(i.title), text=say(i.text)) for i in r.items]
    return r


def _wide(df, ref, mine, theirs, layout: str | None, versus: str) -> str:
    """How much further from the inside of the corner the car was than on the reference, on a track whose edges are known."""
    if layout is None:
        return ""
    gaps = []
    for frame, c in ((df, mine), (ref, theirs)):
        d = corners._prepare(frame)
        if d is None or "world_x" not in d.columns:
            return ""
        gaps.append(trackshape.inside_edge_m(layout, d["world_x"], d["world_z"], d["track_position"], c.apex))
    if None in gaps or gaps[0] - gaps[1] < WIDE_M:
        return ""
    return f" You were {gaps[0] - gaps[1]:.1f} m wider at the slowest point than on {versus}."


def _between(df, ref, spans) -> list:
    """Time lost on the stretches between the matched corners, so a lap never looks fine when the time went somewhere else."""
    lap, best = corners._prepare(df), corners._prepare(ref)
    if lap is None or best is None:
        return []
    end = min(float(lap["track_position"].max()), float(best["track_position"].max()))
    out, at, after = [], 0.0, None
    for turn, (a, b) in [*sorted(spans, key=lambda x: x[1][0]), (None, (end, end))]:
        if a - at >= 50.0:
            s = corners._time_between(lap, at, a) - corners._time_between(best, at, a)
            name = "The run to turn 1" if after is None and turn == 1 else f"After turn {after}" if after else "Between the corners"
            where = f"the run after turn {after}" if after else "the run to the first corner"
            if s >= 2 * SHOW_S:
                out.append((s, Item(name, secs(s), "Slower on this stretch: traffic, a slide, or late on the throttle.", None, (at, a)),
                            f"Look at {where}. That's where the time went.", after))
        at, after = max(at, b), turn if turn is not None else after
    return out


def short_time_words(t: float) -> str:
    """92.44 -> "1 32.4", read as one thirty-two point four."""
    from ..raceeng.live import lap_words
    return lap_words(t)


def perfect_lap(laps: list) -> dict | None:
    """Your best bits put together (the Theoretical tab's own maths) and the corner to nail first.
    `laps`: [(label, frame)]."""
    t = theoretical.theoretical_best(laps)
    if t is None:
        return None
    best = [df for _l, df in laps if theoretical.usable(df)]
    frame = min(best, key=lambda d: abs(float(d["t"].iloc[-1] - d["t"].iloc[0]) - t["actual"]))
    turn, there = None, 0.0
    for c in corners.detect_corners(frame):
        a, b = _span(c)
        s = float(t["loss"][(t["centers"] >= a) & (t["centers"] <= b)].sum())
        if s > there:
            turn, there = c.number, s
    text = f"You have a {short_time(t['theoretical'])} in you, {secs(t['gap'])} quicker than your best lap."
    if t["gap"] < 0.02:
        text = "Your best lap already holds your best corners. Time to find something new."
    elif turn is not None and there >= 0.02:
        text += f" Nail turn {turn} first: {secs(there)} is there."
    text = trackshape.with_names(text, corners.layout(frame))
    return {"time_s": t["theoretical"], "gap_s": t["gap"], "turn": turn, "turn_s": there, "text": text, "laps": len(t["labels"])}


# ── slow motion through one corner ─────────────────────────────────────────────
def corner_view(df, ref, span, before=60.0, after=60.0) -> dict | None:
    """You and the reference through one stretch of track, on one clock that starts at the same place for both.
    {"length", "you": {t, x, z, pos, speed, brake, throttle}, "best": {...}, "map": bool}"""
    a, b = max(0.0, span[0] - before), span[1] + after

    def cut(f):
        d = f.sort_values("track_position").drop_duplicates("track_position")
        pos = d["track_position"].to_numpy(dtype=float)
        if len(pos) < 5 or pos[0] > a + 30 or pos[-1] < span[1]:
            return None
        grid = np.linspace(a, min(b, pos[-1]), 160)
        cols = {k: np.interp(grid, pos, d[c].to_numpy(dtype=float) if c in d else np.zeros(len(pos)))
                for k, c in (("t", "t"), ("x", "world_x"), ("z", "world_z"), ("speed", "speed_kmh"), ("brake", "brake"), ("throttle", "throttle"))}
        cols["t"] = np.maximum.accumulate(cols["t"] - cols["t"][0])
        return {**cols, "pos": grid}

    you, best = cut(df), cut(ref)
    if you is None or best is None:
        return None
    has_map = all(float(np.ptp(s["x"])) + float(np.ptp(s["z"])) > 5 for s in (you, best))
    road = []
    if has_map and (where := corners.layout(df)):
        x, z = np.concatenate([you["x"], best["x"]]), np.concatenate([you["z"], best["z"]])
        road = [line.tolist() for line in trackshape.road_near(where, x.min() - 15, x.max() + 15, z.min() - 15, z.max() + 15)]
    return {"you": you, "best": best, "map": has_map, "from": a, "to": b, "road": road}


def at_time(side: dict, t: float) -> dict:
    """Where one car is `t` seconds after the start of the view."""
    return {k: float(np.interp(t, side["t"], side[k])) for k in ("x", "z", "pos", "speed", "brake", "throttle")}


# ── a whole race ───────────────────────────────────────────────────────────────
def _laps_words(nums) -> str:
    nums = [str(n) for n in nums]
    return f"lap {nums[0]}" if len(nums) == 1 else "laps " + ", ".join(nums[:-1]) + " and " + nums[-1]


def race_review(df, data: dict) -> Review:
    """One race: best stint, what the stops and the mistakes cost, and one thing to fix."""
    from ..raceeng.data import laps_from_samples
    from . import race_charts

    laps = laps_from_samples(df[[c for c in ("lap_number", "t", "speed_kmh", "fuel_remaining", "last_lap_ms") if c in df]].to_dict("records"))
    clean = [lp for lp in laps if not lp.pit and not lp.out and not lp.first and not lp.inlap]
    r = Review("RACE", "--:--.-", "No full laps in this recording", **_about(data))
    if not laps:
        r.line = "Record a race of at least two laps."
        r.spoken = [f"{r.headline}."]
        return r
    pool = clean or laps
    best = min(pool, key=lambda lp: lp.time_s)
    usual = float(np.median([lp.time_s for lp in pool]))
    stops = [lp for lp in laps if lp.pit]
    n = len(laps)
    r.big = short_time(best.time_s)
    r.headline = f"Best lap, on lap {best.lap} of {n}"
    steady = [lp.time_s for lp in pool if lp.time_s - usual <= SLOW_LAP_S]
    spread = float(np.std(steady))
    r.line = f"Most laps were around {short_time(usual)}." if len(pool) >= 3 else ""

    found = []           # (seconds, Item, what to do)
    slow = [lp for lp in clean if lp.time_s - usual > SLOW_LAP_S]
    if slow:
        cost = sum(lp.time_s - usual for lp in slow)
        found.append((cost, Item("Mistakes", secs(cost), f"{_laps_words([lp.lap for lp in slow[:4]]).capitalize()} "
                                 f"{'was' if len(slow) == 1 else 'were'} well off your pace."), "cut out the big mistakes."))
    frames = [f for f in race_charts.race_lap_frames(df) if f[0] in {lp.lap for lp in clean}]
    ref = next((f for lap_no, _t, f in frames if lap_no == best.lap), None)
    ref_corners = []
    if ref is not None and len(frames) >= 3:
        ref_corners, scored = corners.score_laps([(no, f) for no, _t, f in frames if no not in {lp.lap for lp in slow}], ref)
        by_corner: dict = {}
        for _no, deltas in scored:
            for turn, d in deltas.items():
                if d.time_s is not None and math.isfinite(d.time_s):
                    by_corner.setdefault(turn, []).append(d.time_s)
        worst = max(((sum(v) / len(v), len(v), k) for k, v in by_corner.items() if len(v) >= 3), default=None)
        if worst and worst[0] >= SHOW_S:
            mean, count, turn = worst
            c = next(c for c in ref_corners if c.number == turn)
            found.append((mean * count, Item(f"Turn {turn}", secs(mean * count), f"About {secs(mean)} a lap slower than on your best lap.", turn, _span(c)),
                          f"work on turn {turn}. It cost about {secs(mean)} every lap."))
    if stops:
        cost = 0.0
        for lp in stops:
            after = next((o for o in laps if o.lap == lp.lap + 1 and o.out), None)
            into = next((o for o in laps if o.lap == lp.lap - 1 and o.inlap), None)
            cost += lp.time_s - usual + sum(max(0.0, o.time_s - usual) for o in (into, after) if o)
        r.line += f" {len(stops)} stop{'s' if len(stops) > 1 else ''} cost {cost:.0f} s, out-lap{'s' if len(stops) > 1 else ''} included."
        r.line = r.line.strip()
    found.sort(key=lambda x: -x[0])
    r.items = [i for _c, i, _f in found[:MAX_ITEMS]]
    r.fix = found[0][2][0].upper() + found[0][2][1:] if found and found[0][0] >= 0.5 else "Nothing big. Do that again."

    stints: dict = {}
    for lp in clean:
        stints.setdefault(lp.stint, []).append(lp)
    long = [s for s in stints.values() if len(s) >= 3]
    if len(long) > 1:
        top = min(long, key=lambda s: sum(lp.time_s for lp in s) / len(s))
        r.good = f"Best stint: laps {top[0].lap} to {top[-1].lap}, {short_time(sum(lp.time_s for lp in top) / len(top))} on average."
    elif len(steady) >= 4 and spread <= 0.5:
        r.good = f"Steady: your normal laps were within {secs(max(spread, 0.01))} of each other."
    r.map = _map(ref, [i.span for i in r.items if i.span]) if ref is not None else None
    r.spoken = [f"Best lap {short_time_words(best.time_s)}, on lap {best.lap}.", f"Next race: {r.fix[0].lower() + r.fix[1:]}"]
    return _named(r, corners.layout(ref) if ref is not None else None)


# ── progress at each track ─────────────────────────────────────────────────────
def progress_list(rows) -> list:
    """One entry per car and track from records.scan_laps rows, most improved first:
    {"car", "track", "laps", "days": [(date, best lap)], "first", "best", "gain", "first_path", "best_path"}"""
    groups: dict = {}
    for row in rows:
        if row.get("incomplete") or not row.get("current_era", True) or row.get("time_s", 0) <= 0:
            continue
        groups.setdefault((row["track"].casefold(), row["car"].casefold()), []).append(row)
    out = []
    for g in groups.values():
        days: dict = {}
        for row in g:
            day = str(row["recorded_at"])[:8]
            if day not in days or row["time_s"] < days[day]["time_s"]:
                days[day] = row
        order = [days[d] for d in sorted(days)]
        best = min(g, key=lambda x: x["time_s"])
        out.append({"car": best["car"], "track": best["track"], "laps": len(g), "days": [(str(x["recorded_at"])[:8], x["time_s"]) for x in order],
                    "first": order[0]["time_s"], "best": best["time_s"], "gain": order[0]["time_s"] - best["time_s"],
                    "first_path": order[0]["path"], "best_path": best["path"]})
    return sorted(out, key=lambda p: (-p["gain"], p["track"].casefold(), p["car"].casefold()))


def progress_words(p: dict) -> str:
    if len(p["days"]) < 2:
        return f"{p['laps']} lap{'s' if p['laps'] != 1 else ''} on one day. Come back another day to see your progress."
    if p["gain"] < 0.005:
        return f"{len(p['days'])} days here and your first day is still your best."
    return f"{secs(p['gain'])} quicker than your first day here, over {len(p['days'])} days and {p['laps']} laps."


def corners_fixed(first, best) -> list:
    """[(turn, seconds gained)] between the best lap of your first day and your best lap now, biggest first."""
    _a, _b, deltas = corners.match_corners(best, first)
    return sorted(((d.number, -d.time_s) for d in deltas if d.time_s is not None and d.time_s <= -FIXED_S), key=lambda x: -x[1])
