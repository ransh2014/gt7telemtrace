"""filedrop.py: drop a file from the desktop onto a TRACE window (tkinterdnd2, on Windows, macOS and Linux).

Everything still works without it: when the library is missing or won't load, there is just no dropping.
"""
from __future__ import annotations


def accept(window, widget, done) -> bool:
    """Call done(paths) when files are dropped anywhere on `widget`. False when this system can't do it."""
    try:
        from tkinterdnd2 import DND_FILES, TkinterDnD
        TkinterDnD._require(window)

        def dropped(e):
            paths = [str(p) for p in window.tk.splitlist(e.data)]
            window.after(10, lambda: done(paths))        # after the drop is over, so a dialog can't freeze the file manager
            return e.action

        widget.drop_target_register(DND_FILES)
        widget.dnd_bind("<<Drop>>", dropped)
        return True
    except Exception:
        return False
