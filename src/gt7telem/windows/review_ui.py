"""The review screens: a lap or a race in ten seconds, one corner in slow motion, and progress at every track."""

from __future__ import annotations

import queue
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk

from .. import config
from ..analysis import corners, reviews
from ..data import trackshape
from ..laps import records
from ..look import share_card, theme, units

DARK = dict(bg=theme.BG, panel=theme.BG1, btn=theme.BG3, fg=theme.TXT, mid=theme.MID, line="#3a3a40", good=theme.GREEN,
            ranks=(theme.BAD, theme.GOLD, theme.TEAL_2))
PERFECT_LAPS = 10


def analyst_colours(bg, panel, btn, fg, dim, good, ranks) -> dict:
    """The analysts' own palette, which follows the light / dark theme."""
    light = config.THEME == "light"
    return dict(bg=bg, panel=panel, btn=btn, fg=fg, mid=dim if light else theme.MID, line=dim if light else DARK["line"], good=good, ranks=ranks)


class Worker:
    """Runs slow work off the UI thread and hands the result back on it. Only the newest job's answer is delivered."""

    def __init__(self, widget):
        self.widget, self.q, self.gen, self.timer = widget, queue.SimpleQueue(), 0, None

    def run(self, work, done):
        self.gen += 1
        gen = self.gen

        def go():
            try:
                self.q.put((gen, done, work(), None))
            except Exception as e:
                self.q.put((gen, done, None, e))

        threading.Thread(target=go, daemon=True).start()
        if self.timer is None:
            self.timer = self.widget.after(60, self._poll)

    def _poll(self):
        self.timer = None
        try:
            gen, done, value, err = self.q.get_nowait()
        except queue.Empty:
            self.timer = self.widget.after(60, self._poll)
            return
        if gen == self.gen:
            done(value, err)
        else:
            self.timer = self.widget.after(60, self._poll)

    def stop(self):
        self.gen += 1
        if self.timer is not None:
            self.widget.after_cancel(self.timer)
            self.timer = None


def _button(parent, text, command, c, main=False):
    return tk.Button(parent, text=text, command=command, bg=theme.RED if main else c["btn"], fg="#ffffff" if main else c["fg"],
                     relief="flat", bd=0, highlightthickness=0, activebackground=theme.RED_DIM, activeforeground="#ffffff",
                     font=(theme.MONO, 9, "bold"), padx=12, pady=5, cursor="hand2")


