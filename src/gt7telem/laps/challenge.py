"""challenge.py: send a friend your lap as a small file, and chase a lap (a friend's, or a replay you recorded) with the live DELTA."""
from __future__ import annotations

import gzip
import json
import math
import zlib
from datetime import datetime
from pathlib import Path

from .. import config
from ..core.udp import sanitize
from ..online import leaderboard
from .records import lap_header

EXT = ".tracelap"
FOLDER = "challenges"                    # subfolder of a track's folder; never counted as your laps
KIND = "trace-challenge"
MAX_FILE, MAX_OPEN = 4_000_000, 40_000_000        # bytes, packed and unpacked: a lap is far smaller
MAX_SAMPLES = 60_000
NAME_LEN = 24
# only what chasing and the Lap Analyst need: nothing about the sender but the name they typed
KEEP = ("t", "track_position", "world_x", "world_y", "world_z", "speed_kmh", "throttle", "brake", "steering", "gear", "rpm", "max_rpm", "heading",
        "vel_x", "vel_y", "vel_z", "ang_x", "ang_y", "ang_z", "lap_number")
HEAD = ("track", "car", "track_display", "car_display")


def clean_name(text) -> str:
    return " ".join("".join(c for c in str(text or "") if c.isprintable()).split())[:NAME_LEN]


def _num(v) -> float:
    v = float(v)
    if not math.isfinite(v):
        raise ValueError("not a number")
    return round(v, 4)


def pack(path, who: str) -> bytes:
    """The challenge file for one saved lap."""
    data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if data.get("replay") or data.get("challenge"):
        raise ValueError("That lap isn't yours. Pick one you drove.")
    if data.get("incomplete"):
        raise ValueError("That lap isn't complete.")
    samples = [s for s in data.get("samples") or [] if isinstance(s, dict)]
    out = {"kind": KIND, "version": 1, "from": clean_name(who) or "A friend", "lap_time_s": _num(data["lap_time_s"]), "recorded_at": str(data.get("recorded_at") or "")[:15],
           "physics_era": str(data.get("physics_era") or ""), "gear_ratios": [_num(g) for g in data.get("gear_ratios") or []][:12],
           **{k: str(data.get(k) or "")[:120] for k in HEAD}, "samples": {k: [_num(s.get(k) or 0) for s in samples] for k in KEEP}}
    return gzip.compress(json.dumps(out, separators=(",", ":")).encode("utf-8"), 9, mtime=0)


def unpack(raw: bytes) -> dict:
    """A lap in TRACE's own form, or ValueError with a sentence to show. The file comes from someone else: nothing in it is trusted."""
    bad = ValueError("That isn't a TRACE challenge file.")
    if len(raw) > MAX_FILE:
        raise bad
    try:
        z = zlib.decompressobj(31)
        text = z.decompress(raw, MAX_OPEN)
        if z.unconsumed_tail or not z.eof:
            raise bad
        d = json.loads(text)
        if not isinstance(d, dict) or d.get("kind") != KIND:
            raise bad
        cols = {k: [_num(v) for v in d["samples"][k]] for k in KEEP}
        n = len(cols["t"])
        if not 50 <= n <= MAX_SAMPLES or any(len(c) != n for c in cols.values()):
            raise bad
        lap_s = _num(d["lap_time_s"])
        if not 5 < lap_s < 7200:
            raise bad
        ratios = [_num(g) for g in d.get("gear_ratios") or []][:12]
    except (zlib.error, KeyError, TypeError, ValueError, AttributeError, RecursionError):
        raise bad from None
    for k in ("gear", "lap_number", "max_rpm"):
        cols[k] = [int(v) for v in cols[k]]
    head = {k: "".join(c for c in str(d.get(k) or "") if c.isprintable())[:120] for k in HEAD}
    head["track_display"] = head["track_display"] or head["track"] or "Unknown track"
    head["car_display"] = head["car_display"] or head["car"] or "Unknown car"
    return {"recorded_at": datetime.now().strftime("%Y%m%d_%H%M%S"), "track": sanitize(head["track_display"]), "car": head["car_display"],
            "track_display": head["track_display"], "car_display": head["car_display"], "lap_time_s": round(lap_s, 3), "lap_distance_m": round(max(cols["track_position"]), 1),
            "total_samples": n, "incomplete": False, "physics_era": "".join(c for c in str(d.get("physics_era") or "") if c.isalnum() or c == ".")[:8],
            "challenge": clean_name(d.get("from")) or "A friend", "gear_ratios": ratios, "samples": [dict(zip(KEEP, row)) for row in zip(*(cols[k] for k in KEEP))]}


def receive(path, folder) -> Path:
    """Read a friend's file and keep the lap in <track>/challenges. Returns where it went."""
    p = Path(path)
    if p.stat().st_size > MAX_FILE:
        raise ValueError("That isn't a TRACE challenge file.")
    lap = unpack(p.read_bytes())
    dest = Path(folder) / lap["track"] / FOLDER
    dest.mkdir(parents=True, exist_ok=True)
    out = dest / f"{sanitize(lap['challenge'])}_{lap['recorded_at']}.json"
    out.write_text(json.dumps(lap, separators=(",", ":")), encoding="utf-8")
    return out


def targets(folder) -> list[dict]:
    """Laps to chase: recorded replays and friends' challenges, newest first."""
    out = []
    for sub, who in (("replays", "Replay"), (FOLDER, "")):
        for f in Path(folder).glob(f"*/{sub}/*.json") if folder else []:
            h = lap_header(f)
            try:
                t = float(h.get("lap_time_s") or 0) if h else 0.0
            except (TypeError, ValueError):
                t = 0.0
            if t > 0:
                out.append({"path": str(f), "who": who or clean_name(h.get("challenge")) or "A friend", "time_s": t, "at": str(h.get("recorded_at") or ""),
                            "track": str(h.get("track_display") or h.get("track") or ""), "car": str(h.get("car_display") or h.get("car") or ""),
                            "current_era": leaderboard.is_current_era(h)})
    return sorted(out, key=lambda r: r["at"], reverse=True)


# ── the lap you are chasing now ──────────────────────────────────────────────────────────────────
def chase(target: dict | None) -> None:
    now = {k: target[k] for k in ("path", "who", "time_s", "track", "car")} if target else {}
    config.CHASE = now
    config.save(CHASE=now)


def chasing(track: str | None = None) -> dict | None:
    """The target, when there is one and it still exists. With `track`: only when it was driven there."""
    c = config.CHASE
    if not isinstance(c, dict) or not c.get("path") or (track is not None and sanitize(str(c.get("track") or "")) != sanitize(track or "")):
        return None
    return c if Path(c["path"]).is_file() else None


def result(lap_s: float, c: dict) -> str:
    """What to say after a lap."""
    gap = float(c["time_s"]) - lap_s
    who = "the replay" if c["who"] == "Replay" else c["who"]
    if abs(gap) < 0.0005:
        return f"Exactly the same time as {who}!"
    return f"You beat {who} by {gap:.3f} s!" if gap > 0 else f"{-gap:.3f} s off {who}."
