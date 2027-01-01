"""sounds.py: the shift beep and the sound for a new best lap. Both are off until you switch them on.

Windows plays the beep with Beep and the clip with MCI, never with PlaySound: PlaySound plays one thing at a time, so it
would cut the race engineer off in the middle of a call. macOS and Linux start a small player for each sound.
cheer.wav is a real crowd: a few seconds of "Crowd Cheer" by FoolBoyMedia (freesound.org/s/397434, CC0, see NOTICE).
"""
from __future__ import annotations

import math
import shutil
import struct
import sys
import threading
import wave
from pathlib import Path

from .. import config
from . import notify

CHEER = Path(__file__).with_name("cheer.wav")
BEST_CHOICES = (("off", "Off"), ("cheer", "Crowd cheer"), ("file", "My own sound"))
FILE_TYPES = [("Sounds", "*.wav *.mp3"), ("All files", "*.*")]
BEEP_HZ, BEEP_MS = 1500, 90


class ShiftBeep:
    """Says when to beep: once as the revs climb past the target in a gear, then not again until you shift or lift."""

    def __init__(self):
        self.armed, self.gear = True, None

    def update(self, d, target) -> bool:
        """`d`: a telemetry packet. `target`: the rpm to beep at, 0 or None for GT7's own shift light."""
        rpm, gear = float(d.get("rpm") or 0), int(d.get("gear") or 0)
        at = float(target or 0) or float(d.get("rpm_warning") or 0)
        if gear != self.gear:
            self.gear, self.armed = gear, True
            if at and rpm >= at:
                self.armed = False            # still falling from the last gear: wait for it to drop first
        if at <= 0 or gear < 1 or not d.get("car_on_track") or d.get("paused") or d.get("loading"):
            return False
        top = sum(1 for r in d.get("gear_ratios") or [] if isinstance(r, (int, float)) and r > 0)
        if top and gear >= top:
            return False                      # nothing left to shift to
        if rpm < at * 0.95:
            self.armed = True
            return False
        if rpm >= at and self.armed and float(d.get("throttle") or 0) > 0.5:
            self.armed = False
            return True
        return False


def shift_rpm(car: str) -> int:
    """The rpm you set for this car, 0 = GT7's own shift light."""
    try:
        return max(0, int((config.SHIFT_RPM or {}).get((car or "").strip().casefold(), 0)))
    except (AttributeError, TypeError, ValueError):
        return 0


def set_shift_rpm(car: str, rpm: int):
    book = dict(config.SHIFT_RPM) if isinstance(config.SHIFT_RPM, dict) else {}
    key = (car or "").strip().casefold()
    if rpm > 0:
        book[key] = int(rpm)
    else:
        book.pop(key, None)
    config.SHIFT_RPM = book
    config.save(SHIFT_RPM=book)


def _beep_file() -> Path:
    path = config.data_dir() / "shift_beep.wav"
    if not path.exists():
        rate, n = 22050, int(22050 * BEEP_MS / 1000)
        edge = rate * 0.005                    # a 5 ms fade at each end, so it doesn't click
        body = b"".join(struct.pack("<h", int(20000 * min(1.0, i / edge, (n - i) / edge) * math.sin(2 * math.pi * BEEP_HZ * i / rate)))
                        for i in range(n))
        with wave.open(str(path), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(rate)
            w.writeframes(body)
    return path


def beep():
    """The shift beep, off the calling thread."""
    def run():
        try:
            if sys.platform.startswith("win"):
                import winsound
                winsound.Beep(BEEP_HZ, BEEP_MS)
            else:
                _start(_beep_file())
        except Exception:
            pass
    threading.Thread(target=run, daemon=True).start()


def player(path, platform=None, which=shutil.which):
    """The command that plays a sound file here, or None."""
    path, platform = str(path), platform or sys.platform
    if platform == "darwin":
        return ["afplay", path] if which("afplay") else None
    wav = path.lower().endswith(".wav")
    for cmd in (["paplay"], ["aplay", "-q"], ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet"], ["mpv", "--no-video", "--really-quiet"], ["mpg123", "-q"]):
        if cmd[0] in ("paplay", "aplay") and not wav or cmd[0] == "mpg123" and wav:
            continue
        if which(cmd[0]):
            return [*cmd, path]
    return None


def _start(path) -> bool:
    cmd = player(path)
    if cmd is None:
        return False
    notify._spawn(cmd)
    return True


def _mci(path) -> bool:
    """Play one file to the end on this thread, next to whatever else is playing."""
    import ctypes
    send = ctypes.windll.winmm.mciSendStringW
    name = f"trace{threading.get_ident()}"
    kind = "waveaudio" if str(path).lower().endswith(".wav") else "mpegvideo"
    if send(f'open "{path}" type {kind} alias {name}', None, 0, None):
        return False
    try:
        return send(f"play {name} wait", None, 0, None) == 0
    finally:
        send(f"close {name}", None, 0, None)


def play(path, failed=None):
    """Play a sound file in the background. `failed()` is called (on that thread) when it can't be played."""
    def run():
        try:
            ok = Path(path).is_file() and (_mci(path) if sys.platform.startswith("win") else _start(path))
        except Exception:
            ok = False
        if not ok and failed is not None:
            failed()
    threading.Thread(target=run, daemon=True).start()


def best_sound():
    """The file for a new best lap, or None when it is off."""
    if config.BEST_SOUND == "cheer":
        return CHEER
    if config.BEST_SOUND == "file" and config.BEST_SOUND_FILE:
        return Path(config.BEST_SOUND_FILE)
    return None


def new_best(failed=None) -> bool:
    """Play the new best sound. False when it is off, so the caller can use its normal alert sound."""
    path = best_sound()
    if path is None:
        return False
    play(path, failed)
    return True
