"""RACE SCREEN: five things in type you can read from the driving seat. Esc or a click on CLOSE leaves it."""

from __future__ import annotations

import tkinter as tk

from .. import config
from ..look import theme


class RaceScreen(tk.Toplevel):
    def __init__(self, master, full=True):
        super().__init__(master)
        self.title("TRACE - Race Screen")
        self.configure(bg="#000000")
        theme.fit_window(self, 1100, 640, 640, 400)
        self.cells = {}
        for r in (0, 1):
            self.rowconfigure(r, weight=3, uniform="r")
        self.rowconfigure(2, weight=2, uniform="r")
        for c in (0, 1):
            self.columnconfigure(c, weight=1, uniform="c")
        for key, name, r, c in (("box", "NEXT STOP", 0, 0), ("fuel", "FUEL", 0, 1), ("delta", "DELTA", 1, 0), ("laps", "LAPS LEFT", 1, 1)):
            f = tk.Frame(self, bg="#0b0b0d")
            f.grid(row=r, column=c, sticky="nsew", padx=4, pady=4)
            f.pack_propagate(False)
            tk.Label(f, text=name, fg=theme.MID, bg="#0b0b0d", font=(theme.MONO, 14, "bold")).pack(anchor="nw", padx=16, pady=(8, 0))
            v = tk.Label(f, text="--", fg=theme.TXT, bg="#0b0b0d", font=(theme.IMPACT, 80))
            v.pack(expand=True)
            self.cells[key] = v
        self.call = tk.Label(self, text="", fg=theme.TXT, bg="#000000", font=(theme.DISPLAY, 34, "bold"), justify="center")
        self.call.grid(row=2, column=0, columnspan=2, sticky="nsew", padx=16)
        tk.Button(self, text="CLOSE", command=self.destroy, bg="#000000", fg=theme.MID, relief="flat", bd=0, highlightthickness=0,
                  font=(theme.MONO, 10)).place(relx=1.0, rely=1.0, anchor="se", x=-8, y=-8)
        self.top_btn = tk.Button(self, command=self._toggle_top, bg="#000000", relief="flat", bd=0, highlightthickness=0, font=(theme.MONO, 10))
        self.top_btn.place(relx=0.0, rely=1.0, anchor="sw", x=8, y=-8)
        self.on_top()
        self.bind("<Escape>", lambda _e: self.destroy())
        self.bind("<Configure>", self._fit)
        self._size = None
        if full:
            try:
                self.attributes("-fullscreen", True)
            except tk.TclError:
                pass

    def on_top(self):
        """Above every other window, if you asked for that (the MORE window or the button down here)."""
        on = bool(config.RACE_ON_TOP)
        self.attributes("-topmost", on)
        self.top_btn.config(text="ALWAYS ON TOP: ON" if on else "ALWAYS ON TOP: OFF", fg=theme.TXT if on else theme.MID)

    def _toggle_top(self):
        config.RACE_ON_TOP = not config.RACE_ON_TOP
        config.save(RACE_ON_TOP=config.RACE_ON_TOP)
        self.on_top()

    def _fit(self, e):
        if e.widget is not self or (e.width, e.height) == self._size:
            return
        self._size = (e.width, e.height)
        big = max(28, min(int(e.height * 0.17), int(e.width * 0.09)))        # negative = pixels, so it fits any screen scaling
        for v in self.cells.values():
            v.config(font=(theme.IMPACT, -big))
        self.call.config(font=(theme.DISPLAY, -max(20, int(e.height * 0.065)), "bold"), wraplength=max(200, e.width - 60))

    def show(self, s: dict):
        """`s`: raceeng.controller.Controller.state()."""
        lap, box = s.get("lap") or 0, s.get("box")
        if box:
            n = box - lap
            self._set("box", "THIS LAP" if n <= 0 else "NEXT LAP" if n == 1 else f"{n} LAPS", theme.BAD if n <= 0 else theme.GOLD if n == 1 else theme.TXT)
        else:
            self._set("box", "NONE" if s.get("racing") else "--", theme.TXT)
        fuel, left = s.get("fuel_laps"), s.get("laps_left")
        short = fuel is not None and (fuel < 1.5 or (not box and left is not None and fuel < left - 1))
        self._set("fuel", "--" if fuel is None else f"{fuel:.1f} LAPS", theme.BAD if short else theme.TXT)
        d = s.get("delta")
        self._set("delta", "--" if d is None else f"{d:+.1f}", theme.TXT if d is None or abs(d) < 0.05 else theme.BAD if d > 0 else theme.GREEN)
        self._set("laps", "--" if left is None else str(left), theme.TXT)
        self.call.config(text=s.get("text") or s.get("last_call") or "", fg=theme.BAD if s.get("text") and s.get("urgent") else theme.TXT if s.get("text") else theme.DIM)

    def _set(self, key, text, colour):
        self.cells[key].config(text=text, fg=colour)
