"""voice.py -- spoken Dashboard alerts (fuel low, tyres too hot / cold).

Uses the operating system's own voice, so there is nothing to install and no
network involved:

    Windows   SAPI (System.Speech) through PowerShell
    macOS     `say`
    Linux     `spd-say` or `espeak-ng` / `espeak`, if one is installed

With no voice available (a Linux box with none of those, say) it plays the
same alert sound notify.py uses, so an alert is never silently lost. Speaking
never blocks the caller: the voice runs as a separate process started from a
background thread. Never raises -- a failed alert must not take the Dashboard
down. Muting is config.VOICE_ENABLED, checked by the caller.
"""

import math
import os
import re
import shutil
import subprocess
import sys
import threading

from .. import config
from ..look import units
from . import notify

# ── personas ──────────────────────────────────────────────────────────────────
# Who is talking: the same events (fuel low, hot tyres, coach tips, pit calls) in a different voice. Chosen with
# VOICE_PERSONA in settings.json (read at startup). Only the wording changes; the voice is still the system's own.
PERSONAS = {
    "standard": {"label": "Standard", "lead": "",
                 "fuel": "Fuel low", "fuel_laps": "Fuel low. About {laps:.1f} laps left",
                 "hot": "Tyres overheating", "cold": "Tyres cold"},
    "engineer": {"label": "Race engineer", "lead": "Radio check. ",
                 "fuel": "Engineer here. Fuel is getting low, start saving",
                 "fuel_laps": "Engineer here. Fuel is getting low, about {laps:.1f} laps in the tank",
                 "hot": "Engineer here. Tyres are overheating, ease off the slides", "cold": "Engineer here. Tyres are cold, build the temperature"},
    "coach": {"label": "Friendly coach", "lead": "Heads up. ",
              "fuel": "Heads up, fuel is running low",
              "fuel_laps": "Heads up, fuel is running low, roughly {laps:.1f} laps left",
              "hot": "Heads up, the tyres are getting hot", "cold": "Heads up, the tyres are still cold"},
    "terse": {"label": "Terse", "lead": "",
              "fuel": "Fuel", "fuel_laps": "Fuel, {laps:.1f} laps", "hot": "Tyres hot", "cold": "Tyres cold"},
}
DEFAULT_PERSONA = "standard"
_persona = config.VOICE_PERSONA if config.VOICE_PERSONA in PERSONAS else DEFAULT_PERSONA


def set_persona(name) -> str:
    """Select who speaks; an unknown name falls back to the standard voice. Returns the persona now in use."""
    global _persona
    _persona = name if name in PERSONAS else DEFAULT_PERSONA
    return _persona


def get_persona() -> str:
    return _persona


class _Said(str):
    """A line the AlertAnnouncer already worded for the current persona; speak() leaves it alone."""


def persona_text(text, persona=None) -> str:
    """The wording of a coach tip or pit call for `persona`: its lead-in word in front, nothing else changed (the
    numbers, corner labels and directions of a tip must reach the driver exactly as the coach wrote them)."""
    if isinstance(text, _Said):
        return str(text)
    lead = PERSONAS.get(persona or _persona, PERSONAS[DEFAULT_PERSONA])["lead"]
    return f"{lead}{text}" if lead and text else text


# Windows: read the text from an environment variable so nothing the
# Dashboard says is ever parsed as PowerShell code.
_WIN_SCRIPT = (
    "Add-Type -AssemblyName System.Speech; "
    "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
    "$s.Rate = 1; "
    "$s.Speak($env:TRACE_SPEAK_TEXT)"
)
_ENV_TEXT = "TRACE_SPEAK_TEXT"
NORMAL_WPM = 175        # words a minute, the default of both `say` and espeak


def voice_command(platform, text, which=shutil.which, name="", speed=1.0, volume=1.0, wait=False):
    """The command (argv list) that speaks `text` on this OS, or None when no
    voice is installed. Pure, so it can be tested without speaking. The voice name, speed (1 = normal), volume (0-1)
    and `wait` (don't return before it has been said) are for macOS and Linux; Windows has its own in raceeng/voice_out."""
    if platform.startswith("win"):
        for shell in ("powershell", "pwsh"):
            if which(shell):
                return [shell, "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-Command", _WIN_SCRIPT]
        return None
    if platform == "darwin":
        if not which("say"):
            return None
        cmd = ["say", *(["-v", name] if name else []), *(["-r", str(round(NORMAL_WPM * speed))] if speed != 1.0 else [])]
        return [*cmd, f"[[volm {volume:.2f}]] {text}" if volume < 1.0 else text]
    for exe in ("spd-say", "espeak-ng", "espeak"):
        if not which(exe):
            continue
        cmd = [exe]
        if exe == "spd-say":            # its scales run from -100 to 100 with 0 as normal
            cmd += ["-w"] if wait else []
            cmd += ["-y", name] if name else []
            cmd += ["-r", str(round(100 * math.log2(speed)))] if speed != 1.0 else []
            cmd += ["-i", str(round(100 * (volume - 1.0)))] if volume < 1.0 else []
        else:
            cmd += ["-v", name] if name else []
            cmd += ["-s", str(round(NORMAL_WPM * speed))] if speed != 1.0 else []
            cmd += ["-a", str(round(100 * volume))] if volume < 1.0 else []
        return [*cmd, text]
    return None


