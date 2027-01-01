"""
launcher.py — TRACE unified entry point.
First launch shows a one-time onboarding screen (create a free anonymous
account, or skip); every launch after that goes straight to the tool menu.
Picking a tool launches it as its own window -- closing that tool closes
the whole app (re-open the exe to pick a different tool).
"""
# Permanent fix for "attempted relative import with no known parent
# package" -- this file uses relative imports (below) because it's part
# of the gt7telem package, but people naturally try to run it directly
# (F5 in IDLE, double-click, `python launcher.py`), which normally breaks
# relative imports entirely. This block detects that case and patches
# sys.path + __package__ so it works no matter how it's launched --
# `python -m gt7telem.launcher`, F5 in an editor, or a plain double-click.
if __name__ == "__main__" and (not __package__):
    import sys
    from pathlib import Path
    _pkg_dir = Path(__file__).resolve().parent      # .../gt7telem
    _src_dir = _pkg_dir.parent                       # .../src  (or wherever gt7telem/ lives)
    if str(_src_dir) not in sys.path:
        sys.path.insert(0, str(_src_dir))
    __package__ = _pkg_dir.name                      # "gt7telem"

import queue
import sys
import threading
import tkinter as tk
import webbrowser
from typing import TYPE_CHECKING

from . import __version__, config
from .core import demo
from .core.lazyimport import lazy
from .laps import backup, habits, lapbook, records, weekly
from .look import labels as L
from .look import theme
from .online import analytics, auth, updates
from .windows import backup_ui, driver_ui, garage_ui, paddock_ui, review_ui

# Static imports so PyInstaller's analysis bundles these (and their deps:
# numpy, pandas, matplotlib, pycryptodome) -- do NOT switch these back to
# dynamic __import__() calls, PyInstaller can't see those.
from .windows import dashboard as gt7telem

# The analysts load when their card is clicked: they bring in pandas and matplotlib, which the menu and the Dashboard
# don't need. PyInstaller finds them through the TYPE_CHECKING imports, so keep those static too.
if TYPE_CHECKING:
    from .windows import lap_analyst, race_analyst
else:
    lap_analyst, race_analyst = lazy("gt7telem.windows.lap_analyst"), lazy("gt7telem.windows.race_analyst")

config.install_mac_buttons()   # macOS ignores Button colours; no-op elsewhere

# ── Theme (matches the analysis tools) ──────────────────────────────────
if config.THEME == "light":
    BG     = "#f4f2ee"
    PANEL  = "#ffffff"
    PANEL2 = "#ebe8e2"
    CYN    = "#1c5c58"
    PRP    = "#c8102e"
    PINK   = "#c8102e"
    FG     = "#16161a"
    DIM    = "#55535c"
    DIM2   = "#e2dfd8"
    LINK   = theme.BLUE_LINK_LIGHT
else:
    BG     = "#08080a"
    PANEL  = "#0e0e11"
    PANEL2 = "#17171b"
    CYN    = "#5fb3a8"
    PRP    = "#c8102e"
    PINK   = "#e2455a"
    FG     = "#f2f0ec"
    DIM    = "#96949c"
    DIM2   = "#202024"
    LINK   = theme.BLUE_LINK

WIN_W, WIN_H = 900, 650

_uiq = queue.SimpleQueue()  # worker threads -> Tk thread (root.after() isn't thread-safe)
_habit_lbl = None           # days in a row and "on this day", on the menu
_status_lbl = None          # the "current" / "update available" label on the menu, if shown
_update_res = None          # last updates.check() result for this process (None = nothing to show)
_update_done = False
_STORE = updates.is_store_install()   # Microsoft Store (MSIX) build: the Store updates it, so no checks/prompts


def _post(fn, *args):
    _uiq.put((fn, args))


def _poll_ui():
    try:
        while True:
            try:
                fn, args = _uiq.get_nowait()
            except queue.Empty:
                break
            try:
                fn(*args)
            except Exception:
                pass
    finally:
        if root is not None:
            try:
                root.after(150, _poll_ui)
            except tk.TclError:
                pass


