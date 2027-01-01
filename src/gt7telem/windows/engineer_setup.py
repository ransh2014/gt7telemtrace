"""ENGINEER SETUP: high beam flashes with a live tester, coaching, the voice, how it talks, and what it talks about."""

from __future__ import annotations

import re
import sys
import threading
import tkinter as tk
from tkinter import ttk

from .. import config
from ..look import theme
from ..raceeng import personality, voice_out
from ..raceeng.controller import lines_file

_MORE_VOICES = {"win32": "Add more in Windows settings under Speech.", "darwin": "Add more in System Settings under Accessibility, Spoken Content."}.get(
    sys.platform, "Add more with your package manager.")
ACTIONS = (("What if I box now?", "box_now"), ("When do I box?", "box"), ("How much fuel?", "fuel"), ("How many laps left?", "laps"),
           ("What position am I?", "position"), ("Last lap time?", "last"), ("How are the tyres?", "tyres"),
           ("Tyre life left?", "tyre_life"), ("How is my pace?", "pace"), ("Can I stay out?", "stay_out"), ("My mistakes so far?", "mistakes"),
           ("Places gained and lost?", "overtakes"), ("How am I doing?", "mood"), ("How far off my target?", "target"), ("How is my training corner?", "corner"),
           ("I gained a place", "place_up"), ("I lost a place", "place_down"),
           ("I'm boxing this lap", "boxing"), ("New tyres are on", "new_tyres"),
           ("Say that again", "repeat"), ("Mute / unmute", "mute"), ("Nothing", "none"))
SWITCHES = (("ENGINEER_FLASH", "Ask by flashing the high beams"),
            ("ENGINEER_PIT_HELPER", "Pit box helper: says go when the fuel is in"),
            ("ENGINEER_PUSH", "Push mode: says when you have fuel to spare"),
            ("ENGINEER_DELTA", "Lap delta: \"two tenths up\" while you drive"),
            ("ENGINEER_HEADS_UP", "Corner heads-up: a tip before the corner that keeps costing you"),
            ("ENGINEER_TYRE_LIFE", "Tyre life: about how many good laps are left"),
            ("ENGINEER_MISTAKES", "Mistakes: what a spin, a lock-up or going off cost you"),
            ("ENGINEER_OVERTAKES", "Overtakes: places gained and lost, after the race"),
            ("ENGINEER_MOOD", "Mood: a calm word when it gets messy, then fewer tips for two laps"),
            ("ENGINEER_ENDURANCE", "Long races: hourly updates and break reminders"),
            ("REVIEW_SPEAK", "Lap review out loud: two lines after each practice lap"))
STYLE_NAMES = (("Standard", "standard"), ("Chill", "chill"), ("Hype", "hype"), ("Strict", "strict"))
SAMPLE = "Box this lap. Fuel to 62, mediums."


def parse_time(text: str) -> float | None:
    """"1:31.5", "91.5" or "" (no target); None when it isn't a lap time."""
    text = text.strip().replace(",", ".")
    if not text:
        return 0.0
    m = re.fullmatch(r"(?:(\d{1,2}):)?(\d{1,3}(?:\.\d{1,3})?)", text)
    if not m or (m.group(1) and float(m.group(2)) >= 60):
        return None
    s = 60 * int(m.group(1) or 0) + float(m.group(2))
    return s if 10 <= s <= 3600 else None


def show_time(s: float) -> str:
    return "" if s <= 0 else f"{int(s // 60)}:{s % 60:06.3f}".rstrip("0").rstrip(".")


