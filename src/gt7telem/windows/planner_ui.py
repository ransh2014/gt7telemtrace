"""STRATEGY PLANNER window: recorded races in, top three strategies out, with a lap-time chart per stint."""

from __future__ import annotations

import json
import math
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk

from .. import config
from ..look import theme
from ..raceeng import controller as C
from ..raceeng import data as D
from ..raceeng import model as M
from ..raceeng import planner as P
from ..raceeng.practice import practice_plan
from ..raceeng.report import format_plan

FIELDS = (                       # label, key, default
    ("Race laps (0 = timed)", "laps", "20"), ("Race minutes", "minutes", "0"),
    ("Pit lane loss (s)", "pit", "20"), ("Refuel rate (fuel/s)", "rate", "10"),
    ("Tyre change (s)", "tyre", "4"), ("Mandatory stops", "stops", "0"),
    ("Required compounds (comma)", "required", ""), ("Start fuel", "fuel", "100"),
)
CONFIG_KEYS = {"pit": "ENGINEER_PIT_LOSS_S", "rate": "ENGINEER_REFUEL_RATE", "tyre": "ENGINEER_TYRE_CHANGE_S",
               "stops": "ENGINEER_MANDATORY_STOPS", "required": "ENGINEER_REQUIRED",
               "minutes": "ENGINEER_RACE_MINUTES"}
COLOURS = (theme.RED_2, theme.TEAL_2, theme.GOLD, theme.GREEN, theme.TXT, theme.MID)


def plan_from(files_compounds, values: dict, tyre_wear: bool):
    """(plan, model, rules) from [(path, [compounds])] and the form's strings. Pure enough to test without a window."""
    laps = []
    for path, compounds in files_compounds:
        laps += [lp.as_dict() for lp in D.load_race_file(path, compounds)]
    model = M.fit(laps, tyre_wear=tyre_wear)

    def num(k):
        try:
            return float(values.get(k) or 0)
        except ValueError:
            raise ValueError(f"'{values.get(k)}' is not a number") from None

    rules = P.Rules(laps=int(num("laps")), minutes=num("minutes"), pit_loss_s=num("pit"), refuel_rate=num("rate"),
                    tyre_change_s=num("tyre"), mandatory_stops=int(num("stops")),
                    required=tuple(c.strip() for c in values.get("required", "").split(",") if c.strip()),
                    start_fuel=num("fuel") or None)
    return P.plan(model, rules), model, rules


def draw_chart(cv: tk.Canvas, strategy):
    """Predicted lap time, one line per stint."""
    cv.delete("all")
    w, h = max(200, cv.winfo_width()), max(120, cv.winfo_height())
    times = [t for s in strategy.stints for t in s.lap_times]
    if not times:
        return
    lo, hi = min(times), max(times)
    span = max(hi - lo, 0.5)
    left, right, top, bottom = 62, 12, 16, 22
    n = len(times)

    def xy(i, t):
        return (left + (w - left - right) * i / max(1, n - 1), top + (h - top - bottom) * (1 - (t - lo) / span))

    for frac in (0.0, 0.5, 1.0):
        t = lo + span * frac
        _x, y = xy(0, t)
        cv.create_line(left, y, w - right, y, fill=theme.LINE2)
        cv.create_text(left - 6, y, text=f"{t:.2f}s", fill=theme.MID, font=(theme.MONO, 8), anchor="e")
    i = 0
    for k, s in enumerate(strategy.stints):
        colour = COLOURS[k % len(COLOURS)]
        pts = [xy(i + j, t) for j, t in enumerate(s.lap_times)]
        if len(pts) > 1:
            cv.create_line(*[v for p in pts for v in p], fill=colour, width=2)
        else:
            x, y = pts[0]
            cv.create_oval(x - 2, y - 2, x + 2, y + 2, fill=colour, outline="")
        if len(strategy.stints) <= 8:
            cv.create_text(pts[0][0] + 2, h - 10, text=f"{s.compound} {s.laps}", fill=colour,
                           font=(theme.MONO, 8), anchor="w")
        i += s.laps


