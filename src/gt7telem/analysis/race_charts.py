"""The Race Analyst's data loading and chart groups.

No tkinter in here: the Tk window (race_analyst.py) and the terminal UI both import this module, so a chart exists once.
"""
# ruff: noqa: E402
import math
import os
import re
import warnings
from collections.abc import Mapping
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.collections import LineCollection
from matplotlib.gridspec import GridSpec

from .. import config as runtime_config
from ..core.samplelog import SampleLog, load_recording
from ..look import share_card, theme
from ..online import leaderboard
from . import consistency, corners

warnings.filterwarnings("ignore")

# ── Theme (matches lap_analyst.py) ─────────────────────────────────────────────
if runtime_config.THEME == "light":
    BG   = "#f4f2ee"
    PNL  = "#ffffff"
    PNL2 = "#ebe8e2"
    ACC  = "#c8102e"
    CYN  = "#1c5c58"
    GRN  = "#23743f"
    YLW  = "#8a6a1c"
    ORG  = "#8c0c22"
    PRP  = "#55535c"
    FG   = "#16161a"
    DIM  = "#7a7880"
    DIM2 = "#e2dfd8"
else:
    BG   = "#08080a"
    PNL  = "#0e0e11"
    PNL2 = "#17171b"
    ACC  = "#e2455a"
    CYN  = "#5fb3a8"
    GRN  = "#3c9a5f"
    YLW  = "#c9a24b"
    ORG  = "#c8102e"
    PRP  = "#96949c"
    FG   = "#f2f0ec"
    DIM  = "#605e68"
    DIM2 = "#202024"
C = dict(speed=CYN, throttle=GRN, brake=ACC, gear=YLW, rpm=ORG,
         steering=PRP, clutch="#96949c",
         fl=ACC, fr=YLW, rl=GRN, rr=CYN,
         col_a=CYN, col_b=ACC)

plt.rcParams.update({
    "figure.facecolor": BG, "axes.facecolor": PNL2,
    "axes.edgecolor": DIM, "axes.labelcolor": DIM,
    "text.color": FG, "xtick.color": DIM, "ytick.color": DIM,
    "grid.color": DIM2, "grid.alpha": 1.0,
    "legend.facecolor": PNL, "legend.edgecolor": DIM,
    "font.family": theme.mpl_font_family(), "font.size": 8,
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.titlepad": 6,
})

X = "t"          # race charts are plotted against elapsed race time, not track_position
                  # (track_position resets every lap, which would zig-zag across a race)

# ── Data ──────────────────────────────────────────────────────────────────────
_RACE_NUM_COLS = [
    "world_x","world_y","world_z","speed_kmh","throttle","brake","steering",
    "clutch","clutch_engaged","gear","suggested_gear","rpm","max_rpm",
    "rpm_warning","rpm_limiter","rpm_after_clutch","boost",
    "tyre_temp_fl","tyre_temp_fr","tyre_temp_rl","tyre_temp_rr",
    "tyre_slip_fl","tyre_slip_fr","tyre_slip_rl","tyre_slip_rr",
    "susp_fl","susp_fr","susp_rl","susp_rr","ride_height_mm",
    "fuel_remaining","fuel_capacity","oil_temp","water_temp","oil_pressure",
    "ang_x","ang_y","ang_z","vel_x","vel_y","vel_z",
    "heading","track_position","lap_number","current_position",
    "total_positions","in_pit","t","last_lap_ms"]


def _dt_series(df):
    """Per-sample dt; zero / negative / missing gaps get the median dt rather
    than a hard-coded 0.1 s (which is 6x too big at 60 Hz)."""
    dt = df["t"].diff()
    ok = dt[dt > 0]
    fill = float(ok.median()) if len(ok) else 0.1
    return dt.where(dt > 0, fill).fillna(fill)


def load_race(path):
    return load_race_data(load_recording(path))


def load_race_data(data):
    """Build the analysis frame from an already-parsed race dict (load_race reads the file; the terminal UI and
    tests hand the dict in directly)."""
    if not isinstance(data, dict):
        raise ValueError("Not a TRACE race file")
    samples = data.get("samples") or []
    cols = samples.columns(skip=("torque_vectors",)) if isinstance(samples, SampleLog) else None
    if cols is None:
        samples = [s if isinstance(s, dict) else dict(s) for s in samples if isinstance(s, Mapping)]
        if not samples: raise ValueError("No samples in file")
    df = pd.DataFrame(samples if cols is None else cols)
    df = df.drop(columns="torque_vectors", errors="ignore")      # no chart reads it, and it is a list per sample
    for col in _RACE_NUM_COLS:
        if col not in df: df[col] = 0.0
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df.replace([np.inf, -np.inf], np.nan).fillna(0)
    if len(df) > 1 and df["t"].nunique() <= 1:
        df["t"] = np.arange(len(df)) * 0.1   # file without usable timestamps
    # GT7 sends suspension height in metres; every chart labels it mm.
    for _c in ("susp_fl", "susp_fr", "susp_rl", "susp_rr"):
        df[_c] = df[_c] * 1000.0
    df = df.sort_values("t").reset_index(drop=True)
    dt = _dt_series(df)
    dv = df["speed_kmh"].diff().fillna(0) / 3.6
    df["long_g"]       = (dv / dt / 9.81).clip(-4, 4)
    df["lat_g"]        = (df["ang_y"] * df["speed_kmh"] / 3.6 / 9.81).clip(-4, 4)
    df["total_g"]      = np.sqrt(df["long_g"]**2 + df["lat_g"]**2)
    df["fuel_burn"]    = (-df["fuel_remaining"].diff() / dt).clip(0, 10).fillna(0)
    df["coasting"]     = ((df["throttle"] < 0.05) & (df["brake"] < 0.05)).astype(float)
    df["front_t_avg"]  = (df["tyre_temp_fl"] + df["tyre_temp_fr"]) / 2
    df["rear_t_avg"]   = (df["tyre_temp_rl"] + df["tyre_temp_rr"]) / 2
    df["lr_t_bal"]     = (df["tyre_temp_fl"] + df["tyre_temp_rl"]) / 2 \
                       - (df["tyre_temp_fr"] + df["tyre_temp_rr"]) / 2
    df["pit_flag"]     = np.maximum(df["in_pit"].astype(float), _infer_pit_flag(df))
    return data, df

PIT_LANE_MAX_KPH = 100.0   # generous: GT7 pit limiters are 60-80 km/h
REFUEL_MIN_JUMP  = 0.5     # fuel % gained between two samples

def _refuel_spans(fuel, max_gap=6):
    """(start, end) sample-index spans where fuel was added. Looks at the
    total gain over a run of rising samples rather than a single-sample
    jump: at 60 Hz a refuel is a ramp of tiny per-sample steps that never
    exceeded the old 0.5-per-sample threshold, so no stop was ever found."""
    fuel = np.asarray(fuel, dtype=float)
    if len(fuel) < 2:
        return []
    up = np.flatnonzero(np.diff(fuel) > 0.02) + 1
    spans, i = [], 0
    while i < len(up):
        j = i
        while j + 1 < len(up) and up[j + 1] - up[j] <= max_gap:
            j += 1
        start, end = int(up[i]) - 1, int(up[j])
        if fuel[end] - fuel[start] >= REFUEL_MIN_JUMP:
            spans.append((start, end))
        i = j + 1
    return spans


def _infer_pit_flag(df):
    """GT7 has no known "in pit" bit (see udp.py), so `in_pit` is always
    False and the pit-stop count/charts were permanently empty. A refuel
    is unambiguous in the data though: fuel only ever goes up in the pits.
    Each refuel is expanded to the surrounding slow section -- the
    pit-lane drive in and out. Tyre-only stops (no fuel added) still
    aren't detectable."""
    speed = df["speed_kmh"].to_numpy(dtype=float)
    flag  = np.zeros(len(df))
    for s, e in _refuel_spans(df["fuel_remaining"].to_numpy(dtype=float)):
        lo = s
        while lo > 0 and speed[lo - 1] <= PIT_LANE_MAX_KPH:
            lo -= 1
        hi = e
        while hi < len(df) - 1 and speed[hi + 1] <= PIT_LANE_MAX_KPH:
            hi += 1
        flag[lo:hi + 1] = 1.0
    return flag

def export_csv(df, out_path):
    """Dump a race's per-sample telemetry to CSV. distance_m is derived by
    integrating speed_kmh over each frame's dt, since GT7's telemetry has no
    raw distance field of its own. Mirrors lap_analyst.export_csv's column
    set. Vectorised, and written via a temp file so a failure can't leave a
    truncated CSV behind."""
    dt = _dt_series(df)
    out = pd.DataFrame({
        "distance_m": (df["speed_kmh"] / 3.6 * dt).cumsum().round(2),
        "speed_kmh":  df["speed_kmh"].round(2),
        "throttle":   df["throttle"].round(4),
        "brake":      df["brake"].round(4),
        "rpm":        df["rpm"].round(1),
        "gear":       df["gear"].fillna(0).astype(int),
        "steering":   df["steering"].round(4),
    })
    tmp = str(out_path) + ".part"
    try:
        out.to_csv(tmp, index=False, encoding="utf-8")
        os.replace(tmp, out_path)
    except Exception:
        try: os.unlink(tmp)
        except OSError: pass
        raise

def _safe_name(s, default="race"):
    s = re.sub(r'[^\w\-. ]+', "", str(s or "")).strip().replace(" ", "_")
    return s[:80] or default

def _save_df_csv(df, path):
    tmp = str(path) + ".part"
    try:
        df.to_csv(tmp, index=False, encoding="utf-8")
        os.replace(tmp, path)
    except Exception:
        try: os.unlink(tmp)
        except OSError: pass
        raise

def fmt_dur(t):
    try:
        t = float(t)
    except (TypeError, ValueError):
        return "--"
    if not math.isfinite(t) or t < 0:
        return "--"
    ms = int(round(t * 1000))
    m, ms = divmod(ms, 60000)
    return f"{m}:{ms / 1000:06.3f}"

def race_label(data, short=False):
    car   = str(data.get("car") or "?")
    track = str(data.get("track") or "?").replace("_", " ").title()
    dur   = data.get("race_duration_s") or 0
    if not leaderboard.is_current_era(data):
        car = f"{car} [pre-{leaderboard.PHYSICS_ERA}]"
    if short: return f"{car}  {fmt_dur(dur)}"
    return f"{car} @ {track}  {fmt_dur(dur)}"

def get_lap_segments(df):
    """Split race samples into per-lap segments using lap_number transitions."""
    laps = df["lap_number"].to_numpy()
    if len(laps) == 0 or np.abs(laps).max() == 0:
        return [df]
    cuts = (np.flatnonzero(np.diff(laps) != 0) + 1).tolist()
    bounds = [0, *cuts, len(df)]
    segs = [df.iloc[a:b] for a, b in zip(bounds[:-1], bounds[1:])]
    return [s for s in segs if len(s) >= 3]

SHORT_LAP = 0.97             # lap 1 shorter than this share of the others isn't a whole lap