class EngineerSetup(tk.Toplevel):
    def __init__(self, master=None, flash_state=None, speak=None, list_voices=voice_out.system_voices):
        super().__init__(master)
        self.title("TRACE - Engineer Setup")
        self.configure(bg=theme.BG)
        theme.fit_window(self, 720, 620, 620, 560)
        self.flash_state, self.speak, self._timer, self.voices, self._found = flash_state, speak, None, [], None
        self.cfg = cfg = config.load()
        self._label(self, "Engineer Setup", theme.TXT, (theme.DISPLAY, 16, "bold")).pack(anchor="w", padx=18, pady=(14, 6))
        bar = tk.Frame(self, bg=theme.BG)
        bar.pack(fill="x", padx=14)
        self.pages, self.tabs = {}, {}
        self.status = self._label(self, "", theme.BAD)
        self.status.pack(side="bottom", anchor="w", padx=18, pady=(2, 10))
        for name in ("FLASHES", "COACHING", "VOICE", "LINES", "SWITCHES"):
            b = self._button(bar, name, lambda n=name: self.open(n))
            b.pack(side="left", padx=2)
            self.tabs[name], self.pages[name] = b, tk.Frame(self, bg=theme.BG)
        self._flashes(self.pages["FLASHES"], cfg)
        self._coaching(self.pages["COACHING"], cfg)
        self._voice(self.pages["VOICE"], cfg)
        self._lines(self.pages["LINES"])
        self._switches(self.pages["SWITCHES"], cfg)
        self.open("FLASHES")
        threading.Thread(target=lambda: setattr(self, "_found", list_voices()), daemon=True).start()
        self.refresh()

    # -- building blocks ------------------------------------------------------------------------
    def _label(self, parent, text, colour, font=None):
        return tk.Label(parent, text=text, fg=colour, bg=theme.BG, font=font or (theme.BODY, 10), justify="left", anchor="w",
                        wraplength=theme.px(660))

    def _head(self, parent, text):
        self._label(parent, text, theme.MID, (theme.MONO, 8)).pack(anchor="w", padx=18, pady=(14, 2))

    def _note(self, parent, text):
        self._label(parent, text, theme.MID).pack(anchor="w", padx=18)

    def _button(self, parent, text, command):
        return tk.Button(parent, text=text, command=command, bg=theme.BG3, fg=theme.TXT, relief="flat", bd=0, highlightthickness=0,
                         activebackground=theme.RED_DIM, activeforeground="#ffffff", font=(theme.MONO, 9, "bold"), padx=10, pady=4, cursor="hand2")

    def _entry(self, parent, text, width=10):
        e = tk.Entry(parent, width=width, bg=theme.BG3, fg=theme.TXT, insertbackground=theme.TXT, relief="flat", font=(theme.MONO, 11))
        e.insert(0, text)
        return e

    def _row(self, parent, pady=2):
        r = tk.Frame(parent, bg=theme.BG)
        r.pack(fill="x", padx=16, pady=pady)
        return r

    def _check(self, parent, key, text, default):
        v = tk.BooleanVar(self, value=bool(self.cfg.get(key, default)))
        tk.Checkbutton(parent, text=text, variable=v, command=lambda: self.set_switch(key), bg=theme.BG, fg=theme.TXT, selectcolor=theme.BG3,
                       activebackground=theme.BG, activeforeground=theme.TXT, bd=0, highlightthickness=0, font=(theme.BODY, 10), anchor="w").pack(anchor="w", padx=14, pady=2)
        self.vars[key] = v

    def open(self, name):
        for n, page in self.pages.items():
            page.pack_forget()
            self.tabs[n].config(bg=theme.RED_DIM if n == name else theme.BG3, fg="#ffffff" if n == name else theme.TXT)
        self.pages[name].pack(fill="both", expand=True)

    def _save(self, **kw):
        ok = config.save(**kw)
        self.status.config(text="" if ok else "Couldn't save that setting. Is the settings folder read-only?")
        return ok

    # -- pages ----------------------------------------------------------------------------------
    def _flashes(self, p, cfg):
        self._head(p, "WHAT YOUR FLASHES DO")
        names = [text for text, _cmd in ACTIONS]
        self.choice = {}
        for n, default in ((2, "box_now"), (3, "box"), (4, "fuel")):
            row = self._row(p)
            tk.Label(row, text=f"{n} flashes", width=10, anchor="w", fg=theme.TXT, bg=theme.BG, font=(theme.MONO, 10)).pack(side="left")
            box = ttk.Combobox(row, state="readonly", values=names, width=28)
            now = cfg.get(f"ENGINEER_FLASH_{n}", default)
            box.set(next((t for t, c in ACTIONS if c == now), next(t for t, c in ACTIONS if c == default)))
            box.bind("<<ComboboxSelected>>", lambda _e, n=n: self.set_flash(n))
            box.pack(side="left")
            self.choice[n] = box
        self._head(p, "TEST IT")
        self.seen = self._label(p, "", theme.GOLD, (theme.MONO, 14, "bold"))
        self.seen.pack(anchor="w", padx=18)
        self._note(p, "Be on track in GT7 with TRACE connected, then flash quickly. One flash on its own does nothing.")

    def _coaching(self, p, cfg):
        self.vars = {}
        self._head(p, "CORNER TRAINER")
        row = self._row(p)
        self._label(row, "Turn to work on", theme.TXT).pack(side="left")
        turn = int(cfg.get("ENGINEER_TRAIN_TURN", 0) or 0)
        self.turn = self._entry(row, str(turn) if turn else "", 5)
        self.turn.pack(side="left", padx=10)
        self._button(row, "SET", self.set_turn).pack(side="left")
        self._button(row, "OFF", lambda: self.set_turn("")).pack(side="left", padx=4)
        self._note(p, "Every lap it says if you took that turn better or worse than your best, and what to try next.")
        self._head(p, "TARGET TIME")
        row = self._row(p)
        self._label(row, "Lap time to hit", theme.TXT).pack(side="left")
        self.target = self._entry(row, show_time(float(cfg.get("ENGINEER_TARGET_S", 0) or 0)))
        self.target.pack(side="left", padx=10)
        self._button(row, "SET", self.set_target).pack(side="left")
        self._button(row, "OFF", lambda: self.set_target("")).pack(side="left", padx=4)
        self._note(p, "Like 1:31.5. It tells you how far off you are and which corner has the time.")
        self._head(p, "QUALIFYING")
        self._check(p, "ENGINEER_QUALI", "Qualifying mode: your time at the line, and whether to go again", False)
        self._note(p, "Switch it on yourself: GT7 doesn't say when you're qualifying. It replaces the spoken lap review.")

    def _voice(self, p, cfg):
        self._head(p, "PERSONALITY")
        row = self._row(p)
        self.styles = {}
        for text, key in STYLE_NAMES:
            b = self._button(row, text.upper(), lambda k=key: self.set_style(k))
            b.pack(side="left", padx=2)
            self.styles[key] = b
        self.style_line = self._label(p, "", theme.MID)
        self.style_line.pack(anchor="w", padx=18, pady=(4, 0))
        self._head(p, "VOICE")
        row = self._row(p)
        self.voice = ttk.Combobox(row, state="readonly", values=["Best one on this PC"], width=36)
        self.voice.set(cfg.get("ENGINEER_VOICE") or "Best one on this PC")
        self.voice.bind("<<ComboboxSelected>>", lambda _e: self.save_voice())
        self.voice.pack(side="left")
        self.voice_note = self._label(p, "Looking for voices...", theme.MID)
        self.voice_note.pack(anchor="w", padx=18, pady=(4, 0))
        self.scales = {}
        for text, key, lo, hi in (("Speed", "ENGINEER_VOICE_SPEED", 50, 200), ("Volume", "ENGINEER_VOICE_VOLUME", 0, 100)):
            row = self._row(p, 6)
            tk.Label(row, text=text, width=8, anchor="w", fg=theme.TXT, bg=theme.BG, font=(theme.BODY, 10)).pack(side="left")
            value = tk.IntVar(self)
            s = theme.slider(row, value, lo, hi, length=theme.px(300))
            s.set(round(100 * float(cfg.get(key, 1.0))))
            s.bind("<ButtonRelease-1>", lambda _e: self.save_voice())
            s.pack(side="left")
            tk.Label(row, textvariable=value, fg=theme.TXT, bg=theme.BG, font=(theme.MONO, 10), width=4, anchor="e").pack(side="left", padx=(8, 2))
            tk.Label(row, text="%", fg=theme.MID, bg=theme.BG, font=(theme.MONO, 10)).pack(side="left")
            self.scales[key] = s
        self._button(self._row(p, 10), "TEST THE VOICE", self.test_voice).pack(side="left", padx=2)
        self.set_style(str(cfg.get("ENGINEER_PERSONALITY", "standard")), save=False)

    def _lines(self, p):
        self.mine = personality.load_mine(lines_file())
        self._head(p, "WRITE YOUR OWN LINES")
        row = self._row(p)
        self.titles = {title: key for key, title in personality.TITLES.items()}
        self.when = ttk.Combobox(row, state="readonly", values=list(self.titles), width=30, height=16)
        self.when.set(next(iter(self.titles)))
        self.when.bind("<<ComboboxSelected>>", lambda _e: self.show_lines())
        self.when.pack(side="left")
        self.hint = self._label(p, "", theme.MID)
        self.hint.pack(anchor="w", padx=18, pady=4)
        self.lines = tk.Text(p, height=8, bg=theme.BG3, fg=theme.TXT, insertbackground=theme.TXT, relief="flat", wrap="word", font=(theme.BODY, 11),
                             padx=8, pady=6)
        self.lines.pack(fill="both", expand=True, padx=18)
        row = self._row(p, 8)
        for text, command in (("SAVE", self.save_lines), ("HEAR IT", self.hear_line), ("BACK TO NORMAL", self.reset_lines)):
            self._button(row, text, command).pack(side="left", padx=2)
        self.show_lines()

    def _switches(self, p, cfg):
        self._head(p, "WHAT IT TALKS ABOUT")
        for key, text in SWITCHES:
            self._check(p, key, text, True)

    # -- actions --------------------------------------------------------------------------------
    def set_flash(self, n):
        self._save(**{f"ENGINEER_FLASH_{n}": dict(ACTIONS)[self.choice[n].get()]})

    def set_switch(self, key):
        self._save(**{key: bool(self.vars[key].get())})

    def _fill(self, entry, text):
        entry.delete(0, "end")
        entry.insert(0, text)

    def set_turn(self, text=None):
        if text is not None:
            self._fill(self.turn, text)
        raw = self.turn.get().strip()
        if raw and not (raw.isdigit() and 1 <= int(raw) <= 99):
            self.status.config(text="Type a turn number, like 5.")
            return
        self._save(ENGINEER_TRAIN_TURN=int(raw or 0))

    def set_target(self, text=None):
        if text is not None:
            self._fill(self.target, text)
        s = parse_time(self.target.get())
        if s is None:
            self.status.config(text="Type a lap time like 1:31.5.")
            return
        self._save(ENGINEER_TARGET_S=s)

    def set_style(self, key, save=True):
        key = key if key in self.styles else "standard"
        for k, b in self.styles.items():
            b.config(bg=theme.RED_DIM if k == key else theme.BG3, fg="#ffffff" if k == key else theme.TXT)
        self.sample = personality.tables(key)[0]["box_now"][0].format(service="Fuel to 62, mediums.")
        self.style_line.config(text=f"\u201c{self.sample}\u201d")
        if save:
            self._save(ENGINEER_PERSONALITY=key)

    def _voice_now(self):
        name = self.voice.get()
        return ("" if name == "Best one on this PC" else name, self.scales["ENGINEER_VOICE_SPEED"].get() / 100, self.scales["ENGINEER_VOICE_VOLUME"].get() / 100)

    def save_voice(self):
        name, speed, volume = self._voice_now()
        self._save(ENGINEER_VOICE=name, ENGINEER_VOICE_SPEED=float(speed), ENGINEER_VOICE_VOLUME=float(volume))

    def test_voice(self):
        self.save_voice()
        if self.speak:
            self.speak(self.sample or SAMPLE, *self._voice_now())

    def show_lines(self):
        key = self.titles[self.when.get()]
        names = sorted(personality.allowed(key))
        self.hint.config(text="One per line, used in turn." + (f" You can use {', '.join('{' + n + '}' for n in names)}, and TRACE fills it in." if names else ""))
        self.lines.delete("1.0", "end")
        style = str(config.load().get("ENGINEER_PERSONALITY", "standard"))
        self.lines.insert("1.0", "\n".join(self.mine.get(key) or {**personality.tables(style)[0], **personality.tables(style)[1]}[key]))

    def _typed(self):
        return [x.strip() for x in self.lines.get("1.0", "end").splitlines() if x.strip()]

    def save_lines(self):
        key, lines = self.titles[self.when.get()], self._typed()
        for line in lines:
            why = personality.problem(key, line)
            if why:
                self.status.config(text=f"\u201c{line[:40]}\u201d: {why}")
                return
        self.mine = {**self.mine, key: lines} if lines else {k: v for k, v in self.mine.items() if k != key}
        self._store("Saved.")
        if not lines:
            self.show_lines()

    def _store(self, text):
        try:
            personality.save_mine(lines_file(), self.mine)
            self.status.config(text=text)
        except OSError as e:
            self.status.config(text=f"Couldn't save your lines: {e}")

    def reset_lines(self):
        self.mine.pop(self.titles[self.when.get()], None)
        self._store("Back to the original.")
        self.show_lines()

    def hear_line(self):
        key, lines = self.titles[self.when.get()], self._typed()
        if not lines or personality.problem(key, lines[0]):
            self.status.config(text="Fix the line first: " + (personality.problem(key, lines[0]) if lines else "it's empty."))
            return
        demo = {"service": "Fuel to 62, mediums.", "turn": 5, "tenths": "3 tenths", "how": "Short shift.", "target": "7.4", "used": "7.9", "loss": "4 tenths",
                "n": 8, "p": 4, "d": "2 tenths", "end": "Front", "end_l": "front"}
        if self.speak:
            self.speak(lines[0].format(**{k: demo.get(k, 5) for k in personality.allowed(key)}), *self._voice_now())

    def refresh(self):
        """Ten times a second: what the high beams are doing right now."""
        s = self.flash_state() if self.flash_state else None
        if s is None:
            text = "The race engineer is off"
        elif s["now"]:
            text = f"Counting: {s['now']}"
        elif s["last"]:
            text = f"Saw {s['last']} flash{'es' if s['last'] != 1 else ''}"
        else:
            text = "High beams on" if s["on"] else "No flashes yet"
        self.seen.config(text=text)
        if self._found is not None:
            self.voices, self._found = self._found, None
            self.voice.config(values=["Best one on this PC", *self.voices])
            self.voice_note.config(text=f"{len(self.voices)} English voices found. {_MORE_VOICES}" if self.voices else
                                   "Using this device's own voice.")
        self._timer = self.after(100, self.refresh)

    def destroy(self):
        if self._timer is not None:
            self.after_cancel(self._timer)
            self._timer = None
        super().destroy()