def _paint_update_status():
    """Show the cached check result in the menu's status label (Tk thread only). Nothing on error/offline,
    and nothing at all while the user has ticked "Ignore update checks"."""
    lbl = _status_lbl
    if lbl is None or not lbl.winfo_exists():
        return
    res = _update_res if config.UPDATE_CHECK_ENABLED and not _STORE else None
    lbl.unbind("<Button-1>")
    if not res:
        lbl.config(text="", cursor="")
    elif res[0] == updates.AVAILABLE:
        lbl.config(text=L.UPDATE_AVAILABLE_FMT.format(version=res[1]), fg=LINK, cursor="hand2",
                   font=(theme.MONO, 9, "underline"))
        lbl.bind("<Button-1>", lambda e, u=res[2]: webbrowser.open(u))
    else:
        lbl.config(text=L.UPDATE_CURRENT, fg=theme.GREEN, cursor="", font=(theme.MONO, 9))


def _got_update_result(res):
    global _update_res, _update_done
    _update_res, _update_done = res, True
    _paint_update_status()


def _check_for_update():
    """Background: compare the installed version against GitHub's latest release. Silent on any failure;
    runs at most once per process and only if the user hasn't ticked "Ignore update checks"."""
    if _STORE or not config.UPDATE_CHECK_ENABLED:
        return
    if _update_done:
        _paint_update_status()
        return
    updates.check(__version__, lambda res: _post(_got_update_result, res))


def _toggle_ignore_updates(var):
    config.UPDATE_CHECK_ENABLED = not var.get()
    config.save(UPDATE_CHECK_ENABLED=config.UPDATE_CHECK_ENABLED)
    if config.UPDATE_CHECK_ENABLED:
        _check_for_update()
    _paint_update_status()


root = None
_content = None   # the frame currently swapped into root (onboarding or menu)


def _launch(tool, app_cls, demo_of=None):
    global _content
    if demo_of is None:
        analytics.track_launch(tool)
    root.destroy()
    _content = None   # widgets of the destroyed root; main() builds fresh ones
    try:
        cls = app_cls()
        sys.modules[(demo_of() if demo_of else cls).__module__].FROM_MENU = True   # tools opened from here get a "Menu" button that comes back
        app = cls()
    except Exception as e:
        # The menu window is already gone -- say why, then come back to the menu
        # instead of exiting silently.
        from tkinter import messagebox
        tmp = tk.Tk()
        tmp.withdraw()
        try:
            messagebox.showerror("TRACE", f"Couldn't start {tool.replace('_', ' ')}:\n{type(e).__name__}: {e}",
                                 parent=tmp)
        finally:
            tmp.destroy()
        demo.stop()
        main()
        return
    try:
        app.mainloop()
    finally:
        demo.stop()
    if getattr(app, "_to_menu", False):
        main()   # "Menu" button: pick another tool without restarting


def launch_tui():
    """The terminal edition (Textual), from the launcher's footer link. Comes back to the menu when it quits."""
    global _content
    root.destroy()
    _content = None
    from .tui import main as tui_main
    tui_main()
    main()


def launch_demo():
    """TRACE with no console: a live Dashboard fed from two recorded laps, or the Lap Analyst with both loaded."""
    win = tk.Toplevel(root)
    win.title("TRACE - Demo")
    win.configure(bg=theme.BG)
    win.resizable(False, False)
    theme.heading(win, "Try TRACE without a console").pack(anchor="w", padx=24, pady=(20, 4))
    tk.Label(win, text="Plays two real laps of Autumn Ring - Mini as if GT7 was running.\nYour own laps and settings aren't touched, and nothing is uploaded.",
             fg=theme.MID, bg=theme.BG, font=(theme.BODY, 10), justify="left").pack(anchor="w", padx=24)
    row = tk.Frame(win, bg=theme.BG)
    row.pack(anchor="w", padx=24, pady=(16, 22))

    def go(tool, app):
        files = demo.start()

        def ready():
            a = app()()
            if tool == "lap_analyst":
                a.after(300, lambda: [a._load("a", str(files[0])), a._load("b", str(files[1]))])
            return a
        _launch(tool, lambda: ready, demo_of=app)
    theme.button(row, "LIVE DASHBOARD", lambda: go("dashboard", lambda: gt7telem.App), main=True).pack(side="left")
    theme.button(row, "LAP ANALYST", lambda: go("lap_analyst", lambda: lap_analyst.AnalystApp)).pack(side="left", padx=6)
    win.transient(root)
    win.bind("<Escape>", lambda _e: win.destroy())