def _finish_time(df, seg, end_t):
    """Lap time of a finished segment: GT7's own from the first sample past the line, else our clock (old files)."""
    n = int(seg.index[-1]) + 1
    if n < len(df) and "last_lap_ms" in df and int(df["lap_number"].iloc[n]) == int(seg["lap_number"].iloc[0]) + 1:
        ms = float(df["last_lap_ms"].iloc[n])
        if ms > 0:
            return ms / 1000.0
        end_t = df["t"].iloc[n]
    return float(end_t - seg["t"].iloc[0])

def live_positions(df):
    """Race positions when the recording has them moving, else an empty array (some races send only the grid slot)."""
    p = df["current_position"].to_numpy(dtype=float)
    return p if len(np.unique(p[p > 0])) > 1 else p[:0]

def lap_split_stats(df):
    """Returns list of dicts: lap, time_s, complete, avg_speed, top_speed,
    brake%, throttle%, max_lat_g. `complete` is False for the last lap when
    the recording stopped before its line (manual stop, quit, or a race that
    ended on the cool-down lap) -- such a partial lap used to become the
    "Best Lap" and drag the average down."""
    segs = get_lap_segments(df)
    last_lap_seen = int(df["lap_number"].iloc[-1]) if len(df) else 0
    # Lap 0 is the grid / pre-start roll, not a lap.
    if len(segs) > 1:
        segs = [s for s in segs if int(s["lap_number"].iloc[0]) != 0] or segs
    out = []
    for i, seg in enumerate(segs, 1):
        # Measure to the next lap's first sample, not this lap's last one --
        # otherwise every lap loses one sample interval (up to 0.1s at 10 Hz).
        end_t = segs[i]["t"].iloc[0] if i < len(segs) else seg["t"].iloc[-1]
        lap_time = _finish_time(df, seg, end_t)
        lap_no = int(seg["lap_number"].iloc[0])
        out.append({
            "lap": lap_no or i,
            "time_s": lap_time,
            "complete": i < len(segs) or last_lap_seen > lap_no,
            "avg_speed": float(seg["speed_kmh"].mean()),
            "top_speed": float(seg["speed_kmh"].max()),
            "brake_pct": float(seg["brake"].mean() * 100),
            "throttle_pct": float(seg["throttle"].mean() * 100),
            "max_lat_g": float(seg["lat_g"].abs().max()),
            "full": True,
        })
    # A rolling start goes green up to 440 m past the line, so lap 1 is that much shorter than a lap. GT7 doesn't count
    # it as a best lap either.
    if len(out) > 1 and out[0]["lap"] == 1 and "track_position" in df:
        length = [float(s["track_position"].max()) for s in segs]
        others = [m for m, o in zip(length[1:], out[1:]) if o["complete"]]
        if others and length[0] < SHORT_LAP * float(np.median(others)):
            out[0]["full"] = False
    return out

def count_pit_stops(df):
    transitions = (df["pit_flag"].diff() > 0).sum()
    return int(transitions)

def fuel_per_lap_stats(df):
    """Median fuel burn per full lap (units of GT7's fuel gauge, i.e. % for
    nearly every car) and the laps one full tank would last, from the
    recorded samples. Laps that contain a refuel / pit lane, the grid lap
    and a trailing partial lap are skipped so a stop can't skew the figure.
    Returns (fuel_per_lap, laps_per_tank, laps_used); the first two are None
    when there isn't a clean full lap to measure."""
    segs = [s for s in get_lap_segments(df) if int(s["lap_number"].iloc[0]) != 0]
    used = []
    # a lap's burn runs to the next lap's first sample; the last segment has no end, so it's skipped
    for seg, nxt in zip(segs, segs[1:]):
        fuel = seg["fuel_remaining"].to_numpy(dtype=float)
        if len(fuel) < 2:
            continue
        pit = float(seg["pit_flag"].max()) if "pit_flag" in seg.columns else 0.0
        if _refuel_spans(fuel) or pit > 0:
            continue
        burn = float(fuel[0] - float(nxt["fuel_remaining"].iloc[0]))
        if burn >= 0.05:
            used.append(burn)
    if not used:
        return None, None, 0
    fpl = float(np.median(used))
    cap = float(df["fuel_capacity"].max()) if "fuel_capacity" in df.columns else 100.0
    if cap <= 0:   # EVs report a capacity of 0; the gauge is still a 0-100 %
        cap = 100.0
    return fpl, cap / fpl, len(used)
def build_stats(data, df):
    splits = lap_split_stats(df)
    lap_times = [s["time_s"] for s in splits if s["complete"] and s["time_s"] > 1]
    whole = [s["time_s"] for s in splits if s["complete"] and s["full"] and s["time_s"] > 1]
    best_lap = min(whole) if whole else 0
    avg_lap  = float(np.mean(whole)) if whole else 0
    # Sum of the drops, so a refuel mid-race doesn't cancel the fuel burned.
    fuel_used = float(np.abs(np.minimum(np.diff(df["fuel_remaining"].to_numpy(dtype=float)), 0)).sum()) \
        if len(df) > 1 else 0.0
    fuel_lap, laps_tank, _n_fuel_laps = fuel_per_lap_stats(df)
    dur = data.get("race_duration_s", df["t"].iloc[-1] - df["t"].iloc[0])
    return {
        "Duration":     fmt_dur(dur),
        "Laps":         f"{len(lap_times)}" + (f" (+{len(splits) - len(lap_times)} partial)"
                                                    if len(splits) > len(lap_times) else ""),
        "Best Lap":     fmt_dur(best_lap) if best_lap else "--",
        "Avg Lap":      fmt_dur(avg_lap) if avg_lap else "--",
        "Samples":      f"{len(df)}",
        "Top Speed":    f"{df['speed_kmh'].max():.1f} km/h",
        "Avg Speed":    f"{df['speed_kmh'].mean():.1f} km/h",
        "Full Thr%":    f"{(df['throttle']>0.95).mean()*100:.1f}%",
        "Coasting%":    f"{df['coasting'].mean()*100:.1f}%",
        "Max Lat G":    f"{df['lat_g'].abs().max():.2f}g",
        "Max Long G":   f"{df['long_g'].abs().max():.2f}g",
        "Fuel Used":    f"{fuel_used:.2f}",
        "Fuel / Lap":   f"{fuel_lap:.2f}" if fuel_lap else "--",
        "Laps / Tank":  f"{laps_tank:.1f}" if laps_tank else "--",
        "Pit Stops":    f"{count_pit_stops(df)}",
        # The first position sent is where the race started from.
        "Grid Pos":     f"P{int(df['current_position'][df['current_position']>0].iloc[0])}"
                        if (df['current_position']>0).any() else "--",
    }

# ── Per-lap helpers (race card, Corners, Consistency) ─────────────────────────
def _num(v, default=0.0):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return default
    return f if math.isfinite(f) else default

def _lap_segments(df):
    """Lap segments as lap_split_stats counts them (the grid roll is not a lap),
    so the two lists line up one-to-one."""
    segs = get_lap_segments(df)
    if len(segs) > 1:
        segs = [s for s in segs if int(s["lap_number"].iloc[0]) != 0] or segs
    return segs

def race_lap_frames(df):
    """[(lap number, time_s, frame)] for each complete lap long enough to analyse
    corner by corner. Each frame's track_position restarts at the line."""
    segs, splits = _lap_segments(df), lap_split_stats(df)
    out = []
    for seg, sp in zip(segs, splits):
        if sp["complete"] and sp["full"] and sp["time_s"] > 1 and len(seg) >= 20:
            out.append((sp["lap"], sp["time_s"], seg.reset_index(drop=True)))
    return out

def race_card_spec(data, df):
    """Everything share_card.render_card needs for a race card, as a plain dict.
    Only values read straight from the recording go on the card: the best
    complete lap (to 0.01 s), the number of complete laps, top speed, every lap time and a
    speed-coloured map of the best lap."""
    from datetime import datetime
    splits = lap_split_stats(df)
    done = [sp for sp in splits if sp["complete"] and sp["time_s"] > 1]
    times = [sp["time_s"] for sp in done]
    whole = [i for i, sp in enumerate(done) if sp["full"]] or range(len(done))
    best = min(whole, key=times.__getitem__) if times else None
    when = ""
    try:
        when = datetime.strptime(str(data.get("recorded_at"))[:15], "%Y%m%d_%H%M%S").strftime("%d %b %Y")
    except (TypeError, ValueError):
        pass
    top = float(df["speed_kmh"].max()) if len(df) else 0.0
    spec = {
        "kind": "RACE",
        "when": when,
        "car": str(data.get("car_display") or data.get("car") or "Unknown car"),
        "track": str(data.get("track_display") or str(data.get("track") or "unknown track").replace("_", " ")),
        "era": "" if leaderboard.is_current_era(data) else f"pre-{leaderboard.PHYSICS_ERA} physics",
        "headline": {
            "big_label": "BEST LAP",
            "big_value": share_card.fmt_time(times[best], 2) if times else "--:--.--",
            "tiles": [
                ("LAPS", f"{len(done)}"),
                ("TOP SPEED", f"{top:.0f} km/h" if top > 0 else "--"),
            ],
        },
        "chart": {"title": "lap times  -  best lap highlighted", "kind": "bars",
                  "x": [sp["lap"] for sp in done], "y": times, "best": best},
        "map": None,
    }
    # the line on the map: the best lap (one clean lap reads better than the whole race overdrawn)
    if times:
        best_lap_no = done[best]["lap"]
        for seg, sp in zip(_lap_segments(df), splits):
            if (sp["lap"] == best_lap_no and "world_x" in seg.columns and len(seg) > 2
                    and float(seg["world_x"].std()) > 1 and float(seg["world_z"].std()) > 1):
                spec["map"] = {"x": seg["world_x"].tolist(), "z": seg["world_z"].tolist(),
                               "v": seg["speed_kmh"].tolist()}
                break
    return spec

def race_card_png(data, df, width=1200, height=630):
    """Render a shareable race summary card and return it as PNG bytes: best
    lap, laps, top speed, every lap time and a speed-coloured map of the best
    lap. See share_card.py."""
    return share_card.render_card(race_card_spec(data, df), width, height)

# ── Corner baselines ──────────────────────────────────────────────────────────
def pb_reference_path(data, laps_folder=None):
    """Where the Dashboard keeps the saved PB lap for this race's track and car:
    <laps>/<track>/reference_<car>.json. The path is returned whether or not the file exists."""
    from ..core.udp import sanitize
    folder = Path(laps_folder if laps_folder is not None else runtime_config.LAPS_FOLDER)
    track = str(data.get("track") or "")
    car = str(data.get("car") or "unknown")
    return folder / track / f"reference_{sanitize(car)}.json"

def best_lap_baseline(df):
    """(label, frame, note) with the fastest complete lap of this race as the baseline."""
    laps = race_lap_frames(df)
    if not laps:
        return "best lap in this race", None, "No complete lap long enough to analyse in this race."
    n, t, frame = min(laps, key=lambda x: x[1])
    return f"best lap in this race (lap {n}, {fmt_dur(t)})", frame, ""

