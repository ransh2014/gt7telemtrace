"""PC and Android are the same app. These tests fail when something is added on one side only.

A new desktop module has to be listed here: either with the Kotlin file that does the same job, or in PC_ONLY with the
reason a phone can't do it.
"""
import gzip
import json
import re
import sys
from pathlib import Path

import pytest
from test_android_ports import _json_diff

from gt7telem import moved

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "gt7telem"
APP = ROOT / "android" / "app" / "src" / "main" / "kotlin" / "app" / "trace"
TEL = ROOT / "android" / "telemetry" / "src" / "main" / "kotlin" / "app" / "trace" / "telemetry"

PC_ONLY = {
    "cli": "a command line", "tui": "a terminal", "headless": "runs on a server with no screen", "videosync": "needs ffmpeg", "video_ui": "needs ffmpeg",
    "raceeng/voice_out": "Windows and Piper voices; the phone uses its own (RaceEngineer.kt)", "raceeng/inputs": "keyboard hooks and Windows controllers; the phone gets key events",
    "llm": "the TRACE AI edition does this on Android", "llm_ui": "the TRACE AI edition does this on Android", "token_encryption": "Android keeps its own app storage private",
    "filedrop": "a phone has no desktop to drag files from", "uiscroll": "tkinter helper", "lazyimport": "Python imports", "moved": "old Python import names", "core/samplelog": "packs Python dicts", "theme": "tkinter; Theme.kt has the colours", "webui_fonts": "baked into the assets", "add_car": "maintainer script", "add_track": "maintainer script",
}
SAME = {
    "analysis_tools": "AnalysisTools", "analytics": "Alerts", "auth": "Leaderboard", "backup": "Backups", "backup_ui": "BackupUi", "cars": "NameDb", "chassis_events": "ChassisEvents",
    "coach": "Coach", "config": "LiveController", "consistency": "RaceCharts", "corners": "Corners", "dashboard": "LiveScreen", "driver_dna": "DriverDna", "driver_level": "DriverLevel",
    "driver_ui": "GarageUi", "dyno": "Dyno", "dyno_compare": "DynoCompare", "engineer": "Engineer", "engineer_panel": "RaceEngineerUi", "engineer_setup": "EngineerSetupUi", "extras_ui": "ExtrasUi", "garage": "Garage",
    "garage_ui": "GarageUi", "ghost": "Ghost", "groups": "Groups", "habits": "Habits", "keepawake": "LiveController", "labels": "LiveScreen", "lap_analyst": "LapScreen", "lap_charts": "LapCharts",
    "lapbook": "LapBook", "lapclean": "LapClean", "launcher": "Launcher", "leaderboard": "Leaderboard", "metrics_server": "Alerts", "motec": "Motec", "notify": "Alerts", "overlay_page": "WebUiServer",
    "planner": "Planner", "planner_ui": "RaceEngineerUi", "qr": "QrCode", "race_analyst": "RaceScreen", "race_charts": "RaceCharts", "race_screen": "RaceEngineerUi", "records": "LapIndex",
    "replay3d": "ReplayHtml", "review_ui": "ReviewUi", "reviews": "Reviews", "setup_advisor": "SetupAdvisor", "setup_lab": "SetupLab", "setup_lab_ui": "SetupLabUi", "screenshot": "ExtrasUi", "share_card": "ShareCard",
    "sharelink": "ShareLap", "sounds": "ShiftBeep", "theoretical": "Corners", "trackdetect": "TrackDetect", "data/trackshape": "TrackShape", "tracks": "NameDb", "udp": "TelemetryClient", "units": "Units", "updates": "Versions", "validate": "Validate", "voice": "Alerts", "webui_auth": "WebAuth",
    "webui_login": "WebUiServer", "webui_page": "WebUiServer", "webui_server": "WebUiServer", "core/actions": "ReferenceLap", "core/charts": "LapCharts", "core/figspec": "Chart", "core/live": "LiveController",
    "core/recorder": "Recorder", "core/registry": "LapScreen",
    "analysis/cheatsheet": "CheatSheet", "analysis/shame": "Shame", "core/demo": "DemoLaps", "laps/challenge": "Challenge", "laps/money": "Money", "laps/weekly": "Weekly", "look/poster": "PaddockArt",
    "core/timed": "TimedRace", "raceeng/commentator": "Commentator", "windows/paddock_ui": "PaddockUi",
    "raceeng/controller": "RaceEngineer", "raceeng/corner_talk": "RaceEngineer", "raceeng/data": "LiveEngineer", "raceeng/drive": "Drive", "raceeng/extras": "Extras", "raceeng/live": "LiveEngineer",
    "raceeng/model": "LiveEngineer", "raceeng/mood": "Mood", "raceeng/personality": "Personality", "raceeng/phrases": "Phrases", "raceeng/pits": "LiveEngineer", "raceeng/planner": "RaceEngineerUi",
    "raceeng/practice": "RaceEngineerUi", "raceeng/radio": "Radio", "raceeng/report": "RaceEngineerUi", "raceeng/rng": "RaceEngineerUi", "raceeng/voice_in": "RaceEngineer",
}


