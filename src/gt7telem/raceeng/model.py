"""Fit lap time = compound pace + tyre slope x tyre age + fuel weight x fuel on board, robustly.

Only what the data can support is fitted. Tyre age and fuel level fall together inside a stint, so the two effects can
only be told apart when stints started on different fuel loads; otherwise the tyre slope is the net of both and
`fuel_separable` says so. Plain Python (small matrices) so Kotlin matches it digit for digit.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

FUEL_OFF_BELOW = 0.05       # fuel units per lap under which fuel use counts as off
MIN_LAPS_FOR_SLOPE = 4
OUTLIER_SIGMA = 3.5
SLOPE_MIN_T = 2.0           # a tyre slope smaller than this many standard errors is noise ...
SLOPE_MIN_S = 0.01          # ... and under a hundredth a lap it doesn't matter either
SIGMA_FLOOR = 0.08          # s: no driver repeats a lap better than this
MAX_COLLINEAR_R2 = 0.95
OUT_LAP_MAX_S = 15.0        # an out-lap slower than this had the pit lane or trouble in it, not cold tyres


def median(values):
    v = sorted(values)
    n = len(v)
    if not n:
        return 0.0
    return v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2.0


def invert(m):
    """Gauss-Jordan inverse with partial pivoting; None if singular."""
    n = len(m)
    a = [list(m[i]) + [1.0 if i == j else 0.0 for j in range(n)] for i in range(n)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(a[r][c]))
        if abs(a[p][c]) < 1e-10:
            return None
        a[c], a[p] = a[p], a[c]
        piv = a[c][c]
        a[c] = [x / piv for x in a[c]]
        for r in range(n):
            if r != c and a[r][c] != 0.0:
                k = a[r][c]
                a[r] = [x - k * y for x, y in zip(a[r], a[c])]
    return [row[n:] for row in a]


def wls(rows, ys, ws):
    """Weighted least squares -> (beta, (X'WX)^-1) or None."""
    n = len(rows[0])
    xtx = [[0.0] * n for _ in range(n)]
    xty = [0.0] * n
    for x, y, w in zip(rows, ys, ws):
        for i in range(n):
            xty[i] += w * x[i] * y
            for j in range(n):
                xtx[i][j] += w * x[i] * x[j]
    inv = invert(xtx)
    if inv is None:
        return None
    return [sum(inv[i][j] * xty[j] for j in range(n)) for i in range(n)], inv


def huber(rows, ys, iterations=8):
    """Huber-weighted fit -> (beta, inv, sigma) or None."""
    ws = [1.0] * len(ys)
    fit = None
    sigma = SIGMA_FLOOR
    for _ in range(iterations):
        fit = wls(rows, ys, ws)
        if fit is None:
            return None
        res = [y - sum(b * x for b, x in zip(fit[0], r)) for r, y in zip(rows, ys)]
        sigma = max(SIGMA_FLOOR, 1.4826 * median([abs(e) for e in res]))
        ws = [min(1.0, 1.345 * sigma / abs(e)) if e else 1.0 for e in res]
    return fit[0], fit[1], sigma


@dataclass
class Model:
    compounds: list                       # names, sorted
    base: dict                            # compound -> lap time (s) at age 0, empty tank
    deg: dict                             # compound -> s per lap of tyre age
    fuel_coef: float                      # s per fuel unit on board
    fuel_per_lap: float                   # fuel units (0 = fuel use off / unknown)
    sigma: float                          # lap-to-lap spread, s
    names: list                           # fitted parameter names, e.g. "base:Medium"
    cov: list                             # covariance of those parameters
    n_laps: dict                          # compound -> clean laps used
    max_age: dict                         # compound -> oldest tyre age seen
    fuel_separable: bool = False
    fuel_sd: float = 0.0                  # spread of fuel burn per lap
    out_lap_s: float = 0.0                # measured time lost on a lap out of the pits (cold tyres)
    rejected: int = 0                     # laps dropped as pit/out/first/outlier
    notes: list = field(default_factory=list)

    def predict(self, compound, age, fuel_level) -> float:
        return self.base[compound] + self.deg[compound] * age + self.fuel_coef * fuel_level

    def confidence(self) -> str:
        if not self.compounds:
            return "none"
        least = min(self.n_laps.values())
        if least < 5 or self.sigma > 1.5:
            return "low"
        return "medium" if least < 12 else "high"


def usable(lap) -> bool:
    return not (lap["first"] or lap["pit"] or lap["out"] or lap.get("inlap")) and lap["time_s"] > 0


def clean_laps(laps) -> list:
    """Drop first/pit/out laps, then anything wildly off its compound's median (spins, traffic, lift)."""
    cand = [lp for lp in laps if usable(lp)]
    med = {}
    for c in {lp["compound"] for lp in cand}:
        med[c] = median([lp["time_s"] for lp in cand if lp["compound"] == c])
    return [lp for lp in cand if 0.93 * med[lp["compound"]] <= lp["time_s"] <= 1.07 * med[lp["compound"]]]


def _design(laps, comps, slopes, with_fuel):
    names = [f"base:{c}" for c in comps] + [f"deg:{c}" for c in slopes] + (["fuel"] if with_fuel else [])
    rows = []
    for lp in laps:
        x = [1.0 if lp["compound"] == c else 0.0 for c in comps]
        x += [float(lp["age"]) if lp["compound"] == c else 0.0 for c in slopes]
        if with_fuel:
            x.append(lp["fuel_start"] - lp["fuel_used"] / 2.0)
        rows.append(x)
    return names, rows


def _fuel_is_separable(laps, comps, slopes):
    _n, rows = _design(laps, comps, slopes, False)
    level = [lp["fuel_start"] - lp["fuel_used"] / 2.0 for lp in laps]
    fit = wls(rows, level, [1.0] * len(level))
    if fit is None:
        return False
    mean = sum(level) / len(level)
    tot = sum((v - mean) ** 2 for v in level)
    res = sum((v - sum(b * x for b, x in zip(fit[0], r))) ** 2 for r, v in zip(rows, level))
    return tot > 1e-9 and 1.0 - res / tot < MAX_COLLINEAR_R2


def _out_lap_loss(laps, base, deg, kf) -> float:
    """Median extra time of out-laps over what the model says for new tyres. No out-laps: 0, never a guess."""
    extra = [lp["time_s"] - (base[lp["compound"]] + deg[lp["compound"]] * lp["age"]
                             + kf * (lp["fuel_start"] - lp["fuel_used"] / 2.0))
             for lp in laps if lp["out"] and not lp["pit"] and lp["time_s"] > 0 and lp["compound"] in base]
    loss = median(extra)
    return loss if 0.0 < loss <= OUT_LAP_MAX_S else 0.0


def fit(laps, tyre_wear=True, fuel_on=None) -> Model:
    """`laps` are dicts (data.Lap.as_dict()). fuel_on=None works it out from the burn."""
    good = clean_laps(laps)
    burns = [lp["fuel_used"] for lp in laps if not lp["pit"] and not lp["out"] and lp["fuel_used"] >= FUEL_OFF_BELOW]
    fpl = median(burns) if burns else 0.0
    if fuel_on is False:
        fpl = 0.0
    fuel_on = fpl > 0.0
    comps = sorted({lp["compound"] for lp in good})
    notes = []
    if not comps:
        return Model([], {}, {}, 0.0, fpl, 0.0, [], [], {}, {}, notes=["No clean race laps to learn from."])
    slopes = []
    if tyre_wear:
        for c in comps:
            ages = [lp["age"] for lp in good if lp["compound"] == c]
            if len(ages) >= MIN_LAPS_FOR_SLOPE and len(set(ages)) >= 3:
                slopes.append(c)
            else:
                notes.append(f"Too few {c} laps to measure tyre drop-off.")
    with_fuel = fuel_on and _fuel_is_separable(good, comps, slopes)
    keep = good
    while True:
        names, rows = _design(keep, comps, slopes, with_fuel)
        ys = [lp["time_s"] for lp in keep]
        res = huber(rows, ys)
        if res is None:
            if with_fuel:
                with_fuel = False
                continue
            if slopes:
                slopes = slopes[:-1]
                continue
            raise ValueError("lap data cannot be fitted")
        beta, inv, sigma = res
        err = [y - sum(b * x for b, x in zip(beta, r)) for r, y in zip(rows, ys)]
        inliers = [lp for lp, e in zip(keep, err) if abs(e) <= OUTLIER_SIGMA * sigma]
        if len(inliers) < len(keep) and len(inliers) >= len(names) + 1 and {lp["compound"] for lp in inliers} == set(comps):
            keep = inliers
            continue
        cov = [[sigma * sigma * v for v in row] for row in inv]
        bad = None
        if with_fuel and beta[names.index("fuel")] < 0:
            bad = "fuel"
        else:
            for c in slopes:
                i = names.index(f"deg:{c}")
                if beta[i] < SLOPE_MIN_S or beta[i] < SLOPE_MIN_T * math.sqrt(max(0.0, cov[i][i])):
                    bad = c
                    break
        if bad == "fuel":
            with_fuel = False
            continue
        if bad is not None:
            slopes = [c for c in slopes if c != bad]
            notes.append(f"{bad}: pace is not measurably dropping.")
            continue
        break
    base = {c: beta[names.index(f"base:{c}")] for c in comps}
    deg = {c: (beta[names.index(f"deg:{c}")] if c in slopes else 0.0) for c in comps}
    kf = beta[names.index("fuel")] if with_fuel else 0.0
    sd = 0.0
    if burns:
        sd = 1.4826 * median([abs(b - fpl) for b in burns]) if fuel_on else 0.0
    if fuel_on and tyre_wear and not with_fuel:
        notes.append("Fuel weight can't be separated from tyre wear in this data; tyre slope is the net of both.")
    return Model(comps, base, deg, kf, fpl, sigma, names, cov,
                 {c: sum(1 for lp in keep if lp["compound"] == c) for c in comps},
                 {c: max(lp["age"] for lp in keep if lp["compound"] == c) for c in comps},
                 fuel_separable=with_fuel, fuel_sd=sd, out_lap_s=_out_lap_loss(laps, base, deg, kf), rejected=len(laps) - len(keep), notes=notes)


def backtest(laps, tyre_wear=True, folds=4) -> dict:
    """Hold out every `folds`-th clean lap, fit on the rest, report the error on the held-out ones."""
    good = clean_laps(laps)
    t_err, f_err = [], []
    for k in range(folds):
        test = [lp for i, lp in enumerate(good) if i % folds == k]
        ids = {id(lp) for lp in test}
        train = [lp for lp in laps if id(lp) not in ids]
        m = fit(train, tyre_wear=tyre_wear)
        for lp in test:
            if lp["compound"] not in m.base:
                continue
            t_err.append(m.predict(lp["compound"], lp["age"], lp["fuel_start"] - lp["fuel_used"] / 2.0) - lp["time_s"])
            if m.fuel_per_lap > 0:
                f_err.append(m.fuel_per_lap - lp["fuel_used"])

    def stats(e):
        if not e:
            return {"n": 0, "mae": None, "rmse": None, "bias": None}
        return {"n": len(e), "mae": sum(abs(x) for x in e) / len(e),
                "rmse": math.sqrt(sum(x * x for x in e) / len(e)), "bias": sum(e) / len(e)}

    return {"lap_time_s": stats(t_err), "fuel_per_lap": stats(f_err)}