class ReviewView(tk.Frame):
    """One review on screen. `on_full` opens the graphs, `on_corner(item)` the slow-motion view, `on_speak(lines)` reads it out."""

    def __init__(self, parent, colours=None, on_full=None, on_corner=None, on_speak=None, empty="Load a lap to see its review."):
        self.c = {**DARK, **(colours or {})}
        super().__init__(parent, bg=self.c["bg"])
        self.on_full, self.on_corner, self.on_speak, self.review = on_full, on_corner, on_speak, None
        self.labels: list = []
        self.message(empty)

    def message(self, text):
        for w in self.winfo_children():
            w.destroy()
        self.labels, self.review = [], None
        self._text(self, text, self.c["mid"], (theme.BODY, 12)).pack(expand=True)

    def _text(self, parent, text, colour, font, **kw):
        w = tk.Label(parent, text=units.text(text), fg=colour, bg=kw.pop("bg", self.c["bg"]), font=font, justify="left", anchor="w", **kw)
        self.labels.append(w)
        return w

    def show(self, review: reviews.Review):
        for w in self.winfo_children():
            w.destroy()
        self.labels, self.review, c = [], review, self.c
        foot = tk.Frame(self, bg=c["bg"])
        foot.pack(side="bottom", fill="x", padx=28, pady=(6, 18))
        if self.on_full:
            _button(foot, "FULL DATA", self.on_full, c).pack(side="right", padx=(6, 0))
        _button(foot, "SAVE PICTURE", self.save_picture, c).pack(side="right", padx=(6, 0))
        if self.on_speak and review.spoken:
            _button(foot, "READ IT OUT", lambda: self.on_speak(review.spoken), c).pack(side="right")
        self.status = self._text(foot, "", c["mid"], (theme.BODY, 9))
        self.status.pack(side="left")

        body = tk.Frame(self, bg=c["bg"])
        body.pack(fill="both", expand=True, padx=28, pady=(20, 0))
        body.columnconfigure(0, weight=3, uniform="r")
        body.columnconfigure(1, weight=2, uniform="r")
        body.rowconfigure(0, weight=1)
        left = tk.Frame(body, bg=c["bg"])
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 24))
        self._text(left, "   ".join(x for x in (review.track, review.car, review.when) if x), c["mid"], (theme.BODY, 10)).pack(anchor="w")
        self._text(left, review.big, c["fg"], (theme.IMPACT, 44)).pack(anchor="w")
        quicker = "quicker" in review.headline
        self._text(left, review.headline, c["good"] if quicker or review.kind == "RACE" else c["ranks"][1], (theme.DISPLAY, 16, "bold")).pack(anchor="w")
        if review.line:
            self._text(left, review.line, c["mid"], (theme.BODY, 11)).pack(anchor="w", pady=(2, 10))
        for i, item in enumerate(review.items):
            self._card(left, item, c["ranks"][i % 3])
        if review.good:
            self._note(left, "WHAT WENT WELL", review.good, c["good"])
        if review.fix:
            self._note(left, "NEXT RACE, JUST DO THIS" if review.kind == "RACE" else "NEXT LAP, JUST DO THIS", review.fix, c["fg"])
        if review.perfect:
            self._note(left, "YOUR PERFECT LAP", review.perfect, c["fg"])
        self.map = tk.Canvas(body, bg=c["bg"], highlightthickness=0, width=200, height=200)
        self.map.grid(row=0, column=1, sticky="nsew")
        self.map.bind("<Configure>", lambda _e: self.draw_map())
        left.bind("<Configure>", lambda e: [w.config(wraplength=max(200, e.width - 40)) for w in self.labels if w.winfo_exists()])

    def _card(self, parent, item, colour):
        bg = self.c["panel"]
        outer = tk.Frame(parent, bg=colour)
        outer.pack(fill="x", pady=3)
        card = tk.Frame(outer, bg=bg)
        card.pack(fill="both", expand=True, padx=(4, 0))
        top = tk.Frame(card, bg=bg)
        top.pack(fill="x", padx=12, pady=(7, 0))
        self._text(top, item.title, self.c["fg"], (theme.DISPLAY, 12, "bold"), bg=bg).pack(side="left")
        self._text(top, item.cost, colour, (theme.MONO, 12, "bold"), bg=bg).pack(side="right")
        self._text(card, item.text, self.c["mid"], (theme.BODY, 10), bg=bg).pack(anchor="w", padx=12, pady=(1, 8))
        if item.span and self.on_corner:
            self._text(top, "WATCH IT", self.c["fg"], (theme.MONO, 8, "bold"), bg=bg).pack(side="right", padx=14)

            def bind(w):
                w.config(cursor="hand2")
                w.bind("<Button-1>", lambda _e: self.on_corner(item))
                for x in w.winfo_children():
                    bind(x)
            bind(card)

    def _note(self, parent, title, text, colour):
        self._text(parent, title, self.c["mid"], (theme.MONO, 8)).pack(anchor="w", pady=(10, 0))
        self._text(parent, text, colour, (theme.BODY, 12, "bold")).pack(anchor="w")

    def draw_map(self):
        cv, m = self.map, self.review.map if self.review else None
        cv.delete("all")
        if not m:
            return
        w, h, pad = cv.winfo_width(), cv.winfo_height(), 24
        x0, x1, z0, z1 = min(m["x"]), max(m["x"]), min(m["z"]), max(m["z"])
        k = min((w - 2 * pad) / max(1.0, x1 - x0), (h - 2 * pad) / max(1.0, z1 - z0))
        if k <= 0:
            return
        ox, oy = (w - k * (x1 - x0)) / 2, (h - k * (z1 - z0)) / 2

        def pts(p):          # +Z points down the screen, like every other TRACE map
            return [v for x, z in zip(p["x"], p["z"]) for v in (ox + (x - x0) * k, oy + (z - z0) * k)]
        cv.create_line(*pts(m), fill=self.c["line"], width=5, joinstyle="round")
        spans = [i for i, item in enumerate(self.review.items) if item.span]
        for n, part in zip(spans, m["parts"]):
            p = pts(part)
            cv.create_line(*p, fill=self.c["ranks"][n % 3], width=8, joinstyle="round", capstyle="round")

    def add_perfect(self, text):
        if self.review is not None:
            r = self.review
            r.perfect = text
            self.show(r)

    def save_picture(self):
        path = filedialog.asksaveasfilename(parent=self, title="Save picture", defaultextension=".png", initialfile="trace_review.png",
                                            filetypes=[("PNG picture", "*.png")])
        if path:
            self.write_picture(path)

    def write_picture(self, path):
        try:
            Path(path).write_bytes(share_card.render_review(self.review))
            self.status.config(text=f"Saved {Path(path).name}")
        except Exception as e:
            self.status.config(text=f"Couldn't save the picture: {e}")