def kotlin(name):
    return (APP / f"{name}.kt").read_text(encoding="utf-8")


def test_every_desktop_module_has_a_phone_side_or_a_reason():
    short = {new.removeprefix("gt7telem.").replace(".", "/"): old.removeprefix("gt7telem.") for old, new in moved.MOVED.items()}      # named without their folder above
    mods = {short.get(m := p.relative_to(SRC).with_suffix("").as_posix(), m) for p in SRC.rglob("*.py") if p.stem not in ("__init__", "__main__") and "tui" not in p.relative_to(SRC).parts}
    unknown = sorted(mods - set(SAME) - set(PC_ONLY))
    assert not unknown, f"add these to the Android app, or to PC_ONLY with the reason it can't be done there: {unknown}"
    files = {p.stem for p in (ROOT / "android").rglob("*.kt")}
    assert sorted(m for m, k in SAME.items() if k not in files) == []
    assert not set(SAME) & set(PC_ONLY)


def test_same_buttons_flash_actions_and_switches():
    from gt7telem.windows import engineer_panel, engineer_setup
    ui, setup = kotlin("RaceEngineerUi"), kotlin("EngineerSetupUi")
    for _group, items in engineer_panel.GROUPS:
        for text, cmd in items:
            assert f'"{text}" to "{cmd}"' in ui, (text, cmd)
    for text, cmd in engineer_setup.ACTIONS:
        assert f'"{text}" to "{cmd}"' in setup, text
    for key, text in engineer_setup.SWITCHES:
        assert f'"{key}" to {json.dumps(text)}' in setup, key
    for tab in ("FLASHES", "COACHING", "VOICE", "LINES", "SWITCHES"):
        assert f'"{tab}"' in setup
    for _text, key in engineer_setup.STYLE_NAMES:
        assert f'"{key}"' in setup


def test_same_settings():
    """Every engineer setting of the PC is read on the phone, with the same on/off default. The race rules have older names there."""
    from gt7telem import config
    code = "\n".join(p.read_text(encoding="utf-8") for p in APP.glob("*.kt"))
    renamed = {"ENGINEER_TYRE_WEAR", "ENGINEER_COMPOUND", "ENGINEER_PIT_LOSS_S", "ENGINEER_REFUEL_RATE", "ENGINEER_TYRE_CHANGE_S", "ENGINEER_LEARN_PITS", "ENGINEER_MANDATORY_STOPS",
               "ENGINEER_REQUIRED", "ENGINEER_RACE_MINUTES", "ENGINEER_CHATTINESS", "ENGINEER_FLASH_2", "ENGINEER_FLASH_3", "ENGINEER_FLASH_4", "ENGINEER_FLASH_5"}
    for key, default in config._DEFAULTS.items():
        if not key.startswith(("ENGINEER_", "REVIEW_")) or key in renamed:
            continue
        assert f'"{key}"' in code, f"{key} is not used on Android"
        if isinstance(default, bool):
            reads = re.findall(rf'flag\("{key}"(, false)?\)', code)
            assert all(bool(r) != default for r in reads), f"{key} has another default on Android"


