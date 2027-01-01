"""cheatsheet.py: one page for a track in one car, from your best lap there: where to brake, which gear and how slow, corner by corner."""
from __future__ import annotations

import numpy as np

from ..data import trackshape
from ..laps import records
from ..look import theme, units
from ..look.share_card import fmt_time
from . import corners

A4 = (1240, 1754)            # A4 at 150 dpi, so it prints at the right size
BRAKE_STEP_M = 5             # nobody brakes to the metre
BRAKE_ON = 0.1
REACH_M = 120.0              # a corner owns this much road either side of it, or half the way to the next one


def sheets(folder) -> list[dict]:
    """Every track and car with a full lap: {track, car, time_s, laps, path}, the ones driven most first."""
    return sorted(records.build_records(folder), key=lambda r: (-r["laps"], r["track"].casefold(), r["car"].casefold()))


def build(df, data: dict) -> dict:
    """What goes on the page. `df`: the lap as the Lap Analyst reads it (load_lap)."""
    df = df.sort_values("track_position").reset_index(drop=True)
    pos = df["track_position"].to_numpy(dtype=float)
    speed, brake = df["speed_kmh"].to_numpy(dtype=float), df["brake"].to_numpy(dtype=float)
    there = "world_x" in df and "world_z" in df
    known = trackshape.corners_on(pos, df["world_x"].to_numpy(dtype=float), df["world_z"].to_numpy(dtype=float)) if there else []
    # every corner the game has, or the ones TRACE finds in the lap when nobody has surveyed this layout
    turns = sorted((float(p), int(n), name) for p, n, name in known) or [(c.apex, c.number, "") for c in corners.detect_corners(df)]
    rows, floor = [], float(pos[0])
    for k, (p, number, name) in enumerate(turns):
        lo = max(floor, p - REACH_M, (p + turns[k - 1][0]) / 2 if k else pos[0])
        hi = min(p + REACH_M, (p + turns[k + 1][0]) / 2 if k + 1 < len(turns) else pos[-1])
        near = np.where((pos >= lo) & (pos <= hi))[0]
        slow = int(near[speed[near].argmin()]) if len(near) else int(abs(pos - p).argmin())
        # the last time the brakes went on before the slowest point, and not for the corner before this one
        on = slow
        while on > 0 and pos[on] > floor and not brake[on] > BRAKE_ON and pos[slow] - pos[on] < REACH_M:
            on -= 1
        braked = brake[on] > BRAKE_ON
        while braked and on > 0 and brake[on - 1] > BRAKE_ON and pos[on - 1] >= floor:
            on -= 1
        gear = int(df["gear"].iloc[slow]) if "gear" in df else 0
        rows.append({"number": number, "name": name, "gear": gear or None, "brake_m": int(round((pos[slow] - pos[on]) / BRAKE_STEP_M) * BRAKE_STEP_M) if braked else None,
                     "from_kmh": float(speed[on]) if braked else None, "slow_kmh": float(speed[slow]),
                     "x": float(df["world_x"].iloc[slow]) if there else None, "z": float(df["world_z"].iloc[slow]) if there else None})
        floor = float(pos[slow])
    return {"track": str(data.get("track_display") or data.get("track") or ""), "car": str(data.get("car_display") or data.get("car") or ""),
            "time_s": float(data.get("lap_time_s") or 0), "rows": rows,
            "map": (df["world_x"].tolist(), df["world_z"].tolist()) if there else None}


def brake_words(row: dict) -> str:
    if row["brake_m"] is None:
        return "no brakes"
    return "a tap" if row["brake_m"] == 0 else f"{row['brake_m']} m before"


def font(name: str, size: int):
    from PIL import ImageFont
    try:
        return ImageFont.truetype(str(theme.FONT_DIR / name), size)
    except OSError:
        return ImageFont.load_default(size)


def fit_text(draw, text: str, name: str, size: int, width: float, least: int = 14):
    """The font, made smaller until `text` fits."""
    f = font(name, size)
    while size > least and draw.textlength(text, font=f) > width:
        size -= 2
        f = font(name, size)
    return f