def launch_dashboard():
    _launch("dashboard", lambda: gt7telem.App)


def launch_lap_analyst():
    _launch("lap_analyst", lambda: lap_analyst.AnalystApp)


def launch_race_analyst():
    _launch("race_analyst", lambda: race_analyst.AnalystApp)


def _swap_content() -> tk.Frame:
    """Destroy whatever's currently shown and return a fresh empty frame to
    build the next screen into -- used to move between onboarding and the
    tool menu without opening a second window."""
    global _content
    if _content is not None:
        _content.destroy()
    _content = tk.Frame(root, bg=BG)
    _content.place(x=0, y=0, relwidth=1, relheight=1)
    return _content


# ── onboarding ───────────────────────────────────────────────────────────

def _show_onboarding(from_menu: bool = False):
    """The one-time first-launch screen. `from_menu=True` means it was
    reopened later via the "Create Free Account" link on the tool menu
    (ONBOARDING_DONE is already True in that case) -- Skip/Back should just
    return to the menu rather than touching that flag again."""
    f = _swap_content()

    card = tk.Frame(f, bg=BG)
    card.place(relx=0.5, rely=0.46, anchor="center")

    tk.Label(card, text=L.LAUNCHER_TITLE, font=(theme.DISPLAY, 34, "bold"),
              fg=CYN, bg=BG).pack()
    tk.Label(card, text=L.LAUNCHER_SUBTITLE, font=(theme.BODY, 11),
              fg=DIM, bg=BG).pack(pady=(0, 24))

    pitch = ("Want to submit laps to the global leaderboard?\n"
             "Create a free account — just a display name,\n"
             "no email or password needed.")
    tk.Label(card, text=pitch, font=(theme.BODY, 10), fg=FG, bg=BG,
              justify="center").pack(pady=(0, 18))

    name_var = tk.StringVar(value=config.PSN_NAME)
    entry = tk.Entry(card, textvariable=name_var, font=(theme.BODY, 12),
                      width=26, bg=PANEL2, fg=FG, insertbackground=CYN,
                      relief="flat", justify="center")
    entry.pack(ipady=7, pady=(0, 12))
    entry.focus_set()
    entry.bind("<Return>", lambda e: do_create())

    status = tk.Label(card, text="", font=(theme.BODY, 9), bg=BG, fg=PINK,
                       wraplength=theme.px(340), justify="center")
    status.pack(pady=(0, 6))

    btn_row = tk.Frame(card, bg=BG)
    btn_row.pack(pady=(8, 0))

    create_btn = theme.button(btn_row, "CREATE ACCOUNT", None, main=True, font=(theme.MONO, 10, "bold"), padx=20, pady=10)
    create_btn.pack(side="left", padx=6)

    skip_btn = theme.button(btn_row, "BACK" if from_menu else "SKIP FOR NOW", None, bg=PANEL2, fg=FG, font=(theme.MONO, 10, "bold"), padx=20, pady=10)
    skip_btn.pack(side="left", padx=6)

    tk.Label(
        card,
        text=("Skipping still lets you view the leaderboard and download\n"
              "ghost laps — only submitting a lap needs an account, and\n"
              "you can always sign up later from the tool menu."),
        font=(theme.BODY, 8), fg=DIM, bg=BG, justify="center",
    ).pack(pady=(20, 0))

    def set_busy(busy: bool):
        state = "disabled" if busy else "normal"
        create_btn.config(state=state)
        skip_btn.config(state=state)

    def do_skip():
        if not from_menu:
            config.ONBOARDING_DONE = True
            config.save(ONBOARDING_DONE=True)
        _show_menu()

    def do_create():
        # <Return> on the entry calls this directly, bypassing the disabled
        # button -- without this guard, pressing Enter again while a sign-up
        # was in flight created a second (third, ...) anonymous account.
        if str(create_btn.cget("state")) == "disabled":
            return
        name = name_var.get().strip()
        if not name:
            status.config(text="Enter a display name first.")
            return
        set_busy(True)
        status.config(text="Creating account…", fg=DIM)

        def worker():
            session = None
            name_saved = False
            try:
                session = auth.sign_up_anonymous()
                if session:
                    name_saved = auth.set_display_name(session["access_token"], session["user_id"], name)
            except Exception:
                session = None
            _post(after_create, session, name, name_saved)

        threading.Thread(target=worker, daemon=True).start()

    def after_create(session, name, name_saved=True):
        set_busy(False)
        if not session:
            why = auth.last_signup_error or ""
            if why == "certs":
                msg = ("Couldn't verify the server's security certificate — your system may be "
                       "missing CA certificates (install the 'ca-certificates' package). Or skip for now.")
            elif why.startswith("http:"):
                msg = f"The server had a problem ({why[5:]}) — try again later, or skip for now."
            else:
                msg = "Couldn't reach the server — check your connection and try again, or skip for now."
            status.config(text=msg, fg=PINK)
            return
        config.SUPABASE_ACCESS_TOKEN = session["access_token"]
        config.SUPABASE_REFRESH_TOKEN = session["refresh_token"]
        config.SUPABASE_USER_ID = session["user_id"]
        config.PSN_NAME = name
        config.ONBOARDING_DONE = True
        persisted = config.save(
            SUPABASE_ACCESS_TOKEN=config.SUPABASE_ACCESS_TOKEN,
            SUPABASE_REFRESH_TOKEN=config.SUPABASE_REFRESH_TOKEN,
            SUPABASE_USER_ID=config.SUPABASE_USER_ID,
            PSN_NAME=config.PSN_NAME,
            ONBOARDING_DONE=True,
        )
        if not persisted:
            # Don't claim success: a locked / unwritable settings.json means the
            # account is lost on the next launch (and can't be recovered).
            status.config(
                text="Account created, but TRACE couldn't write its settings file, so "
                     "you'll be signed out next launch. Check that the settings folder "
                     "isn't read-only or locked.", fg=PINK)
            root.after(4500, _show_menu)
            return
        if name_saved:
            _show_menu()
            return
        # Account/session creation itself worked -- only the display-name
        # write failed (network). Say so instead of silently looking done;
        # the account still works, submissions use the name typed at
        # submit time either way.
        status.config(
            text="Account created — the display name didn't save (network "
                 "hiccup). Doesn't matter: leaderboard rows use the name you "
                 "type when submitting.", fg=PINK)
        root.after(2200, _show_menu)

    create_btn.config(command=do_create)
    skip_btn.config(command=do_skip)