class CornerWindow(tk.Toplevel):
    """You against the reference through one corner, slowed down."""
    SPEEDS = (("1/4 SPEED", 0.25), ("1/2 SPEED", 0.5), ("FULL SPEED", 1.0))

    def __init__(self, master, item, view, versus="your best", colours=None):
        super().__init__(master)
        self.c, self.view, self.versus = {**DARK, **(colours or {})}, view, versus
        c = self.c
        self.title(f"TRACE - {item.title}")
        self.configure(bg=c["bg"])
        theme.fit_window(self, 760, 620, 560, 480)
        self.rate, self.t, self.timer, self.last, self.playing = 0.5, 0.0, None, None, True
        self.length = float(max(view["you"]["t"][-1], view["best"]["t"][-1]))
        tk.Label(self, text=f"{item.title}   {item.cost} lost", fg=c["fg"], bg=c["bg"], font=(theme.DISPLAY, 16, "bold")).pack(anchor="w", padx=20, pady=(16, 0))
        tk.Label(self, text=units.text(item.text), fg=c["mid"], bg=c["bg"], font=(theme.BODY, 11), wraplength=theme.px(700), justify="left").pack(anchor="w", padx=20)
        self.cv = tk.Canvas(self, bg=c["bg"], highlightthickness=0)
        self.cv.pack(fill="both", expand=True, padx=12, pady=6)
        self.cv.bind("<Configure>", lambda _e: self.draw_track())
        row = tk.Frame(self, bg=c["bg"])
        row.pack(fill="x", padx=20)
        self.you = tk.Label(row, text="", fg=c["ranks"][0], bg=c["bg"], font=(theme.MONO, 12, "bold"))
        self.you.pack(side="left")
        self.best = tk.Label(row, text="", fg=c["ranks"][2], bg=c["bg"], font=(theme.MONO, 12, "bold"))
        self.best.pack(side="right")
        row = tk.Frame(self, bg=c["bg"])
        row.pack(fill="x", padx=18, pady=(8, 16))
        self.play_btn = _button(row, "PAUSE", self.toggle, c, main=True)
        self.play_btn.pack(side="left", padx=2)
        _button(row, "AGAIN", self.again, c).pack(side="left", padx=2)
        self.speed_btns = {}
        for text, rate in self.SPEEDS:
            b = _button(row, text, lambda r=rate: self.set_rate(r), c)
            b.pack(side="left", padx=2)
            self.speed_btns[rate] = b
        self.set_rate(0.5)
        self.tick()

    def points(self, side):
        """Canvas coordinates of one car's line: the real map, or two lanes when the lap has no positions."""
        w, h, pad = max(50, self.cv.winfo_width()), max(50, self.cv.winfo_height()), 40
        if not self.view["map"]:
            y = h * (0.4 if side == "you" else 0.6)
            span = self.view["to"] - self.view["from"]
            return lambda p: (pad + (p["pos"] - self.view["from"]) / span * (w - 2 * pad), y)
        both = [self.view["you"], self.view["best"]]
        x0, x1 = min(b["x"].min() for b in both), max(b["x"].max() for b in both)
        z0, z1 = min(b["z"].min() for b in both), max(b["z"].max() for b in both)
        k = min((w - 2 * pad) / max(1.0, x1 - x0), (h - 2 * pad) / max(1.0, z1 - z0))
        ox, oy = (w - k * (x1 - x0)) / 2, (h - k * (z1 - z0)) / 2
        return lambda p: (ox + (p["x"] - x0) * k, oy + (p["z"] - z0) * k)

    def draw_track(self):
        cv = self.cv
        cv.delete("all")
        self.at = {}
        for edge in self.view["road"]:
            to = self.points("you")
            cv.create_line(*[v for x, z in edge for v in to({"x": x, "z": z, "pos": 0.0})], fill=self.c["line"], width=2)
        for side, colour in (("best", self.c["ranks"][2]), ("you", self.c["ranks"][0])):
            to, s = self.points(side), self.view[side]
            line = [v for i in range(len(s["pos"])) for v in to({k: s[k][i] for k in ("x", "z", "pos")})]
            cv.create_line(*line, fill=colour, width=2)
            self.at[side] = (to, cv.create_oval(0, 0, 0, 0, fill=colour, outline="#ffffff", width=2))
        self.place()

    def place(self):
        for side, label in (("you", "YOU"), ("best", self.versus.upper())):
            now = reviews.at_time(self.view[side], self.t)
            if getattr(self, "at", None):
                to, dot = self.at[side]
                x, y = to(now)
                self.cv.coords(dot, x - 8, y - 8, x + 8, y + 8)
                self.cv.tag_raise(dot)
            doing = "BRAKE" if now["brake"] > 0.05 else "THROTTLE" if now["throttle"] > 0.2 else "COAST"
            (self.you if side == "you" else self.best).config(text=f"{label}  {units.speed(now['speed']):.0f} {units.speed_unit()}  {doing}")

    def tick(self):
        now = time.monotonic()
        if self.playing:
            self.t += self.rate * min(0.2, now - (self.last if self.last is not None else now))
            if self.t >= self.length + 0.3:
                self.t = 0.0
        self.last = now
        self.place()
        self.timer = self.after(33, self.tick)

    def toggle(self):
        self.playing = not self.playing
        self.play_btn.config(text="PAUSE" if self.playing else "PLAY")

    def again(self):
        self.t, self.playing = 0.0, True
        self.play_btn.config(text="PAUSE")

    def set_rate(self, rate):
        self.rate = rate
        for r, b in self.speed_btns.items():
            b.config(bg=theme.RED_DIM if r == rate else self.c["btn"], fg="#ffffff" if r == rate else self.c["fg"])

    def destroy(self):
        if self.timer is not None:
            self.after_cancel(self.timer)
            self.timer = None
        super().destroy()


