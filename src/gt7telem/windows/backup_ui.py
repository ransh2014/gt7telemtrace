"""The Backup Laps window: pick a folder, back up now, back up by itself, put a backup back."""

from __future__ import annotations

import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog

from .. import config
from ..laps import backup
from ..look import theme

EVERY = (("OFF", 0), ("DAILY", 1), ("WEEKLY", 7), ("MONTHLY", 30))


class BackupWindow(tk.Toplevel):
    def __init__(self, master=None):
        super().__init__(master)
        self.title("TRACE - Backup Laps")
        self.configure(bg=theme.BG)
        theme.fit_window(self, 640, 430, 560, 400)
        self.busy, self.result = False, None
        pad = {"padx": 18}
        self._label("Backup Laps", theme.TXT, (theme.DISPLAY, 16, "bold")).pack(anchor="w", pady=(16, 2), **pad)
        self._label("Your laps go into one zip file. Put it in OneDrive or Google Drive and you can get them back on a "
                    "new PC.", theme.MID).pack(anchor="w", **pad)

        self._label("SAVE TO", theme.MID, (theme.MONO, 8)).pack(anchor="w", pady=(16, 2), **pad)
        self.where = self._label("", theme.TXT, (theme.MONO, 10))
        self.where.pack(anchor="w", **pad)
        row = self._row()
        for name, path in backup.cloud_folders():
            self._button(row, name.upper(), lambda p=path: self.choose(p / "TRACE backups"))
        self._button(row, "CHOOSE FOLDER", self._pick)
        self._button(row, "THIS PC", lambda: self.choose(None))

        self._label("BACK UP BY ITSELF", theme.MID, (theme.MONO, 8)).pack(anchor="w", pady=(16, 2), **pad)
        row = self._row()
        self.every = {days: self._button(row, text, lambda d=days: self.set_every(d)) for text, days in EVERY}
        self._label(f"Runs when TRACE opens, if you have new laps. Keeps the last {backup.AUTO_KEEP}.", theme.DIM).pack(
            anchor="w", **pad)

        row = self._row(top=18)
        self.go = self._button(row, "BACK UP NOW", self.back_up, main=True)
        self.put = self._button(row, "PUT A BACKUP BACK", self._pick_restore)
        self.status = self._label("", theme.GOLD)
        self.status.pack(anchor="w", pady=(6, 14), **pad)
        self.refresh()

    def _label(self, text, colour, font=None):
        return tk.Label(self, text=text, fg=colour, bg=theme.BG, font=font or (theme.BODY, 10), justify="left",
                        wraplength=theme.px(600), anchor="w")

    def _row(self, top=4):
        row = tk.Frame(self, bg=theme.BG)
        row.pack(fill="x", padx=16, pady=(top, 2))
        return row

    def _button(self, row, text, command, main=False):
        b = tk.Button(row, text=text, command=command, bg=theme.RED if main else theme.BG3, fg="#ffffff" if main else theme.TXT,
                      relief="flat", highlightthickness=0, activebackground=theme.RED_DIM, activeforeground="#ffffff",
                      font=(theme.MONO, 9, "bold"), padx=10, pady=4, cursor="hand2")
        b.pack(side="left", padx=2)
        return b

    def refresh(self):
        self.where.config(text=str(backup.folder()))
        now = int(config.load().get("BACKUP_EVERY_DAYS") or 0)
        for days, b in self.every.items():
            b.config(bg=theme.RED_DIM if days == now else theme.BG3, fg="#ffffff" if days == now else theme.TXT)
        have = backup.backups()
        if not self.status.cget("text"):
            self.status.config(text=f"Last backup: {have[0][0]:%d %b %Y, %H:%M}" if have else "No backup here yet.")

    def _save(self, **kw):
        ok = config.save(**kw)
        self.status.config(text="" if ok else "Couldn't save that setting. Is the settings folder read-only?")
        self.refresh()

    def choose(self, path):
        if path is not None:
            try:
                Path(path).mkdir(parents=True, exist_ok=True)
            except OSError as e:
                self.status.config(text=f"Can't use that folder: {e}")
                return
        self._save(BACKUP_FOLDER=str(path or ""))

    def set_every(self, days):
        self._save(BACKUP_EVERY_DAYS=days)

    def _pick(self):
        got = filedialog.askdirectory(parent=self, title="Where should backups go?")
        if got:
            self.choose(Path(got))

    def _pick_restore(self):
        got = filedialog.askopenfilename(parent=self, title="Which backup?", initialdir=str(backup.folder()),
                                         filetypes=[("TRACE backup", "*.zip")])
        if got:
            self.put_back(got)

    def back_up(self):
        def work():
            made = config.backup_laps()
            if made:
                return f"Done. Saved {made.name} ({made.stat().st_size / 1e6:.1f} MB)."
            return f"Backup failed: {config.last_backup_error}" if config.last_backup_error else "No laps to back up yet."
        self._start("Backing up...", work)

    def put_back(self, path):
        self._start("Putting laps back...", lambda: backup.describe_restore(backup.restore(path)))

    def _start(self, text, work):
        """Run `work` off the UI thread; it returns the line to show."""
        if self.busy:
            return
        self.busy, self.result = True, None
        self.status.config(text=text)

        def run():
            try:
                self.result = work()
            except Exception as e:
                self.result = str(e) or type(e).__name__

        threading.Thread(target=run, daemon=True).start()
        self._wait()

    def _wait(self):
        if self.result is None:
            self.after(80, self._wait)
            return
        self.busy = False
        self.status.config(text=self.result)
        self.refresh()