# ── tool menu ────────────────────────────────────────────────────────────

_TOOLS = [
    (L.TOOL_LIVE, L.CARD_LIVE_DESC, CYN, launch_dashboard),
    (L.TOOL_LAP, L.CARD_LAP_DESC, PRP, launch_lap_analyst),
    (L.TOOL_RACE, L.CARD_RACE_DESC, PINK, launch_race_analyst),
]


def _show_menu():
    f = _swap_content()

    hdr = tk.Frame(f, bg=BG)
    hdr.pack(fill="x", pady=(50, 8))
    global _status_lbl
    tk.Label(hdr, text=L.LAUNCHER_TITLE, font=(theme.DISPLAY, 30, "bold"),
              fg=CYN, bg=BG).pack()
    ver_row = tk.Frame(hdr, bg=BG)
    ver_row.pack()
    tk.Label(ver_row, text=L.VERSION_FMT.format(version=__version__), font=(theme.MONO, 9),
              fg=theme.GREEN if _STORE else DIM, bg=BG).pack(side="left")
    if _STORE:
        _status_lbl = None
    else:
        _status_lbl = tk.Label(ver_row, text="", font=(theme.MONO, 9), fg=DIM, bg=BG)
        _status_lbl.pack(side="left", padx=(8, 0))
        ignore_var = tk.BooleanVar(value=not config.UPDATE_CHECK_ENABLED)
        tk.Checkbutton(hdr, text=L.IGNORE_UPDATE_CHECKS, variable=ignore_var,
                       command=lambda: _toggle_ignore_updates(ignore_var), bg=BG, fg=DIM,
                       selectcolor=PANEL2, activebackground=BG, activeforeground=FG,
                       font=(theme.MONO, 8), bd=0, highlightthickness=0).pack(pady=(2, 0))
    tk.Label(hdr, text=L.LAUNCHER_SUBTITLE, font=(theme.BODY, 11),
              fg=DIM, bg=BG).pack(pady=(2, 4))
    if config.SUPABASE_ACCESS_TOKEN and config.PSN_NAME:
        tk.Label(hdr, text=L.SIGNED_IN_AS_FMT.format(name=config.PSN_NAME),
                  font=(theme.BODY, 9), fg=DIM, bg=BG).pack()
    _paint_update_status()

    cards = tk.Frame(f, bg=BG)
    cards.pack(expand=True)

    for title, desc, color, cmd in _TOOLS:
        _build_card(cards, title, desc, color, cmd)

    foot = tk.Frame(f, bg=BG)
    foot.pack(side="bottom", fill="x", pady=16)

    # your own pages, in the middle above the small print
    mine = tk.Frame(f, bg=BG)
    mine.pack(side="bottom", pady=(8, 0))

    tk.Label(foot, text=L.FOOTER_NOTE,
              font=(theme.BODY, 8), fg=DIM2, bg=BG).pack(side="left", padx=24)

    theme_lbl = tk.Label(
        foot, text=(L.THEME_LIGHT if config.THEME == "dark" else L.THEME_DARK),
        font=(theme.BODY, 9, "underline"), fg=DIM, bg=BG, cursor="hand2")
    theme_lbl.pack(side="right", padx=(0, 24))
    theme_lbl.bind("<Button-1>", lambda e: _toggle_theme())

    tui_lbl = tk.Label(foot, text="Terminal UI", font=(theme.BODY, 9, "underline"), fg=DIM, bg=BG, cursor="hand2")
    tui_lbl.pack(side="right", padx=(0, 24))
    tui_lbl.bind("<Button-1>", lambda e: launch_tui())

    demo_lbl = tk.Label(foot, text="Try the demo", font=(theme.BODY, 9, "underline"), fg=CYN, bg=BG, cursor="hand2")
    demo_lbl.pack(side="right", padx=(0, 24))
    demo_lbl.bind("<Button-1>", lambda e: launch_demo())

    global _habit_lbl
    _habit_lbl = tk.Label(f, text="", font=(theme.BODY, 11), fg=CYN, bg=BG, wraplength=theme.px(820), justify="center")
    _habit_lbl.pack(side="bottom", pady=(6, 0))
    _habits()

    records_lbl = tk.Label(mine, text=L.RECORDS,
                           font=(theme.BODY, 11, "underline"), fg=FG, bg=BG,
                           cursor="hand2")
    records_lbl.pack(side="left", padx=14)
    records_lbl.bind("<Button-1>", lambda e: _show_records())

    progress_lbl = tk.Label(mine, text="Progress", font=(theme.BODY, 11, "underline"), fg=FG, bg=BG, cursor="hand2")
    progress_lbl.pack(side="left", padx=14)
    progress_lbl.bind("<Button-1>", lambda e: review_ui.ProgressWindow(root, config.load().get("LAPS_FOLDER")))

    driver_lbl = tk.Label(mine, text="Driver", font=(theme.BODY, 11, "underline"), fg=FG, bg=BG, cursor="hand2")
    driver_lbl.pack(side="left", padx=14)
    driver_lbl.bind("<Button-1>", lambda e: driver_ui.DriverWindow(root, config.load().get("LAPS_FOLDER")))

    garage_lbl = tk.Label(mine, text="Garage", font=(theme.BODY, 11, "underline"), fg=FG, bg=BG, cursor="hand2")
    garage_lbl.pack(side="left", padx=14)
    garage_lbl.bind("<Button-1>", lambda e: garage_ui.GarageWindow(root, config.load().get("LAPS_FOLDER")))

    paddock_lbl = tk.Label(mine, text="Paddock", font=(theme.BODY, 11, "underline"), fg=FG, bg=BG, cursor="hand2")
    paddock_lbl.pack(side="left", padx=14)
    paddock_lbl.bind("<Button-1>", lambda e: paddock_ui.open_window(root, config.load().get("LAPS_FOLDER")))

    backup_lbl = tk.Label(mine, text=L.BACKUP_LAPS,
                           font=(theme.BODY, 11, "underline"), fg=FG, bg=BG,
                           cursor="hand2")
    backup_lbl.pack(side="left", padx=14)
    backup_lbl.bind("<Button-1>", lambda e: _show_backup())

    if not config.SUPABASE_ACCESS_TOKEN:
        link = tk.Label(foot, text=L.CREATE_ACCOUNT,
                         font=(theme.BODY, 9, "underline"), fg=CYN, bg=BG,
                         cursor="hand2")
        link.pack(side="right", padx=24)
        link.bind("<Button-1>", lambda e: _show_onboarding(from_menu=True))
    else:
        logout_link = tk.Label(foot, text=L.LOG_OUT,
                         font=(theme.BODY, 9, "underline"), fg=DIM, bg=BG,
                         cursor="hand2")
        logout_link.pack(side="right", padx=24)
        logout_link.bind("<Button-1>", lambda e: _do_logout())