# ── lap reviews from files ─────────────────────────────────────────────────────
def others(data, path, folder, limit=PERFECT_LAPS) -> list:
    """[(row, frame)] of your fastest other saved laps for the same car and track."""
    from ..analysis.lap_charts import load_lap, theory_candidates

    out = []
    for row in theory_candidates(records.scan_laps(folder), data, path, limit) if folder else []:
        try:
            out.append((row, load_lap(row["path"])[1]))
        except Exception:
            continue
    return out


def build_lap(data, df, path, folder, dfb=None, data_b=None):
    """(review, reference frame, what it is called). Against Lap B when one is loaded, else your best other lap."""
    pool = others(data, path, folder)
    lap_s = float(data.get("lap_time_s") or 0)
    if dfb is not None:
        ref, ref_s, versus = dfb, float((data_b or {}).get("lap_time_s") or 0), "the replay" if (data_b or {}).get("replay") else "Lap B"
    elif pool:
        ref, ref_s, versus = pool[0][1], pool[0][0]["time_s"], "your best"
    else:
        ref, ref_s, versus = None, 0.0, "your best"
    r = reviews.lap_review(df, data, ref, lap_s, ref_s, versus)
    perfect = reviews.perfect_lap([("this", df), *((str(i), f) for i, (_row, f) in enumerate(pool))])
    if perfect:
        r.perfect = perfect["text"]
    return r, ref, versus


class LapReviewPane(ReviewView):
    """A ReviewView that builds its own review on a worker thread."""

    def __init__(self, parent, **kw):
        super().__init__(parent, on_corner=self.watch, **kw)
        self.worker = Worker(self)
        self.df = self.ref = None
        self.versus = "your best"

    def load(self, data, df, path, folder, dfb=None, data_b=None):
        self.message("Reading your lap...")
        self.df = df

        def done(value, err):
            if err is not None:
                self.message("This lap can't be reviewed. The graphs may still work.")
                return
            review, self.ref, self.versus = value
            self.show(review)
        self.worker.run(lambda: build_lap(data, df, path, folder, dfb, data_b), done)

    def watch(self, item):
        view = reviews.corner_view(self.df, self.ref, item.span) if self.ref is not None else None
        if view is None:
            self.status.config(text="There isn't enough data to replay that corner.")
            return None
        return CornerWindow(self, item, view, self.versus, self.c)

    def destroy(self):
        self.worker.stop()
        super().destroy()


