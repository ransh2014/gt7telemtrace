"""Setup lab: one tuning change at a time, a few laps, then keep it or put it back.

It reads your laps to find what the car does wrong, suggests the one change most likely to help, and compares the laps
before and after. GT7 doesn't send the car's settings, so every change is relative ("1 softer than now") and you make it
in the game. Pure logic plus one small JSON file; setup_lab_ui.py is the window.

What each setting does in GT7, and which way the numbers go, was checked in December 2026 against the DG Edge guides on
the LSD and brake balance, the GTPlanet tuning threads and the Flux89 cheat sheet. Where they disagree (rear ride height,
how camber behaves) the lab doesn't suggest it as a cure. Nothing in here is trusted: the stopwatch decides.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

from .. import config
from . import setup_advisor

NEED = 3                     # laps before a verdict
MORE = 2                     # extra laps when it's too close to call
MAX_LAPS = 7
SLOW = 1.03                  # a lap this much slower than the best one was a mistake, not the setup
MIN_GAIN_S = 0.05
SURE = 1.3                   # how many standard errors make a difference real
MAX_STEPS = 3                # the same change this many times at most
PARTS = (("susp", "Adjustable suspension"), ("lsd", "Adjustable LSD"), ("aero", "Adjustable downforce"))
DRIVEN = (("rear", "Rear"), ("front", "Front"), ("all", "All four"))


@dataclass(frozen=True)
class Setting:
    name: str
    part: str                # what has to be fitted; "" = every car has it
    up: str                  # "1 stiffer"
    down: str
    menu: str                # where the number goes when you do "up"


SETTINGS = {
    "arb_f": Setting("Front anti-roll bar", "susp", "1 stiffer", "1 softer", "a higher number is stiffer"),
    "arb_r": Setting("Rear anti-roll bar", "susp", "1 stiffer", "1 softer", "a higher number is stiffer"),
    "nf_f": Setting("Front natural frequency", "susp", "0.20 Hz stiffer", "0.20 Hz softer", "a higher number is stiffer"),
    "nf_r": Setting("Rear natural frequency", "susp", "0.20 Hz stiffer", "0.20 Hz softer", "a higher number is stiffer"),
    "comp": Setting("Compression damping, front and rear", "susp", "3 stiffer", "3 softer", "a higher number is stiffer"),
    "height": Setting("Ride height, front and rear", "susp", "3 mm higher", "3 mm lower", "the same change at both ends"),
    "camber_f": Setting("Front negative camber", "susp", "0.5° more", "0.5° less", "a higher number leans the wheels in more"),
    "camber_r": Setting("Rear negative camber", "susp", "0.5° more", "0.5° less", "a higher number leans the wheels in more"),
    "toe_f": Setting("Front toe", "susp", "0.05° towards in", "0.05° towards out", "check it says in or out next to the number"),
    "toe_r": Setting("Rear toe", "susp", "0.05° towards in", "0.05° towards out", "check it says in or out next to the number"),
    "lsd_acc": Setting("LSD acceleration sensitivity", "lsd", "5 higher", "5 lower", "use the driven wheels' LSD"),
    "lsd_brk": Setting("LSD braking sensitivity", "lsd", "5 higher", "5 lower", "use the driven wheels' LSD"),
    "aero_f": Setting("Front downforce", "aero", "a tenth of its range more", "a tenth of its range less", "about a tenth of the slider"),
    "aero_r": Setting("Rear downforce", "aero", "a tenth of its range more", "a tenth of its range less", "about a tenth of the slider"),
    "bb": Setting("Brake balance", "", "1 towards the rear", "1 towards the front", "minus is front, plus is rear"),
    "tcs": Setting("Traction control", "", "1 higher", "1 lower", "it's in the driving options"),
}
PROBLEMS = {
    "under_entry": "It pushes wide when you turn in",
    "under_mid": "It pushes wide in the middle of corners",
    "under_exit": "It pushes wide when you get back on the throttle",
    "over_entry": "The rear steps out when you turn in",
    "over_mid": "The rear steps out in the middle of corners",
    "over_exit": "The rear steps out when you get back on the throttle",
    "spin_one": "One driven wheel spins out of corners",
    "spin_both": "Both driven wheels spin under power",
    "lockup": "The front wheels lock when you brake",
    "bottoming": "The car hits the ground",
}
CURES = {                    # problem -> [(setting, +1 up / -1 down, why)], most likely to help first
    "under_entry": [("arb_f", -1, "A softer front bar lets the front tyres bite."), ("bb", 1, "Less work for the front tyres while you turn."),
                    ("lsd_brk", -1, "A looser diff lets the car rotate off the throttle."), ("toe_f", -1, "Toe-out sharpens the turn-in."),
                    ("nf_f", -1, "Softer front springs give the front more grip.")],
    "under_mid": [("arb_f", -1, "A softer front bar gives the front more grip."), ("arb_r", 1, "A stiffer rear bar helps the car rotate."),
                  ("aero_f", 1, "More front downforce, more front grip in fast corners."), ("camber_f", 1, "In GT7 front camber mostly helps mid-corner."),
                  ("nf_f", -1, "Softer front springs give the front more grip.")],
    "under_exit": [("lsd_acc", -1, "A looser diff pushes the car straight on less."), ("arb_r", 1, "A stiffer rear bar helps the car rotate."),
                   ("arb_f", -1, "A softer front bar gives the front more grip.")],
    "over_entry": [("lsd_brk", 1, "A tighter diff calms the rear off the throttle."), ("bb", -1, "Less braking at the rear keeps it in line."),
                   ("arb_r", -1, "A softer rear bar gives the rear more grip."), ("toe_r", 1, "Rear toe-in makes the back more stable.")],
    "over_mid": [("arb_r", -1, "A softer rear bar gives the rear more grip."), ("aero_r", 1, "More rear downforce holds the back in fast corners."),
                 ("nf_r", -1, "Softer rear springs give the rear more grip."), ("arb_f", 1, "A stiffer front bar moves the balance forward.")],
    "over_exit": [("lsd_acc", -1, "A looser diff makes the rear less snappy."), ("arb_r", -1, "A softer rear bar helps the rear put power down."),
                  ("nf_r", -1, "Softer rear springs help the rear put power down."), ("toe_r", 1, "Rear toe-in makes the back more stable."),
                  ("tcs", 1, "A bit more help on the throttle.")],
    "spin_one": [("lsd_acc", 1, "A tighter diff stops the inside wheel spinning."), ("arb_d", -1, "A softer bar at that end keeps the inside wheel down.")],
    "spin_both": [("nf_d", -1, "Softer springs at the driven end help it grip."), ("lsd_acc", -1, "A looser diff is easier on the outside tyre."),
                  ("tcs", 1, "Less wheelspin for a little less punch.")],
    "lockup": [("bb", 1, "Moving the braking back takes work off the front tyres.")],
    "bottoming": [("height", 1, "Gives the car room to move."), ("nf_both", 1, "Stiffer springs stop it dropping as far."),
                  ("comp", 1, "Stiffer dampers slow the drop.")],
    "speed": [("height", -1, "Lower is usually quicker, until it touches the ground."), ("camber_f", 1, "More front grip mid-corner."),
              ("aero_r", -1, "Less drag on the straights."), ("toe_r", -1, "Less toe, less scrub on the straights."),
              ("bb", 1, "Lets the car turn while you brake.")],
}
SETTINGS["nf_both"] = Setting("Natural frequency, front and rear", "susp", "0.20 Hz stiffer", "0.20 Hz softer", "the same change at both ends")


def problem_text(key: str) -> str:
    return PROBLEMS.get(key, "Nothing's badly wrong, so we're looking for free speed")


def _resolve(setting: str, driven: str) -> str:
    """arb_d / nf_d: that setting at the driven end."""
    return setting[:-1] + ("f" if driven == "front" else "r") if setting.endswith("_d") else setting


def words(setting: str, way: int) -> str:
    s = SETTINGS[setting]
    return s.up if way > 0 else s.down


# -- reading laps -------------------------------------------------------------------------------
def guess_driven(df) -> str:
    """Which wheels put the power down, from which ones run faster than the road under full throttle."""
    def slip(k):
        return setup_advisor._col(df, f"tyre_slip_{k}", 1.0)
    m = (setup_advisor._col(df, "throttle") > 0.9) & (setup_advisor._col(df, "speed_kmh") > 40) & (setup_advisor._col(df, "brake") < 0.05)
    if m.sum() < 20:
        return "rear"
    f = float(np.percentile(np.maximum(slip("fl"), slip("fr"))[m], 80)) - 1.0
    r = float(np.percentile(np.maximum(slip("rl"), slip("rr"))[m], 80)) - 1.0
    if max(f, r) < 0.01:
        return "rear"
    return "all" if min(f, r) > 0.5 * max(f, r) else "front" if f > r else "rear"


def measure(df, driven: str = "rear") -> dict:
    """{problem: share of the driving where it shows} for one lap."""
    res = setup_advisor.diagnose(df)
    if not res["ok"]:
        return {}
    out = {f"{side}_{ph}": b[side] for ph, b in res["balance"].items() for side in ("under", "over")}
    out.update({f.key: f.share for f in res["findings"] if f.key in ("lockup", "bottoming")})
    v, thr = setup_advisor._col(df, "speed_kmh"), setup_advisor._col(df, "throttle")
    acc = (v > 30) & (thr > 0.6) & (setup_advisor._col(df, "brake") < 0.05)
    if acc.sum() >= 20:
        ends = {"front": ("f",), "rear": ("r",), "all": ("f", "r")}[driven]
        one = both = np.zeros(len(df), dtype=bool)
        for e in ends:
            a, b = (setup_advisor._col(df, f"tyre_slip_{e}{s}", 1.0) > setup_advisor.SPIN for s in "lr")
            one, both = one | (a ^ b), both | (a & b)
        out["spin_both"], out["spin_one"] = float(np.mean(both[acc])), float(np.mean((one & ~both)[acc]))
    return {k: round(float(x), 4) for k, x in out.items()}


def average(laps: list) -> dict:
    ms = [x["m"] for x in laps if x.get("m")]
    return {k: float(np.mean([m.get(k, 0.0) for m in ms])) for k in {k for m in ms for k in m}} if ms else {}


def good(laps: list) -> list:
    """Laps that say something about the car: not the ones with a big mistake."""
    if not laps:
        return []
    best = min(x["t"] for x in laps)
    return [x for x in laps if x["t"] <= best * SLOW]


# -- choosing and judging -----------------------------------------------------------------------
def choose(shares: dict, tried: list, driven: str, parts) -> dict | None:
    """The next change. `tried`: [{"setting", "way", "result"}]. A change that was put back is not offered again, one that
    helped can be repeated, and its opposite is never offered."""
    done = [t for t in tried if t["result"] != "skip"]
    ranked = sorted((k for k, v in shares.items() if k in CURES and v >= setup_advisor.MILD), key=lambda k: -shares[k])
    for problem in [*ranked, "speed"]:
        for raw, way, why in CURES[problem]:
            s = _resolve(raw, driven)
            part = SETTINGS[s].part
            same = [t for t in tried if t["setting"] == s and t["way"] == way]
            if (part and part not in parts) or any(t["setting"] == s and t["way"] != way for t in done):
                continue
            if any(t["result"] != "keep" for t in same) or len(same) >= MAX_STEPS:
                continue
            return {"problem": problem, "setting": s, "way": way, "why": why}
    return None


def verdict(before: list, after: list, problem: str) -> dict:
    """{"result": "keep" | "drop" | "more", "delta", "sure", "text"} from two lists of {"t", "m"}."""
    a, b = good(before), good(after)
    out = {"result": "more", "delta": None, "sure": False, "text": ""}
    if len(a) < NEED or len(b) < NEED:
        return out
    ta, tb = [x["t"] for x in a], [x["t"] for x in b]
    d = float(np.median(tb) - np.median(ta))
    sd = max(0.05, math.sqrt((np.var(ta, ddof=1) + np.var(tb, ddof=1)) / 2))
    se = sd * math.sqrt(1 / len(ta) + 1 / len(tb))
    ma, mb = average(a), average(b)
    was, now = ma.get(problem, 0.0), mb.get(problem, 0.0)
    calmer = was >= setup_advisor.MILD and now <= 0.75 * was
    out["delta"], out["sure"] = d, abs(d) >= 2 * se
    how = "" if out["sure"] else " It's close, so don't bet the house on it."
    if d <= -max(MIN_GAIN_S, SURE * se):
        out.update(result="keep", text=f"Keep it. {-d:.2f} s a lap quicker.{how}")
    elif d >= max(MIN_GAIN_S, SURE * se):
        out.update(result="drop", text=f"Put it back. {d:.2f} s a lap slower.{how}")
    elif len(b) < NEED + MORE:
        out["text"] = f"Too close to call. {NEED + MORE - len(b)} more lap{'s' if NEED + MORE - len(b) != 1 else ''}."
    elif calmer and d <= MIN_GAIN_S:
        out.update(result="keep", text="Keep it. No quicker, but the car behaves better.")
    else:
        out.update(result="drop", text="Put it back. It made no real difference.")
    return out


# -- a session ----------------------------------------------------------------------------------
class Lab:
    """One car at one track. `stage`: "base" (first laps), "change" (go and change it), "test" (driving it),
    "back" (put it back), "done"."""

    def __init__(self, car: str, track: str, driven: str = "rear", parts=(), since: str = "", data: dict | None = None):
        d = data or {}
        self.car, self.track = car, track
        self.driven = d.get("driven", driven)
        self.parts = list(d.get("parts", parts))
        self.stage = d.get("stage", "base")
        self.since = d.get("since", since)          # only laps recorded after this count (recorded_at stamp)
        self.used = list(d.get("used", []))         # lap files already read
        self.base = list(d.get("base", []))         # laps on the setup we keep
        self.test = list(d.get("test", []))
        self.idea = d.get("idea")
        self.tried = list(d.get("tried", []))
        self.last = d.get("last", "")
        self.start_t = d.get("start_t")             # median at the beginning

    def as_dict(self) -> dict:
        return {k: getattr(self, k) for k in ("car", "track", "driven", "parts", "stage", "since", "used", "base", "test", "idea", "tried",
                                              "last", "start_t")}

    @staticmethod
    def started(row) -> str:
        """When the lap began: one you were already on when you made the change doesn't count."""
        try:
            return (datetime.strptime(row["recorded_at"][:15], "%Y%m%d_%H%M%S") - timedelta(seconds=row["time_s"] - 2)).strftime("%Y%m%d_%H%M%S")
        except ValueError:
            return ""

    def matches(self, row) -> bool:
        return (not row["incomplete"] and row["car"].casefold() == self.car.casefold() and row["track"].casefold() == self.track.casefold()
                and self.started(row) >= self.since and Path(row["path"]).name not in self.used)

    def add_lap(self, name: str, seconds: float, shares: dict, when: str = "") -> str:
        """A lap was saved. Returns what the engineer should say, or ""."""
        self.used.append(name)
        lap = {"t": round(seconds, 3), "m": shares}
        if self.stage == "base":
            self.base.append(lap)
            return self._next() if len(good(self.base)) >= NEED else ""
        if self.stage != "test":
            return ""
        self.test.append(lap)
        v = verdict(self.base, self.test, self.idea["problem"])
        if v["result"] == "more" and len(self.test) >= MAX_LAPS:
            v = {**v, "result": "drop", "text": "Put it back. Your laps are too different to tell."}
        if v["result"] == "more":
            self.last = v["text"]
            return v["text"]
        self.tried.append({**self.idea, "result": v["result"], "delta": v["delta"], "text": v["text"]})
        self.last = v["text"]
        if v["result"] == "keep":
            self.base, self.test = good(self.test), []
            return f"{v['text']} {self._next()}"
        self.stage, self.test = "back", []
        return f"{v['text']} {self.back_text()}"

    def _next(self) -> str:
        if self.start_t is None and self.base:
            self.start_t = float(np.median([x["t"] for x in good(self.base)]))
        self.test = []
        self.idea = choose(average(good(self.base)), self.tried, self.driven, self.parts)
        self.stage = "change" if self.idea else "done"
        return self.idea_text() if self.idea else "That's everything I'd try. " + self.total_text()

    def idea_text(self) -> str:
        return f"{SETTINGS[self.idea['setting']].name}: {words(self.idea['setting'], self.idea['way'])}." if self.idea else ""

    def back_text(self) -> str:
        return f"{SETTINGS[self.idea['setting']].name}: back to where it was." if self.idea else ""

    def changed(self, now: str):
        """You made the change (or put it back) and are about to drive."""
        if self.stage == "change":
            self.stage, self.test, self.since, self.last = "test", [], now, ""
        elif self.stage == "back":
            self.since = now
            self._next()

    def skip(self):
        if self.stage == "change":
            self.tried.append({**self.idea, "result": "skip", "delta": None, "text": "Skipped."})
            self._next()

    def finish(self):
        self.stage = "done"

    def laps_now(self) -> tuple:
        """(good laps so far, laps wanted) for the step you're on."""
        laps = self.base if self.stage == "base" else self.test
        want = NEED if self.stage == "base" or len(good(laps)) < NEED else NEED + MORE
        return len(good(laps)), want

    def kept(self) -> list:
        """[(setting name, total change in words)] of what stays, the same change added up."""
        n: dict = {}
        for t in self.tried:
            if t["result"] == "keep":
                n[(t["setting"], t["way"])] = n.get((t["setting"], t["way"]), 0) + 1
        return [(SETTINGS[s].name, words(s, w) + (f", {k} times" if k > 1 else "")) for (s, w), k in n.items()]

    def total(self) -> float | None:
        if self.start_t is None or not self.base:
            return None
        return self.start_t - float(np.median([x["t"] for x in good(self.base)]))

    def total_text(self) -> str:
        g = self.total()
        if not self.kept():
            return "None of it beat the setup you came with."
        return f"You're {g:.2f} s a lap quicker than when you started." if g is not None and g > 0 else "The car behaves better than when you started."


# -- the file -----------------------------------------------------------------------------------
def store() -> Path:
    return config.data_dir() / "setup_lab.json"


def _key(car, track) -> str:
    return f"{track.casefold()}|{car.casefold()}"


def load_all(path=None) -> dict:
    try:
        with open(path or store(), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def load(car, track, path=None) -> Lab | None:
    d = load_all(path).get(_key(car, track))
    try:
        return Lab(car, track, data=d) if d else None
    except (TypeError, ValueError, AttributeError):
        return None


def save(lab: Lab, path=None) -> bool:
    path = Path(path or store())
    d = load_all(path)
    d[_key(lab.car, lab.track)] = lab.as_dict()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".part")
        tmp.write_text(json.dumps(d, separators=(",", ":")), encoding="utf-8")
        tmp.replace(path)
        return True
    except OSError:
        return False