def pb_file_baseline(data, laps_folder=None):
    """(label, frame, note) with your saved PB lap for this track and car as the baseline."""
    label = "your saved PB lap"
    path = pb_reference_path(data, laps_folder)
    if not path.exists():
        return label, None, f"No saved PB lap for this car at this track yet ({path.name} not found)."
    try:
        from ..windows.lap_analyst import load_lap
        lap_data, frame = load_lap(path)
    except Exception as e:
        return label, None, f"Couldn't read the saved PB lap: {e}"
    if not leaderboard.is_current_era(lap_data):
        return label, None, "Your saved PB lap was driven before GT7 update 1.71 and isn't comparable."
    lt = _num(lap_data.get("lap_time_s"))
    return f"your saved PB lap ({fmt_dur(lt)})", frame, ""

def corner_baseline(data, df, mode="best", laps_folder=None):
    """Resolve the Corners baseline: mode "best" or "pb"."""
    return pb_file_baseline(data, laps_folder) if mode == "pb" else best_lap_baseline(df)

_SCORE_CACHE = {}

def score_race_corners(df, ref):
    """corners.score_laps over every analysable lap of the race, cached for the
    last (race, baseline) pair so switching tabs doesn't recompute it."""
    key = (id(df), len(df), id(ref))
    if _SCORE_CACHE.get("key") != key:
        laps = race_lap_frames(df)
        ref_corners, scored = corners.score_laps([(n, f) for n, _t, f in laps], ref)
        _SCORE_CACHE.update(key=key, value=(laps, ref_corners, scored))
    return _SCORE_CACHE["value"]

# ── Chart helpers ─────────────────────────────────────────────────────────────
def _ax(ax, title, xl="Race Time (s)", yl=""):
    ax.set_title(title, color=FG, fontsize=9)
    if xl: ax.set_xlabel(xl, fontsize=7)
    if yl: ax.set_ylabel(yl, fontsize=7)
    ax.grid(True, alpha=0.4)

def _L(ax, df, x, y, col, lbl=None, lw=1.5, fill=False, step=False):
    if step:
        ax.step(df[x], df[y], color=col, lw=lw, label=lbl, where="post")
    else:
        ax.plot(df[x], df[y], color=col, lw=lw, label=lbl)
    if fill:
        ax.fill_between(df[x], df[y], alpha=0.12, color=col, step="post" if step else None)

def _Lb(ax, df, x, y, lw=1.2, alpha=0.75):
    """Overlay race B — dashed ACC line."""
    if df is None or x not in df.columns or y not in df.columns: return
    ax.plot(df[x], df[y], color=ACC, lw=lw, alpha=alpha, ls="--")

def _Lb_step(ax, df, x, y, lw=1.2, alpha=0.75):
    if df is None or x not in df.columns or y not in df.columns: return
    ax.step(df[x], df[y], color=ACC, lw=lw, alpha=alpha, ls="--", where="post")

def _track_map(ax, df, col, cmap="turbo", title=""):
    # -z: GT7 world is right-handed Y-up, so +Z points down the screen seen from above
    x, z = df["world_x"].values, -df["world_z"].values
    v = df[col].values
    pts  = np.array([x, z]).T.reshape(-1,1,2)
    segs = np.concatenate([pts[:-1], pts[1:]], axis=1)
    norm = plt.Normalize(v.min(), v.max())
    lc   = LineCollection(segs, cmap=cmap, norm=norm, lw=1.4, alpha=0.75)
    lc.set_array(v)
    ax.add_collection(lc); ax.autoscale(); ax.set_aspect("equal")
    ax.set_title(title, color=FG, fontsize=9); ax.axis("off")
    cb = ax.figure.colorbar(lc, ax=ax, pad=0.02, fraction=0.04)
    cb.ax.tick_params(labelsize=6, colors=DIM)

# ── Chart groups (time-series ones use X = "t" instead of track_position) ─────
def draw_inputs(fig, df, dfb=None):
    axs = fig.subplots(3, 3); fig.subplots_adjust(hspace=0.55, wspace=0.38)
    x = X
    _L(axs[0,0], df, x, "speed_kmh",  C["speed"],    fill=True); _ax(axs[0,0], "Speed",    yl="km/h")
    _L(axs[0,1], df, x, "throttle",   C["throttle"], fill=True); _ax(axs[0,1], "Throttle", yl="0–1")
    _L(axs[0,2], df, x, "brake",      C["brake"],    fill=True); _ax(axs[0,2], "Brake",    yl="0–1")
    axs[1,0].plot(df[x], df["throttle"]*100, color=C["throttle"], lw=1.5, label="Thr A")
    axs[1,0].plot(df[x], df["brake"]*100,    color=C["brake"],    lw=1.5, label="Brk A")
    _ax(axs[1,0], "Throttle + Brake", yl="%"); axs[1,0].legend(fontsize=7)
    _L(axs[1,1], df, x, "gear",     C["gear"],    step=True, fill=True); _ax(axs[1,1], "Gear",    yl="Gear")
    _L(axs[1,2], df, x, "steering", C["steering"]);                       _ax(axs[1,2], "Steering")
    axs[1,2].axhline(0, color=DIM, lw=0.8, ls="--")
    _L(axs[2,0], df, x, "clutch",   C["clutch"],  fill=True); _ax(axs[2,0], "Clutch", yl="0–1")
    axs[2,1].hist(df["speed_kmh"], bins=40, color=C["speed"], alpha=0.85, edgecolor="none", label="A")
    _ax(axs[2,1], "Speed Distribution", xl="km/h", yl="Count"); axs[2,1].grid(False)
    axs[2,2].scatter(df["throttle"]*100, df["speed_kmh"], c=C["throttle"], s=1, alpha=0.25)
    _ax(axs[2,2], "Speed vs Throttle", xl="Throttle %", yl="km/h"); axs[2,2].grid(False)
    if dfb is not None:
        _Lb(axs[0,0], dfb, x, "speed_kmh"); _Lb(axs[0,1], dfb, x, "throttle")
        _Lb(axs[0,2], dfb, x, "brake")
        axs[1,0].plot(dfb[x], dfb["throttle"]*100, color=C["throttle"], lw=1.2, alpha=0.65, ls="--", label="Thr B")
        axs[1,0].plot(dfb[x], dfb["brake"]*100,    color=C["brake"],    lw=1.2, alpha=0.65, ls="--", label="Brk B")
        axs[1,0].legend(fontsize=6)
        _Lb_step(axs[1,1], dfb, x, "gear"); _Lb(axs[1,2], dfb, x, "steering")
        _Lb(axs[2,0], dfb, x, "clutch")
        axs[2,1].hist(dfb["speed_kmh"], bins=40, color=ACC, alpha=0.55, edgecolor="none",
                      label="B", histtype="step", lw=1.5)
        axs[2,1].legend(fontsize=7)
        axs[2,2].scatter(dfb["throttle"]*100, dfb["speed_kmh"], c=ACC, s=1, alpha=0.18)

def draw_engine(fig, df, dfb=None):
    axs = fig.subplots(3, 3); fig.subplots_adjust(hspace=0.55, wspace=0.38)
    x = X
    _L(axs[0,0], df, x, "rpm", C["rpm"], fill=True); _ax(axs[0,0], "RPM", yl="RPM")
    ax2 = axs[0,1].twinx()
    axs[0,1].plot(df[x], df["gear"], color=C["gear"], lw=1.5, label="Gear")
    ax2.plot(df[x], df["rpm"],       color=C["rpm"],  lw=1,   alpha=0.7)
    axs[0,1].set_ylabel("Gear", color=C["gear"], fontsize=7)
    ax2.set_ylabel("RPM", color=C["rpm"], fontsize=7)
    ax2.tick_params(colors=DIM, labelsize=7); _ax(axs[0,1], "RPM + Gear", yl="")
    _L(axs[0,2], df, x, "boost",            ORG, fill=True); _ax(axs[0,2], "Boost",         yl="bar")
    _L(axs[1,0], df, x, "oil_temp",         ACC);            _ax(axs[1,0], "Oil Temp (GT7 constant)", yl="°C")
    _L(axs[1,1], df, x, "water_temp",       CYN);            _ax(axs[1,1], "Water Temp (GT7 constant)", yl="°C")
    _L(axs[1,2], df, x, "oil_pressure",     GRN);            _ax(axs[1,2], "Oil Pressure",   yl="bar")
    _L(axs[2,0], df, x, "rpm_after_clutch", PRP);            _ax(axs[2,0], "RPM @ Clutch")
    axs[2,1].hist(df["rpm"], bins=40, color=C["rpm"], alpha=0.85, edgecolor="none", label="A")
    _ax(axs[2,1], "RPM Distribution", xl="RPM", yl="Count"); axs[2,1].grid(False)
    axs[2,2].hist(df["gear"].clip(1,8), bins=range(1,10), color=C["gear"],
                  alpha=0.85, edgecolor="none", rwidth=0.7, label="A")
    _ax(axs[2,2], "Gear Usage", xl="Gear", yl="Count"); axs[2,2].grid(False)
    if dfb is not None:
        _Lb(axs[0,0], dfb, x, "rpm")
        axs[0,1].plot(dfb[x], dfb["gear"], color=ACC, lw=1.2, alpha=0.65, ls="--")
        ax2.plot(dfb[x], dfb["rpm"], color=ORG, lw=1, alpha=0.55, ls="--")
        _Lb(axs[0,2], dfb, x, "boost");            _Lb(axs[1,0], dfb, x, "oil_temp")
        _Lb(axs[1,1], dfb, x, "water_temp");       _Lb(axs[1,2], dfb, x, "oil_pressure")
        _Lb(axs[2,0], dfb, x, "rpm_after_clutch")
        axs[2,1].hist(dfb["rpm"], bins=40, color=ACC, alpha=0.5, edgecolor="none",
                      label="B", histtype="step", lw=1.5)
        axs[2,1].legend(fontsize=7)
        axs[2,2].hist(dfb["gear"].clip(1,8), bins=range(1,10), color=ACC,
                      alpha=0.55, rwidth=0.35, label="B")
        axs[2,2].legend(fontsize=7)