def _toggle_theme():
    """Flips the saved theme and asks the user to relaunch -- the color
    constants above are module-level and used throughout every widget in
    this file (and lap_analyst/race_analyst), so re-skinning live without
    rebuilding every open window isn't worth the risk. Dashboard keeps its
    own fixed dark palette regardless (its colors are inline, not themed)."""
    new_theme = "light" if config.THEME == "dark" else "dark"
    config.THEME = new_theme
    config.save(THEME=new_theme)
    from tkinter import messagebox
    messagebox.showinfo(
        "Theme",
        f"Switched to {new_theme} mode. Close and reopen TRACE (or just "
        f"the tool you launch next) to see it.", parent=root)


def _show_records():
    """Best lap per car and track, from the saved lap files (see records.py)."""
    records.show_records(root, dict(bg=BG, panel=PANEL, fg=FG, dim=DIM, accent=CYN))


def _show_backup():
    """Where backups go, how often, back up now, put one back (see backup_ui.py)."""
    backup_ui.BackupWindow(root)


def _habits():
    """Days in a row and what you drove on this day, on the menu. Also really deletes the laps that waited 30 days."""
    def work():
        try:
            lapbook.purge()
            folder = config.load().get("LAPS_FOLDER")
            _post(_show_habits, {**habits.summary(folder), "week": weekly.monday_line(records.scan_laps(folder))})
        except Exception:
            pass

    threading.Thread(target=work, daemon=True).start()


