"""The Paddock window: cheat sheets, challenges, last week, the hall of shame, credits per hour and your own colour."""
from __future__ import annotations

import threading
import tkinter as tk
from datetime import date, timedelta
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from .. import config
from ..analysis import cheatsheet, shame
from ..core.udp import sanitize
from ..laps import challenge, garage, money, records, weekly
from ..look import theme
from ..look.share_card import fmt_time

TABS = ("CHEAT SHEETS", "CHALLENGES", "LAST WEEK", "HALL OF SHAME", "MONEY", "COLOURS")
FILES = [("TRACE challenge", f"*{challenge.EXT}"), ("All files", "*.*")]


class PaddockWindow(tk.Toplevel):
    def __init__(self, master, laps_folder, tab=TABS[0], changed=lambda: None):
        super().__init__(master)
        self.title("TRACE - Paddock")
        self.configure(bg=theme.BG)
        theme.fit_window(self, 1000, 720, 820, 560)
        self.folder, self.changed, self.photo, self.job = laps_folder, changed, None, 0
        theme.heading(self, "Paddock").pack(anchor="w", padx=20, pady=(16, 6))
        row = tk.Frame(self, bg=theme.BG)
        row.pack(fill="x", padx=20)
        self.tabs = {}
        for name in TABS:
            self.tabs[name] = theme.button(row, name, lambda n=name: self.show(n), padx=9)
            self.tabs[name].pack(side="left", padx=(0, 4))
        self.body = tk.Frame(self, bg=theme.BG)
        self.body.pack(fill="both", expand=True, padx=20, pady=14)
        self.bind("<Escape>", lambda _e: self.destroy())
        self.show(tab)

    # ── pieces ──
    def show(self, name):
        for n, b in self.tabs.items():
            b.config(bg=theme.RED_DIM if n == name else theme.BG3)
        for w in self.body.winfo_children():
            w.destroy()
        self.job += 1                        # work still running for another tab is dropped
        self.photo = None
        {"CHEAT SHEETS": self._sheets, "CHALLENGES": self._challenges, "LAST WEEK": self._week, "HALL OF SHAME": self._shame, "MONEY": self._money, "COLOURS": self._colours}[name]()

    def _say(self, parent, text, colour=theme.MID, size=10, **pack):
        w = tk.Label(parent, text=text, fg=colour, bg=parent.cget("bg"), font=(theme.BODY, size), justify="left", anchor="w", wraplength=theme.px(900))
        w.pack(anchor="w", **pack)
        return w

    def _busy(self, work, done, text="Reading your laps..."):
        """Run `work` in the background, then done(result) here, unless another tab was opened meanwhile."""
        note, job, box = self._say(self.body, text), self.job, []

        def run():
            try:
                box.append((work(), None))
            except Exception as e:
                box.append((None, e))

        def look():
            try:
                if not self.winfo_exists() or job != self.job:
                    return
            except tk.TclError:
                return
            if not box:
                self.after(60, look)
                return
            got, err = box[0]
            note.destroy()
            if err is not None:
                self._say(self.body, f"That didn't work: {err}", theme.BAD)
            else:
                done(got)
        threading.Thread(target=run, daemon=True).start()
        self.after(60, look)

    def _table(self, parent, cols, rows, height=12):
        f = tk.Frame(parent, bg=theme.BG)
        f.pack(fill="both", expand=True)
        st = ttk.Style(self)
        flat = dict(bordercolor=theme.BG1, lightcolor=theme.BG1, darkcolor=theme.BG1)
        st.configure("Paddock.Treeview", background=theme.BG1, foreground=theme.TXT, fieldbackground=theme.BG1, font=(theme.BODY, 10), rowheight=theme.px(28), borderwidth=0, **flat)
        st.configure("Paddock.Treeview.Heading", background=theme.BG, foreground=theme.MID, font=(theme.MONO, 8), relief="flat", bordercolor=theme.BG, lightcolor=theme.BG, darkcolor=theme.BG)
        st.map("Paddock.Treeview", background=[("selected", theme.RED_DIM)], foreground=[("selected", "#ffffff")])
        t = ttk.Treeview(f, columns=[c[0] for c in cols], show="headings", height=height, style="Paddock.Treeview", selectmode="browse")
        for name, width, side in cols:
            t.heading(name, text=name, anchor=side)
            t.column(name, width=theme.px(width), anchor=side, stretch=side == "w")
        for i, r in enumerate(rows):
            t.insert("", "end", iid=str(i), values=r)
        sb = ttk.Scrollbar(f, orient="vertical", command=t.yview)
        t.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        t.pack(side="left", fill="both", expand=True)
        return t

    @staticmethod
    def _picked(table):
        got = table.selection()
        return int(got[0]) if got else None

    def _save_picture(self, img_bytes, name, title):
        path = filedialog.asksaveasfilename(parent=self, title=title, defaultextension=".png", initialfile=f"{name}.png", filetypes=[("PNG image", "*.png")])
        if path:
            Path(path).write_bytes(img_bytes)
        return path

    # ── cheat sheets ──
    def _sheets(self):
        self._busy(lambda: cheatsheet.sheets(self.folder), self._show_sheets)

    def _show_sheets(self, rows):
        if not rows:
            self._say(self.body, "No laps yet. Save one, and its track gets a page here.")
            return
        left = tk.Frame(self.body, bg=theme.BG, width=theme.px(400))
        left.pack(side="left", fill="y")
        left.pack_propagate(False)
        self._say(left, "One page for each track and car, from your best lap there.", pady=(0, 8)).config(wraplength=theme.px(380))
        t = self._table(left, (("TRACK", 160, "w"), ("CAR", 150, "w"), ("LAPS", 50, "e")), [(r["track"], r["car"], r["laps"]) for r in rows])
        right = tk.Frame(self.body, bg=theme.BG)
        right.pack(side="left", fill="both", expand=True, padx=(16, 0))
        bar = tk.Frame(right, bg=theme.BG)
        bar.pack(side="bottom", fill="x", pady=(10, 0))
        page = tk.Label(right, bg=theme.BG, fg=theme.MID, font=(theme.BODY, 10))
        page.pack(fill="both", expand=True)
        state = {"img": None, "row": None}

        def save():
            if state["img"] is None:
                return
            r = state["row"]
            path = filedialog.asksaveasfilename(parent=self, title="Save the page", defaultextension=".pdf", initialfile=f"{sanitize(r['track'])}_{sanitize(r['car'])}.pdf",
                                                filetypes=[("PDF, to print", "*.pdf"), ("PNG image", "*.png")])
            if path:
                state["img"].save(path, resolution=150.0)
        theme.button(bar, "SAVE OR PRINT", save, main=True).pack(side="left")

        def draw():
            from PIL import Image, ImageTk
            h = max(200, right.winfo_height() - theme.px(60))
            img = state["img"]
            w = int(h * img.width / img.height)
            if w > right.winfo_width() > 50:
                w = right.winfo_width()
                h = int(w * img.height / img.width)
            self.photo = ImageTk.PhotoImage(img.resize((w, h), Image.LANCZOS), master=self)
            page.config(image=self.photo, text="")

        def pick(_e=None):
            i = self._picked(t)
            if i is None:
                return
            r = rows[i]
            page.config(image="", text="")
            state.update(img=None, row=r)
            try:
                state["img"] = cheatsheet.make(r["path"])[1]
                right.update_idletasks()
                draw()
            except Exception as e:
                page.config(text=f"That lap couldn't be read: {e}")
        t.bind("<<TreeviewSelect>>", pick)
        self.after(50, lambda: t.winfo_exists() and t.selection_set("0"))

    # ── challenges ──
    def _challenges(self):
        self._busy(lambda: challenge.targets(self.folder), self._show_challenges, "Looking for laps to chase...")

    def _show_challenges(self, rows):
        now = challenge.chasing()
        self._say(self.body, f"Chasing {now['who']}: {fmt_time(now['time_s'])} at {now['track']}." if now else "Pick a lap and press CHASE. DELTA on the Dashboard then shows how far off it you are, every lap.",
                  theme.TXT, 12, pady=(0, 10))
        t = self._table(self.body, (("WHO", 130, "w"), ("TRACK", 230, "w"), ("CAR", 250, "w"), ("TIME", 100, "e")), [(r["who"], r["track"], r["car"], fmt_time(r["time_s"])) for r in rows], 9)
        if not rows:
            self._say(self.body, "Nothing to chase yet. Open a friend's file, or record a replay (Dashboard, MORE, \"I'm watching a replay\").", pady=(8, 0))
        bar = tk.Frame(self.body, bg=theme.BG)
        bar.pack(fill="x", pady=(12, 0))

        def go():
            i = self._picked(t)
            if i is None:
                return
            challenge.chase(rows[i])
            self.changed()
            self.show("CHALLENGES")

        def stop():
            challenge.chase(None)
            self.changed()
            self.show("CHALLENGES")
        theme.button(bar, "CHASE", go, main=True).pack(side="left")
        if now:
            theme.button(bar, "STOP CHASING", stop).pack(side="left", padx=6)
        theme.button(bar, "OPEN A FRIEND'S FILE", self._open_file).pack(side="right")
        theme.button(bar, "SEND A CHALLENGE", self._send).pack(side="right", padx=6)

    def _open_file(self):
        path = filedialog.askopenfilename(parent=self, title="Open a challenge", filetypes=FILES)
        if not path:
            return
        try:
            challenge.receive(path, self.folder)
        except (OSError, ValueError) as e:
            messagebox.showerror("TRACE", str(e), parent=self)
            return
        self.show("CHALLENGES")

    def _send(self):
        """Your best laps, a name, and one file to send."""
        self.job += 1
        for w in self.body.winfo_children():
            w.destroy()
        self._busy(lambda: cheatsheet.sheets(self.folder), self._show_send)

    def _show_send(self, rows):
        self._say(self.body, "Which lap should they beat?", theme.TXT, 12, pady=(0, 10))
        t = self._table(self.body, (("TRACK", 260, "w"), ("CAR", 300, "w"), ("YOUR BEST", 110, "e")), [(r["track"], r["car"], r["time"]) for r in rows], 9)
        if rows:
            t.selection_set("0")
        bar = tk.Frame(self.body, bg=theme.BG)
        bar.pack(fill="x", pady=(12, 0))
        self._name_label(bar)
        name = tk.StringVar(value=config.PSN_NAME)
        tk.Entry(bar, textvariable=name, width=22, bg=theme.BG3, fg=theme.TXT, insertbackground=theme.TXT, relief="flat", font=(theme.BODY, 11)).pack(side="left", ipady=4, padx=(8, 14))

        def save():
            i = self._picked(t)
            if i is None:
                return
            r = rows[i]
            try:
                raw = challenge.pack(r["path"], name.get())
                path = filedialog.asksaveasfilename(parent=self, title="Save the challenge", defaultextension=challenge.EXT, initialfile=f"{sanitize(r['track'])}_{r['time'].replace(':', '-')}{challenge.EXT}", filetypes=FILES)
                if not path:
                    return
                Path(path).write_bytes(raw)
            except (OSError, ValueError, KeyError) as e:
                messagebox.showerror("TRACE", str(e), parent=self)
                return
            self.show("CHALLENGES")
            self._say(self.body, f"Saved {Path(path).name}. Send it to your friend; they open it here in their TRACE.", theme.GREEN, pady=(10, 0))
        theme.button(bar, "MAKE THE FILE", save, main=True).pack(side="left")
        theme.button(bar, "BACK", lambda: self.show("CHALLENGES")).pack(side="left", padx=6)
        self._say(self.body, "The file holds the lap, the car, the track and this name. Nothing is uploaded.", pady=(10, 0))

    def _name_label(self, bar):
        tk.Label(bar, text="Your name", fg=theme.TXT, bg=theme.BG, font=(theme.BODY, 10)).pack(side="left")

    # ── last week ──
    def _week(self, back=1):
        start = weekly.monday(date.today()) - timedelta(days=7 * back)
        self._busy(lambda: weekly.recap(records.scan_laps(self.folder), start), lambda r: self._show_week(r, back))

    def _show_week(self, r, back):
        bar = tk.Frame(self.body, bg=theme.BG)
        bar.pack(fill="x", pady=(0, 12))
        end = r["start"] + timedelta(days=6)
        tk.Label(bar, text=f"{r['start'].day} {r['start']:%B} to {end.day} {end:%B}" + ("  (so far)" if back == 0 else ""), fg=theme.TXT, bg=theme.BG, font=(theme.DISPLAY, 14, "bold")).pack(side="left")

        def move(to):
            for w in self.body.winfo_children():
                w.destroy()
            self.job += 1
            self._week(to)
        if back > 0:
            theme.button(bar, "LATER", lambda: move(back - 1)).pack(side="right")
        theme.button(bar, "EARLIER", lambda: move(back + 1)).pack(side="right", padx=6)
        for i, text in enumerate(weekly.lines(r)):
            self._say(self.body, text, theme.TXT if i == 0 else theme.MID, 12 if i == 0 else 11, pady=2)
        if r["faster"]:
            self._say(self.body, "Bests you beat", theme.TXT, 12, pady=(16, 6))
            self._table(self.body, (("TRACK", 250, "w"), ("CAR", 280, "w"), ("NOW", 100, "e"), ("GAINED", 100, "e")),
                        [(f["track"], f["car"], fmt_time(f["time_s"]), f"{f['old_s'] - f['time_s']:.3f} s") for f in r["faster"]], 9)

    # ── hall of shame ──
    def _shame(self):
        self._busy(lambda: shame.summary(shame.load(self.folder)), self._show_shame, "Counting your mistakes. The first time takes a moment...")

    def _show_shame(self, s):
        theme.heading(self.body, shame.verdict(s), 15).pack(anchor="w")
        if not s["total"]:
            return
        row = tk.Frame(self.body, bg=theme.BG)
        row.pack(fill="x", pady=(14, 10))
        for label, n in (("SPINS", s["spin"]), ("CRASHES", s["crash"]), ("TRIPS TO THE GRASS", s["grass"])):
            box = tk.Frame(row, bg=theme.BG1, padx=18, pady=10)
            box.pack(side="left", padx=(0, 10))
            tk.Label(box, text=str(n), fg=theme.BAD, bg=theme.BG1, font=(theme.IMPACT, 34)).pack(anchor="w")
            tk.Label(box, text=label, fg=theme.MID, bg=theme.BG1, font=(theme.MONO, 8)).pack(anchor="w")
        every = s["every_km"]
        self._say(self.body, f"That's one every {every:.1f} km, over {s['km']:.0f} km.", theme.TXT, 11)
        if s["cursed"]:
            track, corner, n = s["cursed"]
            self._say(self.body, f"Most cursed corner: {corner[0].upper() + corner[1:]} at {track}, {n} time{'' if n == 1 else 's'}.", theme.GOLD, 12, pady=(10, 10))
            self._table(self.body, (("CORNER", 220, "w"), ("TRACK", 340, "w"), ("TIMES", 80, "e")), [(c[0].upper() + c[1:], t, k) for t, c, k in s["corners"]], 8)

    # ── money ──
    def _money(self):
        self._busy(lambda: garage.load_races(self.folder), self._show_money, "Reading your races...")

    def _show_money(self, races):
        rows = money.grinds(races, money.pays())
        self._say(self.body, "Type what a race pays once. GT7 doesn't send credits, so TRACE only knows what you tell it. The time is your own average, menus not counted.", pady=(0, 10))
        if not rows:
            self._say(self.body, "No races yet. Record one with Record Race and it shows up here.")
            return
        best = rows[0]
        if best["pay"]:
            self._say(self.body, f"Best grind: {best['track']}, {best['laps']} laps, {money.credits(best['per_hour'])} an hour.", theme.TXT, 13, pady=(0, 8))
        t = self._table(self.body, (("TRACK", 270, "w"), ("LAPS", 60, "e"), ("YOUR TIME", 100, "e"), ("PAYS", 130, "e"), ("AN HOUR", 130, "e"), ("DONE", 60, "e")),
                        [(r["track"], r["laps"], fmt_time(r["avg_s"], 0), money.credits(r["pay"]) if r["pay"] else "-", money.credits(r["per_hour"]) if r["pay"] else "-", r["races"]) for r in rows], 10)
        bar = tk.Frame(self.body, bg=theme.BG)
        bar.pack(fill="x", pady=(12, 0))
        tk.Label(bar, text="This race pays Cr.", fg=theme.TXT, bg=theme.BG, font=(theme.BODY, 11)).pack(side="left")
        pay = tk.StringVar()
        e = tk.Entry(bar, textvariable=pay, width=14, bg=theme.BG3, fg=theme.TXT, insertbackground=theme.TXT, relief="flat", font=(theme.MONO, 11))
        e.pack(side="left", padx=8, ipady=4)

        def pick(_e=None):
            i = self._picked(t)
            if i is not None:
                pay.set(f"{rows[i]['pay']:,}" if rows[i]["pay"] else "")

        def save(_e=None):
            i = self._picked(t)
            if i is None:
                return
            try:
                money.set_pay(rows[i]["track"], rows[i]["laps"], money.number(pay.get()))
            except OSError as err:
                messagebox.showerror("TRACE", f"Couldn't save that: {err}", parent=self)
                return
            self.show("MONEY")
        t.bind("<<TreeviewSelect>>", pick)
        e.bind("<Return>", save)
        theme.button(bar, "SAVE", save, main=True).pack(side="left")
        t.selection_set("0")

    # ── colours ──
    def _colours(self):
        self._say(self.body, "TRACE's own colour: buttons, headings and the lines on the map. Warnings stay red.", pady=(0, 14))
        grid = tk.Frame(self.body, bg=theme.BG)
        grid.pack(anchor="w")
        note = tk.Label(self.body, text="", fg=theme.TXT, bg=theme.BG, font=(theme.BODY, 11))
        boxes = {}

        def pick(name):
            config.ACCENT = name
            ok = config.save(ACCENT=name)
            for n, b in boxes.items():
                b.config(highlightbackground=theme.TXT if n == name else theme.BG)
            note.config(text="Close TRACE and open it again to see it." if ok else "TRACE couldn't write its settings file.")
        for i, (name, (main, _dark, light)) in enumerate(theme.ACCENTS.items()):
            b = tk.Frame(grid, bg=main, width=theme.px(150), height=theme.px(84), cursor="hand2", highlightthickness=3, highlightbackground=theme.TXT if name == config.ACCENT else theme.BG)
            b.grid(row=i // 4, column=i % 4, padx=6, pady=6)
            b.pack_propagate(False)
            lbl = tk.Label(b, text=name.capitalize(), fg="#ffffff", bg=main, font=(theme.DISPLAY, 11, "bold"), cursor="hand2")
            lbl.pack(side="left", anchor="s", padx=10, pady=8)
            tk.Frame(b, bg=light, height=theme.px(8)).place(relx=0, rely=0, relwidth=1)
            for w in (b, lbl):
                w.bind("<Button-1>", lambda _e, n=name: pick(n))
            boxes[name] = b
        note.pack(anchor="w", pady=(14, 0))


def open_window(master, folder, tab=TABS[0], changed=lambda: None):
    return PaddockWindow(master, folder, tab, changed)


__all__ = ["PaddockWindow", "TABS", "open_window"]