def draw_tyres(fig, df, dfb=None):
    axs = fig.subplots(3, 3); fig.subplots_adjust(hspace=0.55, wspace=0.38)
    x = X
    for col,lbl,c in [("tyre_temp_fl","FL",C["fl"]),("tyre_temp_fr","FR",C["fr"]),
                       ("tyre_temp_rl","RL",C["rl"]),("tyre_temp_rr","RR",C["rr"])]:
        axs[0,0].plot(df[x], df[col], color=c, lw=1.2, label=lbl)
    _ax(axs[0,0], "All Tyre Temps", yl="°C"); axs[0,0].legend(fontsize=7)
    axs[0,0].axhspan(80, 100, alpha=0.07, color=GRN)
    axs[0,1].plot(df[x], df["tyre_temp_fl"], color=C["fl"], lw=1.3, label="FL")
    axs[0,1].plot(df[x], df["tyre_temp_fr"], color=C["fr"], lw=1.3, label="FR")
    _ax(axs[0,1], "Front Temps °C"); axs[0,1].legend(fontsize=7)
    axs[0,1].axhspan(80, 100, alpha=0.07, color=GRN)
    axs[0,2].plot(df[x], df["tyre_temp_rl"], color=C["rl"], lw=1.3, label="RL")
    axs[0,2].plot(df[x], df["tyre_temp_rr"], color=C["rr"], lw=1.3, label="RR")
    _ax(axs[0,2], "Rear Temps °C"); axs[0,2].legend(fontsize=7)
    axs[0,2].axhspan(80, 100, alpha=0.07, color=GRN)
    axs[1,0].plot(df[x], df["front_t_avg"], color=C["fl"], lw=1.3, label="Front avg")
    axs[1,0].plot(df[x], df["rear_t_avg"],  color=C["rl"], lw=1.3, label="Rear avg")
    _ax(axs[1,0], "Front vs Rear Avg °C"); axs[1,0].legend(fontsize=7)
    for col,lbl,c in [("tyre_slip_fl","FL",C["fl"]),("tyre_slip_fr","FR",C["fr"]),
                       ("tyre_slip_rl","RL",C["rl"]),("tyre_slip_rr","RR",C["rr"])]:
        axs[1,1].plot(df[x], df[col], color=c, lw=1.0, label=lbl)
    axs[1,1].axhline(1.0, color=DIM, lw=0.8, ls="--")
    _ax(axs[1,1], "All Slip Ratios", yl="Slip"); axs[1,1].legend(fontsize=7)
    axs[1,2].plot(df[x], df["tyre_slip_fl"], color=C["fl"], lw=1.3, label="FL")
    axs[1,2].plot(df[x], df["tyre_slip_fr"], color=C["fr"], lw=1.3, label="FR")
    axs[1,2].axhline(1.0, color=DIM, lw=0.8, ls="--")
    _ax(axs[1,2], "Front Slip"); axs[1,2].legend(fontsize=7)
    axs[2,0].plot(df[x], df["tyre_slip_rl"], color=C["rl"], lw=1.3, label="RL")
    axs[2,0].plot(df[x], df["tyre_slip_rr"], color=C["rr"], lw=1.3, label="RR")
    axs[2,0].axhline(1.0, color=DIM, lw=0.8, ls="--")
    _ax(axs[2,0], "Rear Slip"); axs[2,0].legend(fontsize=7)
    _L(axs[2,1], df, x, "lr_t_bal", YLW); axs[2,1].axhline(0, color=DIM, lw=0.8, ls="--")
    _ax(axs[2,1], "L−R Balance °C", yl="Left − Right")
    axs[2,2].scatter(df["speed_kmh"], df["tyre_slip_rr"], s=1.2, alpha=0.25, color=C["rr"])
    axs[2,2].axhline(1.0, color=DIM, lw=0.8, ls="--")
    _ax(axs[2,2], "Rear-R Slip vs Speed", xl="km/h", yl="Slip"); axs[2,2].grid(False)
    if dfb is not None:
        for col in ["tyre_temp_fl","tyre_temp_fr","tyre_temp_rl","tyre_temp_rr"]:
            axs[0,0].plot(dfb[x], dfb[col], lw=0.8, alpha=0.4, ls="--", color=DIM)
        _Lb(axs[0,1], dfb, x, "tyre_temp_fl"); _Lb(axs[0,1], dfb, x, "tyre_temp_fr")
        _Lb(axs[0,2], dfb, x, "tyre_temp_rl"); _Lb(axs[0,2], dfb, x, "tyre_temp_rr")
        _Lb(axs[1,0], dfb, x, "front_t_avg"); _Lb(axs[1,0], dfb, x, "rear_t_avg")
        for col in ["tyre_slip_fl","tyre_slip_fr","tyre_slip_rl","tyre_slip_rr"]:
            axs[1,1].plot(dfb[x], dfb[col], lw=0.8, alpha=0.3, ls="--", color=DIM)
        _Lb(axs[1,2], dfb, x, "tyre_slip_fl"); _Lb(axs[1,2], dfb, x, "tyre_slip_fr")
        _Lb(axs[2,0], dfb, x, "tyre_slip_rl"); _Lb(axs[2,0], dfb, x, "tyre_slip_rr")
        _Lb(axs[2,1], dfb, x, "lr_t_bal")
        axs[2,2].scatter(dfb["speed_kmh"], dfb["tyre_slip_rr"], s=1.2, alpha=0.18, color=ACC)

def draw_dynamics(fig, df, dfb=None):
    axs = fig.subplots(3, 3); fig.subplots_adjust(hspace=0.55, wspace=0.38)
    x = X
    for col,lbl,c in [("susp_fl","FL",C["fl"]),("susp_fr","FR",C["fr"]),
                       ("susp_rl","RL",C["rl"]),("susp_rr","RR",C["rr"])]:
        axs[0,0].plot(df[x], df[col], color=c, lw=1.0, label=lbl)
    _ax(axs[0,0], "All Suspension mm"); axs[0,0].legend(fontsize=7)
    axs[0,1].plot(df[x], df["susp_fl"], color=C["fl"], lw=1.3, label="FL")
    axs[0,1].plot(df[x], df["susp_fr"], color=C["fr"], lw=1.3, label="FR")
    _ax(axs[0,1], "Front Suspension mm"); axs[0,1].legend(fontsize=7)
    axs[0,2].plot(df[x], df["susp_rl"], color=C["rl"], lw=1.3, label="RL")
    axs[0,2].plot(df[x], df["susp_rr"], color=C["rr"], lw=1.3, label="RR")
    _ax(axs[0,2], "Rear Suspension mm"); axs[0,2].legend(fontsize=7)
    _L(axs[1,0], df, x, "ride_height_mm", ORG);  _ax(axs[1,0], "Ride Height mm")
    _L(axs[1,1], df, x, "ang_y",  PRP);  axs[1,1].axhline(0,color=DIM,lw=0.8,ls="--"); _ax(axs[1,1], "Yaw Rate (ang_y)", yl="rad/s")
    _L(axs[1,2], df, x, "vel_x",  CYN);  axs[1,2].axhline(0,color=DIM,lw=0.8,ls="--"); _ax(axs[1,2], "Lateral Vel X",   yl="m/s")
    _L(axs[2,0], df, x, "vel_y",  GRN);  axs[2,0].axhline(0,color=DIM,lw=0.8,ls="--"); _ax(axs[2,0], "Vertical Vel Y",  yl="m/s")
    _L(axs[2,1], df, x, "long_g", YLW);  axs[2,1].axhline(0,color=DIM,lw=0.8,ls="--"); _ax(axs[2,1], "Long G",          yl="g")
    axs[2,1].fill_between(df[x], df["long_g"], 0, where=df["long_g"]>0, alpha=0.12, color=GRN)
    axs[2,1].fill_between(df[x], df["long_g"], 0, where=df["long_g"]<0, alpha=0.12, color=ACC)
    _L(axs[2,2], df, x, "lat_g",  PRP);  axs[2,2].axhline(0,color=DIM,lw=0.8,ls="--"); _ax(axs[2,2], "Lat G", yl="g")
    if dfb is not None:
        for col in ["susp_fl","susp_fr","susp_rl","susp_rr"]:
            axs[0,0].plot(dfb[x], dfb[col], lw=0.8, alpha=0.4, ls="--", color=DIM)
        _Lb(axs[0,1], dfb, x, "susp_fl"); _Lb(axs[0,1], dfb, x, "susp_fr")
        _Lb(axs[0,2], dfb, x, "susp_rl"); _Lb(axs[0,2], dfb, x, "susp_rr")
        _Lb(axs[1,0], dfb, x, "ride_height_mm")
        _Lb(axs[1,1], dfb, x, "ang_y"); _Lb(axs[1,2], dfb, x, "vel_x")
        _Lb(axs[2,0], dfb, x, "vel_y"); _Lb(axs[2,1], dfb, x, "long_g")
        _Lb(axs[2,2], dfb, x, "lat_g")

def draw_maps(fig, df, dfb=None):
    axs = fig.subplots(2, 2); fig.subplots_adjust(hspace=0.3, wspace=0.25)
    has = df["world_x"].abs().max() > 1
    if not has:
        for ax in axs.flat:
            ax.text(0.5,0.5,"No GPS data in this race",ha="center",va="center",color=DIM,fontsize=11)
            ax.axis("off")
        return
    _track_map(axs[0,0], df, "speed_kmh",     "turbo",  "Speed (km/h) — all laps")
    _track_map(axs[0,1], df, "throttle",       "Greens", "Throttle — all laps")
    _track_map(axs[1,0], df, "brake",          "Reds",   "Brake — all laps")
    gf = df.copy(); gf["gear_f"] = df["gear"].astype(float)
    _track_map(axs[1,1], gf, "gear_f",         "plasma", "Gear — all laps")

def draw_gforce(fig, df, dfb=None):
    axs = fig.subplots(2, 2); fig.subplots_adjust(hspace=0.42, wspace=0.35)
    x = X
    _L(axs[0,0], df, x, "long_g", YLW); axs[0,0].axhline(0,color=DIM,lw=0.8,ls="--")
    axs[0,0].fill_between(df[x],df["long_g"],0,where=df["long_g"]>0,alpha=0.15,color=GRN)
    axs[0,0].fill_between(df[x],df["long_g"],0,where=df["long_g"]<0,alpha=0.15,color=ACC)
    _ax(axs[0,0], "Longitudinal G", yl="g")
    _L(axs[0,1], df, x, "lat_g", PRP); axs[0,1].axhline(0,color=DIM,lw=0.8,ls="--")
    _ax(axs[0,1], "Lateral G", yl="g")
    sc = axs[1,0].scatter(df["lat_g"], df["long_g"], c=df["speed_kmh"],
                           cmap="turbo", s=1.5, alpha=0.3)
    axs[1,0].axhline(0,color=DIM,lw=0.5); axs[1,0].axvline(0,color=DIM,lw=0.5)
    th = np.linspace(0, 2*np.pi, 100)
    for r in [1.0, 2.0]: axs[1,0].plot(np.cos(th)*r, np.sin(th)*r, color=DIM, lw=0.6, ls="--")
    _ax(axs[1,0], "G-G Diagram", xl="Lat G", yl="Long G"); axs[1,0].grid(False)
    axs[1,0].figure.colorbar(sc, ax=axs[1,0], fraction=0.04, pad=0.02).ax.tick_params(labelsize=6, colors=DIM)
    _L(axs[1,1], df, x, "total_g", CYN, fill=True); _ax(axs[1,1], "Total G", yl="g")
    if dfb is not None:
        _Lb(axs[0,0], dfb, x, "long_g"); _Lb(axs[0,1], dfb, x, "lat_g")
        axs[1,0].scatter(dfb["lat_g"], dfb["long_g"], c=ACC, s=1.2, alpha=0.18)
        _Lb(axs[1,1], dfb, x, "total_g")

