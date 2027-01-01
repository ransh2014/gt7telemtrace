"""theme.py -- the TRACE website's design tokens for the desktop windows.

Colours and font families are taken verbatim from the website's ``assets/styles.css`` (:root block), so the
desktop dashboard, launcher and analysts match trace's site: obsidian surfaces, one signature red, quiet teal,
muted racing green and gold.

Fonts: Anton (impact), Sora (display), Manrope (body) and JetBrains Mono (data) -- the same four families the
site loads from Google Fonts. Tk can't read web fonts, so TTF copies placed in ``gt7telem/look/fonts/`` are
registered privately for this process (Windows; no install needed). Any family that isn't available falls back
to the platform's own font, so a missing file never breaks the UI. Never imports tkinter (headless-safe).
"""
from __future__ import annotations

import sys
from pathlib import Path

# ── Surfaces ──────────────────────────────────────────────────────────────────
BG    = "#08080a"   # --bg
BG1   = "#0e0e11"   # --bg-1   (panels)
BG2   = "#17171b"   # --bg-2   (raised panels / header bars)
BG3   = "#202024"   # --bg-3   (inputs, buttons, grid lines)
CBG   = "#050506"   # --cbg    (canvas / code wells)
LINE  = "#1c1c1e"   # --line   (rgba(255,255,255,.08) over --bg)
LINE2 = "#2f2f31"   # --line-2 (rgba(255,255,255,.16) over --bg)

# ── Accents ───────────────────────────────────────────────────────────────────
RED      = "#c8102e"   # --orange (the signature team red)
RED_DIM  = "#8c0c22"   # --orange-dim
RED_2    = "#e2455a"   # --orange-2 (lighter red, legible as text)
TEAL     = "#1c5c58"   # --blue
TEAL_2   = "#5fb3a8"   # --blue-2 (links / data)
BAD      = RED_2       # slower, too hot, recording: always red, whatever colour you pick below
BAD_DIM  = RED_DIM
GREEN    = "#3c9a5f"   # --green  (live / throttle)
GOLD     = "#c9a24b"   # --gold
GOLD_DIM = "#3a2f14"   # dimmed gold: the off-phase of the FUEL LOW flash
BLUE_LINK = "#4da3ff"  # clear blue for links / "update available" (dark theme); not the petrol teal
BLUE_LINK_LIGHT = "#1f6fd1"  # same, readable on the light theme

# ── Text ──────────────────────────────────────────────────────────────────────
TXT = "#f2f0ec"   # --txt
MID = "#96949c"   # --mid
DIM = "#605e68"   # --dim

# ── Your own colour ───────────────────────────────────────────────────────────
# name: (buttons and bars, darker for selected things, lighter for text)
ACCENTS = {
    "red": (RED, RED_DIM, RED_2),
    "orange": ("#c2540a", "#8a3b07", "#f08a3c"),
    "gold": ("#96700f", "#6b500b", "#dcb44e"),
    "green": ("#23804a", "#185a34", "#4fbf7c"),
    "teal": ("#1d7a73", "#145651", "#52c4b8"),
    "blue": ("#1f64c4", "#16478c", "#6aa5f0"),
    "purple": ("#7440c4", "#522d8b", "#a986ec"),
    "pink": ("#bf2f7c", "#882158", "#ee74b0"),
}


def _accent() -> tuple:
    try:
        from .. import config
        return ACCENTS.get(config.ACCENT, ACCENTS["red"])
    except Exception:
        return ACCENTS["red"]


RED, RED_DIM, RED_2 = _accent()

# ── Font files (TTF) bundled next to this module ──────────────────────────────
FONT_DIR = Path(__file__).with_name("fonts")
_FONT_FILES = {
    "Anton": ["Anton-Regular.ttf"],
    "Sora": ["Sora-Regular.ttf", "Sora-Bold.ttf"],
    "Manrope": ["Manrope-Regular.ttf", "Manrope-Bold.ttf"],
    "JetBrains Mono": ["JetBrainsMono-Regular.ttf", "JetBrainsMono-Bold.ttf"],
}


