"""screenshot.py: a clean picture of the Dashboard, saved to Pictures/TRACE.

Clean means: only the race information. The header rows and the log are left out, because they show your console's address and
the web dashboard's code, which don't belong in a picture you post.
"""
from __future__ import annotations

import os
import sys
from datetime import datetime
from pathlib import Path

from . import theme

_DISPLAY, _BODY = "Sora-Bold.ttf", "Manrope-Regular.ttf"


def folder() -> Path:
    home = Path.home()
    base = next((p for p in (home / "OneDrive" / "Pictures", home / "Pictures") if p.is_dir()), None)
    if sys.platform.startswith("win"):
        try:                                      # wherever Windows keeps Pictures (moved, or in OneDrive)
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
                p = Path(os.path.expandvars(winreg.QueryValueEx(k, "My Pictures")[0]))
            base = p if p.is_dir() else base
        except OSError:
            pass
    return base / "TRACE" if base else home / "TRACE" / "pictures"


def _windows_scale() -> float:
    """Real pixels for each one Tk counts. Above 1 when Windows is enlarging the window itself (125% and up)."""
    import ctypes
    from ctypes import wintypes
    user, gdi = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")
    user.GetDC.restype = wintypes.HDC
    user.GetDC.argtypes, gdi.GetDeviceCaps.argtypes, user.ReleaseDC.argtypes = [wintypes.HWND], [wintypes.HDC, ctypes.c_int], [wintypes.HWND, wintypes.HDC]
    dc = user.GetDC(None)
    try:
        return (gdi.GetDeviceCaps(dc, 118) or 1) / (gdi.GetDeviceCaps(dc, 8) or 1)       # DESKTOPHORZRES / HORZRES
    finally:
        user.ReleaseDC(None, dc)


def _grab(win):
    """The window's inside as a picture, in the screen's own pixels."""
    from PIL import ImageGrab
    x, y, w, h = win.winfo_rootx(), win.winfo_rooty(), win.winfo_width(), win.winfo_height()
    if sys.platform.startswith("win"):
        k = _windows_scale()
        img = ImageGrab.grab(bbox=tuple(round(v * k) for v in (x, y, x + w, y + h)), all_screens=True)
    else:
        img = ImageGrab.grab(bbox=(x, y, x + w, y + h))
    return img.convert("RGB")


def _font(name, size):
    from PIL import ImageFont
    path = Path(__file__).with_name("fonts") / name
    try:
        return ImageFont.truetype(str(path), size)
    except OSError:
        return ImageFont.load_default()


def compose(img, top, hide, title, when):
    """The picture itself: `img` from `top` down, the `hide` boxes painted over, under a strip with the brand, title and date."""
    from PIL import Image, ImageDraw
    draw = ImageDraw.Draw(img)
    for box in hide:
        draw.rectangle(box, fill=theme.BG)
    body = img.crop((0, top, img.width, img.height))
    strip = max(40, img.width // 26)
    out = Image.new("RGB", (img.width, body.height + strip), theme.BG2)
    out.paste(body, (0, strip))
    d, pad = ImageDraw.Draw(out), strip // 3
    big, small = _font(_DISPLAY, int(strip * 0.52)), _font(_BODY, int(strip * 0.36))
    d.text((pad, strip // 2), "TRACE", font=big, fill=theme.RED_2, anchor="lm")
    d.text((pad * 2 + d.textlength("TRACE", font=big), strip // 2), title, font=small, fill=theme.TXT, anchor="lm")
    d.text((img.width - pad, strip // 2), when, font=small, fill=theme.MID, anchor="rm")
    return out


def _boxes(widgets, x0, y0):
    return [(w.winfo_rootx() - x0, w.winfo_rooty() - y0, w.winfo_rootx() - x0 + w.winfo_width(), w.winfo_rooty() - y0 + w.winfo_height())
            for w in widgets if w.winfo_ismapped()]


def save(win, top_widget, hide_widgets, title, where=None, grab=_grab, now=None) -> Path:
    """Photograph `win` from `top_widget` down, without `hide_widgets`. Returns the file."""
    now = now or datetime.now()
    win.lift()
    win.attributes("-topmost", True)              # over a race screen that is kept on top, just for the picture
    win.update()
    x0, y0 = win.winfo_rootx(), win.winfo_rooty()
    try:
        img = grab(win)
    finally:
        win.attributes("-topmost", False)
    k = img.width / max(1, win.winfo_width())     # a Retina or enlarged screen has more pixels than Tk counts
    boxes = [tuple(round(v * k) for v in b) for b in _boxes(hide_widgets, x0, y0)]
    out = compose(img, max(0, round((top_widget.winfo_rooty() - y0) * k)), boxes, title, f"{now:%d %b %Y}".lstrip("0"))
    where = Path(where or folder())
    where.mkdir(parents=True, exist_ok=True)
    path = where / f"TRACE_{now:%Y%m%d_%H%M%S}.png"
    out.save(path)
    return path