def draw_fuel(fig, df, dfb=None):
    axs = fig.subplots(2, 3); fig.subplots_adjust(hspace=0.52, wspace=0.4)
    x = X
    _L(axs[0,0], df, x, "fuel_remaining", GRN, fill=True); _ax(axs[0,0], "Fuel Remaining",  yl="% (GT7)")
    _spans = _refuel_spans(df["fuel_remaining"].to_numpy(dtype=float))
    if _spans:
        _ii = [e for _, e in _spans]
        axs[0,0].scatter(df[x].iloc[_ii], df["fuel_remaining"].iloc[_ii], c=YLW, s=20, zorder=5, label="Refuel")
        axs[0,0].legend(fontsize=6)
    _L(axs[0,1], df, x, "fuel_burn",      ORG);            _ax(axs[0,1], "Fuel Burn Rate",   yl="% per s (GT7 gauge)")
    axs[0,2].fill_between(df[x], df["coasting"], alpha=0.6, color=DIM2, step="post")
    _ax(axs[0,2], "Coasting Zones", yl="1=coasting")
    axs[1,0].hist(df["throttle"]*100, bins=30, color=C["throttle"], alpha=0.85, edgecolor="none", label="A")
    _ax(axs[1,0], "Throttle Distribution", xl="%", yl="Count"); axs[1,0].grid(False)
    axs[1,1].hist(df["brake"]*100, bins=30, color=C["brake"], alpha=0.85, edgecolor="none", label="A")
    _ax(axs[1,1], "Brake Distribution", xl="%", yl="Count"); axs[1,1].grid(False)
    axs[1,2].scatter(df["brake"]*100, df["speed_kmh"], s=1.2, alpha=0.25, color=C["brake"])
    _ax(axs[1,2], "Speed vs Brake", xl="Brake %", yl="km/h"); axs[1,2].grid(False)
    if dfb is not None:
        _Lb(axs[0,0], dfb, x, "fuel_remaining"); _Lb(axs[0,1], dfb, x, "fuel_burn")
        axs[0,2].fill_between(dfb[x], dfb["coasting"], alpha=0.3, color=ACC, step="post")
        axs[1,0].hist(dfb["throttle"]*100, bins=30, color=ACC, alpha=0.5, edgecolor="none",
                      label="B", histtype="step", lw=1.5)
        axs[1,0].legend(fontsize=7)
        axs[1,1].hist(dfb["brake"]*100, bins=30, color=ACC, alpha=0.5, edgecolor="none",
                      label="B", histtype="step", lw=1.5)
        axs[1,1].legend(fontsize=7)
        axs[1,2].scatter(dfb["brake"]*100, dfb["speed_kmh"], s=1.2, alpha=0.18, color=ACC)

def draw_braking(fig, df, dfb=None):
    axs = fig.subplots(3, 3); fig.subplots_adjust(hspace=0.55, wspace=0.38)
    x = X
    braking = df[df["brake"] > 0.05]

    _L(axs[0,0], df, x, "brake", C["brake"], fill=True); _ax(axs[0,0], "Brake Trace", yl="0–1")

    axs[0,1].hist(braking["brake"]*100 if len(braking) else [0],
                  bins=30, color=C["brake"], alpha=0.85, edgecolor="none", label="A")
    _ax(axs[0,1], "Brake Pressure Dist", xl="Brake %", yl="Count"); axs[0,1].grid(False)

    axs[0,2].plot(df[x], df["throttle"]*100, color=GRN, lw=1.0, alpha=0.8, label="Thr")
    axs[0,2].plot(df[x], df["brake"]*100,    color=ACC, lw=1.3,             label="Brk")
    overlap = (df["throttle"] > 0.05) & (df["brake"] > 0.05)
    if overlap.any():
        axs[0,2].fill_between(df[x], df["throttle"]*100, df["brake"]*100,
                               where=overlap, alpha=0.3, color=YLW, label="Overlap")
    _ax(axs[0,2], "Trail Braking Overlap", yl="%"); axs[0,2].legend(fontsize=7)

    has = df["world_x"].abs().max() > 1
    if has:
        _track_map(axs[1,0], df, "brake", "Reds", "Brake Intensity (Map)")
    else:
        axs[1,0].text(0.5,0.5,"No GPS data",ha="center",va="center",color=DIM,fontsize=10)
        axs[1,0].axis("off")

    _L(axs[1,1], df, x, "long_g", YLW); axs[1,1].axhline(0, color=DIM, lw=0.8, ls="--")
    axs[1,1].fill_between(df[x], df["long_g"], 0, where=df["long_g"]<0, alpha=0.2, color=ACC)
    _ax(axs[1,1], "Long G (Deceleration)", yl="g")

    brake_starts = df[(df["brake"].diff() > 0.1) & (df["brake"] > 0.1)]
    axs[1,2].plot(df[x], df["speed_kmh"], color=CYN, lw=0.6, alpha=0.3)
    if len(brake_starts):
        axs[1,2].scatter(brake_starts[x], brake_starts["speed_kmh"], c=ACC, s=10, alpha=0.6, zorder=3)
    _ax(axs[1,2], "Speed at Brake Points", yl="km/h")

    _on = (df["brake"].to_numpy() > 0.1)
    _t  = df["t"].to_numpy(dtype=float)
    _edges = np.diff(_on.astype(int), prepend=0, append=0)
    _st = np.flatnonzero(_edges == 1)
    _en = np.flatnonzero(_edges == -1)
    zones = list((np.append(_t, _t[-1])[_en] - _t[_st])) if len(_t) else []
    if zones:
        axs[2,0].hist(zones, bins=min(25, len(zones)), color=ACC, alpha=0.85, edgecolor="none")
    _ax(axs[2,0], "Brake Zone Duration", xl="s", yl="Count"); axs[2,0].grid(False)

    dt2 = _dt_series(df)
    release_rate = -(df["brake"].diff() / dt2)
    release_rate = release_rate[release_rate > 1.0]
    if len(release_rate):
        axs[2,1].scatter(df.loc[release_rate.index, x], release_rate, s=3, color=ORG, alpha=0.5)
    _ax(axs[2,1], "Brake Release Rate", xl="Race Time (s)", yl="Δbrake/s")

    if df["tyre_slip_rl"].abs().max() > 0.01 and len(braking) > 10:
        avg_rear = (braking["tyre_slip_rl"] + braking["tyre_slip_rr"]) / 2
        axs[2,2].scatter(braking["brake"]*100, avg_rear, s=1.5, alpha=0.25, color=PRP)
        axs[2,2].axhline(1.0, color=DIM, lw=0.8, ls="--")
        _ax(axs[2,2], "Rear Slip vs Brake %", xl="Brake %", yl="Slip"); axs[2,2].grid(False)
    else:
        axs[2,2].text(0.5,0.5,"No slip data",ha="center",va="center",color=DIM)
        axs[2,2].axis("off")

    if dfb is not None:
        _Lb(axs[0,0], dfb, x, "brake")
        _Lb(axs[1,1], dfb, x, "long_g")
        axs[1,2].plot(dfb[x], dfb["speed_kmh"], color=ACC, lw=0.5, alpha=0.18)
        brk_b = dfb[dfb["brake"] > 0.05]
        if len(brk_b):
            axs[0,1].hist(brk_b["brake"]*100, bins=30, color=ACC, alpha=0.5,
                          edgecolor="none", label="B", histtype="step", lw=1.5)
            axs[0,1].legend(fontsize=7)

# ── Laps (replaces lap_analyst's "Sectors" — splits per lap, not per track third) ──
def draw_laps(fig, df, dfb=None):
    splits_a = lap_split_stats(df)
    splits_b = lap_split_stats(dfb) if dfb is not None else None

    t_a    = [s["time_s"] for s in splits_a]
    avg_a  = [s["avg_speed"] for s in splits_a]
    top_a  = [s["top_speed"] for s in splits_a]
    brk_a  = [s["brake_pct"] for s in splits_a]
    thr_a  = [s["throttle_pct"] for s in splits_a]
    latg_a = [s["max_lat_g"] for s in splits_a]
    na = len(t_a)

    t_b = avg_b = top_b = brk_b = thr_b = latg_b = None
    if splits_b:
        t_b    = [s["time_s"] for s in splits_b]
        avg_b  = [s["avg_speed"] for s in splits_b]
        top_b  = [s["top_speed"] for s in splits_b]
        brk_b  = [s["brake_pct"] for s in splits_b]
        thr_b  = [s["throttle_pct"] for s in splits_b]
        latg_b = [s["max_lat_g"] for s in splits_b]

    axs = fig.subplots(3, 3); fig.subplots_adjust(hspace=0.55, wspace=0.42)

    def bars2(ax, vals_a, vals_b, title, yl="", col_a=CYN, col_b=ACC):
        nb_ = min(len(vals_a), len(vals_b)) if vals_b else len(vals_a)
        xs = list(range(1, nb_+1))
        bw = 0.37 if vals_b else 0.6
        offs_a = -bw/2 if vals_b else 0
        ax.bar([v + offs_a for v in xs], vals_a[:nb_], width=bw, color=col_a, alpha=0.88, label="A")
        if vals_b:
            ax.bar([v + bw/2 for v in xs], vals_b[:nb_], width=bw, color=col_b, alpha=0.78, label="B")
            ax.legend(fontsize=7)
        _ax(ax, title, xl="Lap", yl=yl)
        if nb_ <= 20: ax.set_xticks(xs)

    bars2(axs[0,0], t_a,    t_b,    "Lap Times",      yl="s")
    bars2(axs[0,1], avg_a,  avg_b,  "Avg Speed/Lap",  yl="km/h", col_a=CYN)
    bars2(axs[0,2], top_a,  top_b,  "Top Speed/Lap",  yl="km/h", col_a=GRN)

    if t_b is not None:
        nb_ = min(len(t_a), len(t_b))
        delta = [tb - ta for ta, tb in zip(t_a[:nb_], t_b[:nb_])]
        cols_d = [GRN if d < 0 else ACC for d in delta]
        xs = list(range(1, nb_+1))
        axs[1,0].bar(xs, delta, color=cols_d, alpha=0.88, width=0.65)
        axs[1,0].axhline(0, color=DIM, lw=0.8, ls="--")
        axs[1,0].set_title("Lap Δ B−A", color=FG, fontsize=8)
        axs[1,0].set_xlabel("Lap", fontsize=7, color=DIM)
        axs[1,0].set_ylabel("Δs", fontsize=7, color=DIM)
        axs[1,0].grid(True, alpha=0.4)
        if nb_ <= 20: axs[1,0].set_xticks(xs)
    else:
        cum = list(np.cumsum(t_a))
        lnums = list(range(1, na+1))
        axs[1,0].plot(lnums, cum, color=CYN, marker="o", ms=5, lw=1.5)
        _ax(axs[1,0], "Cumulative Race Time", xl="Lap", yl="s")
        if na <= 20: axs[1,0].set_xticks(lnums)

    heat = np.array(avg_a[:na]).reshape(1, -1) if na else np.zeros((1,1))
    im = axs[1,1].imshow(heat, aspect="auto", cmap="turbo", extent=[0.5, max(na,1)+0.5, 0, 1])
    for i, v in enumerate(avg_a):
        axs[1,1].text(i+1, 0.5, f"L{i+1}\n{v:.0f}", ha="center", va="center",
                      color="white", fontsize=6, fontweight="bold")
    axs[1,1].set_yticks([]); axs[1,1].set_xticks([])
    axs[1,1].set_title("Speed Heatmap by Lap", color=FG, fontsize=9)
    axs[1,1].figure.colorbar(im, ax=axs[1,1], fraction=0.04).ax.tick_params(labelsize=5, colors=DIM)

    bars2(axs[1,2], brk_a, brk_b, "Avg Brake%/Lap",   yl="%", col_a=ACC, col_b=PRP)

    has = df["world_x"].abs().max() > 1
    if has:
        segs_a = get_lap_segments(df)
        n_show = min(len(segs_a), 10)  # keep the overlay legible
        seg_colors = [plt.cm.tab10(i / max(n_show-1, 1)) for i in range(n_show)]
        for i in range(n_show):
            seg = segs_a[i]
            xi = seg["world_x"].values; zi = -seg["world_z"].values   # -z: see _track_map
            axs[2,0].plot(xi, zi, color=seg_colors[i], lw=1.4, alpha=0.85)
        axs[2,0].set_aspect("equal"); axs[2,0].axis("off")
        axs[2,0].set_title(f"Lap Lines (first {n_show})", color=FG, fontsize=9)
    else:
        axs[2,0].text(0.5,0.5,"No GPS data",ha="center",va="center",color=DIM,fontsize=10)
        axs[2,0].axis("off")

    bars2(axs[2,1], thr_a,  thr_b,  "Avg Throttle%/Lap", yl="%", col_a=GRN, col_b=YLW)
    bars2(axs[2,2], latg_a, latg_b, "Max |Lat G|/Lap",   yl="g", col_a=PRP, col_b=ORG)