def _habit_text(h):
    n = h["streak"]
    row = "" if n < 2 else f"{n} days in a row" + ("." if h["driven_today"] else ". Drive today to keep it going.")
    return "   ".join(x for x in (h.get("week", ""), row, h["on_this_day"]) if x)


def _show_habits(h):
    try:
        if _habit_lbl is not None and _habit_lbl.winfo_exists():
            _habit_lbl.config(text=_habit_text(h))
    except tk.TclError:
        pass                      # the menu has been swapped for another page


def _auto_backup():
    """The backup TRACE makes by itself, if it is switched on and due. Quiet: a failure must never get in the way."""
    def work():
        try:
            backup.run_auto()
        except Exception:
            pass

    threading.Thread(target=work, daemon=True).start()


def _do_logout():
    """Clear the local Supabase session so the account menu shows signed-out
    state again. PSN_NAME is left alone so it still pre-fills next time.

    Accounts are anonymous (no email/password), so there is no way to sign
    back into one after logging out -- the laps already submitted stay on
    the leaderboard but can't be edited or deleted from here any more.
    Warn before doing it."""
    from tkinter import messagebox
    if not messagebox.askyesno(
            "Log out?",
            "TRACE accounts have no email or password, so once you log out "
            "you can't sign back into this one.\n\n"
            "Laps you've already submitted stay on the leaderboard, but you "
            "won't be able to manage them. You can create a new free account "
            "any time.\n\nLog out anyway?", parent=root):
        return
    config.SUPABASE_ACCESS_TOKEN = ""
    config.SUPABASE_REFRESH_TOKEN = ""
    config.SUPABASE_USER_ID = ""
    if not config.save(
        SUPABASE_ACCESS_TOKEN="",
        SUPABASE_REFRESH_TOKEN="",
        SUPABASE_USER_ID="",
    ):
        messagebox.showwarning(
            "Log out", "Logged out for this session, but TRACE couldn't update its "
            "settings file -- you may be signed back in next launch.", parent=root)
    _show_menu()