def _platform_mono(platform: str = sys.platform) -> str:
    if platform.startswith("win"):
        return "Consolas"
    if platform == "darwin":
        return "Menlo"
    return "monospace"


def _platform_sans(platform: str = sys.platform) -> str:
    if platform.startswith("win"):
        return "Segoe UI"
    if platform == "darwin":
        return "Helvetica Neue"
    return "sans-serif"


def _register(path: Path) -> bool:
    """Make one font file usable by this process only (nothing is installed system-wide).
    Windows: GDI private font. macOS: CoreText process-scope registration. Linux: fontconfig app font."""
    try:
        import ctypes

        if sys.platform.startswith("win"):
            FR_PRIVATE = 0x10
            return bool(ctypes.windll.gdi32.AddFontResourceExW(str(path), FR_PRIVATE, 0))
        if sys.platform == "darwin":
            cf = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
            ct = ctypes.CDLL("/System/Library/Frameworks/CoreText.framework/CoreText")
            cf.CFURLCreateFromFileSystemRepresentation.restype = ctypes.c_void_p
            cf.CFURLCreateFromFileSystemRepresentation.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_long, ctypes.c_bool]
            ct.CTFontManagerRegisterFontsForURL.restype = ctypes.c_bool
            ct.CTFontManagerRegisterFontsForURL.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p]
            raw = str(path).encode()
            url = cf.CFURLCreateFromFileSystemRepresentation(None, raw, len(raw), False)
            # kCTFontManagerScopeProcess = 1; True also when it is already registered
            return bool(url) and bool(ct.CTFontManagerRegisterFontsForURL(url, 1, None))
        fc = ctypes.CDLL("libfontconfig.so.1")
        fc.FcConfigAppFontAddFile.restype = ctypes.c_int
        fc.FcConfigAppFontAddFile.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
        return bool(fc.FcConfigAppFontAddFile(None, str(path).encode()))
    except Exception:
        return False


def load_fonts() -> dict[str, bool]:
    """Register every bundled TTF; returns {family: usable}. Safe to call repeatedly or with no files."""
    got: dict[str, bool] = {}
    for family, files in _FONT_FILES.items():
        ok = False
        for name in files:
            p = FONT_DIR / name
            if p.is_file():
                ok = _register(p) or ok
        got[family] = ok
    return got


_LOADED = load_fonts()


def _pick(family: str, fallback: str) -> str:
    return family if _LOADED.get(family) else fallback


IMPACT  = _pick("Anton", _platform_mono())            # big numerals (gear, speed)
DISPLAY = _pick("Sora", _platform_sans())             # titles / headings
BODY    = _pick("Manrope", _platform_sans())          # prose
MONO    = _pick("JetBrains Mono", _platform_mono())   # data, labels, eyebrows


def mpl_font_family() -> str:
    """Family for matplotlib's rcParams (registers the bundled TTFs with matplotlib too)."""
    if _LOADED.get("JetBrains Mono"):
        try:
            from matplotlib import font_manager

            for name in _FONT_FILES["JetBrains Mono"]:
                p = FONT_DIR / name
                if p.is_file():
                    font_manager.fontManager.addfont(str(p))
            return "JetBrains Mono"
        except Exception:
            pass
    return "monospace"


# ── DPI ────────────────────────────────────────────────────────────────────────
SCALE = 1.0   # display scale factor once the process is DPI-aware (1.0 otherwise); see enable_dpi_awareness()