# ── Race overview (new — position, pit stops, fuel over the whole race) ────────
def draw_race(fig, df, dfb=None):
    axs = fig.subplots(2, 2); fig.subplots_adjust(hspace=0.45, wspace=0.32)
    x = X

    # Some races send only the starting-grid slot (-1 once under way), others keep the position live.
    def _grid(d):
        g = d["current_position"][d["current_position"] > 0]
        n = d["total_positions"][d["total_positions"] > 0]
        end = f", finished P{int(g.iloc[-1])}" if len(live_positions(d)) else ""
        return (f"P{int(g.iloc[0])}" + (f" of {int(n.iloc[0])}" if len(n) else "") + end) if len(g) else "--"
    txt = f"Grid (A): {_grid(df)}"
    if dfb is not None:
        txt += f"\nGrid (B): {_grid(dfb)}"
    axs[0,0].text(0.5, 0.6, txt, ha="center", va="center", color=FG, fontsize=12,
                  transform=axs[0,0].transAxes)
    if not len(live_positions(df)):
        axs[0,0].text(0.5, 0.25, "GT7 sent the starting grid slot only --\nno live race position",
                      ha="center", va="center", color=DIM, fontsize=8, transform=axs[0,0].transAxes)
    axs[0,0].axis("off")

    axs[0,1].fill_between(df[x], df["pit_flag"], alpha=0.6, color=ORG, step="post", label="A")
    if dfb is not None:
        axs[0,1].fill_between(dfb[x], dfb["pit_flag"]*0.6, alpha=0.4, color=ACC, step="post", label="B")
        axs[0,1].legend(fontsize=7)
    axs[0,1].set_ylim(-0.05, 1.05)
    _ax(axs[0,1], f"Pit Stops (A: {count_pit_stops(df)})", yl="In Pit")

    _L(axs[1,0], df, x, "fuel_remaining", GRN, fill=True)
    _spans = _refuel_spans(df["fuel_remaining"].to_numpy(dtype=float))
    if _spans:
        _ii = [e for _, e in _spans]
        axs[1,0].scatter(df[x].iloc[_ii], df["fuel_remaining"].iloc[_ii], c=YLW, s=18, zorder=5)
    if dfb is not None: _Lb(axs[1,0], dfb, x, "fuel_remaining")
    _ax(axs[1,0], "Fuel Over Race", yl="% (GT7)")

    splits = lap_split_stats(df)
    if splits:
        lap_nums = list(range(1, len(splits)+1))
        lap_ts   = [s["time_s"] for s in splits]
        axs[1,1].plot(lap_nums, lap_ts, color=CYN, marker="o", ms=4, lw=1.3, label="A")
        if dfb is not None:
            splits_b = lap_split_stats(dfb)
            if splits_b:
                lap_nums_b = list(range(1, len(splits_b)+1))
                lap_ts_b   = [s["time_s"] for s in splits_b]
                axs[1,1].plot(lap_nums_b, lap_ts_b, color=ACC, marker="s", ms=4, lw=1.1,
                              ls="--", alpha=0.8, label="B")
                axs[1,1].legend(fontsize=7)
        _ax(axs[1,1], "Lap Time Trend", xl="Lap", yl="s")
    else:
        axs[1,1].axis("off")

# ── Traction Circle ─────────────────────────────────────────────────────────────
def draw_traction(fig, df, dfb=None):
    axs = fig.subplots(2, 3); fig.subplots_adjust(hspace=0.5, wspace=0.42)
    x = X
    th = np.linspace(0, 2*np.pi, 200)

    sc = axs[0,0].scatter(df["lat_g"], df["long_g"], c=df["speed_kmh"],
                           cmap="turbo", s=1.5, alpha=0.35)
    if dfb is not None:
        axs[0,0].scatter(dfb["lat_g"], dfb["long_g"], c=ACC, s=1.2, alpha=0.18, label="B")
        axs[0,0].legend(fontsize=7, markerscale=3)
    axs[0,0].axhline(0,color=DIM,lw=0.5); axs[0,0].axvline(0,color=DIM,lw=0.5)
    for r in [1.0, 2.0, 3.0]:
        axs[0,0].plot(np.cos(th)*r, np.sin(th)*r, color=DIM, lw=0.5, ls="--", alpha=0.7)
    axs[0,0].set_xlim(-3.5, 3.5); axs[0,0].set_ylim(-3.5, 3.5)
    _ax(axs[0,0], "G-G Traction Circle", xl="Lat G", yl="Long G"); axs[0,0].grid(False)
    axs[0,0].figure.colorbar(sc, ax=axs[0,0], fraction=0.04, pad=0.02).ax.tick_params(labelsize=6, colors=DIM)

    _L(axs[0,1], df, x, "lat_g", PRP); axs[0,1].axhline(0,color=DIM,lw=0.8,ls="--")
    if dfb is not None: _Lb(axs[0,1], dfb, x, "lat_g")
    _ax(axs[0,1], "Lateral G", yl="g")

    _L(axs[0,2], df, x, "total_g", CYN, fill=True)
    if dfb is not None: _Lb(axs[0,2], dfb, x, "total_g")
    _ax(axs[0,2], "Total G", yl="g")

    sc2 = axs[1,0].scatter(df["lat_g"].abs(), df["speed_kmh"],
                            c=df["throttle"], cmap="RdYlGn", s=1.5, alpha=0.3, vmin=0, vmax=1)
    if dfb is not None:
        axs[1,0].scatter(dfb["lat_g"].abs(), dfb["speed_kmh"], c=ACC, s=1.2, alpha=0.15)
    _ax(axs[1,0], "|Lat G| vs Speed", xl="|Lat G|", yl="km/h"); axs[1,0].grid(False)
    axs[1,0].figure.colorbar(sc2, ax=axs[1,0], fraction=0.04, pad=0.02).ax.tick_params(labelsize=6, colors=DIM)

    n = len(df); e = n // 3
    axs[1,1].hist(df.iloc[:e]["lat_g"].abs(),    bins=25, color=GRN, alpha=0.65, label="Early", density=True)
    axs[1,1].hist(df.iloc[e:2*e]["lat_g"].abs(), bins=25, color=YLW, alpha=0.65, label="Mid",   density=True)
    axs[1,1].hist(df.iloc[2*e:]["lat_g"].abs(),  bins=25, color=ACC, alpha=0.65, label="Late",  density=True)
    _ax(axs[1,1], "|Lat G| Early/Mid/Late", xl="|Lat G|", yl="Density")
    axs[1,1].legend(fontsize=7); axs[1,1].grid(False)

    pos_g = df["long_g"][df["long_g"] > 0]
    neg_g = df["long_g"][df["long_g"] < 0].abs()
    axs[1,2].hist(pos_g, bins=25, color=GRN, alpha=0.75, label="Accel A", density=True)
    axs[1,2].hist(neg_g, bins=25, color=ACC, alpha=0.75, label="Brake A", density=True)
    if dfb is not None:
        pg_b = dfb["long_g"][dfb["long_g"] > 0]
        ng_b = dfb["long_g"][dfb["long_g"] < 0].abs()
        axs[1,2].hist(pg_b, bins=25, color=GRN, alpha=0.35, histtype="step", lw=1.5, density=True, label="Accel B")
        axs[1,2].hist(ng_b, bins=25, color=ACC, alpha=0.35, histtype="step", lw=1.5, density=True, label="Brake B")
    _ax(axs[1,2], "Long G Distribution", xl="|Long G|", yl="Density")
    axs[1,2].legend(fontsize=7); axs[1,2].grid(False)

# ── Telemetry Diff ──────────────────────────────────────────────────────────────
def draw_telediff(fig, df, dfb=None):
    axs = fig.subplots(3, 3); fig.subplots_adjust(hspace=0.55, wspace=0.38)

    if dfb is None:
        for ax in axs.flat:
            ax.text(0.5, 0.5, "Load Race B &\nEnable Compare Mode\nto see telemetry diffs",
                    ha="center", va="center", color=DIM, fontsize=11)
            ax.axis("off")
        return

    dur_a = max(df["t"].max(), 1); dur_b = max(dfb["t"].max(), 1)
    pa = (df["t"]  / dur_a).values
    pb = (dfb["t"] / dur_b).values
    pa_s = np.sort(pa); pb_s = np.sort(pb)

    # A is already on its own timebase -- np.interp(pa_s, pa_s, y) just
    # returns y, so only B needs resampling onto A's normalised time points.
    def va(col): return df.sort_values("t")[col].values
    def vb(col): return np.interp(pa_s, pb_s, dfb.sort_values("t")[col].values)
    def diff(col): return vb(col) - va(col)

    def dp(ax, col, title, yl="Δ"):
        d = diff(col)
        ax.plot(pa_s, d, color=YLW, lw=1.0)
        ax.axhline(0, color=DIM, lw=0.8, ls="--")
        ax.fill_between(pa_s, d, 0, where=d>0, alpha=0.15, color=ACC)
        ax.fill_between(pa_s, d, 0, where=d<0, alpha=0.15, color=GRN)
        _ax(ax, title, xl="Race %", yl=yl)

    dp(axs[0,0], "speed_kmh", "Δ Speed (B−A)",    yl="Δkm/h")
    dp(axs[0,1], "throttle",  "Δ Throttle (B−A)", yl="Δ")
    dp(axs[0,2], "brake",     "Δ Brake (B−A)",    yl="Δ")
    dp(axs[1,0], "rpm",       "Δ RPM (B−A)",      yl="ΔRPM")
    dp(axs[1,1], "steering",  "Δ Steering (B−A)", yl="Δ (−1..1)")
    dp(axs[1,2], "lat_g",     "Δ Lat G (B−A)",    yl="Δg")
    dp(axs[2,1], "long_g", "Δ Long G (B−A)", yl="Δg")

    axs[2,0].text(0.5, 0.5,
                  f"A duration: {fmt_dur(dur_a)}\nB duration: {fmt_dur(dur_b)}\nΔ: {dur_b-dur_a:+.1f}s",
                  ha="center", va="center", color=FG, fontsize=10)
    axs[2,0].axis("off")

    axs[2,2].plot(pa_s, va("speed_kmh"), color=CYN, lw=1.3, label="A")
    axs[2,2].plot(pa_s, vb("speed_kmh"), color=ACC, lw=1.3, ls="--", label="B")
    _ax(axs[2,2], "Speed Overlay", xl="Race %", yl="km/h"); axs[2,2].legend(fontsize=7)