def test_same_track_shapes():
    """One file, under a name Android doesn't unpack by itself."""
    assert (SRC / "data" / "track_shapes.json.gz").read_bytes() == (ROOT / "android/app/src/main/assets/track_shapes.bin").read_bytes()


def test_same_cheer_and_same_words():
    """The crowd is one file, and the MORE page says the same as the MORE window."""
    from gt7telem.sound import sounds
    assert sounds.CHEER.read_bytes() == (ROOT / "android/app/src/main/assets/cheer.wav").read_bytes()
    pc, phone = (SRC / "windows" / "extras_ui.py").read_text(encoding="utf-8"), kotlin("ExtrasUi")
    for text in ("Show mph and °F", "Beep when it's time to change gear", "Only count laps that stayed on the road", "I'm watching a replay", "Each car keeps its own number."):
        assert text in pc and text in phone, text


def test_same_alert_voices():
    from gt7telem.sound import voice
    kt = kotlin("Alerts")
    for p in voice.PERSONAS.values():
        for text in p.values():
            assert text == "" or json.dumps(text.replace("{laps:.1f}", "{laps}")) in kt, text


def test_overlay_builder_is_the_same_page(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "tools"))
    gen = pytest.importorskip("gen_android_webui")
    assert gen.OUT_BUILDER.read_text(encoding="utf-8") == gen.render_builder(), "run  python tools/gen_android_webui.py"


def test_phone_fixtures_match_the_python_code(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "tools"))
    sys.modules.pop("gen_phone_fixtures", None)
    gen = pytest.importorskip("gen_phone_fixtures")
    saved = json.loads(gzip.decompress(gen.OUT.read_bytes()))
    now = json.loads(json.dumps(gen.build(), default=float))
    for side in (saved, now):
        for m in side["tools"]["motec"]:
            m.pop("b64")                       # float32 rounding may differ between machines; the Kotlin test checks every byte
    problems = _json_diff(saved, now, "$")
    assert not problems, "phone.json.gz is stale: run  python tools/gen_phone_fixtures.py  (" + "; ".join(problems[:5]) + ")"


def test_paddock_is_the_same(monkeypatch):
    """Same demo laps, colours, commentary and answers as the PC."""
    from gt7telem.analysis import shame
    from gt7telem.look import theme
    from gt7telem.raceeng.commentator import SAY
    assert (SRC / "data" / "demo_laps.json.gz").read_bytes() == (ROOT / "android/app/src/main/assets/demo_laps.bin").read_bytes()
    colours = kotlin("Theme")
    for name, shades in theme.ACCENTS.items():
        assert f'"{name}" to Triple({", ".join("0xFF" + c[1:] for c in shades)})' in colours, name
    said = (TEL / "Commentator.kt").read_text(encoding="utf-8")
    for lines in SAY.values():
        for text in lines:
            assert json.dumps(text) in said, text
    for total, km in ((1, 1.0), (1, 5.0), (1, 20.0), (1, 90.0), (0, 5.0), (0, 0.0)):
        assert f'"{shame.verdict({"km": km, "total": total, "every_km": km / total if total else None})}"' in (TEL / "Shame.kt").read_text(encoding="utf-8")
    monkeypatch.syspath_prepend(str(ROOT / "tools"))
    sys.modules.pop("gen_paddock_fixtures", None)
    gen = pytest.importorskip("gen_paddock_fixtures")
    saved, now = json.loads(gzip.decompress(gen.OUT.read_bytes())), json.loads(json.dumps(gen.build()))
    for side in (saved, now):
        side["challenge"].pop("file")          # gzip may pack differently on another machine; the Kotlin test opens it
    problems = _json_diff(saved, now, "$")
    assert not problems, "paddock.json.gz is stale: run  python tools/gen_paddock_fixtures.py  (" + "; ".join(problems[:5]) + ")"