def list_command(platform, which=shutil.which):
    """The command that lists this system's voices (macOS, Linux), or None."""
    if platform == "darwin":
        return ["say", "-v", "?"] if which("say") else None
    if platform.startswith("win"):
        return None
    if which("spd-say"):
        return ["spd-say", "-L"]
    return next(([exe, "--voices=en"] for exe in ("espeak-ng", "espeak") if which(exe)), None)


def english_voices(command, output) -> list:
    """Voice names, as `voice_command(name=...)` takes them, from what `list_command` printed."""
    names = []
    for line in output.splitlines():
        if command[0] == "say":         # Daniel (Enhanced)   en_GB    # Hello! My name is Daniel.
            m = re.match(r"(.+?)\s+en[_-]\w+\s+#", line)
        elif command[0] == "spd-say":   #  English_(America)   en-US   none
            m = None if "+" in line else re.match(r"\s*(\S.*?)\s+en(?:[_-]\S+)?\s+\S+\s*$", line)      # "+Alex": a variant of it
        else:                           #  5  en-us   --/M   English_(America)   gmw/en-US   (en 3)
            m = re.match(r"\s*\d+\s+en\S*\s+\S+\s+(\S+)\s+(?=\S)(?!mb/)", line)        # mb/: needs a voice file of its own
        name = m.group(1) if m else ""
        if command[0].startswith("espeak"):
            name = name.replace("_", " ")                # listed with underscores, asked for with spaces
        if name and name not in names:
            names.append(name)
    return names


def available(platform=None, which=shutil.which):
    """True if an OS voice can be used here."""
    return voice_command(platform or sys.platform, "", which) is not None


def child_env() -> dict:
    env = dict(os.environ)
    if getattr(sys, "frozen", False) and not sys.platform.startswith("win"):
        # a PyInstaller build points LD_LIBRARY_PATH at its own libraries, which can
        # stop the system's speech tools from starting (same fix as notify._spawn)
        orig = env.pop("LD_LIBRARY_PATH_ORIG", None)
        if orig is not None:
            env["LD_LIBRARY_PATH"] = orig
        else:
            env.pop("LD_LIBRARY_PATH", None)
    return env


def _run(cmd, text):
    env = child_env()
    kwargs = {}
    if sys.platform.startswith("win"):
        env[_ENV_TEXT] = text
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            stdin=subprocess.DEVNULL, env=env, **kwargs)
    proc.wait()  # we are on our own thread; this just reaps the process


def _speak_now(text, platform, which, run, fallback):
    cmd = voice_command(platform, text, which)
    if cmd is not None:
        try:
            run(cmd, text)
            return
        except Exception:
            pass
    fallback()


def speak(text, platform=None, which=shutil.which, run=_run, fallback=None, threaded=True):
    """Say `text` out loud without blocking, or play the alert sound if there is
    no voice. The keyword arguments exist so the tests can swap the pieces out."""
    platform = platform or sys.platform
    fallback = fallback or (lambda: notify._beep(None))
    text = persona_text(units.text(text))

    def work():
        try:
            _speak_now(text, platform, which, run, fallback)
        except Exception:
            pass

    if threaded:
        threading.Thread(target=work, daemon=True).start()
    else:
        work()


# ── when to speak ─────────────────────────────────────────────────────────────
class AlertAnnouncer:
    """Turns the Dashboard's per-frame alert flags into a few spoken lines.

    An alert is spoken the moment it turns on. Fuel and hot-tyre alerts repeat
    every `repeat_s` while they stay on; the cold-tyre alert is said once (tyres
    start cold, nagging about it would be noise). An alert only counts as
    cleared after it has been off for `clear_s`, so a temperature hovering round
    its limit doesn't make it talk every few seconds. Pure -- feed it the time."""

    MESSAGES = {"fuel": "Fuel low", "hot": "Tyres overheating", "cold": "Tyres cold"}
    REPEATS = {"fuel": True, "hot": True, "cold": False}

    def __init__(self, repeat_s: float = 60.0, clear_s: float = 5.0):
        self.repeat_s = repeat_s
        self.clear_s = clear_s
        self._spoken_at: dict[str, float] = {}   # kind -> when it was last said
        self._off_since: dict[str, float] = {}   # kind -> when it went quiet

    def reset(self):
        self._spoken_at.clear()
        self._off_since.clear()

    def update(self, active, now: float, fuel_laps=None) -> list[str]:
        """`active` is the set of alert kinds ("fuel", "hot", "cold") on this
        frame. Returns what to say now, in a fixed priority order."""
        out = []
        for kind in ("fuel", "hot", "cold"):
            if kind in active:
                self._off_since.pop(kind, None)
                last = self._spoken_at.get(kind)
                if last is None or (self.REPEATS[kind] and now - last >= self.repeat_s):
                    self._spoken_at[kind] = now
                    out.append(self._message(kind, fuel_laps))
            elif kind in self._spoken_at:
                since = self._off_since.setdefault(kind, now)
                if now - since >= self.clear_s:
                    del self._spoken_at[kind]
                    del self._off_since[kind]
        return out

    def _message(self, kind, fuel_laps):
        p = PERSONAS[_persona]
        if kind == "fuel" and fuel_laps is not None and 0 < fuel_laps < 99:
            return _Said(p["fuel_laps"].format(laps=fuel_laps))
        return _Said(p[kind])