class RaceReviewPane(LapReviewPane):
    def load_race(self, data, df):
        self.message("Reading your race...")

        def work():
            from ..analysis.race_charts import race_lap_frames
            review = reviews.race_review(df, data)
            frames = {f[0]: f[2] for f in race_lap_frames(df)}
            return review, frames

        def done(value, err):
            if err is not None:
                self.message("This race can't be reviewed. The graphs may still work.")
                return
            review, self.frames = value
            self.show(review)
        self.worker.run(work, done)

    def watch(self, item):
        """The worst lap at that corner against the best lap of the race."""
        from ..analysis import corners
        timed = {n: float(f["t"].iloc[-1] - f["t"].iloc[0]) for n, f in self.frames.items()}
        best = min(timed, key=timed.get)
        ref = self.frames[best]
        worst, cost = None, 0.0
        for n, f in self.frames.items():
            lost = corners._time_between(corners._prepare(f), *item.span) - corners._time_between(corners._prepare(ref), *item.span) if n != best else 0.0
            if cost < lost <= 3.0:
                worst, cost = n, lost
        if worst is None:
            self.status.config(text="There isn't enough data to replay that corner.")
            return None
        self.df, self.ref, self.versus = self.frames[worst], ref, f"lap {best}"
        shown = reviews.Item(f"{item.title}, lap {worst}", reviews.secs(cost), item.text, item.turn, item.span)
        return super().watch(shown)


class LapReviewWindow(tk.Toplevel):
    """REVIEW LAST LAP on the Dashboard."""

    def __init__(self, master, path, folder, on_speak=None):
        super().__init__(master)
        self.title("TRACE - Lap Review")
        self.configure(bg=theme.BG)
        theme.fit_window(self, 980, 700, 760, 560)
        self.pane = LapReviewPane(self, on_speak=on_speak, empty="Reading your lap...")
        self.pane.pack(fill="both", expand=True)
        from ..analysis.lap_charts import load_lap
        try:
            data, df = load_lap(path)
        except Exception:
            self.pane.message("Couldn't open that lap.")
            return
        self.pane.load(data, df, path, folder)


