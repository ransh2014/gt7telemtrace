"""The Driver window: your level, what the next one takes, and your badges."""

from __future__ import annotations

import tkinter as tk

from ..laps import driver_level, habits
from ..look import theme
from .review_ui import Worker


class DriverWindow(tk.Toplevel):
    def __init__(self, master, folder, path=None):
        super().__init__(master)
        self.title("TRACE - Driver")
        self.configure(bg=theme.BG)
        theme.fit_window(self, 860, 620, 680, 520)
        self.data = None
        self.worker = Worker(self)
        head = tk.Frame(self, bg=theme.BG)
        head.pack(fill="x", padx=24, pady=(18, 6))
        self.level = tk.Label(head, text="", fg=theme.TXT, bg=theme.BG, font=(theme.IMPACT, 48))
        self.level.pack(side="left")
        side = tk.Frame(head, bg=theme.BG)
        side.pack(side="left", fill="x", expand=True, padx=20)
        self.rank = tk.Label(side, text="Counting your laps...", fg=theme.TXT, bg=theme.BG, font=(theme.DISPLAY, 16, "bold"), anchor="w")
        self.rank.pack(anchor="w")
        self.bar = tk.Canvas(side, height=10, bg=theme.BG3, highlightthickness=0)
        self.bar.pack(fill="x", pady=6)
        self.bar.bind("<Configure>", lambda _e: self.draw())
        self.line = tk.Label(side, text="", fg=theme.MID, bg=theme.BG, font=(theme.BODY, 10), anchor="w")
        self.line.pack(anchor="w")
        self.habit = tk.Label(self, text="", fg=theme.TEAL_2, bg=theme.BG, font=(theme.BODY, 11), anchor="w", justify="left", wraplength=theme.px(800))
        self.habit.pack(fill="x", padx=24)
        self.grid_f = tk.Frame(self, bg=theme.BG)
        self.grid_f.pack(fill="both", expand=True, padx=18, pady=(10, 18))
        self.worker.run(lambda: {**driver_level.update(folder, path), "habits": habits.summary(folder, path=path) if folder else None}, self.show)

    def show(self, d, err):
        if err is not None or d is None:
            self.rank.config(text="Couldn't read your laps")
            return
        self.data = d
        self.level.config(text=str(d["level"]))
        self.rank.config(text=d["rank"])
        self.line.config(text=f"{d['to'] - d['xp']} XP to level {d['level'] + 1}   ·   {d['laps']} laps, {d['races']} races, {d['bests']} times you beat your best")
        h = d.get("habits")
        if h and h["longest"]:
            self.habit.config(text=f"{h['streak']} day{'s' if h['streak'] != 1 else ''} in a row, {h['longest']} at your longest." + (f"\n{h['on_this_day']}" if h["on_this_day"] else ""))
        self.draw()
        for i, b in enumerate(d["badges"]):
            got = b["got"]
            f = tk.Frame(self.grid_f, bg=theme.BG1, highlightthickness=1, highlightbackground=theme.GOLD if got else theme.LINE2)
            f.grid(row=i // 3, column=i % 3, sticky="nsew", padx=6, pady=6)
            tk.Label(f, text=b["name"], fg=theme.GOLD if got else theme.MID, bg=theme.BG1, font=(theme.DISPLAY, 12, "bold")).pack(anchor="w", padx=12, pady=(10, 0))
            tk.Label(f, text=b["what"], fg=theme.TXT if got else theme.MID, bg=theme.BG1, font=(theme.BODY, 9), wraplength=theme.px(220), justify="left").pack(anchor="w", padx=12)
            tk.Label(f, text="DONE" if got else f"{b['have']} / {b['need']}", fg=theme.GREEN if got else theme.MID, bg=theme.BG1,
                     font=(theme.MONO, 9, "bold")).pack(anchor="w", padx=12, pady=(4, 10))
        for k in range(3):
            self.grid_f.columnconfigure(k, weight=1, uniform="b")
        for k in range(4):
            self.grid_f.rowconfigure(k, weight=1, uniform="b")

    def draw(self):
        self.bar.delete("all")
        if self.data:
            d = self.data
            self.bar.create_rectangle(0, 0, self.bar.winfo_width() * (d["xp"] - d["from"]) / (d["to"] - d["from"]), 10, fill=theme.RED, width=0)

    def destroy(self):
        self.worker.stop()
        super().destroy()