def _build_card(parent, title, desc, color, cmd):
    card = tk.Frame(parent, bg=PANEL, width=theme.px(250), height=theme.px(300), cursor="hand2",
                     highlightthickness=1, highlightbackground=DIM2)
    card.pack(side="left", padx=16, pady=10)
    card.pack_propagate(False)

    tk.Frame(card, bg=color, height=4).pack(fill="x", side="top")

    body = tk.Frame(card, bg=PANEL)
    body.pack(fill="both", expand=True, padx=20, pady=20)

    tk.Label(body, text=title, font=(theme.BODY, 15, "bold"), fg=color,
              bg=PANEL, wraplength=theme.px(200), justify="left").pack(anchor="w", pady=(4, 10))
    tk.Label(body, text=desc, font=(theme.BODY, 9), fg=DIM, bg=PANEL,
              wraplength=theme.px(190), justify="left").pack(anchor="w")

    launch_lbl = tk.Label(body, text=L.LAUNCH, font=(theme.BODY, 10, "bold"),
                           fg=color, bg=PANEL)
    launch_lbl.pack(anchor="w", side="bottom")

    clickable = [card, body, launch_lbl] + body.winfo_children()

    def on_enter(_e=None):
        card.config(highlightbackground=color, highlightthickness=2)

    def on_leave(_e=None):
        card.config(highlightbackground=DIM2, highlightthickness=1)

    for w in clickable:
        w.bind("<Button-1>", lambda e: cmd())
        w.bind("<Enter>", on_enter)
        w.bind("<Leave>", on_leave)


def main(argv=None):
    """Open the TRACE launcher. `gt7telem tui` (or --tui) opens the terminal edition instead, and so does a machine
    with no display (for example an SSH session), where the desktop windows can't open."""
    global root
    args = sys.argv[1:] if argv is None else list(argv)
    if "tui" in args or "--tui" in args:
        from .tui import main as tui_main
        sys.exit(tui_main())
    theme.enable_dpi_awareness()
    try:
        root = tk.Tk()
    except tk.TclError:
        from .tui import main as tui_main
        print("No display found: opening the terminal edition.")
        sys.exit(tui_main())
    root.title(L.window_title(L.LAUNCHER_WINDOW_TOOL, __version__))
    root.configure(bg=BG)
    theme.style_ttk(root)   # scrollbars, tables and drop-downs in the windows opened from here
    root.resizable(True, True)
    theme.fit_window(root, WIN_W, WIN_H, 760, 560)

    if config.ONBOARDING_DONE:
        _show_menu()
    else:
        _show_onboarding()

    root.after(150, _poll_ui)
    _check_for_update()
    root.after(300, _auto_backup)

    root.mainloop()


if __name__ == "__main__":
    main()