def enable_dpi_awareness() -> float:
    """Windows only: draw at the screen's real resolution instead of letting Windows bitmap-stretch (blur) the
    window at 125/150/175 % scaling. Must run before the first Tk window. Sets and returns SCALE; pixel sizes in
    the UI go through px() so layouts keep their proportions. No-op elsewhere (macOS/Linux scale themselves)."""
    global SCALE
    if not sys.platform.startswith("win"):
        return SCALE
    try:
        import ctypes

        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)   # system-DPI aware
        except Exception:
            ctypes.windll.user32.SetProcessDPIAware()
        try:
            dpi = ctypes.windll.user32.GetDpiForSystem()
        except Exception:
            hdc = ctypes.windll.user32.GetDC(0)
            dpi = ctypes.windll.gdi32.GetDeviceCaps(hdc, 88)   # LOGPIXELSX
            ctypes.windll.user32.ReleaseDC(0, hdc)
        SCALE = max(1.0, dpi / 96.0)
    except Exception:
        SCALE = 1.0
    return SCALE


def px(n):
    """A pixel size designed at 100% scaling, converted for this display (see enable_dpi_awareness)."""
    return int(round(n * SCALE))


# ── Window helpers (tkinter objects are passed in; this module never imports tkinter at load) ──────────────────
def fit_window(win, width: int, height: int, min_w: int = 0, min_h: int = 0) -> None:
    """Size `win` to the wanted size but never larger than the screen (leaving room for the taskbar and title
    bar), centre it, and clamp its minimum size the same way. On a scaled display (e.g. 150% -> a 1280x720 logical
    screen) a fixed 1280x920 window used to hang off the bottom and hide controls."""
    win.update_idletasks()
    sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
    width, height, min_w, min_h = px(width), px(height), px(min_w), px(min_h)
    w, h = min(width, sw - px(16)), min(height, sh - px(90))
    win.minsize(min(min_w or w, w), min(min_h or h, h))
    win.geometry(f"{w}x{h}+{max(0, (sw - w) // 2)}+{max(0, (sh - h - px(60)) // 2)}")


def style_ttk(root, light: bool = False) -> None:
    """Dark (or, with light=True, light) TRACE look for ttk widgets: progress bars, scrollbars, combo boxes and
    tables. The native Windows/macOS ttk themes ignore colours, which is why bars and tables showed up white;
    'clam' honours them. The light values are the website's light palette."""
    from tkinter import ttk

    if light:
        c = dict(bg1="#ebe8e2", bg3="#e2dfd8", cbg="#ffffff", line="#d4d1ca", line2="#bdbab3", txt="#16161a",
                 mid="#55535c", dim="#7a7880", red="#c8102e", head="#c8102e")
    else:
        c = dict(bg1=BG1, bg3=BG3, cbg=CBG, line=LINE, line2=LINE2, txt=TXT, mid=MID, dim=DIM, red=RED, head=RED_2)
    s = ttk.Style(root)
    s.theme_use("clam")
    # drop-downs and anything without a font of its own: TRACE's body font instead of the system one
    for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont"):
        root.tk.call("font", "configure", name, "-family", BODY, "-size", 10)
    # Tk's default focus ring is a white (Linux, macOS) or light grey (Windows) box round every widget
    for kind in ("Button", "Checkbutton", "Radiobutton", "Entry", "Listbox", "Text", "Canvas", "Scale", "Spinbox"):
        root.option_add(f"*{kind}.highlightThickness", 0)
    root.option_add("*Listbox.borderWidth", 0)
    root.option_add("*Scale.borderWidth", 0)
    for orient in ("Vertical", "Horizontal"):
        s.configure(f"{orient}.TScrollbar", troughcolor=c["bg1"], background=c["bg3"], bordercolor=c["bg1"],
                    lightcolor=c["bg3"], darkcolor=c["bg3"], arrowcolor=c["mid"], relief="flat")
        s.map(f"{orient}.TScrollbar", background=[("active", c["dim"])])
    s.configure("Horizontal.TProgressbar", troughcolor=c["bg3"], background=c["red"], bordercolor=c["bg3"],
                lightcolor=c["red"], darkcolor=c["red"])
    s.configure("TCombobox", fieldbackground=c["bg3"], background=c["bg3"], foreground=c["txt"], arrowcolor=c["mid"],
                bordercolor=c["line2"], lightcolor=c["bg3"], darkcolor=c["bg3"], selectbackground=c["bg3"],
                selectforeground=c["txt"])
    s.map("TCombobox", fieldbackground=[("readonly", c["bg3"])], foreground=[("readonly", c["txt"])],
          selectbackground=[("readonly", c["bg3"])], selectforeground=[("readonly", c["txt"])])
    s.configure("Treeview", background=c["cbg"], fieldbackground=c["cbg"], foreground=c["txt"], bordercolor=c["line"],
                lightcolor=c["cbg"], darkcolor=c["cbg"])
    s.configure("Treeview.Heading", background=c["bg1"], foreground=c["head"], relief="flat", bordercolor=c["line"])
    root.option_add("*TCombobox*Listbox.background", c["bg3"])
    root.option_add("*TCombobox*Listbox.foreground", c["txt"])
    root.option_add("*TCombobox*Listbox.selectBackground", c["red"])
    root.option_add("*TCombobox*Listbox.selectForeground", "#ffffff" if light else c["txt"])


