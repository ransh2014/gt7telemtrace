"""
gt7telem (TRACE) -- GT7 telemetry capture and lap/race analysis toolkit.

Public data API (re-exported here for convenience):
    get_snapshot, get, get_int, get_float
    set_ip, set_car, set_track, is_connected, wait_for_connection
    get_diagnostics, get_last_error, register_event, reset_lap
    discover_ps_ip
    get_car_name, get_track_name, all_track_names
    load, save, remember_good_ip (settings)

GUI apps (Live Dashboard, Lap Analyst, Race Analyst) are not re-exported
here -- run `gt7telem` from the command line, or import the submodules
directly: gt7telem.windows.dashboard, gt7telem.windows.lap_analyst,
gt7telem.windows.race_analyst. moved.py lists which folder every module is in.
"""
__version__ = "2.0.0"

import os as _os

# numpy's OpenBLAS reserves memory for every CPU core as soon as it loads (about 100 MB on a 4-thread Windows laptop).
# TRACE only does small fits with it, so one thread is enough. Must run before the first numpy import.
_os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

from . import moved as _moved

_moved.install()          # the old module names keep working

from .config import load, remember_good_ip, save  # noqa: E402
from .core.udp import (  # noqa: E402
    discover_ps_ip,
    get,
    get_diagnostics,
    get_float,
    get_int,
    get_last_error,
    get_snapshot,
    is_connected,
    register_event,
    reset_lap,
    set_car,
    set_ip,
    set_track,
    wait_for_connection,
)
from .data.cars import get_car_name  # noqa: E402
from .data.tracks import all_track_names, get_track_name  # noqa: E402

__all__ = [
    "get_snapshot", "get", "get_int", "get_float",
    "set_ip", "set_car", "set_track", "is_connected", "wait_for_connection",
    "get_diagnostics", "get_last_error", "register_event", "reset_lap",
    "discover_ps_ip",
    "get_car_name", "get_track_name", "all_track_names",
    "load", "save", "remember_good_ip",
]


def __getattr__(name):
    """gt7telem.udp and the other old names, for scripts written before the modules had folders."""
    if f"gt7telem.{name}" in _moved.MOVED:
        import importlib
        return importlib.import_module(_moved.MOVED[f"gt7telem.{name}"])
    raise AttributeError(f"module 'gt7telem' has no attribute {name!r}")
