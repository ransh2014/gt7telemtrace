"""lapbook.py: favourite laps, the last ten you opened, and deleted laps, which wait 30 days before they are really gone.

* Stars are kept in stars.json in the laps folder (so a backup has them), by lap and not by file name.
* A deleted lap is moved, with a note of where it came from, to deleted_laps in TRACE's own folder: outside the laps
  folder, so nothing counts it any more. Each one has its own folder there, so one bad file can't take the others along.
* If the lap was your best, the best time and the reference lap go back to the best one that is left. Putting the lap
  back puts those back too.
"""
from __future__ import annotations

import json
import os
import shutil
import time
from datetime import datetime
from pathlib import Path

from .. import config
from ..online import leaderboard
from . import records

KEEP_DAYS = 30
RECENT = 10
STARS = "stars.json"


def _read(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, type(default)) else default
    except (OSError, ValueError):
        return default


def _write(path, data) -> bool:
    path = Path(path)
    tmp = path.with_name(path.name + ".part")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, path)
        return True
    except OSError:
        return False


# ── stars ─────────────────────────────────────────────────────────────────────
def lap_id(row) -> str:
    """The same lap has the same id wherever its file is. `row`: a records row, or a lap file's own fields."""
    track = str(row.get("track_display") or row.get("track") or "Unknown track")
    car = str(row.get("car_display") or row.get("car") or "Unknown car")
    try:
        t = float(row.get("time_s", row.get("lap_time_s")) or 0)
    except (TypeError, ValueError):
        t = 0.0
    return f"{row.get('recorded_at') or ''}|{track.casefold()}|{car.casefold()}|{t:.3f}"


def stars(folder) -> set[str]:
    return {s for s in _read(Path(folder) / STARS, []) if isinstance(s, str)}


def set_star(folder, lid: str, on: bool) -> bool:
    have = stars(folder)
    if (lid in have) == on:
        return True
    return _write(Path(folder) / STARS, sorted(have | {lid} if on else have - {lid}))


# ── recent laps ───────────────────────────────────────────────────────────────
def _recent_file() -> Path:
    return config.data_dir() / "recent_laps.json"


def add_recent(path):
    path = str(Path(path).absolute())
    _write(_recent_file(), [path, *(p for p in _read(_recent_file(), []) if p != path)][:RECENT])


def recent() -> list[dict]:
    """The last laps you opened, newest first, as {path, label}. Ones that have moved away are left out."""
    out = []
    for p in _read(_recent_file(), []):
        h = records.lap_header(p) if isinstance(p, str) and os.path.isfile(p) else None
        if h:
            out.append({"path": p, "label": f"{records._fmt(records._number(h.get('lap_time_s')))}  {h.get('track_display') or h.get('track') or ''}  ·  "
                                            f"{h.get('car_display') or h.get('car') or ''}"})
    return out[:RECENT]


# ── deleted laps ──────────────────────────────────────────────────────────────
def bin_dir() -> Path:
    return config.data_dir() / "deleted_laps"


def can_delete(path) -> str | None:
    """Why this file can't be deleted here, or None."""
    name = Path(path).name
    if name.startswith("reference_"):
        return "That's the copy TRACE races you against. Delete the lap itself and the copy follows."
    if not Path(path).is_file():
        return "That file isn't there any more."
    return None


def delete(path, folder, now=None) -> Path:
    """Move a lap to the deleted laps. Returns its place there, for restore()."""
    path, now = Path(path), time.time() if now is None else now
    head = records.lap_header(path) or {}
    base = datetime.fromtimestamp(now).strftime("%Y%m%d_%H%M%S")
    slot, n = bin_dir() / base, 1
    while slot.exists():
        n += 1
        slot = bin_dir() / f"{base}_{n}"
    slot.mkdir(parents=True)
    note = {"from": str(path.absolute()), "folder": str(Path(folder).absolute()), "at": now,
            **{k: head.get(k) for k in ("recorded_at", "track", "car", "track_display", "car_display", "lap_time_s")}}
    try:
        if not _write(slot / "info.json", note):
            raise OSError("couldn't write to TRACE's folder")
        shutil.move(str(path), str(slot / path.name))
    except OSError:
        if path.is_file():                    # nothing was lost: tidy up and say so
            shutil.rmtree(slot, ignore_errors=True)
        raise
    _best_left(folder, path.parent, head)
    return slot


def _slot_file(slot):
    return next((f for f in Path(slot).glob("*.json") if f.name != "info.json"), None)