def draw_map(draw, xy, box, colour, width: int, marks=()):
    """The driven line inside `box` (x0, y0, x1, y1), keeping its shape. `marks`: (x, z, text)."""
    xs, zs = xy
    x0, y0, x1, y1 = box
    lo_x, lo_z = min(xs), min(zs)
    scale = min((x1 - x0) / ((max(xs) - lo_x) or 1), (y1 - y0) / ((max(zs) - lo_z) or 1))
    ox = x0 + (x1 - x0 - (max(xs) - lo_x) * scale) / 2
    oy = y0 + (y1 - y0 - (max(zs) - lo_z) * scale) / 2

    def at(x, z):
        return ox + (x - lo_x) * scale, oy + (z - lo_z) * scale
    pts = [at(x, z) for x, z in zip(xs, zs)]
    draw.line(pts, fill=colour, width=width, joint="curve")
    if width > 10:                       # a wide line shows cracks where it bends: round every joint
        for px, py in pts:
            draw.ellipse([px - width / 2, py - width / 2, px + width / 2, py + width / 2], fill=colour)
    for x, z, text in marks:
        px, py = at(x, z)
        r = 19
        draw.ellipse([px - r, py - r, px + r, py + r], fill="#ffffff", outline=colour, width=3)
        draw.text((px, py), text, fill="#111111", font=font("JetBrainsMono-Bold.ttf", 19), anchor="mm")


def render(sheet: dict):
    """The page as a picture. White, so it prints without emptying the printer."""
    from PIL import Image, ImageDraw
    w, h = A4
    img = Image.new("RGB", A4, "#ffffff")
    d = ImageDraw.Draw(img)
    ink, soft, line, red, m = "#111111", "#666666", "#dddddd", "#c8102e", 80
    d.rectangle([0, 0, w, 14], fill=red)
    d.text((m, 70), sheet["track"], fill=ink, font=fit_text(d, sheet["track"], "Sora-Bold.ttf", 54, w - 2 * m), anchor="lt")
    d.text((m, 145), sheet["car"], fill=soft, font=fit_text(d, sheet["car"], "Manrope-Regular.ttf", 30, w - 2 * m - 330), anchor="lt")
    d.text((w - m, 145), f"from your {fmt_time(sheet['time_s'])}", fill=red, font=font("JetBrainsMono-Bold.ttf", 28), anchor="rt")
    rows = sheet["rows"]
    top = 230
    if sheet["map"] and len(sheet["map"][0]) > 2:
        marks = [(r["x"], r["z"], str(r["number"])) for r in rows if r["x"] is not None]
        draw_map(d, sheet["map"], (m + 40, top + 20, w - m - 40, top + 500), red, 7, marks)
        top += 560
    unit = units.speed_unit()
    cols = ((m, "TURN", "lt"), (m + 560, "GEAR", "mt"), (m + 760, "BRAKE", "mt"), (w - m, f"SLOWEST {unit}", "rt"))
    for x, text, anchor in cols:
        d.text((x, top), text, fill=soft, font=font("JetBrainsMono-Regular.ttf", 20), anchor=anchor)
    top += 36
    step = min(62, (h - top - 110) / max(1, len(rows)))
    size = max(13, int(step * 0.5))
    for r in rows:
        d.line([m, top, w - m, top], fill=line, width=1)
        y = top + step / 2
        name = f"{r['number']}  {r['name']}".rstrip()
        d.text((m, y), name, fill=ink, font=fit_text(d, name, "Manrope-Bold.ttf", size, 490, 12), anchor="lm")
        d.text((m + 560, y), "-" if r["gear"] is None else str(r["gear"]), fill=ink, font=font("JetBrainsMono-Bold.ttf", size), anchor="mm")
        d.text((m + 760, y), brake_words(r), fill=soft if r["brake_m"] is None else ink, font=font("JetBrainsMono-Regular.ttf", size), anchor="mm")
        d.text((w - m, y), f"{units.speed(r['slow_kmh']):.0f}", fill=red, font=font("JetBrainsMono-Bold.ttf", size), anchor="rm")
        top += step
    if not rows:
        d.text((m, top + 30), "TRACE found no corners in this lap.", fill=soft, font=font("Manrope-Regular.ttf", 28), anchor="lt")
    d.text((m, h - 60), "Made with TRACE. Brake distances are counted to the slowest point of the corner.", fill=soft, font=font("Manrope-Regular.ttf", 20), anchor="lm")
    return img


def make(path):
    """(sheet, picture) for one saved lap."""
    from .lap_charts import load_lap
    data, df = load_lap(path)
    sheet = build(df, data)
    return sheet, render(sheet)
