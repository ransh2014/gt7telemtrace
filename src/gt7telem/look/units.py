"""units.py: km/h and Celsius, or mph and Fahrenheit. Recordings always stay in km/h and Celsius; only what is shown changes.

Set with MPH AND °F in the Dashboard's MORE window (config UNITS). Everything is a plain function of the setting, so a
number is converted once, at the moment it goes on screen.
"""
from __future__ import annotations

import re

from .. import config

MPH = 0.621371192


def imperial() -> bool:
    return config.UNITS == "imperial"


def speed(kmh) -> float:
    return float(kmh) * MPH if imperial() else float(kmh)


def temp(c) -> float:
    return float(c) * 1.8 + 32 if imperial() else float(c)


def speed_unit() -> str:
    return "mph" if imperial() else "km/h"


def temp_letter() -> str:
    return "F" if imperial() else "C"


_KMH = re.compile(r"([ ]*)([+-]?\d+(?:\.\d+)?)(\s*)km/h")
_KMH_WORD = re.compile(r"km/h")
_C = re.compile(r"([+-]?\d+(?:\.\d+)?)(\s*)°C")


def text(s: str) -> str:
    """Every "123 km/h" and "85 °C" inside a sentence, in the units you picked. Padding is kept, so tables stay in line.
    A table that has its own km/h column (km/h/1000) is left alone as a whole: half a conversion would be wrong."""
    if not s or not imperial() or "km/h/" in s:
        return s

    def kmh(m):
        pad, num, gap = m.groups()
        places = len(num.partition(".")[2])
        out = f"{float(num) * MPH:{'+' if num[0] == '+' else ''}.{places}f}"
        return " " * max(0, len(pad) + len(num) - len(out)) + out + gap + "mph" if pad else out + gap + "mph"

    def cel(m):
        num, gap = m.groups()
        return f"{float(num) * 1.8 + 32:.{len(num.partition('.')[2])}f}{gap}°F"

    return _C.sub(cel, _KMH_WORD.sub("mph", _KMH.sub(kmh, s)))


def stat(name: str, value: str) -> tuple[str, str]:
    """One row of an analyst's stats table."""
    if imperial() and name.endswith("°C"):
        try:
            return name[:-1] + "F", f"{temp(value):.1f}"
        except ValueError:
            return name, value
    return name, text(value)


# ── charts ────────────────────────────────────────────────────────────────────
def _rescale(axis, k, add=0.0):
    """Round numbers in the new unit on an axis whose data stays as recorded."""
    from matplotlib.ticker import FuncFormatter, MaxNLocator

    class Round(MaxNLocator):
        def tick_values(self, vmin, vmax):
            return (super().tick_values(vmin * k + add, vmax * k + add) - add) / k

    axis.set_major_locator(Round(nbins=6, steps=[1, 2, 2.5, 5, 10]))
    axis.set_major_formatter(FuncFormatter(lambda v, _p: f"{round(v * k + add, 2):g}"))


def convert_axis(axis, label: str) -> str:
    """Rescale one axis by its label and return the new label (the same one when there is nothing to convert)."""
    if imperial() and "km/h" in label:
        _rescale(axis, MPH)
        return label.replace("km/h", "mph")
    if imperial() and "°C" in label:
        _rescale(axis, 1.8, 0.0 if "Balance" in label else 32.0)          # a difference has no 32 to add
        return label.replace("°C", "°F")
    return label


def convert_figure(fig):
    """A drawn chart in mph and °F. Works on the finished figure, so the chart code itself only knows km/h and °C."""
    if not imperial():
        return
    import matplotlib.text as mtext
    bars = {}
    for ax in fig.axes:
        cb = getattr(ax, "_colorbar", None)
        if cb is not None and cb.mappable.axes is not None:
            bars[cb.mappable.axes] = cb
    for ax in fig.axes:
        x, y, title = ax.get_xlabel(), ax.get_ylabel(), ax.get_title()
        cb = bars.get(ax)
        if cb is not None and ("km/h" in title or title.startswith("Tyre Temp")):
            if "km/h" in title:
                ax.set_title(convert_axis(cb.ax.yaxis, title), color=ax.title.get_color(), fontsize=ax.title.get_fontsize())
            else:
                convert_axis(cb.ax.yaxis, "°C")
                ax.set_title(title + " (°F)", color=ax.title.get_color(), fontsize=ax.title.get_fontsize())
        elif "°C" in title:
            ax.set_title(convert_axis(ax.yaxis, title), color=ax.title.get_color(), fontsize=ax.title.get_fontsize())
        if x:
            ax.set_xlabel(convert_axis(ax.xaxis, x))
        if y:
            ax.set_ylabel(convert_axis(ax.yaxis, y))
        for t in ax.texts:
            t.set_text(text(t.get_text()))
    for t in fig.findobj(mtext.Text):
        if "km/h" in t.get_text():
            t.set_text(text(t.get_text()))