def deleted(now=None) -> list[dict]:
    """What is waiting, newest first: {slot, label, days} (days left)."""
    now, out = time.time() if now is None else now, []
    for slot in bin_dir().glob("*") if bin_dir().is_dir() else []:
        info = _read(slot / "info.json", {})
        if _slot_file(slot) is None or not isinstance(info.get("at"), (int, float)):
            continue
        out.append({"slot": slot, "at": info["at"], "days": max(0, KEEP_DAYS - int((now - info["at"]) // 86400)),
                    "label": f"{records._fmt(records._number(info.get('lap_time_s')))}  {info.get('track_display') or info.get('track') or ''}  ·  "
                             f"{info.get('car_display') or info.get('car') or ''}"})
    return sorted(out, key=lambda e: e["at"], reverse=True)


def restore(slot) -> Path:
    """Put a deleted lap back where it was. A file that has taken its name since is never overwritten."""
    slot = Path(slot)
    info, src = _read(slot / "info.json", {}), _slot_file(slot)
    if src is None or not info.get("from"):
        raise OSError("that lap isn't there any more")
    dest, n = Path(info["from"]), 1
    while dest.exists():
        n += 1
        dest = Path(info["from"]).with_name(f"{Path(info['from']).stem}_{n}.json")
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(src), str(dest))
    shutil.rmtree(slot, ignore_errors=True)
    _best_back(dest)
    return dest


def purge(now=None) -> int:
    """Really delete what has waited 30 days."""
    now, n = time.time() if now is None else now, 0
    for slot in bin_dir().glob("*") if bin_dir().is_dir() else []:
        at = _read(slot / "info.json", {}).get("at")
        if isinstance(at, (int, float)) and now - at >= KEEP_DAYS * 86400:
            shutil.rmtree(slot, ignore_errors=True)
            n += 1
    return n


# ── the best time and the reference lap ───────────────────────────────────────
def _car_safe(head):
    from ..core import udp
    return udp.sanitize(str(head.get("car") or "unknown"))


def _best_left(folder, track_dir, head):
    """After a delete: if it was the best (or the reference), the best lap that is left takes its place."""
    stamp, car = str(head.get("recorded_at") or ""), _car_safe(head)
    book, ref = Path(track_dir) / "personal_bests.json", Path(track_dir) / f"reference_{car}.json"
    bests = _read(book, {})
    was_best = bool(stamp) and (bests.get(car) or {}).get("recorded_at") == stamp
    ref_head = records.lap_header(ref) or {}
    was_ref = bool(stamp) and ref_head.get("recorded_at") == stamp
    if not (was_best or was_ref):
        return
    left = [(t, f, h) for f in Path(track_dir).glob("*.json") if not f.name.startswith("reference_")
            for h in [records.lap_header(f)] if h and not h.get("incomplete") and _car_safe(h) == car and leaderboard.is_current_era(h)
            for t in [records._number(h.get("lap_time_s"))] if t > 0]
    best = min(left, key=lambda e: e[0], default=None)
    if was_best:
        bests.pop(car, None)
        if best:
            bests[car] = _entry(best[2])
        _write(book, bests)
    if was_ref:
        if best:
            _copy(best[1], ref)
        else:
            ref.unlink(missing_ok=True)


def _entry(h):
    return {"lap_time_s": round(records._number(h.get("lap_time_s")), 3), "car_display": h.get("car_display") or h.get("car"),
            "recorded_at": h.get("recorded_at"), "physics_era": h.get("physics_era") or leaderboard.PHYSICS_ERA}


def _copy(src, dest):
    tmp = dest.with_name(dest.name + ".tmp")
    try:
        shutil.copyfile(src, tmp)
        os.replace(tmp, dest)
    except OSError:
        tmp.unlink(missing_ok=True)


def _best_back(path):
    h = records.lap_header(path) or {}
    t = records._number(h.get("lap_time_s"))
    if h.get("incomplete") or t <= 0 or not leaderboard.is_current_era(h):
        return
    car = _car_safe(h)
    book, ref = path.parent / "personal_bests.json", path.parent / f"reference_{car}.json"
    bests = _read(book, {})
    now = bests.get(car) or {}
    if not now.get("lap_time_s") or not leaderboard.is_current_era(now) or t < records._number(now.get("lap_time_s")):
        bests[car] = _entry(h)
        _write(book, bests)
    rh = records.lap_header(ref) or {}
    if not rh or not leaderboard.is_current_era(rh) or t < records._number(rh.get("lap_time_s")):
        _copy(path, ref)
