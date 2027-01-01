"""Glue between a front end and the engineer. Everything slow (planning, loading recorded races, speaking) happens on
its own threads, so posting a snapshot from the UI never blocks."""

from __future__ import annotations

import importlib
import json
import queue
import threading
import time
from pathlib import Path

from .. import config
from ..core import udp as telem
from ..data import trackshape
from . import data as D
from . import drive as DR
from . import personality
from . import radio as R
from .corner_talk import corner_fn
from .extras import FLASH_CHOICES, FLASH_DEFAULTS, Extras
from .live import QUESTIONS, Engineer, Setup
from .pits import PitStore
from .voice_in import Listener
from .voice_out import Speaker

MAX_RACE_FILES = 6
SETTINGS_EVERY_S = 2.0       # how soon a switch in the setup window takes effect


def setup_from_config() -> Setup:
    cfg = config.load()
    wear = str(cfg.get("ENGINEER_TYRE_WEAR", "ask")).lower()
    req = tuple(c.strip().title() for c in str(cfg.get("ENGINEER_REQUIRED", "")).split(",") if c.strip())
    return Setup(minutes=float(cfg.get("ENGINEER_RACE_MINUTES", 0) or 0),
                 tyre_wear={"on": True, "off": False}.get(wear),
                 compound=str(cfg.get("ENGINEER_COMPOUND", "Medium")).strip().title() or "Medium",
                 pit_loss_s=float(cfg.get("ENGINEER_PIT_LOSS_S", 20)),
                 refuel_rate=float(cfg.get("ENGINEER_REFUEL_RATE", 10)),
                 tyre_change_s=float(cfg.get("ENGINEER_TYRE_CHANGE_S", 4)),
                 mandatory_stops=int(cfg.get("ENGINEER_MANDATORY_STOPS", 0)),
                 required=req, chattiness=str(cfg.get("ENGINEER_CHATTINESS", "normal")))


def apply_extras(extras: Extras, cfg: dict):
    for name, key in (("flash", "ENGINEER_FLASH"), ("pit", "ENGINEER_PIT_HELPER"), ("push", "ENGINEER_PUSH"),
                      ("delta", "ENGINEER_DELTA"), ("heads_up", "ENGINEER_HEADS_UP")):
        extras.on[name] = bool(cfg.get(key, True))
    for n, default in FLASH_DEFAULTS.items():
        does = cfg.get(f"ENGINEER_FLASH_{n}", default)
        extras.flash_does[n] = does if does in FLASH_CHOICES else default


def lines_file() -> Path:
    return config.data_dir() / "engineer_lines.json"


def apply_drive(drive, cfg: dict):
    for name, key, default in (("quali", "ENGINEER_QUALI", False), ("overtakes", "ENGINEER_OVERTAKES", True), ("tyre_life", "ENGINEER_TYRE_LIFE", True),
                               ("mistakes", "ENGINEER_MISTAKES", True), ("endurance", "ENGINEER_ENDURANCE", True)):
        drive.on[name] = bool(cfg.get(key, default))
    drive.mood.on = bool(cfg.get("ENGINEER_MOOD", True))
    drive.set_turn(max(0, int(cfg.get("ENGINEER_TRAIN_TURN", 0) or 0)))
    drive.set_target(max(0.0, float(cfg.get("ENGINEER_TARGET_S", 0.0) or 0.0)))


def compounds_path(race_file: Path) -> Path:
    return race_file.with_suffix(".compounds")


def read_compounds(race_file: Path) -> list:
    try:
        with open(compounds_path(race_file), encoding="utf-8") as f:
            return [str(c) for c in json.load(f)]
    except Exception:
        return []


def write_compounds(race_file: Path, compounds: list):
    with open(compounds_path(race_file), "w", encoding="utf-8") as f:
        json.dump(list(compounds), f)


def race_files(laps_folder, track: str, car: str) -> list:
    """Newest recorded races for this car and track."""
    folder = Path(laps_folder) / telem.sanitize(track) / "races"
    if not track or not folder.is_dir():
        return []
    files = sorted(folder.glob(f"race_{telem.sanitize(car or 'unknown')}_*.json"), reverse=True)
    return files[:MAX_RACE_FILES]


def load_history(files, default_compound="Medium") -> list:
    laps = []
    for f in files:
        try:
            laps += [lp.as_dict() for lp in D.load_race_file(f, read_compounds(Path(f)) or [default_compound])]
        except Exception:
            continue
    return laps