def tabs(style, bg: str, fg: str, sel_bg: str, sel_fg: str, page: str) -> None:
    """Flat notebook tabs: no light edges, and the chosen one doesn't grow or jump."""
    edge = dict(bordercolor=page, lightcolor=bg, darkcolor=bg)
    style.configure("TNotebook", tabmargins=(0, 0, 0, 0))
    style.configure("TNotebook.Tab", background=bg, foreground=fg, padding=(px(14), px(6)), font=(MONO, 9, "bold"), borderwidth=0, focuscolor=bg, **edge)
    style.map("TNotebook.Tab", background=[("selected", sel_bg)], foreground=[("selected", sel_fg)], lightcolor=[("selected", sel_bg)],
              darkcolor=[("selected", sel_bg)], bordercolor=[("selected", page)], focuscolor=[("selected", sel_bg)],
              padding=[("selected", (px(14), px(6)))], expand=[("selected", (0, 0, 0, 0))])


def bar_style(root, name: str, colour: str) -> str:
    """A progress-bar style filled with `colour`; returns the style name to pass as style=."""
    from tkinter import ttk

    style = f"{name}.Horizontal.TProgressbar"
    ttk.Style(root).configure(style, troughcolor=BG3, background=colour, bordercolor=BG3,
                              lightcolor=colour, darkcolor=colour)
    return style


def reflow(frame, pad: int = 6) -> None:
    """Turn a frame whose children were pack()ed in a row into one that wraps onto extra rows when the window is
    narrower than the row. Visual order is kept (left-packed first, then right-packed, last-created leftmost)."""
    kids = list(frame.winfo_children())
    lefts, rights = [], []
    for w in kids:
        try:
            side = w.pack_info().get("side", "left")
        except Exception:
            continue
        (rights if side == "right" else lefts).append(w)
    order = lefts + rights[::-1]
    for w in order:
        w.pack_forget()
    sig = {"v": None}

    def layout(_e=None):
        try:
            width = frame.winfo_width()
            key = (width, tuple(w.winfo_reqwidth() for w in order))
            if width <= 1 or key == sig["v"]:
                return
            sig["v"] = key
            x = row = 0
            rowh = max(w.winfo_reqheight() for w in order) + 2
            for w in order:
                need = w.winfo_reqwidth() + pad
                if x and x + need > width:
                    row, x = row + 1, 0
                w.place(x=x, y=row * rowh + 2)   # place (not grid): rows must not share column widths
                x += need
            frame.configure(height=(row + 1) * rowh + 4)
        except Exception:
            pass

    def later(_e=None):
        frame.after_idle(layout)

    frame.bind("<Configure>", later)
    for w in order:
        w.bind("<Configure>", later, add="+")
    later()


