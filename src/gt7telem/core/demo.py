"""demo.py: TRACE without a console. Plays two real laps through the same path live packets take.

While it runs, laps, settings and everything else are saved in a temporary folder and nothing is shared or uploaded; your own laps and settings stay as they are."""
from __future__ import annotations

import gzip
import json
import shutil
import tempfile
import threading
import time
from pathlib import Path

from .. import config
from . import udp

FILE = Path(__file__).resolve().parents[1] / "data" / "demo_laps.json.gz"
HZ = 30
# switched for the demo only, never written to settings.json
SWITCHES = {"ANALYTICS_ENABLED": False, "GHOST_ENABLED": False, "AUTO_LAP_ENABLED": True, "METRICS_ENABLED": False, "WEBUI_ENABLED": False, "CHASE": {}, "GOAL_LAPS": 0}
_on: dict | None = None


def laps() -> list[dict]:
    """The two demo laps in TRACE's own form, the quicker one first."""
    d = json.loads(gzip.decompress(FILE.read_bytes()))
    out = []
    for lap in d["laps"]:
        cols = lap["samples"]
        out.append({**d["about"], **{k: v for k, v in lap.items() if k != "samples"}, "samples": [dict(zip(cols, row)) for row in zip(*cols.values())]})
    return out


def active() -> bool:
    return _on is not None


def start() -> list[Path]:
    """Switch to the demo: a temporary laps folder with both laps in it. Returns their files, the quicker one first."""
    global _on
    if _on is not None:
        return _on["files"]
    root = Path(tempfile.mkdtemp(prefix="trace_demo_"))
    folder = root / "laps"
    (root / "data").mkdir()
    files = []
    for lap in laps():
        p = folder / lap["track"] / f"{udp.sanitize(lap['car'])}_{lap['recorded_at']}.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(lap), encoding="utf-8")
        files.append(p)
    _on = {"root": root, "files": files, "stop": threading.Event(), "was": {k: getattr(config, k) for k in config.load() if hasattr(config, k)}}
    config.DEMO_DATA = root / "data"
    config.OVERRIDES = {**SWITCHES, "LAPS_FOLDER": str(folder)}
    for k, v in config.OVERRIDES.items():
        setattr(config, k, v)
    return files


def feed() -> None:
    """Pretend to be the console, lap after lap, until stop()."""
    assert _on is not None
    udp.play(_packets(laps(), _on["stop"]))


def stop() -> None:
    global _on
    if _on is None:
        return
    was, _on = _on, None
    was["stop"].set()
    udp.play(None)
    config.OVERRIDES, config.DEMO_DATA = {}, None
    for k, v in was["was"].items():
        setattr(config, k, v)
    shutil.rmtree(was["root"], ignore_errors=True)


SMOOTH = ("world_x", "world_y", "world_z", "track_position", "speed_kmh", "rpm", "throttle", "brake", "steering", "vel_x", "vel_y", "vel_z")


def _packets(both: list[dict], stop: threading.Event):
    """One snapshot after another at HZ, the slower lap first, so there is something to beat."""
    best = last = 0
    n = 1
    due = time.monotonic()
    while not stop.is_set():
        lap = both[1 - (n - 1) % 2]
        s = lap["samples"]
        end, i, t = float(lap["lap_time_s"]), 0, 0.0
        while t < end:
            while i + 2 < len(s) and s[i + 1]["t"] <= t:
                i += 1
            a, b = s[i], s[i + 1]
            f = min(1.0, max(0.0, (t - a["t"]) / ((b["t"] - a["t"]) or 1.0)))
            d = {**a, **{k: a[k] + (b[k] - a[k]) * f for k in SMOOTH if k in a}}
            d.pop("t")
            d.update(lap_number=n, total_laps=0, current_lap_ms=int(t * 1000), last_lap_ms=last or -1, best_lap_ms=best or -1, paused=False, loading=False, car_on_track=True,
                     in_pit=False, gear_ratios=lap["gear_ratios"], current_position=-1, total_positions=-1)
            yield d
            due += 1.0 / HZ
            if stop.wait(max(0.0, due - time.monotonic())):
                return
            t += 1.0 / HZ
        last = int(round(end * 1000))
        best = min(best or last, last)
        n += 1
