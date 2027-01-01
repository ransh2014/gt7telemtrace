"""Garage: every car you've driven, how far, where and how quick, plus which of them is quickest at each track.

Counted from the laps and races on this PC. Race files are big, so what is needed from each is kept in garage.json and a
race is read once. Pure logic; garage_ui.py is the window.
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

import numpy as np

from .. import config
from . import records

TIERS = ((5000, "Legend"), (1000, "Old friend"), (500, "Trusted"), (100, "Broken in"), (0, "New"))
FEW_LAPS = 5                 # fewer than this at a track and the time says little about the car
PHOTO_PX = (960, 540)


def folder() -> Path:
    return config.data_dir() / "garage"


def store() -> Path:
    return config.data_dir() / "garage.json"


def key(car: str) -> str:
    return " ".join(str(car).split()).casefold()


def _read_race(path) -> dict:
    from ..analysis.race_charts import load_race
    from ..raceeng.data import laps_from_samples
    try:
        data, df = load_race(path)
        laps = laps_from_samples(data.get("samples") or [])
        return {"car": str(data.get("car_display") or data.get("car") or "Unknown car"), "track": str(data.get("track_display") or data.get("track") or ""),
                "when": str(data.get("recorded_at") or ""), "times": [round(x.time_s, 3) for x in laps], "lap_m": round(float(df["track_position"].max()), 1)}
    except Exception:
        return {}


def load_races(laps_folder, path=None, read=_read_race) -> list:
    path = Path(path or store())
    try:
        seen = json.loads(path.read_text(encoding="utf-8"))
        seen = seen if isinstance(seen, dict) else {}
    except (OSError, ValueError):
        seen = {}
    new = False
    for f in sorted(Path(laps_folder).glob("*/races/race_*.json")) if laps_folder else []:
        name = f"{f.parent.parent.name}/{f.name}"
        if name not in seen:
            seen[name], new = read(f), True
    if new:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(path.name + ".part")
            tmp.write_text(json.dumps(seen, separators=(",", ":")), encoding="utf-8")
            tmp.replace(path)
        except OSError:
            pass                      # read again next time
    return [r for r in seen.values() if isinstance(r, dict) and r.get("car")]


def day(stamp: str) -> str:
    try:
        d = datetime.strptime(str(stamp)[:8], "%Y%m%d")
        return f"{d.day} {d:%b %Y}"
    except ValueError:
        return ""


def tier(km: float) -> str:
    return next(name for at, name in TIERS if km >= at)


def cars(rows: list, races: list) -> list:
    """One entry per car, the most driven first. `rows`: records.scan_laps, `races`: load_races."""
    out: dict = {}

    def car(name):
        return out.setdefault(key(name), {"car": name, "laps": 0, "m": 0.0, "races": 0, "days": set(), "tracks": {}})

    def drive(c, track, times, metres, when):
        c["laps"] += len(times)
        c["m"] += metres
        if day(when):
            c["days"].add(str(when)[:8])
        t = c["tracks"].setdefault(track.casefold(), {"track": track, "laps": 0, "best": None, "first": None, "path": None})
        t["laps"] += len(times)
        return t
    ordered = sorted(rows, key=lambda r: r["recorded_at"])
    saved = {(key(r["car"]), r["track"].casefold(), round(r["time_s"], 2)) for r in ordered}
    for r in ordered:
        t = drive(car(r["car"]), r["track"], [] if r["incomplete"] else [r["time_s"]], r.get("distance_m", 0.0), r["recorded_at"])
        if not r["incomplete"] and r["current_era"]:
            t["first"] = t["first"] or r["time_s"]
            if t["best"] is None or r["time_s"] < t["best"]:
                t["best"], t["path"] = r["time_s"], r["path"]
    for race in races:
        c = car(race["car"])
        c["races"] += 1
        # a race lap that was also saved as a lap is already counted
        fresh = [t for t in race["times"] if (key(race["car"]), race["track"].casefold(), round(t, 2)) not in saved]
        drive(c, race["track"] or "Unknown track", fresh, len(fresh) * race["lap_m"], race["when"])
    quick = {t["track"].casefold(): t["cars"][0]["car"] for t in finder(rows) if len(t["cars"]) > 1}
    for c in out.values():
        c["km"] = c.pop("m") / 1000.0
        c["tier"] = tier(c["km"])
        c["days"] = sorted(c["days"])
        c["tracks"] = sorted(c["tracks"].values(), key=lambda t: (-t["laps"], t["track"].casefold()))
        c["quickest"] = [t["track"] for t in c["tracks"] if key(quick.get(t["track"].casefold(), "")) == key(c["car"])]
        c["story"] = story(c)
    return sorted(out.values(), key=lambda c: (-c["km"], c["car"].casefold()))


def story(c: dict) -> str:
    """Two or three sentences about you and this car."""
    parts = []
    if c["days"]:
        n = len(c["days"])
        parts.append(f"First drive {day(c['days'][0])}" + (f", {n} days behind the wheel since." if n > 1 else "."))
    if c["tracks"] and c["tracks"][0]["laps"]:
        home, n = c["tracks"][0], len(c["tracks"])
        parts.append(f"Home is {home['track']}: {home['laps']} lap{'s' if home['laps'] != 1 else ''} there" + (f" and {n - 1} other track{'s' if n > 2 else ''}." if n > 1 else "."))
    gain = max(((t["first"] - t["best"], t["track"]) for t in c["tracks"] if t["best"]), default=(0, ""))
    if gain[0] >= 0.1:
        parts.append(f"You've found {gain[0]:.1f} s at {gain[1]}.")
    if c["quickest"]:
        q = c["quickest"]
        parts.append(f"It's your quickest car at {q[0]}." if len(q) == 1 else f"It's your quickest car at {len(q)} tracks.")
    return " ".join(parts)


# -- car finder ---------------------------------------------------------------------------------
def finder(rows: list) -> list:
    """[{"track", "cars": [{"car", "best", "gap", "laps", "sure"}], "ideas": [{"car", "time"}]}], by track name.

    "ideas" are cars you haven't tried there. Their time is worked out from the tracks where you've driven both that car
    and others: each car gets one speed factor and each track one lap time. It's a guess, and marked as one."""
    best: dict = {}
    names: dict = {}
    for r in rows:
        if r["incomplete"] or not r["current_era"]:
            continue
        c, t = key(r["car"]), r["track"].casefold()
        names[c], names[t, "t"] = r["car"], r["track"]
        b = best.setdefault((t, c), [r["time_s"], 0])
        b[0], b[1] = min(b[0], r["time_s"]), b[1] + 1
    guess = _model(best)
    out = []
    for t in sorted({t for t, _c in best}):
        here = sorted(((b[0], c, b[1]) for (tt, c), b in best.items() if tt == t))
        lead = here[0][0]
        cars_here = {c for _s, c, _n in here}
        ideas = sorted((s, c) for (tt, c), s in guess.items() if tt == t and c not in cars_here and s < lead)
        out.append({"track": names[t, "t"], "cars": [{"car": names[c], "best": s, "gap": s - lead, "laps": n, "sure": n >= FEW_LAPS} for s, c, n in here],
                    "ideas": [{"car": names[c], "time": s} for s, c in ideas[:3]]})
    return out