# ── Small helpers that draw with tkinter (imported lazily so this module stays headless-safe) ──────────────
def button(parent, text: str, command, main: bool = False, **kw):
    """The TRACE button: flat, capitals in the data font, red for the one thing you came to do."""
    import tkinter as tk

    look = dict(bg=RED if main else BG3, fg="#ffffff" if main else TXT, disabledforeground="#e79aa7" if main else DIM, activebackground=RED_DIM, activeforeground="#ffffff",
                relief="flat", bd=0, highlightthickness=0, font=(MONO, 9, "bold"), padx=12, pady=5, cursor="hand2")
    return tk.Button(parent, text=text, command=command, **{**look, **kw})


def slider(parent, var, lo, hi, trough: str = BG3, **kw):
    """A flat slider with a red handle. Show the value in a label beside it (textvariable=var)."""
    import tkinter as tk

    look = dict(orient="horizontal", showvalue=False, bg=RED, activebackground=RED_2, troughcolor=trough, relief="flat", sliderrelief="flat",
                bd=0, highlightthickness=0, width=px(10), sliderlength=px(16), cursor="hand2")
    return tk.Scale(parent, variable=var, from_=lo, to=hi, **{**look, **kw})


def heading(parent, text: str, size: int = 15, bg: str = BG, fg: str = TXT):
    """A window's own title, as on the website."""
    import tkinter as tk

    return tk.Label(parent, text=text, bg=bg, fg=fg, font=(DISPLAY, size, "bold"), anchor="w", justify="left")


# ── Tooltips ───────────────────────────────────────────────────────────────────────────────────────────────
def tooltip(widget, text: str, delay_ms: int = 450) -> None:
    import tkinter as tk

    """A small hover help bubble in the TRACE look. Appears after `delay_ms`, goes away on leave or click."""
    state = {"win": None, "job": None}

    def hide(_e=None):
        try:
            if state["job"] is not None:
                widget.after_cancel(state["job"])
        except tk.TclError:
            pass
        state["job"] = None
        if state["win"] is not None:
            try:
                state["win"].destroy()
            except tk.TclError:
                pass
            state["win"] = None

    def show():
        state["job"] = None
        try:
            if state["win"] is not None or not widget.winfo_exists():
                return
            win = tk.Toplevel(widget)
            win.overrideredirect(True)
            try:
                win.attributes("-topmost", True)
            except tk.TclError:
                pass
            frame = tk.Frame(win, bg=BG2, highlightthickness=1,
                             highlightbackground=LINE2, highlightcolor=LINE2)
            frame.pack()
            tk.Label(frame, text=text, bg=BG2, fg=TXT, font=(MONO, 8), justify="left",
                     wraplength=px(300), padx=8, pady=5).pack()
            win.update_idletasks()
            sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
            x = max(0, min(widget.winfo_rootx() + 8, sw - win.winfo_reqwidth() - 4))
            y = widget.winfo_rooty() + widget.winfo_height() + 6
            if y + win.winfo_reqheight() > sh - px(40):
                y = max(0, widget.winfo_rooty() - win.winfo_reqheight() - 6)
            win.geometry(f"+{x}+{y}")
            state["win"] = win
        except tk.TclError:
            state["win"] = None

    def schedule(_e=None):
        hide()
        try:
            state["job"] = widget.after(delay_ms, show)
        except tk.TclError:
            pass

    widget.bind("<Enter>", schedule, add="+")
    widget.bind("<Leave>", hide, add="+")
    widget.bind("<ButtonPress>", hide, add="+")
    widget.bind("<Destroy>", hide, add="+")


def checker_flag(parent, bg: str, cols: int = 5, rows: int = 3, cell: int = 7):
    import tkinter as tk

    """A tiny checkered flag on a Canvas (drawn, so it needs no emoji font)."""
    cell = px(cell)
    cv = tk.Canvas(parent, width=cols * cell, height=rows * cell, bg=bg, highlightthickness=0)
    for r in range(rows):
        for c in range(cols):
            if (r + c) % 2 == 0:
                cv.create_rectangle(c * cell, r * cell, (c + 1) * cell, (r + 1) * cell, fill=TXT, outline="")
    return cv
