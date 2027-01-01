"""The Dashboard's MORE window: units, the shift beep, the new best sound, today's goal and the race screen on top.
Every change counts straight away; there is nothing to save."""

from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import filedialog

from .. import config
from ..look import theme
from ..sound import sounds

GOAL_MAX = 500


class ExtrasWindow(tk.Toplevel):
    """`car()`: the car in the Dashboard's CAR box. `changed()`: called after every change.
    `session`: the current recording, whose replay switch is here. `chase()`: opens the laps you can chase."""

    def __init__(self, master, car, changed, session, chase=None):
        super().__init__(master)
        self.title("TRACE - More")
        self.configure(bg=theme.BG)
        theme.fit_window(self, 620, 800, 520, 480)
        self.car, self.changed = (car() or "").strip(), changed

        f = self._part("Units")
        self.imperial = tk.BooleanVar(value=config.UNITS == "imperial")
        self._check(f, "Show mph and °F", self.imperial, lambda: self._save(UNITS="imperial" if self.imperial.get() else "metric"))
        self._say(f, "Your recordings stay the same either way.")

        f = self._part("Shift beep")
        self.shift = tk.BooleanVar(value=bool(config.SHIFT_BEEP))
        self._check(f, "Beep when it's time to change gear", self.shift, lambda: self._save(SHIFT_BEEP=self.shift.get()))
        row = self._row(f)
        self._text(row, "Beep at")
        now = sounds.shift_rpm(self.car)
        self.rpm = tk.StringVar(value=str(now) if now else "")
        e = self._entry(row, self.rpm, 7)
        e.config(state="normal" if self.car else "disabled")
        self._text(row, f"rpm in the {self.car}" if self.car else "rpm (get in a car first)")
        self._button(row, "TEST", sounds.beep).pack(side="right")
        self._say(f, "Leave it empty to use GT7's own shift light. Each car keeps its own number.")

        f = self._part("New best lap")
        self.best = tk.StringVar(value=config.BEST_SOUND if config.BEST_SOUND in dict(sounds.BEST_CHOICES) else "off")
        row = self._row(f)
        for key, name in sounds.BEST_CHOICES:
            tk.Radiobutton(row, text=name, value=key, variable=self.best, command=self._pick_best, bg=theme.BG1, fg=theme.TXT, selectcolor=theme.BG3,
                           activebackground=theme.BG1, activeforeground=theme.TXT, font=(theme.BODY, 11), highlightthickness=0).pack(side="left", padx=(0, 12))
        self._button(row, "TEST", self._test_best).pack(side="right")
        self.note = self._say(f, "")
        self._show_file()

        f = self._part("Today's goal")
        row = self._row(f)
        self._text(row, "Drive")
        self.goal = tk.StringVar(value=str(config.GOAL_LAPS or ""))
        self._entry(row, self.goal, 5)
        self._text(row, "laps today")
        self.clean = tk.BooleanVar(value=bool(config.GOAL_CLEAN))
        self._check(f, "Only count laps that stayed on the road", self.clean, lambda: self._save(GOAL_CLEAN=self.clean.get()))
        self._say(f, "Laps you save with Record Lap or AUTO LAP count. Leave it empty for no goal.")

        f = self._part("Record a replay")
        self.replay = tk.BooleanVar(value=session.replay)
        self._check(f, "I'm watching a replay", self.replay, lambda: setattr(session, "replay", self.replay.get()))
        self._say(f, "Tick this, then play a GT7 replay, such as the fastest one on a time trial board. Its laps go in the track's replays "
                     "folder, to load as lap B. They never count as yours. It switches off when you close the Dashboard.")
        self.talk = tk.BooleanVar(value=bool(config.COMMENTATOR))
        self._check(f, "Call it like a TV commentator", self.talk, lambda: self._save(COMMENTATOR=self.talk.get()))
        if chase is not None:
            row = self._row(f)
            self._text(row, "Race a replay or a friend's lap with the live DELTA")
            self._button(row, "CHASE A LAP", chase).pack(side="right")

        f = self._part("Race screen")
        self.top = tk.BooleanVar(value=bool(config.RACE_ON_TOP))
        self._check(f, "Keep it on top of every other window", self.top, lambda: self._save(RACE_ON_TOP=self.top.get()))

        self.rpm.trace_add("write", lambda *_: self._typed_rpm())
        self.goal.trace_add("write", lambda *_: self._typed_goal())
        self.bind("<Escape>", lambda _e: self.destroy())

    # ── pieces ──
    def _part(self, name):
        tk.Label(self, text=name, fg=theme.TXT, bg=theme.BG, font=(theme.DISPLAY, 12, "bold")).pack(anchor="w", padx=20, pady=(12, 3))
        f = tk.Frame(self, bg=theme.BG1, padx=14, pady=8)
        f.pack(fill="x", padx=20)
        return f

    def _row(self, parent):
        row = tk.Frame(parent, bg=theme.BG1)
        row.pack(fill="x", pady=2)
        return row

    def _text(self, parent, text):
        tk.Label(parent, text=text, fg=theme.TXT, bg=theme.BG1, font=(theme.BODY, 11)).pack(side="left", padx=(0, 6))

    def _say(self, parent, text):
        w = tk.Label(parent, text=text, fg=theme.MID, bg=theme.BG1, font=(theme.BODY, 9), justify="left", wraplength=theme.px(520))
        w.pack(anchor="w")
        return w

    def _check(self, parent, text, var, command):
        tk.Checkbutton(parent, text=text, variable=var, command=command, bg=theme.BG1, fg=theme.TXT, selectcolor=theme.BG3, activebackground=theme.BG1,
                       activeforeground=theme.TXT, font=(theme.BODY, 11), highlightthickness=0, bd=0).pack(anchor="w")

    def _entry(self, parent, var, width):
        e = tk.Entry(parent, textvariable=var, width=width, bg=theme.BG3, fg=theme.TXT, insertbackground=theme.TXT, relief="flat", justify="center",
                     disabledbackground=theme.BG2, font=(theme.MONO, 11))
        e.pack(side="left", padx=(0, 6), ipady=2)
        return e

    def _button(self, parent, text, command):
        return tk.Button(parent, text=text, command=command, bg=theme.BG3, fg=theme.TXT, relief="flat", bd=0, activebackground=theme.LINE2,
                         activeforeground=theme.TXT, font=(theme.MONO, 9, "bold"), padx=10, pady=2, cursor="hand2")

    # ── changes ──
    def _save(self, **kw):
        for k, v in kw.items():
            setattr(config, k, v)
        config.save(**kw)
        self.changed()

    @staticmethod
    def _number(text, top):
        digits = "".join(c for c in text if c.isdigit())[:6]
        return min(top, int(digits)) if digits else 0

    def _typed_rpm(self):
        n = self._number(self.rpm.get(), 30000)
        if n and n < 1000:
            return                            # still typing
        sounds.set_shift_rpm(self.car, n)
        self.changed()

    def _typed_goal(self):
        self._save(GOAL_LAPS=self._number(self.goal.get(), GOAL_MAX))

    def _pick_best(self):
        if self.best.get() == "file":
            path = filedialog.askopenfilename(parent=self, title="Pick a sound", filetypes=sounds.FILE_TYPES)
            if not path and not config.BEST_SOUND_FILE:
                self.best.set(config.BEST_SOUND if config.BEST_SOUND != "file" else "off")
                return
            self._save(BEST_SOUND="file", **({"BEST_SOUND_FILE": path} if path else {}))
        else:
            self._save(BEST_SOUND=self.best.get())
        self._show_file()

    def _show_file(self):
        self.note.config(fg=theme.MID, text=f"Plays {Path(config.BEST_SOUND_FILE).name}. Click the button again to change it." if self.best.get() == "file"
                         else "Plays when a lap you save beats your best in that car on that track.")

    def _test_best(self):
        if self.best.get() == "off":
            self.note.config(text="It's off. Pick one of the other two to hear it.")
            return
        self._show_file()
        sounds.new_best(lambda: self.after(0, lambda: self.note.config(text="This computer couldn't play that file. Try a .wav.", fg=theme.GOLD)))
