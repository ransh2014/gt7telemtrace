"""Keys and controller buttons, polled so they work while another window has focus. No extra packages.

    Windows   user32 and winmm
    Linux     the X server for keys (under Wayland: while a TRACE window has focus), /dev/input/js* for the controller
    macOS     CoreGraphics for keys (hold fn on a Mac keyboard); a controller plugged into a Mac isn't read

GT7's own pad is paired with the console, not this computer, so a button here means a wheel, button box or gamepad plugged
into the computer.
"""

from __future__ import annotations

import os
import struct
import sys
import time

KEYS = {"F2": "fuel", "F3": "laps", "F4": "box", "F7": "mute", "F8": "talk", "F9": "repeat"}
_VK = {"F2": 0x71, "F3": 0x72, "F4": 0x73, "F7": 0x76, "F8": 0x77, "F9": 0x78}
_MAC = {"F2": 0x78, "F3": 0x63, "F4": 0x76, "F7": 0x62, "F8": 0x64, "F9": 0x65}        # kVK_F2 ... in HIToolbox/Events.h
_KEYSYM_F1 = 0xFFBE
BUTTONS = {1: "talk", 2: "repeat", 3: "mute"}      # controller button number -> action
REOPEN_S = 3.0             # how often to look for a controller that isn't there


class Pressed:
    """Turns "what is held down now" into one action per press."""

    def __init__(self, read=None):
        self.read = read or reader()
        self.held: set = set()

    def poll(self) -> list:
        try:
            now = self.read()
        except Exception:
            return []
        new = [a for a in sorted(now - self.held)]
        self.held = now
        return new


def reader(platform: str = sys.platform):
    """A function that returns the actions held down right now on this system."""
    try:
        if platform.startswith("win"):
            return read_windows
        if platform == "darwin":
            return MacKeys().read
        if platform.startswith("linux"):
            keys, sticks = X11Keys(), LinuxSticks()
            return lambda: keys.read() | sticks.read()
    except Exception:
        pass
    return set


def read_windows() -> set:
    if not sys.platform.startswith("win"):
        return set()
    import ctypes
    from ctypes import wintypes

    class JOYINFOEX(ctypes.Structure):
        _fields_ = [(n, wintypes.DWORD) for n in ("dwSize", "dwFlags", "dwXpos", "dwYpos", "dwZpos", "dwRpos",
                                                  "dwUpos", "dwVpos", "dwButtons", "dwButtonNumber", "dwPOV",
                                                  "dwReserved1", "dwReserved2")]

    down = {action for key, action in KEYS.items() if ctypes.windll.user32.GetAsyncKeyState(_VK[key]) & 0x8000}
    info = JOYINFOEX()
    info.dwSize, info.dwFlags = ctypes.sizeof(info), 0x80      # JOY_RETURNBUTTONS
    for stick in range(2):
        if ctypes.windll.winmm.joyGetPosEx(stick, ctypes.byref(info)) == 0:
            down |= {action for n, action in BUTTONS.items() if info.dwButtons & (1 << (n - 1))}
    return down


class MacKeys:
    def __init__(self, cg=None):
        if cg is None:
            import ctypes
            cg = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
            cg.CGEventSourceKeyState.argtypes = [ctypes.c_int32, ctypes.c_uint16]
            cg.CGEventSourceKeyState.restype = ctypes.c_bool
        self.cg = cg

    def read(self) -> set:
        return {action for key, action in KEYS.items() if self.cg.CGEventSourceKeyState(0, _MAC[key])}      # 0: this login session


class X11Keys:
    """The state of the whole keyboard, asked for over a connection of its own."""

    def __init__(self, display=None):
        self.x = self.d = None
        self.codes: dict = {}
        if display is None and not os.environ.get("DISPLAY"):
            return
        import ctypes
        import ctypes.util
        name = ctypes.util.find_library("X11") or "libX11.so.6"
        try:
            x = ctypes.CDLL(name)
        except OSError:
            return
        x.XOpenDisplay.argtypes, x.XOpenDisplay.restype = [ctypes.c_char_p], ctypes.c_void_p
        x.XKeysymToKeycode.argtypes, x.XKeysymToKeycode.restype = [ctypes.c_void_p, ctypes.c_ulong], ctypes.c_ubyte
        x.XQueryKeymap.argtypes = [ctypes.c_void_p, ctypes.c_char * 32]
        self.x, self.d = x, x.XOpenDisplay(display.encode() if display else None)
        self.state = (ctypes.c_char * 32)()
        if self.d:
            for key, action in KEYS.items():
                code = x.XKeysymToKeycode(self.d, _KEYSYM_F1 + int(key[1:]) - 1)
                if code:
                    self.codes[code] = action

    def read(self) -> set:
        if not self.d:
            return set()
        self.x.XQueryKeymap(self.d, self.state)
        bits = self.state.raw
        return {action for code, action in self.codes.items() if bits[code // 8] & (1 << (code % 8))}


class LinuxSticks:
    """/dev/input/js0 and js1, read without waiting."""
    EVENT = struct.Struct("<IhBB")       # time, value, type (1 = button, +0x80 = how it was when opened), number

    def __init__(self, paths=("/dev/input/js0", "/dev/input/js1"), clock=time.monotonic):
        self.paths, self.clock = paths, clock
        self.open: dict = {}             # path -> (file descriptor, buttons held)
        self.looked = -REOPEN_S

    def read(self) -> set:
        now = self.clock()
        if now - self.looked >= REOPEN_S:
            self.looked = now
            for p in self.paths:
                if p not in self.open:
                    try:
                        self.open[p] = (os.open(p, os.O_RDONLY | os.O_NONBLOCK), set())
                    except OSError:
                        pass
        down: set = set()
        for p, (fd, held) in list(self.open.items()):
            try:
                while data := os.read(fd, self.EVENT.size * 64):
                    for _t, value, kind, number in self.EVENT.iter_unpack(data[:len(data) // 8 * 8]):
                        if kind & 0x7F == 1:
                            (held.add if value else held.discard)(number + 1)
            except BlockingIOError:
                pass                     # nothing new
            except OSError:              # unplugged
                os.close(fd)
                del self.open[p]
                continue
            down |= {BUTTONS[n] for n in held if n in BUTTONS}
        return down
