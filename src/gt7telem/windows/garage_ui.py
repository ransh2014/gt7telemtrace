"""The Garage window: a wall of your cars, a page for each, and the car finder."""

from __future__ import annotations

import base64
import tkinter as tk
from tkinter import filedialog, ttk

from ..laps import garage
from ..look import theme
from ..look.share_card import fmt_time
from .review_ui import DARK, Worker, _button

TIER_COLOUR = {"Legend": theme.RED_2, "Old friend": theme.GOLD, "Trusted": theme.TEAL_2, "Broken in": theme.TXT, "New": theme.MID}
COLS = 3


class Scroll(tk.Frame):
    """A frame that scrolls when it's taller than the window."""

    def __init__(self, parent):
        super().__init__(parent, bg=theme.BG)
        self.cv = tk.Canvas(self, bg=theme.BG, highlightthickness=0)
        bar = ttk.Scrollbar(self, orient="vertical", command=self.cv.yview)
        self.cv.config(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.cv.pack(side="left", fill="both", expand=True)
        self.inner = tk.Frame(self.cv, bg=theme.BG)
        item = self.cv.create_window(0, 0, window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", lambda _e: self.cv.config(scrollregion=self.cv.bbox("all")))
        self.cv.bind("<Configure>", lambda e: self.cv.itemconfig(item, width=e.width))

    def wheel(self):
        """Call when the content is in place."""
        def go(e):
            if self.inner.winfo_reqheight() > self.cv.winfo_height():
                self.cv.yview_scroll(-1 if getattr(e, "num", 0) == 4 or e.delta > 0 else 1, "units")

        def bind(w):
            for ev in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
                w.bind(ev, go)
            for k in w.winfo_children():
                bind(k)
        bind(self.cv)


class GarageWindow(tk.Toplevel):
    def __init__(self, master, folder, path=None, photos=None):
        super().__init__(master)
        self.title("TRACE - Garage")
        self.configure(bg=theme.BG)
        theme.fit_window(self, 1020, 680, 800, 540)
        self.photos, self.data, self.images = photos, None, []
        self.worker = Worker(self)
        head = tk.Frame(self, bg=theme.BG)
        head.pack(fill="x", padx=22, pady=(16, 8))
        self.title_l = tk.Label(head, text="Garage", fg=theme.TXT, bg=theme.BG, font=(theme.DISPLAY, 18, "bold"))
        self.title_l.pack(side="left")
        self.tabs = {}
        for name, show in (("CAR FINDER", self.show_finder), ("MY CARS", self.show_wall)):
            self.tabs[name] = _button(head, name, show, DARK)
            self.tabs[name].pack(side="right", padx=2)
        self.body = tk.Frame(self, bg=theme.BG)
        self.body.pack(fill="both", expand=True, padx=22, pady=(0, 16))
        self._text(self.body, "Counting your laps...", theme.MID, 12).pack(anchor="w")
        self.worker.run(lambda: garage.load(folder, path), self.loaded)

    def _text(self, parent, text, colour, size=11, bold=False, font=None, wrap=0, **kw):
        return tk.Label(parent, text=text, fg=colour, bg=parent["bg"], justify="left", anchor="w", wraplength=theme.px(wrap),
                        font=(font or (theme.DISPLAY if bold else theme.BODY), size, *(("bold",) if bold else ())), **kw)

    def _page(self, tab=""):
        for w in self.body.winfo_children():
            w.destroy()
        self.images = []
        for name, b in self.tabs.items():
            b.config(bg=theme.RED_DIM if name == tab else theme.BG3)

    def loaded(self, data, err):
        self.data = data or {"cars": [], "tracks": []}
        self.show_wall()

    def _empty(self):
        self._text(self.body, "No cars yet", theme.TXT, 14, True).pack(anchor="w")
        self._text(self.body, "Record a lap with the car filled in on the Dashboard and it gets a page here.", theme.MID, 11).pack(anchor="w")

    def picture(self, parent, car, size):
        """The photo, or a plain plate until there is one."""
        w, h = theme.px(size[0]), theme.px(size[1])
        cv = tk.Canvas(parent, width=w, height=h, bg=theme.BG3, highlightthickness=0)
        png = garage.thumb(car, (int(w * 1.3), h), self.photos)      # wider than the plate, so it still fills one that stretches
        if png:
            img = tk.PhotoImage(master=self, data=base64.b64encode(png))
            self.images.append(img)
            item = cv.create_image(w // 2, h // 2, image=img)
        else:
            item = cv.create_text(w // 2, h // 2, text="NO PHOTO YET", fill=theme.MID, font=(theme.MONO, 8))
        cv.bind("<Configure>", lambda e: cv.coords(item, e.width // 2, e.height // 2))
        return cv

    # -- the wall -------------------------------------------------------------------------------
    def show_wall(self):
        if self.data is None:
            return
        self._page("MY CARS")
        cars = self.data["cars"]
        if not cars:
            return self._empty()
        s = Scroll(self.body)
        s.pack(fill="both", expand=True)
        for i, c in enumerate(cars):
            f = tk.Frame(s.inner, bg=theme.BG1, highlightthickness=1, highlightbackground=theme.LINE2, cursor="hand2")
            f.grid(row=i // COLS, column=i % COLS, sticky="nsew", padx=6, pady=6)
            self.picture(f, c["car"], (290, 130)).pack(fill="x")
            self._text(f, c["car"], theme.TXT, 12, True, wrap=280).pack(anchor="w", padx=12, pady=(8, 0))
            row = tk.Frame(f, bg=theme.BG1)
            row.pack(fill="x", padx=12, pady=(2, 10))
            self._text(row, f"{c['km']:,.0f} km  ·  {c['laps']:,} laps", theme.MID, 9, font=theme.MONO).pack(side="left")
            self._text(row, c["tier"].upper(), TIER_COLOUR[c["tier"]], 9, font=theme.MONO).pack(side="right")

            def bind(w, c=c):
                w.bind("<Button-1>", lambda _e: self.show_car(c))
                for k in w.winfo_children():
                    bind(k)
            bind(f)
        for k in range(COLS):
            s.inner.columnconfigure(k, weight=1, uniform="c")
        s.wheel()

    # -- one car --------------------------------------------------------------------------------
    def show_car(self, c):
        self._page()
        self.car = c
        top = tk.Frame(self.body, bg=theme.BG)
        top.pack(fill="x")
        self.picture(top, c["car"], (420, 236)).pack(side="left", anchor="n")
        side = tk.Frame(top, bg=theme.BG)
        side.pack(side="left", fill="both", expand=True, padx=(22, 0))
        self._text(side, c["car"], theme.TXT, 20, True, wrap=500).pack(anchor="w")
        self._text(side, c["tier"].upper(), TIER_COLOUR[c["tier"]], 10, font=theme.MONO).pack(anchor="w")
        nums = tk.Frame(side, bg=theme.BG)
        nums.pack(anchor="w", pady=10)
        for i, (big, small) in enumerate(((f"{c['km']:,.0f}", "KM"), (f"{c['laps']:,}", "LAPS"), (len(c["tracks"]), "TRACKS"), (c["races"], "RACES"))):
            self._text(nums, str(big), theme.TXT, 22, font=theme.IMPACT).grid(row=0, column=i, sticky="w", padx=(0, 28))
            self._text(nums, small, theme.MID, 8, font=theme.MONO).grid(row=1, column=i, sticky="w")
        self._text(side, c["story"], theme.TXT, 11, wrap=500).pack(anchor="w")
        row = tk.Frame(self.body, bg=theme.BG)
        row.pack(fill="x", pady=12)
        _button(row, "BACK", self.show_wall, DARK).pack(side="left")
        _button(row, "CHANGE PHOTO" if garage.photo_path(c["car"], self.photos).exists() else "ADD PHOTO", self.pick_photo, DARK).pack(side="left", padx=6)
        _button(row, "SAVE CARD", self.save_card, DARK, main=True).pack(side="left")
        self.status = self._text(row, "", theme.MID, 10)
        self.status.pack(side="left", padx=12)
        s = Scroll(self.body)
        s.pack(fill="both", expand=True)
        for i, t in enumerate(c["tracks"]):
            self._text(s.inner, t["track"], theme.TXT, 11).grid(row=i, column=0, sticky="w", pady=2)
            self._text(s.inner, f"{t['laps']} laps", theme.MID, 10, font=theme.MONO).grid(row=i, column=1, sticky="e", padx=20)
            self._text(s.inner, fmt_time(t["best"]) if t["best"] else "--", theme.GREEN if t["track"] in c["quickest"] else theme.TXT, 11, font=theme.MONO).grid(
                row=i, column=2, sticky="e")
            self._text(s.inner, "your quickest car here" if t["track"] in c["quickest"] else "", theme.GREEN, 9).grid(row=i, column=3, sticky="w", padx=12)
        s.inner.columnconfigure(3, weight=1)
        s.wheel()

    def pick_photo(self):
        p = filedialog.askopenfilename(parent=self, title="Pick a photo of this car", filetypes=[("Pictures", "*.png *.jpg *.jpeg *.webp *.bmp"), ("All", "*.*")])
        if p:
            self.use_photo(p)

    def use_photo(self, p):
        try:
            garage.set_photo(self.car["car"], p, self.photos)
        except (OSError, ValueError):
            self.status.config(text="Couldn't open that picture.")
            return
        self.show_car(self.car)

    def save_card(self):
        p = filedialog.asksaveasfilename(parent=self, title="Save card", defaultextension=".png", initialfile=garage.photo_path(self.car["car"]).stem + "_card.png",
                                         filetypes=[("PNG image", "*.png")])
        if p:
            self.write_card(p)

    def write_card(self, p):
        try:
            with open(p, "wb") as f:
                f.write(garage.render_card(self.car, self.photos))
            self.status.config(text="Saved.")
        except OSError as e:
            self.status.config(text=f"Couldn't save it: {e}")

    # -- car finder -----------------------------------------------------------------------------
    def show_finder(self):
        if self.data is None:
            return
        self._page("CAR FINDER")
        tracks = self.data["tracks"]
        if not tracks:
            return self._empty()
        self.list = tk.Listbox(self.body, width=32, bg=theme.BG1, fg=theme.TXT, selectbackground=theme.RED_DIM, selectforeground="#ffffff", relief="flat",
                               highlightthickness=0, activestyle="none", font=(theme.BODY, 10), exportselection=False)
        self.list.pack(side="left", fill="y")
        for t in tracks:
            self.list.insert("end", f" {t['track']}")
        self.main = tk.Frame(self.body, bg=theme.BG)
        self.main.pack(side="left", fill="both", expand=True, padx=(24, 0))
        self.list.bind("<<ListboxSelect>>", lambda _e: self.pick_track())
        self.list.selection_set(max(range(len(tracks)), key=lambda i: len(tracks[i]["cars"])))
        self.pick_track()

    def pick_track(self):
        sel = self.list.curselection()
        if not sel:
            return
        t = self.data["tracks"][sel[0]]
        for w in self.main.winfo_children():
            w.destroy()
        top = t["cars"][0]
        self._text(self.main, f"YOUR QUICKEST CAR AT {t['track'].upper()}", theme.MID, 9, font=theme.MONO, wrap=600).pack(anchor="w")
        self._text(self.main, top["car"], theme.TXT, 22, True, wrap=600).pack(anchor="w")
        self._text(self.main, fmt_time(top["best"]), theme.GREEN, 18, font=theme.MONO).pack(anchor="w", pady=(0, 10))
        rest = tk.Frame(self.main, bg=theme.BG)
        rest.pack(anchor="w", fill="x")
        for i, c in enumerate(t["cars"][1:9]):
            self._text(rest, c["car"], theme.TXT, 11, wrap=340).grid(row=i, column=0, sticky="w", pady=2)
            self._text(rest, f"+{c['gap']:.2f} s", theme.MID, 11, font=theme.MONO).grid(row=i, column=1, sticky="e", padx=18)
            self._text(rest, "" if c["sure"] else f"only {c['laps']} lap{'s' if c['laps'] != 1 else ''}, it could be quicker", theme.GOLD, 9).grid(row=i, column=2, sticky="w")
        if len(t["cars"]) == 1:
            self._text(rest, "It's the only car you've driven here, so there's nothing to compare yet.", theme.MID, 11, wrap=560).grid(row=0, column=0, sticky="w")
        if t["ideas"]:
            self._text(self.main, "WORTH TRYING HERE", theme.MID, 9, font=theme.MONO).pack(anchor="w", pady=(20, 2))
            for c in t["ideas"]:
                self._text(self.main, f"{c['car']}, around {fmt_time(c['time'], 1)}", theme.TEAL_2, 12, wrap=600).pack(anchor="w")
            self._text(self.main, "A guess, from how these cars compare at other tracks you've driven them on.", theme.MID, 9, wrap=600).pack(anchor="w")

    def destroy(self):
        self.worker.stop()
        super().destroy()