# ── Driver Ratings ───────────────────────────────────────────────────────────────
def draw_ratings(fig, df, dfb=None):
    gs  = GridSpec(2, 2, figure=fig, hspace=0.5, wspace=0.45)
    ax1 = fig.add_subplot(gs[0, 0])
    ax_r= fig.add_subplot(gs[0, 1], projection="polar")
    ax3 = fig.add_subplot(gs[1, 0])
    ax4 = fig.add_subplot(gs[1, 1])

    def compute_scores(d):
        # per-sample change shrinks as the recording rate rises: scale to a 10 Hz equivalent
        _st = d["t"].diff()
        _st = _st[_st > 1e-4]
        _k = 0.1 / float(_st.median()) if len(_st) else 1.0
        steer_smooth = max(0.0, 1.0 - min(1.0, _num(d["steering"].diff().fillna(0).std() * _k) * 5)) * 100
        braking = d[d["brake"] > 0.1]
        brk_eff = (min(100.0, braking["speed_kmh"].mean() / max(1.0, d["speed_kmh"].mean()) * 100)
                   if len(braking) > 10 else 50.0)
        not_brk = d[d["brake"] < 0.05]
        thr_app = float((not_brk["throttle"] > 0.85).mean() * 100) if len(not_brk) > 0 else 0.0
        cornering = d[d["lat_g"].abs() > 0.5]
        crn_spd = (min(100.0, cornering["speed_kmh"].mean() / max(1.0, d["speed_kmh"].max()) * 120)
                   if len(cornering) > 10 else 50.0)
        has_sg = d["suggested_gear"].abs().max() > 0
        gear_m = float((d["gear"] == d["suggested_gear"]).mean() * 100) if has_sg else 60.0
        splits = lap_split_stats(d)
        lap_times = [s["time_s"] for s in splits if s["complete"] and s["time_s"] > 1]
        consist = (max(0.0, min(100.0, 100.0 - (np.std(lap_times) / max(1.0, np.mean(lap_times))) * 100))
                   if len(lap_times) > 1 else 60.0)
        slip_var = float(d[["tyre_slip_rl", "tyre_slip_rr"]].std().mean())
        traction = max(0.0, 100.0 - slip_var * 20)
        return {
            "Steering\nSmooth":   steer_smooth,
            "Braking\nEffic.":    brk_eff,
            "Throttle\nApply":    thr_app,
            "Corner\nSpeed":      crn_spd,
            "Gear\nEffic.":       gear_m,
            "Lap\nConsist.":      consist,
            "Traction\nCtrl":     traction,
        }

    sc_a = compute_scores(df)
    sc_b = compute_scores(dfb) if dfb is not None else None
    labels = list(sc_a.keys())
    va = [sc_a[k] for k in labels]
    overall_a = float(np.mean(va))

    y_pos = np.arange(len(labels))
    bh = 0.34 if sc_b else 0.55
    bar_col_a = [GRN if v >= 70 else YLW if v >= 45 else ACC for v in va]
    ax1.barh([y + (bh/2 if sc_b else 0) for y in y_pos], va,
              height=bh, color=bar_col_a, alpha=0.9, label="A")
    if sc_b:
        vb2 = [sc_b[k] for k in labels]
        bar_col_b = [GRN if v >= 70 else YLW if v >= 45 else ACC for v in vb2]
        ax1.barh([y - bh/2 for y in y_pos], vb2,
                  height=bh, color=bar_col_b, alpha=0.65, hatch="//", label="B")
        ax1.legend(fontsize=7)
    for y, v in zip(y_pos, va):
        ax1.text(v + 1, y + (bh/2 if sc_b else 0), f"{v:.0f}",
                 va="center", color=FG, fontsize=7)
    ax1.set_yticks(y_pos); ax1.set_yticklabels(labels, fontsize=7)
    ax1.set_xlim(0, 115)
    ax1.axvline(70, color=GRN, lw=0.7, ls="--", alpha=0.5)
    ax1.set_title("Driver Ratings", color=FG, fontsize=9)
    ax1.set_xlabel("Score (0–100)", fontsize=7, color=DIM)
    ax1.grid(axis="y", alpha=0.3); ax1.set_facecolor(PNL2)
    ax1.tick_params(colors=DIM, labelsize=7)

    cats   = labels
    N_c    = len(cats)
    angles = np.linspace(0, 2*np.pi, N_c, endpoint=False).tolist()
    va_r   = [v/100 for v in va] + [va[0]/100]
    angs_c = angles + [angles[0]]
    ax_r.set_theta_offset(np.pi/2); ax_r.set_theta_direction(-1)
    ax_r.plot(angs_c, va_r, color=CYN, lw=1.5)
    ax_r.fill(angs_c, va_r, color=CYN, alpha=0.18)
    if sc_b:
        vb_r = [sc_b[k]/100 for k in cats] + [sc_b[cats[0]]/100]
        ax_r.plot(angs_c, vb_r, color=ACC, lw=1.5, ls="--")
        ax_r.fill(angs_c, vb_r, color=ACC, alpha=0.1)
    ax_r.set_thetagrids(np.degrees(angles), cats, fontsize=6, color=FG)
    ax_r.set_ylim(0, 1); ax_r.set_facecolor(PNL2)
    ax_r.tick_params(colors=DIM, labelsize=5)
    ax_r.set_title("Performance Radar", color=FG, fontsize=9, pad=20)
    ax_r.grid(color=DIM, alpha=0.5)

    win = max(1, len(df) // 40)
    ax3.plot(df[X], df["throttle"].rolling(win, min_periods=1).mean()*100,
             color=GRN, lw=1.3, label="Throttle A")
    ax3.plot(df[X], df["brake"].rolling(win, min_periods=1).mean()*100,
             color=ACC, lw=1.3, label="Brake A")
    if dfb is not None:
        win_b = max(1, len(dfb) // 40)
        ax3.plot(dfb[X], dfb["throttle"].rolling(win_b, min_periods=1).mean()*100,
                 color=YLW, lw=1.1, ls="--", alpha=0.75, label="Throttle B")
        ax3.plot(dfb[X], dfb["brake"].rolling(win_b, min_periods=1).mean()*100,
                 color=PRP, lw=1.1, ls="--", alpha=0.75, label="Brake B")
    ax3.set_title("Rolling Throttle / Brake", color=FG, fontsize=9)
    ax3.set_xlabel("Race Time (s)", fontsize=7, color=DIM)
    ax3.set_ylabel("%", fontsize=7, color=DIM)
    ax3.legend(fontsize=7); ax3.grid(True, alpha=0.4)
    ax3.set_facecolor(PNL2); ax3.tick_params(colors=DIM, labelsize=7)

    grade = ("S"  if overall_a >= 90 else "A"  if overall_a >= 80 else
             "B+" if overall_a >= 75 else "B"  if overall_a >= 70 else
             "C"  if overall_a >= 60 else "D")
    gcol  = (GRN if grade in ("S","A","B+") else YLW if grade == "B" else
              ORG if grade == "C" else ACC)
    ax4.set_facecolor(PNL2); ax4.axis("off")
    ax4.text(0.5, 0.70, grade,  ha="center", va="center", color=gcol,
             fontsize=58, fontweight="bold", transform=ax4.transAxes)
    ax4.text(0.5, 0.42, f"{overall_a:.1f} / 100", ha="center", va="center",
             color=FG, fontsize=13, transform=ax4.transAxes)
    if sc_b:
        overall_b = float(np.mean([sc_b[k] for k in labels]))
        diff_ov   = overall_a - overall_b
        dc = GRN if diff_ov > 0 else ACC
        ax4.text(0.5, 0.24, f"B: {overall_b:.1f}   (Δ {diff_ov:+.1f})",
                 ha="center", va="center", color=dc, fontsize=9, transform=ax4.transAxes)
    ax4.set_title("Grade", color=FG, fontsize=9)

# ── Mini Map Heatmap ────────────────────────────────────────────────────────────
def draw_minimap_heatmap(fig, df, dfb=None):
    has_a = df["world_x"].abs().max() > 1
    has_b = dfb is not None and dfb["world_x"].abs().max() > 1

    METRICS_9 = [
        ("speed_kmh",    "turbo",    "Speed (km/h)"),
        ("throttle",     "Greens",   "Throttle"),
        ("brake",        "Reds",     "Brake"),
        ("lat_g",        "RdBu_r",   "Lat G"),
        ("long_g",       "RdYlGn",   "Long G"),
        ("total_g",      "hot",      "Total G"),
        ("tyre_temp_fl", "YlOrRd",   "Tyre Temp FL"),
        ("rpm",          "plasma",   "RPM"),
        ("steering",     "coolwarm", "Steering"),
    ]
    METRICS_4 = [
        ("speed_kmh", "turbo",  "Speed"),
        ("throttle",  "Greens", "Throttle"),
        ("brake",     "Reds",   "Brake"),
        ("lat_g",     "RdBu_r", "Lat G"),
    ]

    if not has_b:
        axs = fig.subplots(3, 3); fig.subplots_adjust(hspace=0.3, wspace=0.28)
        if not has_a:
            for ax in axs.flat:
                ax.text(0.5,0.5,"No GPS data",ha="center",va="center",color=DIM,fontsize=11)
                ax.axis("off")
            return
        for ax, (col, cmap, title) in zip(axs.flat, METRICS_9):
            _track_map(ax, df, col, cmap, title)
    else:
        axs = fig.subplots(4, 2); fig.subplots_adjust(hspace=0.28, wspace=0.18)
        for i, (col, cmap, title) in enumerate(METRICS_4):
            _track_map(axs[i, 0], df,  col, cmap, f"A — {title}")
            _track_map(axs[i, 1], dfb, col, cmap, f"B — {title}")

# ── Race Timeline ────────────────────────────────────────────────────────────────
def draw_timeline(fig, df, dfb=None):
    fig.subplots_adjust(hspace=0.55)

    def make_band(ax, d, label="A", col=CYN):
        xp  = d[X].values
        ft  = d["throttle"].values > 0.95
        brk = d["brake"].values    > 0.05
        cst = (d["throttle"].values < 0.05) & (d["brake"].values < 0.05)
        ax.fill_between(xp, 2, 3, where=ft,  color=GRN, alpha=0.85, step="post")
        ax.fill_between(xp, 1, 2, where=brk, color=ACC, alpha=0.85, step="post")
        ax.fill_between(xp, 0, 1, where=cst, color=DIM, alpha=0.75, step="post")
        pit = d["pit_flag"].values > 0.5
        if pit.any():
            ax.fill_between(xp, -0.4, 0, where=pit, color=ORG, alpha=0.9, step="post")
        ax.set_yticks([0.5, 1.5, 2.5])
        ax.set_yticklabels(["Coast", "Brake", "Full Thr"], fontsize=7, color=DIM)
        ax.set_ylim(-0.5, 3.5); ax.set_xlim(xp.min(), xp.max())
        ax.set_title(f"Race Timeline — {label}  (orange band = pit)", color=col, fontsize=9)
        ax.set_xlabel("Race Time (s)", fontsize=7, color=DIM)
        ax.grid(True, axis="x", alpha=0.3); ax.set_facecolor(PNL2)
        ax.tick_params(colors=DIM, labelsize=7)

    if dfb is None:
        ax1 = fig.add_subplot(3, 1, 1); make_band(ax1, df, "A", CYN)
        ax2 = fig.add_subplot(3, 1, 2)
        ax2.plot(df[X], df["speed_kmh"], color=CYN, lw=1.2)
        ax2.fill_between(df[X], df["speed_kmh"], alpha=0.12, color=CYN)
        _ax(ax2, "Speed Trace", yl="km/h")
        ax3 = fig.add_subplot(3, 1, 3)
        ax3.step(df[X], df["gear"], color=YLW, lw=1.2, where="post")
        ax3.fill_between(df[X], df["gear"], alpha=0.15, color=YLW, step="post")
        _ax(ax3, "Gear", yl="Gear")
    else:
        ax1 = fig.add_subplot(2, 1, 1); make_band(ax1, df,  "A", CYN)
        ax2 = fig.add_subplot(2, 1, 2); make_band(ax2, dfb, "B", ACC)

def _no_data(ax, msg):
    ax.set_facecolor(PNL2); ax.set_xticks([]); ax.set_yticks([])
    for s in ax.spines.values(): s.set_visible(False)
    ax.text(0.5, 0.5, msg, ha="center", va="center", color=DIM, fontsize=10, transform=ax.transAxes)

def draw_corners(fig, df, dfb=None, baseline=None):
    """Every lap of the race scored corner by corner against one baseline: the
    best lap of the race, or your saved PB lap (switch it with the Baseline
    button). Each cell is the time that lap lost (red) or gained (green) in that
    corner, in seconds. `baseline` is (label, frame, note) from corner_baseline()."""
    label, ref, note = baseline if baseline is not None else best_lap_baseline(df)
    if ref is None:
        ax = fig.add_subplot(1, 1, 1)
        _no_data(ax, note or "No baseline lap available.")
        return
    laps, ref_corners, scored = score_race_corners(df, ref)
    nums = [c.number for c in ref_corners]
    if not laps or not nums:
        ax = fig.add_subplot(1, 1, 1)
        _no_data(ax, "No corners found to compare." if laps else "No complete laps in this race.")
        return
    mat = np.full((len(laps), len(nums)), np.nan)
    for i, (_lap_id, deltas) in enumerate(scored):
        for j, n in enumerate(nums):
            d = deltas.get(n)
            if d is not None and d.time_s is not None:
                mat[i, j] = d.time_s
    ax1, ax2 = fig.subplots(2, 1, gridspec_kw={"height_ratios": [2.4, 1]})
    fig.subplots_adjust(hspace=0.35, left=0.08, right=0.97, top=0.9, bottom=0.07)
    fig.suptitle(f"Corners — every lap vs {label}", color=FG, fontsize=11)
    finite = mat[np.isfinite(mat)]
    lim = max(0.3, float(np.percentile(np.abs(finite), 90))) if finite.size else 0.3
    im = ax1.imshow(np.ma.masked_invalid(mat), cmap="RdYlGn_r", vmin=-lim, vmax=lim, aspect="auto")
    ax1.set_xticks(range(len(nums))); ax1.set_xticklabels([f"T{n}" for n in nums], fontsize=7)
    ax1.set_yticks(range(len(laps)))
    ax1.set_yticklabels([f"L{n}  {fmt_dur(t)}" for n, t, _f in laps], fontsize=7)
    if mat.size <= 400:
        for i in range(mat.shape[0]):
            for j in range(mat.shape[1]):
                if np.isfinite(mat[i, j]):
                    ax1.text(j, i, f"{mat[i, j]:+.2f}", ha="center", va="center", fontsize=6, color="#101010")
    ax1.set_title("Time lost (red) / gained (green) per corner, s", color=FG, fontsize=9)
    cb = fig.colorbar(im, ax=ax1, pad=0.01, fraction=0.025)
    cb.ax.tick_params(labelsize=6, colors=DIM)
    with np.errstate(all="ignore"):
        mean = np.nanmean(mat, axis=0)
    mean = np.where(np.isfinite(mean), mean, 0.0)
    ax2.bar([f"T{n}" for n in nums], mean, color=[GRN if v <= 0 else ACC for v in mean])
    ax2.axhline(0, color=FG, lw=0.8)
    ax2.set_title("Average per corner over the race (above 0 = slower than the baseline, s)", color=FG, fontsize=9)
    ax2.set_facecolor(PNL2); ax2.tick_params(colors=DIM, labelsize=7); ax2.grid(axis="y", alpha=0.3)

def draw_consistency(fig, df, dfb=None):
    """How steady the race was: lap-time spread and trend, and which corners you
    nail every lap versus the ones that vary. Laps more than 7 % off the best
    (pit laps, spins) are left out of the numbers and shown dimmed."""
    laps = race_lap_frames(df)
    times = [t for _n, t, _f in laps]
    stats = consistency.lap_time_stats(times)
    if stats is None:
        ax = fig.add_subplot(1, 1, 1)
        _no_data(ax, "No complete laps in this race.")
        return
    axs = fig.subplots(2, 2); fig.subplots_adjust(hspace=0.45, wspace=0.3, left=0.08, right=0.97, top=0.92, bottom=0.07)
    nos = np.array([n for n, _t, _f in laps], dtype=float)
    ts = np.array(times)
    clean = np.zeros(len(ts), dtype=bool); clean[stats["clean_idx"]] = True

    ax = axs[0, 0]
    ax.axhspan(stats["avg"] - stats["std"], stats["avg"] + stats["std"], color=CYN, alpha=0.12)
    ax.axhline(stats["avg"], color=CYN, lw=0.8, ls="--")
    ax.plot(nos, ts, color=DIM, lw=1)
    ax.scatter(nos[clean], ts[clean], color=CYN, s=22, zorder=3)
    ax.scatter(nos[~clean], ts[~clean], color=DIM, s=22, zorder=3)
    if stats["trend"] is not None and clean.sum() >= 2:
        fit = np.polyfit(nos[clean], ts[clean], 1)
        ax.plot(nos[clean], np.polyval(fit, nos[clean]), color=ORG, lw=1.4)
    ax.set_ylim(stats["best"] - 0.5, stats["best"] * consistency.CLEAN_LAP_FACTOR + 0.5)
    _ax(ax, "Lap time by lap (band = ±1 std)", xl="Lap", yl="s")

    ax = axs[0, 1]
    dev = ts - stats["avg"]
    ax.bar(nos, np.where(clean, dev, 0), color=[GRN if v <= 0 else ACC for v in dev])
    ax.axhline(0, color=FG, lw=0.8)
    lim = max(1.0, 3 * stats["std"])
    ax.set_ylim(-lim, lim)
    _ax(ax, "Lap vs your average (clean laps, s)", xl="Lap", yl="s")

    ax = axs[1, 0]
    ref_label, ref, _note = best_lap_baseline(df)
    spreads = []
    if ref is not None:
        _l, _rc, scored = score_race_corners(df, ref)
        spreads = corners.corner_spreads(scored)
    if spreads:
        ordered = sorted(spreads, key=lambda c: c.ref_number)
        stds = [c.std_time_s for c in ordered]
        lo, hi = min(stds), max(stds)
        ax.bar([f"T{c.ref_number}" for c in ordered], stds,
               color=[GRN if v == lo else ACC if v == hi else CYN for v in stds])
        _ax(ax, "Corner time spread across laps (lower = more consistent)", xl="", yl="std, s")
        ax.tick_params(axis="x", labelsize=7)
    else:
        _no_data(ax, "Needs at least 3 laps with matching corners.")

    ax = axs[1, 1]
    ax.axis("off")
    score = f"{stats['score']}/100" if stats["score"] is not None else "--"
    lines = [f"Consistency score   {score}",
             f"Clean laps          {stats['n_clean']} of {stats['n']}",
             f"Best / average      {fmt_dur(stats['best'])} / {fmt_dur(stats['avg'])}",
             f"Spread (max-min)    {stats['spread']:.2f} s",
             f"Std deviation       ±{stats['std']:.2f} s",
             f"Trend               {consistency.trend_label(stats['trend'])}"]
    if spreads:
        best_c, worst_c = spreads[0], spreads[-1]
        lines += ["",
                  f"Most consistent corner   T{best_c.ref_number}  (±{best_c.std_time_s:.2f} s)",
                  f"Least consistent corner  T{worst_c.ref_number}  (±{worst_c.std_time_s:.2f} s)"]
        wb = [c for c in spreads if c.std_brake_m is not None]
        loose = max(wb, key=lambda c: c.std_brake_m) if wb else None
        if loose is not None and loose.std_brake_m >= 1:
            lines.append(f"Brake point varies most  T{loose.ref_number}  (±{loose.std_brake_m:.0f} m)")
    ax.text(0.0, 1.0, "\n".join(lines), ha="left", va="top", color=FG, fontsize=8, family="monospace",
            transform=ax.transAxes)
    ax.set_title("Consistency report", color=FG, fontsize=9)

# ── Groups registry ────────────────────────────────────────────────────────────
GROUPS = [
    ("Race",      draw_race,            (2,2), (12, 8)),
    ("Inputs",    draw_inputs,          (3,3), (13,10)),
    ("Engine",    draw_engine,          (3,3), (13,10)),
    ("Tyres",     draw_tyres,           (3,3), (13,10)),
    ("Dynamics",  draw_dynamics,        (3,3), (13,10)),
    ("Maps",      draw_maps,            (2,2), (12, 8)),
    ("G-Force",   draw_gforce,          (2,2), (12, 8)),
    ("Fuel",      draw_fuel,            (2,3), (13, 8)),
    ("Braking",   draw_braking,         (3,3), (13,10)),
    ("Laps",      draw_laps,            (3,3), (13,10)),
    ("Traction",  draw_traction,        (2,3), (13, 9)),
    ("Tele Diff", draw_telediff,        (3,3), (13,10)),
    ("Ratings",   draw_ratings,         (2,2), (12, 9)),
    ("Heat Maps", draw_minimap_heatmap, (3,3), (13,10)),
    ("Timeline",  draw_timeline,        (3,1), (13, 9)),
    ("Corners",   draw_corners,         (2,1), (13, 9)),
    ("Consistency", draw_consistency,   (2,2), (13, 9)),
]

