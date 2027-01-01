"""Backups of the laps folder: where they go, when the automatic one runs, and putting one back.

A backup is an ordinary zip on your own disk. Point it at a folder that OneDrive, Google Drive or Dropbox already syncs
and it is off this PC too: TRACE itself uploads nothing. No tkinter here (the window is backup_ui.py).
"""

from __future__ import annotations

import os
import re
import shutil
import sys
import zipfile
from datetime import datetime, timedelta
from pathlib import Path, PurePosixPath

from .. import config

AUTO_KEEP = 5            # automatic backups kept; the ones you make yourself are never deleted
_NAME = re.compile(r"laps_(backup|auto)_(\d{8}-\d{6})\.zip$")


def folder() -> Path:
    chosen = str(config.load().get("BACKUP_FOLDER") or "").strip()
    return Path(chosen).expanduser() if chosen else Path.home() / "TRACE" / "backups"


def cloud_folders(home=None, env=None, platform=sys.platform) -> list:
    """[(name, folder)] of synced folders found on this PC."""
    home, env = Path(home or Path.home()), os.environ if env is None else env
    found = [("OneDrive", Path(env[k])) for k in ("OneDrive", "OneDriveConsumer") if env.get(k)]
    found += [("OneDrive", home / "OneDrive"), ("Google Drive", home / "Google Drive"), ("Google Drive", home / "My Drive"),
              ("Dropbox", home / "Dropbox")]
    if platform.startswith("win"):
        found += [("Google Drive", Path(f"{d}:/My Drive")) for d in "GHIJ"]
    elif platform == "darwin":
        store = home / "Library/CloudStorage"
        for prefix, name, sub in (("OneDrive", "OneDrive", ""), ("GoogleDrive", "Google Drive", "My Drive"), ("Dropbox", "Dropbox", "")):
            found += [(name, p / sub) for p in sorted(store.glob(prefix + "*"))] if store.is_dir() else []
        found.append(("iCloud Drive", home / "Library/Mobile Documents/com~apple~CloudDocs"))
    out, seen = [], set()
    for name, p in found:
        try:
            if name not in seen and p.is_dir():
                seen.add(name)
                out.append((name, p))
        except OSError:          # an empty or locked drive
            continue
    return out


def backups(where=None) -> list:
    """[(made at, path, automatic)] in the backup folder, newest first."""
    out = []
    try:
        for p in Path(where or folder()).glob("laps_*.zip"):
            m = _NAME.search(p.name)
            if m:
                out.append((datetime.strptime(m.group(2), "%Y%m%d-%H%M%S"), p, m.group(1) == "auto"))
    except (OSError, ValueError):
        pass
    return sorted(out, key=lambda x: x[0], reverse=True)


def _newest_lap(laps: Path):
    times = [f.stat().st_mtime for f in laps.rglob("*") if f.is_file()]
    return datetime.fromtimestamp(max(times)) if times else None


def due(now=None) -> bool:
    """Is it time for the automatic backup? Never when it is off or no lap was added since the last one."""
    cfg = config.load()
    days = int(cfg.get("BACKUP_EVERY_DAYS") or 0)
    laps = Path(cfg.get("LAPS_FOLDER") or config.LAPS_FOLDER)
    if days <= 0 or not laps.is_dir():
        return False
    have = backups()
    if have and (now or datetime.now()) - have[0][0] < timedelta(days=days):
        return False
    newest = _newest_lap(laps)
    return newest is not None and (not have or newest > have[0][0] + timedelta(seconds=1))     # names hold whole seconds


def run_auto(now=None):
    """Back up if it is due. Returns the new zip, or None."""
    if not due(now):
        return None
    for p in folder().glob("laps_*.zip.part"):          # left by a backup that was cut off
        try:
            if datetime.fromtimestamp(p.stat().st_mtime) < datetime.now() - timedelta(days=1):
                p.unlink()
        except OSError:
            pass
    made = config.backup_laps(auto=True)
    if made is not None:
        for _t, p, _a in [b for b in backups() if b[2]][AUTO_KEEP:]:
            try:
                p.unlink()
            except OSError:
                pass
    return made


def restore(zip_path, laps=None) -> dict:
    """Copy laps out of a backup into the laps folder. Files already there are never touched.
    {"added", "kept", "failed"}; raises ValueError if it isn't a backup."""
    laps = Path(laps or config.load().get("LAPS_FOLDER") or config.LAPS_FOLDER)
    count = {"added": 0, "kept": 0, "failed": 0}
    try:
        zf = zipfile.ZipFile(zip_path)
    except (OSError, zipfile.BadZipFile) as e:
        raise ValueError(f"Couldn't open that backup: {e}") from e
    with zf:
        names = [i for i in zf.infolist() if not i.is_dir()]
        if not any(i.filename.lower().endswith(".json") for i in names):
            raise ValueError("That zip has no TRACE laps in it.")
        root = laps.resolve()
        for info in names:
            rel = PurePosixPath(info.filename.replace("\\", "/"))
            dest = laps.joinpath(*rel.parts)
            if rel.is_absolute() or ".." in rel.parts or ":" in info.filename or root not in dest.resolve().parents:
                count["failed"] += 1          # never write outside the laps folder
                continue
            if dest.exists():
                count["kept"] += 1
                continue
            part = dest.with_name(dest.name + ".part")
            try:
                dest.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(info) as src, open(part, "wb") as out:
                    shutil.copyfileobj(src, out)
                os.replace(part, dest)
                count["added"] += 1
            except (OSError, zipfile.BadZipFile, RuntimeError):
                count["failed"] += 1
                part.unlink(missing_ok=True)
    return count


def describe_restore(count: dict) -> str:
    def files(n):
        return f"{n} file{'' if n == 1 else 's'}"
    text = f"Put back {files(count['added'])}." if count["added"] else "Nothing was missing, so nothing was put back."
    if count["kept"]:
        text += f" {files(count['kept'])} you already had stayed as they were."
    if count["failed"]:
        text += f" {files(count['failed'])} couldn't be put back."
    return text
