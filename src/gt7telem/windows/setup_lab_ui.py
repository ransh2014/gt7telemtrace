"""The Setup Lab window: what to change now, how many laps to drive, and what the stopwatch said."""

from __future__ import annotations

import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import ttk

from ..analysis import setup_lab
from ..laps import records
from ..look import theme
from .review_ui import DARK, Worker, _button

POLL_MS = 3000
RESULT = {"keep": ("KEPT", theme.GREEN), "drop": ("PUT BACK", theme.BAD), "skip": ("SKIPPED", theme.MID)}


def stamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def recent_pairs(rows) -> list:
    """[(car, track)], the ones you drove last first."""
    out = {}
    for r in sorted(rows, key=lambda r: r["recorded_at"], reverse=True):
        if not r["incomplete"]:
            out.setdefault((r["car"].casefold(), r["track"].casefold()), (r["car"], r["track"]))
    return list(out.values())


class SetupLabWindow(tk.Toplevel):
    def __init__(self, master, folder, say=None, path=None, now=stamp):
        super().__init__(master)
        self.title("TRACE - Setup Lab")
        self.configure(bg=theme.BG)
        theme.fit_window(self, 940, 620, 760, 540)
        self.folder, self.say, self.path, self.now = folder, say or (lambda _t: None), path, now
        self.lab, self.pairs, self.timer = None, [], None
        self.scan, self.read = Worker(self), Worker(self)
        tk.Label(self, text="Setup Lab", fg=theme.TXT, bg=theme.BG, font=(theme.DISPLAY, 18, "bold")).pack(anchor="w", padx=22, pady=(16, 0))
        self.where = tk.Label(self, text="One change at a time. The stopwatch decides.", fg=theme.MID, bg=theme.BG, font=(theme.BODY, 10))
        self.where.pack(anchor="w", padx=22)
        self.body = tk.Frame(self, bg=theme.BG)
        self.body.pack(fill="both", expand=True, padx=22, pady=(10, 18))
        self._text(self.body, "Reading your laps...", theme.MID, 12).pack(anchor="w")
        self.scan.run(lambda: recent_pairs(records.scan_laps(folder)), self.start_page)

    def _text(self, parent, text, colour, size=11, bold=False, font=None, wrap=0):
        return tk.Label(parent, text=text, fg=colour, bg=parent["bg"], justify="left", anchor="w", wraplength=theme.px(wrap),
                        font=(font or (theme.DISPLAY if bold else theme.BODY), size, *(("bold",) if bold else ())))

    def _clear(self):
        for w in self.body.winfo_children():
            w.destroy()

    # -- choosing -------------------------------------------------------------------------------
    def start_page(self, pairs, err=None):
        self.stop_timer()
        self._clear()
        self.lab, self.pairs = None, pairs or []
        self.where.config(text="One change at a time. The stopwatch decides.")
        if not self.pairs:
            self._text(self.body, "No saved laps yet", theme.TXT, 14, True).pack(anchor="w")
            self._text(self.body, "Record a lap with the car and track filled in on the Dashboard, then open this again.", theme.MID, 11).pack(anchor="w")
            return
        self._text(self.body, "CAR AND TRACK", theme.MID, 8, font=theme.MONO).pack(anchor="w", pady=(6, 2))
        self.pick = ttk.Combobox(self.body, state="readonly", width=70, values=[f"{c}  ·  {t}" for c, t in self.pairs])
        self.pick.current(0)
        self.pick.pack(anchor="w")
        self._text(self.body, "DRIVEN WHEELS", theme.MID, 8, font=theme.MONO).pack(anchor="w", pady=(16, 2))
        row = tk.Frame(self.body, bg=theme.BG)
        row.pack(anchor="w")
        self.driven = tk.StringVar(value="rear")
        for key, name in setup_lab.DRIVEN:
            tk.Radiobutton(row, text=name, value=key, variable=self.driven, **self._tick()).pack(side="left", padx=(0, 16))
        self._text(self.body, "WHAT YOU CAN CHANGE ON THIS CAR", theme.MID, 8, font=theme.MONO).pack(anchor="w", pady=(16, 2))
        self.parts = {}
        for key, name in setup_lab.PARTS:
            v = self.parts[key] = tk.BooleanVar(value=True)
            tk.Checkbutton(self.body, text=name, variable=v, **self._tick()).pack(anchor="w")
        self._text(self.body, "Use a time trial or a race with tyre wear and fuel off, so only the setup changes. Do a few warm-up laps first. "
                              "Turn on AUTO LAP so every lap is saved.", theme.MID, 10, wrap=700).pack(anchor="w", pady=(16, 12))
        row = tk.Frame(self.body, bg=theme.BG)
        row.pack(anchor="w")
        _button(row, "START", self.begin, DARK, main=True).pack(side="left")
        self.resume = _button(row, "CARRY ON WHERE I LEFT OFF", self.carry_on, DARK)
        self.pick.bind("<<ComboboxSelected>>", lambda _e: self.picked())
        self.picked()

    def _tick(self) -> dict:
        return dict(bg=theme.BG, fg=theme.TXT, selectcolor=theme.BG3, activebackground=theme.BG, activeforeground=theme.TXT, bd=0,
                    highlightthickness=0, font=(theme.BODY, 11))

    def pair(self):
        return self.pairs[self.pick.current()]

    def picked(self):
        """Guess the driven wheels from the newest lap, and offer to carry on."""
        car, track = self.pair()
        saved = setup_lab.load(car, track, self.path)
        if saved is not None and saved.stage != "done":
            self.resume.pack(side="left", padx=8)
        else:
            self.resume.pack_forget()

        def work():
            from ..analysis.lap_charts import load_lap
            rows = [r for r in records.scan_laps(self.folder) if not r["incomplete"] and (r["car"].casefold(), r["track"].casefold()) == (
                car.casefold(), track.casefold())]
            return setup_lab.guess_driven(load_lap(max(rows, key=lambda r: r["recorded_at"])["path"])[1])
        self.read.run(work, lambda v, err: self.driven.set(v) if err is None and v and self.lab is None else None)

    def begin(self):
        car, track = self.pair()
        self.lab = setup_lab.Lab(car, track, self.driven.get(), [k for k, v in self.parts.items() if v.get()], since=self.now())
        setup_lab.save(self.lab, self.path)
        self.lab_page()
        self.poll()

    def carry_on(self):
        self.lab = setup_lab.load(*self.pair(), self.path)
        self.lab_page()
        self.poll()

    # -- the lab --------------------------------------------------------------------------------
    def lab_page(self):
        self._clear()
        lab = self.lab
        self.where.config(text=f"{lab.car}  ·  {lab.track}")
        left = tk.Frame(self.body, bg=theme.BG)
        left.pack(side="left", fill="both", expand=True)
        right = tk.Frame(self.body, bg=theme.BG1, highlightthickness=1, highlightbackground=theme.LINE2)
        right.pack(side="right", fill="y", padx=(20, 0))
        n, want = lab.laps_now()
        idea = lab.idea
        head, big, why = {
            "base": ("STEP 1", "Drive it as it is", "I need a few normal laps first, so I know what the car does and how quick you are."),
            "change": ("CHANGE THIS IN GT7", "", ""), "test": ("NOW DRIVE", "", ""), "back": ("PUT IT BACK", "", ""),
            "done": ("FINISHED", lab.total_text(), "Save this setup in GT7 so you don't lose it."),
        }[lab.stage]
        s = setup_lab.SETTINGS.get(idea["setting"]) if idea else None
        if lab.last and lab.stage != "test":
            self._text(left, lab.last, theme.GREEN if lab.last.startswith("Keep") else theme.GOLD, 13, True, wrap=480).pack(anchor="w", pady=(0, 14))
        self._text(left, head, theme.MID, 9, font=theme.MONO).pack(anchor="w")
        if s and lab.stage in ("change", "test", "back"):
            big = s.name
            step = "back to where it was" if lab.stage == "back" else setup_lab.words(idea["setting"], idea["way"])
            self._text(left, big, theme.TXT, 22, True, wrap=520).pack(anchor="w")
            self._text(left, step, theme.TEAL_2, 20, True, wrap=520).pack(anchor="w")
            self._text(left, f"In the menu: {s.menu}.", theme.MID, 10, wrap=500).pack(anchor="w", pady=(2, 10))
            if lab.stage != "back":
                self._text(left, f"{setup_lab.problem_text(idea['problem'])}. {idea['why']}", theme.TXT, 11, wrap=500).pack(anchor="w")
        else:
            self._text(left, big, theme.TXT, 22, True, wrap=520).pack(anchor="w")
            self._text(left, why, theme.TXT, 11, wrap=500).pack(anchor="w", pady=(4, 0))
        if lab.stage in ("base", "test"):
            row = tk.Frame(left, bg=theme.BG)
            row.pack(anchor="w", pady=(18, 4))
            for i in range(want):
                c = tk.Canvas(row, width=theme.px(26), height=theme.px(26), bg=theme.BG, highlightthickness=0)
                c.create_oval(3, 3, theme.px(24), theme.px(24), fill=theme.GREEN if i < n else theme.BG3, outline="")
                c.pack(side="left", padx=2)
            self._text(left, lab.last or f"{n} of {want} good laps. Laps with a big mistake don't count.", theme.MID, 11, wrap=500).pack(anchor="w")
        row = tk.Frame(left, bg=theme.BG)
        row.pack(anchor="w", side="bottom")
        if lab.stage in ("change", "back"):
            _button(row, "I'VE CHANGED IT" if lab.stage == "change" else "IT'S BACK", self.changed, DARK, main=True).pack(side="left")
        if lab.stage == "change":
            _button(row, "CAN'T DO THAT, SKIP", self.skip, DARK).pack(side="left", padx=8)
        if lab.stage != "done":
            _button(row, "FINISH HERE", self.finish, DARK).pack(side="left", padx=8 if lab.stage in ("base", "test") else 0)
        else:
            _button(row, "NEW TEST", lambda: self.start_page(self.pairs), DARK, main=True).pack(side="left")
        self._text(right, "SO FAR", theme.MID, 8, font=theme.MONO).pack(anchor="w", padx=14, pady=(12, 4))
        if not lab.tried:
            self._text(right, "Nothing tried yet", theme.MID, 10, wrap=250).pack(anchor="w", padx=14)
        for t in lab.tried[-8:]:
            word, colour = RESULT[t["result"]]
            self._text(right, f"{setup_lab.SETTINGS[t['setting']].name}: {setup_lab.words(t['setting'], t['way'])}", theme.TXT, 10, wrap=250).pack(
                anchor="w", padx=14, pady=(6, 0))
            d = "" if t["delta"] is None else f"  {t['delta']:+.2f} s"
            self._text(right, word + d, colour, 9, font=theme.MONO).pack(anchor="w", padx=14)
        g = lab.total()
        if g is not None and lab.kept():
            self._text(right, f"{-g:+.2f} s a lap", theme.GREEN if g > 0 else theme.TXT, 16, True).pack(anchor="w", padx=14, pady=(16, 0), side="bottom")
            self._text(right, "SINCE YOU STARTED", theme.MID, 8, font=theme.MONO).pack(anchor="w", padx=14, side="bottom")
        tk.Frame(right, bg=theme.BG1, width=theme.px(280), height=1).pack(side="bottom")

    def _saved(self):
        setup_lab.save(self.lab, self.path)
        self.lab_page()

    def changed(self):
        self.lab.changed(self.now())
        self._saved()

    def skip(self):
        self.lab.skip()
        self.lab.last = ""
        self._saved()

    def finish(self):
        self.lab.finish()
        self.lab.last = ""
        self._saved()

    # -- new laps -------------------------------------------------------------------------------
    def poll(self):
        self.timer = None
        lab = self.lab
        if lab is None or lab.stage == "done":
            return
        if lab.stage in ("base", "test"):
            self.scan.run(lambda: self.new_laps(lab), self.got_laps)
        self.timer = self.after(POLL_MS, self.poll)

    def new_laps(self, lab):
        from ..analysis.lap_charts import load_lap
        out = []
        for r in sorted((r for r in records.scan_laps(self.folder) if lab.matches(r)), key=lambda r: r["recorded_at"]):
            out.append((Path(r["path"]).name, r["time_s"], setup_lab.measure(load_lap(r["path"])[1], lab.driven), r["recorded_at"]))
        return out

    def got_laps(self, laps, err):
        lab = self.lab
        if err is not None or not laps or lab is None:
            return
        for lap in laps:
            if lap[0] in lab.used or lab.stage not in ("base", "test"):
                continue
            text = lab.add_lap(*lap)
            if text:
                self.say(text)
        self._saved()

    def stop_timer(self):
        if self.timer is not None:
            self.after_cancel(self.timer)
            self.timer = None

    def destroy(self):
        self.stop_timer()
        self.scan.stop()
        self.read.stop()
        super().destroy()