def _model(best: dict) -> dict:
    """{(track, car): seconds} for pairs you haven't driven but that connect through shared tracks."""
    tracks, cars_ = sorted({t for t, _c in best}), sorted({c for _t, c in best})
    enough = {(t, c): b[0] for (t, c), b in best.items() if b[1] >= 2}
    shared = {t for t in tracks if sum(1 for tt, _c in enough if tt == t) >= 2}
    pairs = [(t, c, s) for (t, c), s in enough.items() if t in shared]
    if len(shared) < 2:
        return {}
    ti, ci = {t: i for i, t in enumerate(tracks)}, {c: len(tracks) + i for i, c in enumerate(cars_)}
    group = {n: n for n in [*tracks, *((c, "c") for c in cars_)]}

    def root(n):
        while group[n] != n:
            n = group[n]
        return n
    A, y = np.zeros((len(pairs), len(tracks) + len(cars_))), np.zeros(len(pairs))
    for k, (t, c, s) in enumerate(pairs):
        A[k, ti[t]], A[k, ci[c]], y[k] = 1.0, 1.0, np.log(s)
        group[root((c, "c"))] = root(t)
    x = np.linalg.lstsq(A, y, rcond=None)[0]
    seen = {}
    for _t, c, _s in pairs:
        seen[c] = seen.get(c, 0) + 1
    return {(t, c): float(np.exp(x[ti[t]] + x[ci[c]])) for t in shared for c in cars_
            if (t, c) not in best and seen.get(c, 0) >= 2 and root(t) == root((c, "c"))}


