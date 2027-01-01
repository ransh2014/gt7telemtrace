"""headless.py -- run TRACE with no window: the telemetry engine plus the LAN web dashboard, for a server, a Raspberry Pi
or a Docker container.

    gt7telem-serve --ip 192.168.1.20                 # console IP, dashboard on http://<this machine>:8080
    gt7telem-serve --ip 192.168.1.20 --local-only    # only this machine may open the dashboard

It records laps, speaks nothing (a container has no sound card), serves the same web dashboard and /overlay page as the
desktop app and, with --forward, copies the raw telemetry to other tools. Other devices need the 6-digit code that is
printed once at start-up. The code goes to this process's own output (a container's `docker logs`) and nowhere else.
Environment variables work too, for Docker: GT7_PS_IP, GT7_WEB_PORT, GT7_FORWARD (comma separated host:port list).
"""

from __future__ import annotations

import argparse
import os
import signal
import sys
import threading

from . import config
from .core import udp
from .core.live import LiveEngine
from .core.recorder import Hooks
from .raceeng.controller import Controller
from .web import webui_server

POLL_S = 0.1


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="gt7telem-serve", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ip", default=os.environ.get("GT7_PS_IP", ""), help="PlayStation IP (default: settings.json)")
    ap.add_argument("--port", type=int, default=int(os.environ.get("GT7_WEB_PORT", "8080") or 8080),
                    help="dashboard port (default 8080)")
    ap.add_argument("--local-only", action="store_true", help="listen on this machine only (default: whole network)")
    ap.add_argument("--forward", action="append", default=[], metavar="HOST:PORT",
                    help="also send every telemetry packet to HOST:PORT (repeatable)")
    ap.add_argument("--laps-dir", default="", help="where recorded laps are saved (default: ~/TRACE/laps)")
    return ap


def _forward_specs(args) -> list[str]:
    env = [x.strip() for x in os.environ.get("GT7_FORWARD", "").split(",") if x.strip()]
    return list(args.forward) + env


def serve(args, stop: threading.Event | None = None, out=print) -> int:
    stop = stop or threading.Event()
    ip = (args.ip or config.load().get("PS_IP") or "").strip()
    if not ip or ip == "192.168.1.1":
        out("No console IP set. Pass --ip 192.168.x.x (or set GT7_PS_IP) so TRACE knows where to send its heartbeat.")
        return 2
    udp.set_ip(ip)
    for problem in udp.set_forward_targets(_forward_specs(args) or config.load().get("FORWARD_TO", [])):
        out(f"Forwarding skipped: {problem}")
    if not webui_server.start(args.port, "127.0.0.1" if args.local_only else "0.0.0.0", config.load().get("WEBUI_HZ", 30)):
        out(f"Could not start the web dashboard on port {args.port} (port busy, or the 'websockets' package is missing).")
        return 1
    where = "this machine only" if args.local_only else "anyone on this network"
    out(f"TRACE headless: console {ip}, dashboard on port {args.port} ({where}).")
    if not args.local_only:
        out(f"Login code for other devices: {webui_server.code()}  (new every start; it is not written anywhere else)")

    laps_dir = args.laps_dir or str(config.load().get("LAPS_FOLDER") or "")
    hooks_kw = {"log": lambda m: out(m)}
    if laps_dir:
        from pathlib import Path
        hooks_kw["laps_folder"] = lambda: Path(laps_dir)
    hooks = Hooks(track=lambda: str(udp.get("track_name") or ""), car=lambda: str(udp.get("car_name") or ""),
                  rate=lambda: int(config.load().get("SAMPLE_RATE", 30) or 30),
                  auto_lap_enabled=lambda: bool(config.load().get("AUTO_LAP_ENABLED", False)),
                  gear_info=lambda: (list(udp.get("gear_ratios") or []), float(udp.get("tyre_radius_m") or 0.0)),
                  **hooks_kw)
    engine = LiveEngine(hooks, speak=lambda *_a, **_k: None, voice_enabled=lambda: False,
                        ghost_enabled=lambda: bool(config.load().get("GHOST_ENABLED", True)),
                        analytics_enabled=lambda: bool(config.load().get("ANALYTICS_ENABLED", False)),
                        race_engineer=Controller(voice_enabled=lambda: False, log=out)     # text on the web page only
                        if config.load().get("RACE_ENGINEER", True) else None)
    engine.start()
    try:
        while not stop.is_set():
            try:
                res = engine.poll()
                d = udp.get_snapshot()
                if d and res["connected"]:
                    webui_server.update(d, {"connected": True, "strategy": res["strategy"], "delta": res["delta"],
                                            "vs_top": res["gap"], "cur_ms": int(res["cur_elapsed"] * 1000) or None,
                                            "car": d.get("car_name"), "track": d.get("track_name"),
                                            "coach": res["cue"], "engineer": res.get("engineer")})
            except Exception as e:        # one bad frame must not take the service down
                out(f"poll error: {e}")
            stop.wait(POLL_S)
    finally:
        webui_server.stop()
    return 0


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    stop = threading.Event()
    for sig in (signal.SIGINT, getattr(signal, "SIGTERM", None)):
        if sig is not None:
            try:
                signal.signal(sig, lambda *_: stop.set())
            except ValueError:
                pass
    return serve(args, stop)


if __name__ == "__main__":
    sys.exit(main())
