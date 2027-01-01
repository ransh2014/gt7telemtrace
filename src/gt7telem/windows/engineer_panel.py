"""The race engineer on the Live Dashboard: one slim strip with the last call, and a window with every button.

ALL BUTTONS on that window puts the buttons back on the Dashboard for anyone who prefers them there (ENGINEER_FULL).
"""

from __future__ import annotations

import sys
import tkinter as tk

from .. import config
from ..look import theme

GROUPS = (("RACE", (("FUEL?", "fuel"), ("LAPS?", "laps"), ("BOX?", "box"), ("BOX NOW?", "box_now"), ("+1 LAP?", "stretch1"),
                    ("+2?", "stretch2"), ("+3?", "stretch3"), ("STAY OUT?", "stay_out"))),
          ("DRIVING", (("LAST LAP?", "last"), ("BEST?", "best"), ("PACE?", "pace"), ("TYRES?", "tyres"), ("TYRE LIFE?", "tyre_life"),
                       ("MISTAKES?", "mistakes"), ("HOW AM I DOING?", "mood"), ("PRACTISE?", "practice"))),
          ("PLACES", (("POSITION?", "position"), ("PLACE +1", "place_up"), ("PLACE -1", "place_down"), ("PLACES?", "overtakes"))),
          ("TELL IT", (("I'M BOXING", "boxing"), ("I PITTED", "pitted"), ("NEW TYRES", "new_tyres"), ("WEAR: YES", "yes"), ("WEAR: NO", "no"))),
          ("RADIO", (("TALK", "talk"), ("REPEAT", "repeat"), ("MUTE", "mute"))))
KEYS = ("Keys: F2 fuel  F3 laps  F4 box  F7 mute  F8 talk  F9 repeat\n"
        + ("On a Mac keyboard, hold fn\n" if sys.platform == "darwin" else "Controller on this PC: button 1 talk, 2 repeat, 3 mute\n")
        + "Or flash your high beams in the game")


def _button(parent, text, command, main=False, size=8):
    return tk.Button(parent, text=text, command=command, bg=theme.RED if main else theme.BG3, fg="#ffffff" if main else theme.TXT,
                     relief="flat", bd=0, highlightthickness=0, activebackground=theme.RED_DIM, activeforeground="#ffffff",
                     font=(theme.MONO, size, "bold"), padx=8, pady=3, cursor="hand2")


def _groups(parent, on_command, buttons, size=8, label_w=9):
    """The question buttons, one labelled row for each group."""
    for name, items in GROUPS:
        row = tk.Frame(parent, bg=theme.BG)
        row.pack(fill="x", pady=2)
        tk.Label(row, text=name, fg=theme.MID, bg=theme.BG, font=(theme.MONO, size), width=label_w, anchor="w").pack(side="left")
        for text, cmd in items:
            b = _button(row, text, lambda c=cmd: on_command(c), size=size)
            b.pack(side="left", padx=2)
            buttons[cmd] = b


class EngineerWindow(tk.Toplevel):
    """Everything you can ask or tell the engineer, and the way to its other windows."""

    def __init__(self, panel):
        super().__init__(panel)
        self.panel, self.buttons = panel, {}
        self.title("TRACE - Race Engineer")
        self.configure(bg=theme.BG)
        theme.fit_window(self, 820, 380, 640, 360)
        theme.heading(self, "Race Engineer").pack(anchor="w", padx=18, pady=(14, 0))
        self.call = tk.Label(self, text="Radio idle", fg=theme.MID, bg=theme.BG, font=(theme.BODY, 12), anchor="nw", justify="left", height=2)
        self.call.pack(fill="x", padx=18, pady=(2, 6))
        self.call.bind("<Configure>", lambda e: self.call.config(wraplength=max(200, e.width - 8)))
        body = tk.Frame(self, bg=theme.BG)
        body.pack(fill="x", padx=18)
        _groups(body, panel.on_command, self.buttons, size=9)
        links = tk.Frame(self, bg=theme.BG)
        links.pack(fill="x", padx=16, pady=(14, 6))
        for text, command in panel.links:
            _button(links, text, command, size=9).pack(side="left", padx=2)
        foot = tk.Frame(self, bg=theme.BG)
        foot.pack(fill="x", padx=18, pady=(6, 14))
        tk.Label(foot, text=KEYS, fg=theme.MID, bg=theme.BG, font=(theme.MONO, 8), justify="left", anchor="w").pack(side="left")
        self.full = tk.BooleanVar(value=panel.full)
        tk.Checkbutton(foot, text="ALL BUTTONS ON THE DASHBOARD", variable=self.full, command=lambda: panel.set_full(self.full.get()),
                       bg=theme.BG, fg=theme.MID, selectcolor=theme.BG3, activebackground=theme.BG, activeforeground=theme.TXT, bd=0,
                       highlightthickness=0, font=(theme.MONO, 8)).pack(side="right", anchor="s")


