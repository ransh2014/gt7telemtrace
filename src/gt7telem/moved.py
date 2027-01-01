"""Where each module lives now. Before 2.0.0 they all sat in one folder, so older scripts say `import gt7telem.udp`: those names
still work and give you the very same module (gt7telem.core.udp)."""
from __future__ import annotations

import importlib
import importlib.abc
import importlib.util
import sys

FOLDERS = {
    "windows": (
        "backup_ui", "dashboard", "driver_ui", "engineer_panel", "engineer_setup", "extras_ui", "garage_ui",
        "lap_analyst", "planner_ui", "race_analyst", "race_screen", "review_ui", "setup_lab_ui", "video_ui",
    ),
    "analysis": (
        "analysis_tools", "chassis_events", "coach", "consistency", "corners", "driver_dna", "dyno", "dyno_compare",
        "engineer", "lap_charts", "motec", "planner", "race_charts", "replay3d", "reviews", "setup_advisor",
        "setup_lab", "theoretical", "validate", "videosync",
    ),
    "web": (
        "metrics_server", "overlay_page", "qr", "webui_auth", "webui_fonts", "webui_login", "webui_page",
        "webui_server",
    ),
    "look": (
        "filedrop", "labels", "screenshot", "share_card", "theme", "uiscroll", "units",
    ),
    "laps": (
        "backup", "driver_level", "garage", "habits", "lapbook", "lapclean", "records",
    ),
    "online": (
        "analytics", "auth", "ghost", "groups", "leaderboard", "sharelink", "updates",
    ),
    "data": (
        "add_car", "add_track", "cars", "trackdetect", "tracks",
    ),
    "sound": (
        "notify", "sounds", "voice",
    ),
    "ai": (
        "llm", "llm_ui",
    ),
    "core": (
        "keepawake", "lazyimport", "udp",
    ),
}
MOVED = {f"gt7telem.{m}": f"gt7telem.{folder}.{m}" for folder, names in FOLDERS.items() for m in names}


class _OldNames(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    def find_spec(self, name, path=None, target=None):
        return importlib.util.spec_from_loader(name, self) if name in MOVED else None

    def create_module(self, spec):
        module = importlib.import_module(MOVED[spec.name])
        spec.loader_state = module.__spec__          # importing by the old name must not relabel the real module
        return module

    def exec_module(self, module):
        module.__spec__ = module.__spec__.loader_state

    def get_code(self, name):                        # python -m gt7telem.add_car
        return compile(f"import runpy; runpy.run_module({MOVED[name]!r}, run_name='__main__')", name, "exec")


def install():
    if not any(isinstance(f, _OldNames) for f in sys.meta_path):
        sys.meta_path.append(_OldNames())