class PlannerWindow(tk.Toplevel):
    def __init__(self, master=None, laps_folder=None):
        super().__init__(master)
        self.title("TRACE - Strategy Planner")
        self.configure(bg=theme.BG)
        theme.fit_window(self, 900, 800, 720, 640)
        self.laps_folder = laps_folder or config.load().get("LAPS_FOLDER")
        self.files: list = []          # [(Path, compounds)]
        self.plan = None
        cfg = config.load()
        theme.heading(self, "Strategy Planner").pack(anchor="w", padx=16, pady=(14, 0))
        top = tk.Frame(self, bg=theme.BG)
        top.pack(fill="x", padx=10, pady=8)
        self.entries = {}
        for i, (label, key, default) in enumerate(FIELDS):
            tk.Label(top, text=label.upper(), fg=theme.MID, bg=theme.BG, font=(theme.MONO, 8)).grid(
                row=i // 4 * 2, column=i % 4, sticky="w", padx=6)
            e = tk.Entry(top, width=18, bg=theme.BG3, fg=theme.TXT, insertbackground=theme.TXT, relief="flat",
                         font=(theme.MONO, 11))
            value = cfg.get(CONFIG_KEYS.get(key, ""), default)
            if key == "laps" and float(cfg.get("ENGINEER_RACE_MINUTES", 0) or 0) > 0:
                value = "0"            # the last race set up here was a timed one
            e.insert(0, (f"{value:g}" if isinstance(value, float) else str(value)) or default)
            e.grid(row=i // 4 * 2 + 1, column=i % 4, sticky="w", padx=6, pady=(0, 6))
            self.entries[key] = e
        self.wear_var = tk.BooleanVar(value=str(cfg.get("ENGINEER_TYRE_WEAR")) != "off")
        tk.Checkbutton(top, text="TYRE WEAR ON IN THIS RACE", variable=self.wear_var, bg=theme.BG, fg=theme.TXT,
                       selectcolor=theme.BG3, activebackground=theme.BG, font=(theme.MONO, 9), bd=0, highlightthickness=0, activeforeground=theme.TXT).grid(
            row=4, column=0, columnspan=2, sticky="w", padx=6)
        self.learn_var = tk.BooleanVar(value=bool(cfg.get("ENGINEER_LEARN_PITS", True)))
        tk.Checkbutton(top, text="LEARN MY PIT STOPS (LIVE)", variable=self.learn_var, bg=theme.BG, fg=theme.TXT,
                       selectcolor=theme.BG3, activebackground=theme.BG, font=(theme.MONO, 9),
                       command=lambda: config.save(ENGINEER_LEARN_PITS=bool(self.learn_var.get()))).grid(
            row=4, column=2, columnspan=2, sticky="w", padx=6)

        files = tk.Frame(self, bg=theme.BG)
        files.pack(fill="x", padx=16)
        row = tk.Frame(files, bg=theme.BG)
        row.pack(fill="x")
        self._button(row, "ADD RECORDED RACE", self._add).pack(side="left")
        self._button(row, "CLEAR", self._clear).pack(side="left", padx=6)
        tk.Label(row, text="Compounds per stint of the selected race:", fg=theme.MID, bg=theme.BG,
                 font=(theme.MONO, 8)).pack(side="left", padx=(12, 4))
        self.compounds = tk.Entry(row, width=28, bg=theme.BG3, fg=theme.TXT, insertbackground=theme.TXT,
                                  relief="flat", font=(theme.MONO, 10))
        self.compounds.pack(side="left")
        self._button(row, "SET", self._set_compounds).pack(side="left", padx=6)
        self.listbox = tk.Listbox(files, height=4, bg=theme.BG1, fg=theme.TXT, relief="flat",
                                  selectbackground=theme.RED_DIM, selectforeground="#ffffff", bd=0, highlightthickness=0, activestyle="none",
                                  font=(theme.MONO, 9), exportselection=False)
        self.listbox.pack(fill="x", pady=4)
        self.listbox.bind("<<ListboxSelect>>", lambda _e: self._selected())

        bar = tk.Frame(self, bg=theme.BG)
        bar.pack(fill="x", padx=16, pady=(4, 0))
        self.go = self._button(bar, "PLAN THE RACE", self._run, main=True)
        self.go.pack(side="left")
        self._button(bar, "USE TIMED PIT STOPS", self._use_timed).pack(side="left", padx=6)
        self._button(bar, "PRACTICE PLAN", self._practice).pack(side="left")
        self.status = tk.Label(bar, text="", fg=theme.GOLD, bg=theme.BG, font=(theme.MONO, 9))
        self.status.pack(side="left", padx=10)
        self.which = ttk.Combobox(bar, state="readonly", width=44, values=[])
        self.which.pack(side="right")
        self.which.bind("<<ComboboxSelected>>", lambda _e: self._chart())
        self.text = tk.Text(self, height=12, bg=theme.BG1, fg=theme.TXT, relief="flat", wrap="word",
                            font=(theme.MONO, 10), bd=0, highlightthickness=0, padx=12, pady=10)
        self.text.pack(fill="both", expand=True, padx=16, pady=8)
        self.canvas = tk.Canvas(self, height=200, bg=theme.CBG, highlightthickness=0)
        self.canvas.pack(fill="x", padx=16, pady=(0, 16))
        self.canvas.bind("<Configure>", lambda _e: self._chart())

    def _button(self, parent, text, command, main=False):
        return theme.button(parent, text, command, main=main)

    def _add(self):
        paths = filedialog.askopenfilenames(parent=self, title="Recorded races", initialdir=self.laps_folder,
                                            filetypes=[("TRACE race", "race_*.json"), ("JSON", "*.json")])
        for p in paths:
            self.add_file(Path(p))

    def add_file(self, path: Path):
        try:
            with open(path, encoding="utf-8-sig") as f:
                stints = D.stint_count(json.load(f).get("samples") or [])
        except Exception as e:
            self.status.config(text=f"Couldn't read {path.name}: {e}")
            return
        comps = C.read_compounds(path) or ["Medium"] * max(1, stints)
        self.files.append((path, comps))
        self._refresh()

    def _refresh(self):
        self.listbox.delete(0, "end")
        for path, comps in self.files:
            self.listbox.insert("end", f"{path.name}   [{', '.join(comps)}]")

    def _clear(self):
        self.files = []
        self._refresh()

    def _selected(self):
        sel = self.listbox.curselection()
        if sel:
            self.compounds.delete(0, "end")
            self.compounds.insert(0, ", ".join(self.files[sel[0]][1]))

    def _set_compounds(self):
        sel = self.listbox.curselection()
        comps = [c.strip().title() for c in self.compounds.get().split(",") if c.strip()]
        if not sel or not comps:
            self.status.config(text="Pick a race and type its compounds, e.g. Medium, Hard")
            return
        path = self.files[sel[0]][0]
        self.files[sel[0]] = (path, comps)
        try:
            C.write_compounds(path, comps)
        except OSError as e:
            self.status.config(text=f"Not saved: {e}")
        self._refresh()

    def _learned(self) -> dict:
        """Stops timed at the track of the first race in the list (laps/<track>/races/<file>)."""
        return C.pit_file().learned(self.files[0][0].parent.parent.name) if self.files else {}

    def _use_timed(self):
        got = self._learned()
        for key, name in (("pit", "pit_loss_s"), ("rate", "refuel_rate"), ("tyre", "tyre_change_s")):
            if name in got:
                self.entries[key].delete(0, "end")
                self.entries[key].insert(0, f"{got[name]:.1f}")
        self.status.config(text="Filled in from your own stops here." if got else
                           "No timed stops at this track yet." if self.files else "Add a recorded race first.")

    def _practice(self):
        laps = [lp.as_dict() for p, c in self.files for lp in D.load_race_file(p, c)]
        need = [c.strip().title() for c in self.entries["required"].get().split(",") if c.strip()]
        longest = {}
        if self.plan and self.plan.ok:
            for s in self.plan.strategies[0].stints:
                longest[s.compound] = max(longest.get(s.compound, 0), s.laps)
        comps = sorted({*need, *(lp["compound"] for lp in laps)} or {"Medium"})
        steps = practice_plan(laps, comps, bool(self.wear_var.get()), longest, bool(self._learned()))
        self.text.delete("1.0", "end")
        self.text.insert("1.0", "PRACTICE PLAN\n\n" + "\n".join(f"{i}. {s}" for i, s in enumerate(steps, 1)))

    def _run(self):
        values = {k: e.get().strip() for k, e in self.entries.items()}
        saved = {}
        for key, name in CONFIG_KEYS.items():
            try:
                if key == "required":
                    saved[name] = values[key]
                    continue
                n = float(values[key] or 0)
                if math.isfinite(n) and (n > 0 or key != "rate"):       # no refuel rate is a blank box, not zero
                    saved[name] = int(n) if key == "stops" else n
            except ValueError:
                pass
        try:
            if float(values["laps"] or 0) > 0:
                saved["ENGINEER_RACE_MINUTES"] = 0.0          # counted in laps, so not a timed race
        except ValueError:
            pass
        config.save(**saved)          # the live engineer picks up the same race rules within seconds
        if not self.files:
            self.status.config(text="Race rules saved for the live engineer. Add a recorded race to get a plan.")
            return
        self.go.config(state="disabled")
        self.status.config(text="Planning...")
        args, wear = list(self.files), bool(self.wear_var.get())
        result: list = []

        def work():                    # off the UI thread: a 24 h race must not freeze the window
            try:
                result.append(plan_from(args, values, wear))
            except Exception as e:
                result.append(e)

        worker = threading.Thread(target=work, daemon=True)
        worker.start()

        def check():
            if worker.is_alive():
                self.after(50, check)
            else:
                self._done(result[0])

        check()

    def _done(self, res):
        self.go.config(state="normal")
        if isinstance(res, Exception):
            self.status.config(text=str(res))
            return
        self.plan, model, _rules = res
        self.status.config(text="" if self.plan.ok else self.plan.msg)
        self.text.delete("1.0", "end")
        self.text.insert("1.0", format_plan(self.plan, model.fuel_per_lap > 0))
        names = [f"#{i} {s.label()}"[:60] for i, s in enumerate(self.plan.strategies, 1)]
        self.which.config(values=names)
        if names:
            self.which.current(0)
        self._chart()

    def _chart(self):
        if self.plan and self.plan.strategies:
            draw_chart(self.canvas, self.plan.strategies[max(0, self.which.current())])