class EngineerPanel(tk.Frame):
    def __init__(self, parent, on_command, on_planner, on_setup=None, on_review=None, on_screen=None, on_lab=None):
        super().__init__(parent, bg=theme.BG, highlightthickness=1, highlightbackground=theme.LINE2)
        self.on_command, self.window = on_command, None
        self.links = [(t, c) for t, c in (("ENGINEER SETUP", on_setup), ("STRATEGY PLANNER", on_planner), ("SETUP LAB", on_lab),
                                          ("RACE SCREEN", on_screen)) if c is not None]
        strip = tk.Frame(self, bg=theme.BG)
        strip.pack(fill="x", padx=8, pady=5)
        tk.Label(strip, text="ENGINEER", fg=theme.RED_2, bg=theme.BG, font=(theme.MONO, 9)).pack(side="left", padx=(0, 10))
        if on_review is not None:
            _button(strip, "REVIEW LAST LAP", on_review, main=True).pack(side="right", padx=2)
        self.more = _button(strip, "ASK / MORE", self.open_window)
        self.more.pack(side="right", padx=2)
        self.mute = _button(strip, "MUTE", lambda: on_command("mute"))
        self.mute.pack(side="right", padx=2)
        _button(strip, "TALK", lambda: on_command("talk")).pack(side="right", padx=2)
        self.wear = tk.Frame(strip, bg=theme.BG)              # only there while the engineer is waiting for the answer
        for text, cmd in (("WEAR: YES", "yes"), ("WEAR: NO", "no")):
            _button(self.wear, text, lambda c=cmd: on_command(c)).pack(side="left", padx=2)
        self.call = tk.Label(strip, text="Radio idle", fg=theme.DIM, bg=theme.BG, font=(theme.MONO, 14, "bold"), justify="left", anchor="w")
        self.call.pack(side="left", fill="x", expand=True)
        self.call.bind("<Configure>", lambda e: self.call.config(wraplength=max(200, e.width - 8)))
        self.info = tk.Label(self, text="", fg=theme.GOLD, bg=theme.BG, font=(theme.MONO, 12, "bold"), anchor="w")
        self.buttons = {}
        self.all = tk.Frame(self, bg=theme.BG)
        _groups(self.all, on_command, self.buttons)
        row = tk.Frame(self.all, bg=theme.BG)
        row.pack(fill="x", pady=2)
        for text, command in self.links:
            _button(row, text, command).pack(side="left", padx=2)
        self.full = False
        if config.load().get("ENGINEER_FULL", False):
            self.set_full(True, save=False)

    def set_full(self, on: bool, save=True):
        self.full = bool(on)
        if self.full:
            self.all.pack(fill="x", padx=8, pady=(0, 6))
        else:
            self.all.pack_forget()
        if save:
            config.save(ENGINEER_FULL=self.full)

    def open_window(self):
        if self.window is None or not self.window.winfo_exists():
            self.window = EngineerWindow(self)
        self.window.lift()

    def show(self, state: dict):
        if state["text"]:
            self.call.config(text=state["text"], fg=theme.BAD if state["urgent"] else theme.TXT)
        else:
            self.call.config(fg=theme.DIM, text=self.call.cget("text") if state["racing"] else "Radio idle")
        bits = []
        if state["box"]:
            bits.append(f"BOX LAP {state['box']}  {state['service']}".strip())
        if state["target"]:
            bits.append(f"SAVE FUEL: {state['target']:.1f} / LAP")
        if state["muted"]:
            bits.append("MUTED")
        text = "   ".join(bits)
        if text != self.info.cget("text"):
            self.info.config(text=text)
            if text:
                self.info.pack(fill="x", padx=8, pady=(0, 4), after=self.winfo_children()[0])
            else:
                self.info.pack_forget()
        if bool(state.get("ask_wear")) != bool(self.wear.winfo_manager()):
            if state.get("ask_wear"):
                self.wear.pack(side="right", padx=6)
            else:
                self.wear.pack_forget()
        mute = [self.mute, self.buttons["mute"]]
        if self.window is not None and self.window.winfo_exists():
            mute.append(self.window.buttons["mute"])
            self.window.call.config(text=self.call.cget("text"), fg=self.call.cget("fg"))
        for b in mute:
            b.config(text="UNMUTE" if state["muted"] else "MUTE")