# ── progress ───────────────────────────────────────────────────────────────────
class ProgressWindow(tk.Toplevel):
    def __init__(self, master, folder):
        super().__init__(master)
        self.title("TRACE - Progress")
        self.configure(bg=theme.BG)
        theme.fit_window(self, 900, 600, 700, 480)
        self.folder, self.rows, self.tracks, self.shown = folder, [], [], None
        self.worker, self.detail = Worker(self), Worker(self)
        tk.Label(self, text="Progress", fg=theme.TXT, bg=theme.BG, font=(theme.DISPLAY, 18, "bold")).pack(anchor="w", padx=22, pady=(16, 6))
        body = tk.Frame(self, bg=theme.BG)
        body.pack(fill="both", expand=True, padx=22, pady=(0, 18))
        side = tk.Frame(body, bg=theme.BG)
        side.pack(side="left", fill="y")
        self.list = tk.Listbox(side, width=34, bg=theme.BG1, fg=theme.TXT, selectbackground=theme.RED_DIM, selectforeground="#ffffff",
                               relief="flat", highlightthickness=0, activestyle="none", font=(theme.BODY, 10), exportselection=False)
        bar = ttk.Scrollbar(side, command=self.list.yview)
        self.list.config(yscrollcommand=bar.set)
        self.list.pack(side="left", fill="y")
        bar.pack(side="left", fill="y")
        self.list.bind("<<ListboxSelect>>", lambda _e: self.pick())
        self.main = tk.Frame(body, bg=theme.BG)
        self.main.pack(side="left", fill="both", expand=True, padx=(24, 0))
        self.name = self._label("Reading your laps...", theme.TXT, (theme.DISPLAY, 14, "bold"))
        self.big = self._label("", theme.GREEN, (theme.IMPACT, 40))
        self.line = self._label("", theme.MID, (theme.BODY, 11))
        self.cv = tk.Canvas(self.main, bg=theme.BG, highlightthickness=0, height=theme.px(170))
        self.cv.pack(fill="x", pady=12)
        self.cv.bind("<Configure>", lambda _e: self.draw())
        self.fixed = self._label("", theme.TXT, (theme.BODY, 12))
        self.todo = self._label("", theme.TXT, (theme.BODY, 12))
        self.main.bind("<Configure>", lambda e: [w.config(wraplength=max(200, e.width - 10)) for w in (self.line, self.fixed, self.todo)])
        self.worker.run(lambda: reviews.progress_list(records.scan_laps(folder)), self.loaded)

    def _label(self, text, colour, font):
        w = tk.Label(self.main, text=text, fg=colour, bg=theme.BG, font=font, justify="left", anchor="w")
        w.pack(anchor="w", pady=1)
        return w

    def loaded(self, tracks, err):
        self.tracks = tracks or []
        for p in self.tracks:
            self.list.insert("end", f" {p['track']}  ·  {p['car']}")
        if not self.tracks:
            self.name.config(text="No saved laps yet")
            self.line.config(text="Record some laps in the Live Dashboard and they show up here.")
            return
        self.list.selection_set(0)
        self.pick()

    def pick(self):
        sel = self.list.curselection()
        if not sel:
            return
        p = self.shown = self.tracks[sel[0]]
        self.name.config(text=f"{p['track']}  ·  {p['car']}")
        better = p["gain"] >= 0.005
        self.big.config(text=f"-{p['gain']:.1f} s" if p["gain"] >= 0.05 else f"-{p['gain']:.2f} s" if better else reviews.short_time(p["best"]),
                        fg=theme.GREEN if better else theme.TXT)
        self.line.config(text=reviews.progress_words(p))
        self.fixed.config(text="")
        self.todo.config(text="")
        self.draw()
        self.detail.run(lambda: self.read(p), self.read_done)

    def read(self, p):
        from ..analysis.lap_charts import load_lap
        data, best = load_lap(p["best_path"])
        fixed = reviews.corners_fixed(load_lap(p["first_path"])[1], best) if p["first_path"] != p["best_path"] else []
        where = corners.layout(best)
        fixed = [(trackshape.with_names(f"turn {n}", where), s) for n, s in fixed]
        perfect = reviews.perfect_lap([("best", best), *((str(i), f) for i, (_r, f) in enumerate(others(data, p["best_path"], self.folder)))])
        return fixed, perfect

    def read_done(self, value, err):
        if err is not None or value is None:
            return
        fixed, perfect = value
        if fixed:
            self.fixed.config(text="Fixed since day one: " + ", ".join(f"{n} ({reviews.secs(s)})" for n, s in fixed[:3]) + ".")
        if perfect:
            self.todo.config(text=perfect["text"])

    def draw(self):
        cv, p = self.cv, self.shown
        cv.delete("all")
        if not p or len(p["days"]) < 2:
            return
        w, h, pad = cv.winfo_width(), cv.winfo_height(), 34
        times = [t for _d, t in p["days"]]
        lo, hi = min(times), max(times)
        span = max(hi - lo, 0.05)
        pts = [(pad + i * (w - 2 * pad) / (len(times) - 1), pad + (hi - t) / span * (h - 2 * pad)) for i, t in enumerate(times)]
        # lower on the screen is quicker, so the line falls as you improve
        cv.create_line(*[v for q in pts for v in q], fill=theme.TEAL_2, width=3)
        for (x, y), t in zip(pts, times):
            colour = theme.GREEN if t == lo else theme.TEAL_2
            cv.create_oval(x - 5, y - 5, x + 5, y + 5, fill=colour, outline="")
        for i in {0, times.index(lo), len(times) - 1}:
            x, y = pts[i]
            anchor = "w" if i == 0 else "e" if i == len(times) - 1 else "center"
            cv.create_text(x, y - 16, text=reviews.short_time(times[i]), fill=theme.TXT, font=(theme.MONO, 10, "bold"), anchor=anchor)

    def destroy(self):
        self.worker.stop()
        self.detail.stop()
        super().destroy()
