"""poster.py: the race poster. A tall picture (1080 x 1350) with the track, the car, every lap and the best one."""
from __future__ import annotations

import io

from . import theme, units
from .share_card import fmt_time

SIZE = (1080, 1350)


def render(spec: dict) -> bytes:
    """`spec`: race_charts.race_card_spec. PNG bytes. Only numbers read from the recording."""
    from PIL import Image, ImageDraw

    from ..analysis.cheatsheet import draw_map, fit_text, font
    w, h = SIZE
    m = 70
    accent = theme.RED_2
    img = Image.new("RGB", SIZE, theme.BG)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, w, 10], fill=theme.RED)
    d.text((m, 52), "RACE", fill=accent, font=font("JetBrainsMono-Bold.ttf", 24), anchor="lt")
    d.text((w - m, 52), spec.get("when") or "", fill=theme.MID, font=font("JetBrainsMono-Regular.ttf", 24), anchor="rt")
    d.text((m, 100), spec["track"].upper(), fill=theme.TXT, font=fit_text(d, spec["track"].upper(), "Anton-Regular.ttf", 96, w - 2 * m, 30), anchor="lt")
    d.text((m, 218), spec["car"], fill=theme.MID, font=fit_text(d, spec["car"], "Manrope-Regular.ttf", 34, w - 2 * m), anchor="lt")
    path = spec.get("map")
    if path and len(path["x"]) > 2:
        draw_map(d, (path["x"], path["z"]), (m + 40, 300, w - m - 40, 800), theme.LINE2, 26)
        draw_map(d, (path["x"], path["z"]), (m + 40, 300, w - m - 40, 800), accent, 8)
    head = spec["headline"]
    d.text((m, 860), head["big_label"], fill=theme.MID, font=font("JetBrainsMono-Regular.ttf", 24), anchor="lt")
    d.text((m, 896), head["big_value"], fill=theme.TXT, font=font("Anton-Regular.ttf", 110), anchor="lt")
    x = w - m
    for label, value in reversed(head["tiles"]):
        if label == "TOP SPEED" and value != "--":
            value = f"{units.speed(float(value.split()[0])):.0f} {units.speed_unit()}"
        f = font("Sora-Bold.ttf", 40)
        d.text((x, 860), label, fill=theme.MID, font=font("JetBrainsMono-Regular.ttf", 24), anchor="rt")
        d.text((x, 900), value, fill=theme.TXT, font=f, anchor="rt")
        x -= max(d.textlength(value, font=f), 120) + 50
    # one bar a lap: the quicker the lap, the taller the bar
    laps, best = [t for t in spec["chart"]["y"] if t], spec["chart"].get("best")
    if laps:
        lo, hi = min(laps), max(laps)
        top, floor, gap = 1060, 1250, 8 if len(laps) < 30 else 2
        bw = min(90.0, (w - 2 * m + gap) / len(laps) - gap)
        for i, t in enumerate(laps):
            tall = 0.25 + 0.75 * ((hi - t) / (hi - lo) if hi > lo else 1.0)
            x0 = m + i * (bw + gap)
            d.rectangle([x0, floor - (floor - top) * tall, x0 + bw, floor], fill=accent if i == best else theme.BG3)
            if bw >= 78:
                d.text((x0 + bw / 2, floor + 12), fmt_time(t, 1), fill=theme.TXT if i == best else theme.MID, font=font("JetBrainsMono-Regular.ttf", 18), anchor="mt")
    d.text((m, h - 40), "TRACE", fill=theme.TXT, font=font("Sora-Bold.ttf", 24), anchor="lm")
    d.text((w - m, h - 40), "gt7trace.netlify.app", fill=theme.DIM, font=font("JetBrainsMono-Regular.ttf", 20), anchor="rm")
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()