# -- photos -------------------------------------------------------------------------------------
def photo_path(car: str, where=None) -> Path:
    slug = re.sub(r"[^a-z0-9]+", "_", key(car)).strip("_")[:60] or "car"
    return Path(where or folder()) / f"{slug}.png"


def set_photo(car: str, source, where=None) -> Path:
    """Keep a cropped copy of the picture, so moving the original doesn't matter."""
    from PIL import Image, ImageOps
    out = photo_path(car, where)
    out.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(source) as im:
        ImageOps.fit(ImageOps.exif_transpose(im).convert("RGB"), PHOTO_PX, Image.LANCZOS).save(out, format="PNG")
    return out


def thumb(car: str, size: tuple, where=None):
    """The photo as PNG bytes at `size`, or None."""
    import io

    from PIL import Image, ImageOps
    try:
        with Image.open(photo_path(car, where)) as im:
            buf = io.BytesIO()
            ImageOps.fit(im.convert("RGB"), size, Image.LANCZOS).save(buf, format="PNG")
            return buf.getvalue()
    except (OSError, ValueError):
        return None


def render_card(c: dict, where=None, width: int = 1200, height: int = 630) -> bytes:
    """The car's card as a picture to share."""
    import io
    import textwrap

    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    from ..look.share_card import _MONO, CARD, fmt_time
    k, dpi = CARD, 100
    fig = Figure(figsize=(width / dpi, height / dpi), dpi=dpi, facecolor=k["bg"])
    FigureCanvasAgg(fig)

    def text(x, y, s, size, colour, bold=False, **kw):
        fig.text(x, y, s, fontsize=size, color=colour, fontweight="bold" if bold else "normal", va="center", **{**_MONO, **kw})
    photo = thumb(c["car"], (660, 630), where)
    left = 0.04
    if photo:
        from PIL import Image
        ax = fig.add_axes([0, 0, 0.55, 1])
        ax.imshow(np.asarray(Image.open(io.BytesIO(photo))), aspect="auto")
        ax.axis("off")
        left = 0.59
    room = 0.96 - left
    text(left, 0.93, "TRACE GARAGE", 11, k["cyan"], True)
    text(0.96, 0.93, c["tier"].upper(), 11, k["yellow"], True, ha="right")
    name = textwrap.wrap(c["car"], int(room * 66))[:3]
    text(left, 0.80, "\n".join(name), 21 if len(name) < 3 else 17, k["fg"], True, linespacing=1.25)
    for i, (big, small) in enumerate(((f"{c['km']:,.0f}", "KM"), (f"{c['laps']:,}", "LAPS"), (str(len(c["tracks"])), "TRACKS"), (str(c["races"]), "RACES"))):
        text(left + i * room / 4, 0.62, big, 19, k["fg"], True)
        text(left + i * room / 4, 0.555, small, 8, k["dim"])
    for i, t in enumerate([t for t in c["tracks"] if t["best"]][:3]):
        text(left, 0.45 - i * 0.065, t["track"][:int(room * 1200 / 8.4) - 11], 10, k["dim"])
        text(0.96, 0.45 - i * 0.065, fmt_time(t["best"]), 11, k["green"], True, ha="right")
    text(left, 0.165, "\n".join(textwrap.wrap(c["story"], int(room * 145))[:5]), 9.5, k["fg"], linespacing=1.5)
    text(0.96, 0.035, "gt7trace.netlify.app", 8, k["dim"], ha="right")
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=dpi, facecolor=k["bg"])
    return buf.getvalue()


def load(laps_folder, path=None) -> dict:
    rows = records.scan_laps(laps_folder) if laps_folder else []
    return {"cars": cars(rows, load_races(laps_folder, path)), "tracks": finder(rows)}