def pit_file() -> PitStore:
    return PitStore(config.data_dir() / "pit_stops.json")


class Controller:
    def __init__(self, setup=None, speaker=None, listener=None, voice_enabled=lambda: True, log=lambda _m: None,
                 clock=time.monotonic, pressed=None, pit_store=None):
        self.engineer = Engineer(setup or setup_from_config(), corner_fn=corner_fn)
        self.extras = Extras(self.engineer)
        self.drive = DR.Drive(self.engineer, self.extras)
        self._rules = None if setup else self.engineer.setup      # from the settings file, and kept up with it
        self._words = None
        self._lap_seen = self._layout = None
        self._settings_at = None
        self.speaker = speaker or Speaker(config.data_dir() / "voices")
        self.listener = listener or Listener(self.command)
        self.voice_enabled, self.log, self.clock = voice_enabled, log, clock
        self.pressed = pressed                      # inputs.Pressed, or None for no keys / controller
        self._q: queue.Queue = queue.Queue(maxsize=600)
        self._history_key = None
        self.pit_store = pit_store or pit_file()
        self.shown = {"text": "", "until": 0.0, "priority": R.INFO}
        self.racing = False
        self._last_d: dict = {}
        self._debrief_logged = False
        self._thread = threading.Thread(target=self._work, daemon=True)
        self._thread.start()

    # -- called from the front end --------------------------------------------------------------
    def post(self, d: dict, laps_folder="", track="", car=""):
        self._put(("frame", d, (str(laps_folder), track, car)))

    def command(self, cmd: str):
        """any of live.QUESTIONS / repeat / mute / unmute / yes / no / pitted / talk"""
        if cmd == "talk":
            self.listener.listen()
        else:
            self._put(("cmd", cmd, None))

    def state(self) -> dict:
        e, now = self.engineer, self.clock()
        return {"text": self.shown["text"] if now < self.shown["until"] else "",
                "urgent": self.shown["priority"] <= R.PIT, "box": e.box_lap, "lap": e.lap, "racing": self.racing,
                "target": e.saving, "muted": e.radio.muted, "service": e.service() if e.box_lap else "",
                "ask_wear": self.racing and e.wear is None, "debrief": e.debrief,
                "tyre_sets": e.tyre_sets, "over": e.finished and e.timed(),
                **self._numbers()}

    def test_voice(self, text: str, name="", speed=1.0, volume=1.0):
        """From the setup window: heard at once, even when voice alerts are off."""
        self.speaker.preview(text, name, speed, volume)

    def announce(self, text: str):
        """Say something of your own when the radio is free (the lap review); it never cuts in on a call."""
        self._put(("say", text, None))

    def flash_state(self) -> dict:
        """For the setup window: are the high beams on, how many flashes were seen last."""
        x = self.extras
        return {"on": x.beam_on, "now": x.flashes, "last": x.last_flashes}

    @property
    def talking(self) -> bool:
        return self.speaker.speaking or self.clock() < self.engineer.radio.busy_until

    def _numbers(self) -> dict:
        """For the race screen."""
        e = self.engineer
        try:
            burn = e.fuel_per_lap()
            return {"laps_left": e.laps_left() if e.lap else None, "fuel_laps": e.fuel / burn if e.fuel_on and burn > 0 else None,
                    "delta": self.extras.delta, "last_call": e.radio.last.text if e.radio.last else ""}
        except Exception:                 # the worker is changing them right now: next time
            return {"laps_left": None, "fuel_laps": None, "delta": None, "last_call": ""}

    def close(self):
        self._put(("stop", None, None))
        self._thread.join(timeout=10)
        self.speaker.close()
        self.listener.close()

    def _put(self, item):
        try:
            self._q.put_nowait(item)
        except queue.Full:
            pass                      # the worker is behind: losing a frame is harmless

    # -- worker ---------------------------------------------------------------------------------
    def _work(self):
        while True:
            try:
                kind, value, extra = self._q.get(timeout=0.1)
            except queue.Empty:
                kind = None
            try:
                if kind == "stop":
                    return
                if kind == "frame":
                    self._frame(value, extra)
                elif kind == "cmd":
                    self._command(value)
                elif kind == "say":
                    self.engineer.now = self.clock()
                    self.engineer.raw_call(value, R.COACH, "review", 20.0)
                for action in (self.pressed.poll() if self.pressed else ()):
                    if action == "talk":
                        self.listener.listen()
                    else:
                        self._command(action)
                self._speak()
            except Exception as ex:          # the engineer must never take the Dashboard down
                self.log(f"Race engineer error: {ex!r}")

    def _frame(self, d, where):
        folder, track, car = where
        if where != self._history_key and track:
            self._history_key = where
            if not self.engineer.lap:           # the track was put right in the middle of a race: keep what is known about it
                self.extras.reset()
                self.drive.reset()
            learn = config.load().get("ENGINEER_LEARN_PITS", True)
            self.engineer.learned = self.pit_store.learned(track) if learn else {}
            self.engineer.history = load_history(race_files(folder, track, car), self.engineer.setup.compound)
        if not self._last_d:
            importlib.import_module("pandas")      # now, not at the first corner it has to talk about
        self._last_d = d
        now = self.clock()
        if self._settings_at is None or now - self._settings_at >= SETTINGS_EVERY_S:
            self._settings_at = now
            self._settings(config.load())
        self.engineer.feed(d, now)
        self.extras.feed(d, now)
        self.drive.feed(d, now)
        while self.extras.commands:
            self._command(self.extras.commands.pop(0))
        while self.engineer.measured:
            got = self.engineer.measured.pop(0)
            if config.load().get("ENGINEER_LEARN_PITS", True):
                self.pit_store.add(track, got)
        self.racing = self.engineer.lap > 0 and not self.engineer.finished
        if self.engineer.debrief and not self._debrief_logged:
            self._debrief_logged = True
            self.log(self.engineer.debrief)
        elif not self.engineer.debrief:
            self._debrief_logged = False

    def _race_rules(self, new: Setup):
        """The Strategy Planner saved something: use it from now on."""
        e = self.engineer
        self._rules = e.setup = new
        if not self.drive.mood.left:
            e.radio.chattiness = new.chattiness
        if not e.lap:                       # still before the start
            e.wear, e.compound, e.used = new.tyre_wear, new.compound, {new.compound}
        elif not e.finished:
            e.now = self.clock()
            e.replan(force=True)

    def _settings(self, cfg):
        if self._rules is not None:
            new = setup_from_config()
            if new != self._rules:
                self._race_rules(new)
        apply_extras(self.extras, cfg)
        apply_drive(self.drive, cfg)
        try:
            stamp = lines_file().stat().st_mtime_ns
        except OSError:
            stamp = 0
        words = (str(cfg.get("ENGINEER_PERSONALITY", "standard")), stamp)
        if words != self._words:
            self._words = words
            self.engineer.say.table, self.extras.say.table = personality.tables(words[0], personality.load_mine(lines_file()) if stamp else {})
        how = (str(cfg.get("ENGINEER_VOICE", "")), float(cfg.get("ENGINEER_VOICE_SPEED", 1.0)), float(cfg.get("ENGINEER_VOICE_VOLUME", 1.0)))
        if hasattr(self.speaker, "set_voice"):
            self.speaker.set_voice(*how)

    def _command(self, cmd):
        e = self.engineer
        e.now = self.clock()
        if cmd in QUESTIONS:
            e.answer(cmd)
        elif cmd in DR.QUESTIONS or cmd in DR.COMMANDS:
            self.drive.answer(cmd)
        elif cmd == "repeat":
            e.radio.repeat(e.now)
        elif cmd in ("mute", "unmute"):
            e.radio.muted = (not e.radio.muted) if cmd == "mute" else False
            self.log("Race engineer muted" if e.radio.muted else "Race engineer unmuted")
        elif cmd in ("yes", "no") and e.wear is None:
            e.set_wear(cmd == "yes")
        elif cmd == "pitted" and e.lap:
            e.pitted(manual=True)
        elif cmd == "boxing":
            e.boxing()
        elif cmd == "new_tyres":
            e.new_tyres()

    def _named(self, text):
        """Corners by their own names, once a full lap has shown which layout this is."""
        best = self.engineer.best_samples or self.extras.best_samples
        if best is not None and best is not self._lap_seen:
            self._lap_seen = best
            self._layout = trackshape.layout_of([s.get("world_x") or 0.0 for s in best], [s.get("world_z") or 0.0 for s in best])
        return trackshape.with_names(text, self._layout)

    def _speak(self):
        call = self.engineer.tick(self.clock(), self._last_d, speaking=self.speaker.speaking)
        if call is None:
            return
        call.text = self._named(call.text)
        self.shown = {"text": call.text, "until": self.clock() + 8.0, "priority": call.priority}
        self.log(f"Engineer: {call.text}")
        if not self.engineer.radio.muted and self.voice_enabled():
            self.speaker.say(call.text)
