"""The race engineer's keys, controller and voice on Linux and macOS (Windows: test_raceeng_voice.py)."""
import ctypes
import ctypes.util
import os
import shutil
import struct
import subprocess
import sys
import time
from types import SimpleNamespace

import pytest

from gt7telem.raceeng import inputs, voice_out
from gt7telem.sound import voice

SPD = "                NAME                 LANGUAGE   VARIANT\n   Afrikaans   af   none\n   English (America)      en-US     none\n   English (America)+Alex   en-US   Alex\n   English (America, New York City)  en-US-NYC  none\n"
ESPEAK = "Pty Language Age/Gender VoiceName File Other Languages\n 2  en-us  --/M  English_(America)  gmw/en-US  (en 3)\n 5  en-us  --/F  us-mbrola-1  mb/mb-us1  (en 8)\n 5  fr  --/M  French  roa/fr\n"
SAY = "Alex                en_US    # Most people recognize me.\nEddy (English (UK)) en_GB    # Hi\nThomas              fr_FR    # Bonjour\n"


def have(*names):
    return lambda exe: f"/usr/bin/{exe}" if exe in names else None


def test_voices_are_listed_on_mac_and_linux():
    run = lambda out: lambda *_a, **_k: SimpleNamespace(stdout=out, returncode=0)       # noqa: E731
    assert voice_out.system_voices(run(SAY), "darwin", have("say")) == ["Alex", "Eddy (English (UK))"]
    assert voice_out.system_voices(run(SPD), "linux", have("spd-say", "espeak-ng")) == ["English (America)", "English (America, New York City)"]
    assert voice_out.system_voices(run(ESPEAK), "linux", have("espeak-ng")) == ["English (America)"]
    assert voice_out.system_voices(run(SPD), "linux", have()) == []


def test_name_speed_and_volume_reach_the_voice():
    c = voice.voice_command
    assert c("darwin", "hi", have("say")) == ["say", "hi"]
    assert c("darwin", "hi", have("say"), "Alex", 1.2, 0.5) == ["say", "-v", "Alex", "-r", "210", "[[volm 0.50]] hi"]
    assert c("linux", "hi", have("spd-say"), "English (America)", 2.0, 0.25, wait=True) == ["spd-say", "-w", "-y", "English (America)", "-r", "100", "-i", "-75", "hi"]
    assert c("linux", "hi", have("espeak"), "English (America)", 0.5, 0.5) == ["espeak", "-v", "English (America)", "-s", "88", "-a", "50", "hi"]


def test_a_voice_that_is_gone_falls_back_to_the_usual_one():
    said = []

    def run(cmd, **_k):
        said.append(cmd)
        return SimpleNamespace(returncode=1 if "Gone" in cmd else 0)

    voice_out._SystemVoice("Gone", 1.5, 1.0, run, "darwin", have("say")).say("box")
    assert said == [["say", "-v", "Gone", "-r", "262", "box"], ["say", "-r", "262", "box"]]
    assert isinstance(voice_out.open_backend(platform="linux", name="X"), voice_out._SystemVoice)


@pytest.mark.skipif(not shutil.which("espeak-ng"), reason="needs espeak-ng")
def test_real_espeak_accepts_every_listed_name():
    only = have("espeak-ng")
    names = voice_out.system_voices(platform="linux", which=only)
    assert names
    for n in names[:5]:
        cmd = voice.voice_command("linux", "box this lap", only, n, 1.4, 0.6)
        out = subprocess.run(["espeak-ng", "--stdout", *cmd[1:]], capture_output=True)
        assert out.returncode == 0 and len(out.stdout) > 1000, n


def test_mac_keys():
    held = {0x76, 0x64}
    keys = inputs.MacKeys(SimpleNamespace(CGEventSourceKeyState=lambda state, code: state == 0 and code in held))
    assert keys.read() == {"box", "talk"}


@pytest.mark.skipif(sys.platform == "win32", reason="needs a fifo")
def test_linux_controller(tmp_path):
    p, now = str(tmp_path / "js0"), [0.0]
    sticks = inputs.LinuxSticks((p,), lambda: now[0])
    assert sticks.read() == set()                    # not plugged in
    os.mkfifo(p)
    now[0] += inputs.REOPEN_S
    assert sticks.read() == set()
    w = os.open(p, os.O_WRONLY)

    def send(*events):
        os.write(w, b"".join(struct.pack("<IhBB", 0, *e) for e in events))

    send((0, 0x81, 0), (0, 0x81, 1), (32000, 2, 0), (1, 1, 0))      # how it starts, an axis, button 1 down
    assert sticks.read() == {"talk"} and sticks.read() == {"talk"}
    send((0, 1, 0), (1, 1, 2), (1, 1, 9))
    assert sticks.read() == {"mute"}
    os.close(w)


@pytest.mark.skipif(not (sys.platform.startswith("linux") and os.environ.get("DISPLAY") and ctypes.util.find_library("Xtst")), reason="needs an X server with XTEST")
def test_linux_keys_without_focus():
    x, t = ctypes.CDLL(ctypes.util.find_library("X11")), ctypes.CDLL(ctypes.util.find_library("Xtst"))
    x.XOpenDisplay.restype, x.XKeysymToKeycode.argtypes, x.XSync.argtypes = ctypes.c_void_p, [ctypes.c_void_p, ctypes.c_ulong], [ctypes.c_void_p, ctypes.c_int]
    t.XTestFakeKeyEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, ctypes.c_ulong]
    d = x.XOpenDisplay(None)
    f4 = x.XKeysymToKeycode(d, 0xFFC1)

    def key(down):
        t.XTestFakeKeyEvent(d, f4, down, 0)
        x.XSync(d, 0)
        time.sleep(0.05)

    pressed = inputs.Pressed()
    assert pressed.poll() == []
    key(1)
    assert pressed.poll() == ["box"] and pressed.poll() == []
    key(0)
    assert pressed.poll() == []


def test_no_display_and_unknown_systems_are_quiet(monkeypatch):
    monkeypatch.delenv("DISPLAY", raising=False)
    assert inputs.X11Keys().read() == set()
    assert inputs.reader("sunos5")() == set() and inputs.Pressed(inputs.reader("linux")).poll() == []
