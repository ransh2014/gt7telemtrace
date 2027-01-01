"""Strategy search: which stints, on what, with how much fuel.

A dynamic programme over (laps done, tyres fitted, required compounds used, stops made). With minimum-fuel stops the
fuel left after n laps is always max(start - burn*n, reserve), so those four numbers are the whole state and the search
is exact (tests/test_raceeng_planner.py checks it against brute force).

Pit model: every stop costs pit_loss + fuel added / refuel rate + tyre change time, plus the measured out-lap loss when
tyres are changed. Tyres can only be left on when that
compound shows no drop-off (tyre wear off, or none measured).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from .model import Model
from .rng import Rng

SEED = 1700
SIMS = 2000
FIRST = -2              # back-pointer of a first stint
TIE = 1e-7              # s per lap^2: between equal plans prefer even stints
EXTRA_STOPS = 2         # alternatives are searched up to this many stops beyond the optimum


@dataclass
class Rules:
    laps: int = 0                     # race length in laps ...
    minutes: float = 0.0              # ... or in time (used when laps == 0)
    pit_loss_s: float = 20.0          # drive through the pit lane, without service
    refuel_rate: float = 10.0         # fuel units per second
    tyre_change_s: float = 4.0
    mandatory_stops: int = 0
    required: tuple = ()              # compounds that must all be used
    capacity: float = 100.0
    start_fuel: float | None = None   # None = full tank
    reserve_laps: float = 0.5         # fuel margin kept at every stop and at the flag


@dataclass
class State:
    """Where a replan starts from. The default is the race start."""
    compound: str | None = None       # tyres on the car (None: choose freely)
    age: int = 0
    used: tuple = ()                  # compounds already used
    stops: int = 0                    # stops already made
    elapsed_s: float = 0.0
    first_len: int = 0                # force the first stint to this many laps (to price an existing plan)


@dataclass
class Stint:
    compound: str
    laps: int
    start_age: int
    fuel_load: float                  # on board at the start of the stint
    fuel_add: float                   # added at the stop before it (0 for the first)
    change_tyres: bool
    lap_times: list = field(default_factory=list)


@dataclass
class Strategy:
    stints: list
    laps: int
    total_s: float                    # predicted time from now to the flag
    stops: int
    breakdown: dict                   # base / tyres / fuel weight / pit lane / refuel / tyre change / cold tyres
    win_prob: float = 0.0

    def pit_laps(self, from_lap=0) -> list:
        """Lap numbers at whose end to box, counting from `from_lap` laps already done."""
        out, n = [], from_lap
        for s in self.stints[:-1]:
            n += s.laps
            out.append(n)
        return out

    def label(self) -> str:
        return " > ".join(f"{s.compound} {s.laps}" for s in self.stints)


@dataclass
class Plan:
    ok: bool
    msg: str
    strategies: list = field(default_factory=list)
    why: str = ""
    confidence: str = "none"
    notes: list = field(default_factory=list)


class _Search:
    def __init__(self, model: Model, rules: Rules, state: State, max_laps: int):
        self.m, self.r, self.st = model, rules, state
        self.comps = list(model.compounds)
        self.req = [c for c in rules.required]
        self.n = max_laps
        self.burn = model.fuel_per_lap
        self.reserve = rules.reserve_laps * self.burn
        self.start = rules.capacity if rules.start_fuel is None else rules.start_fuel
        self.need_stops = max(0, rules.mandatory_stops - state.stops)
        self.full_mask = (1 << len(self.req)) - 1
        self.change_s = rules.tyre_change_s + model.out_lap_s        # new tyres: fitting them, then a cold lap
        # In a long race a stint with drop-off longer than this is always beaten by splitting it (with margin).
        self.cap = []
        for c in self.comps:
            d = model.deg[c]
            stop = rules.pit_loss_s + self.change_s
            self.cap.append(max(40, int(2.2 * math.sqrt(stop / d)) + 1) if d > 0 and max_laps > 200 else max_laps)
        self.used0 = 0
        for c in state.used:
            if c in self.req:
                self.used0 |= 1 << self.req.index(c)

    def bit(self, c):
        return 1 << self.req.index(c) if c in self.req else 0

    def carry(self, n):
        return max(self.start - self.burn * n, self.reserve)

    def max_len(self, n):
        """Longest stint that may start after n laps."""
        left = self.n - n
        if self.burn <= 0:
            return left
        if n == 0:
            fits = int((self.start - self.reserve) / self.burn + 1e-9)
            if fits < 1 and self.start >= self.burn * 0.999:
                fits = 1          # replanning on the last of the fuel: this lap is still drivable
        else:
            fits = int((self.r.capacity - self.reserve) / self.burn + 1e-9)
        return max(0, min(left, fits))

    def stint_cost(self, c, n, age, lens):
        """Time of stints of lengths `lens` (array) on compound c starting after n laps with tyre age `age`."""
        m = self.m
        lf = lens.astype(float)
        t = m.base[c] * lf + m.deg[c] * (lf * age + lf * (lf - 1) / 2.0)
        if self.burn > 0 and n > 0:
            have = self.carry(n)
            load = np.maximum(have, self.burn * lf + self.reserve)
        else:
            have = self.start
            load = np.full(len(lens), self.start if self.burn > 0 else 0.0)
        if self.burn > 0:
            t += m.fuel_coef * (lf * load - self.burn * lf * lf / 2.0)
        add = load - have if (self.burn > 0 and n > 0) else np.zeros(len(lens))
        return t + TIE * lf * lf, add

    def keeps_tyres(self, prev, c):
        return prev == c and self.m.deg[c] == 0.0

    def run(self, smax, exact):
        """best[n, c, mask, s] = least time to finish n laps with the last stint on c. When not `exact` the stop count
        saturates at the mandatory number."""
        nc, masks = len(self.comps), self.full_mask + 1
        shape = (self.n + 1, nc, masks, smax + 1)
        best = np.full(shape, np.inf)
        back = np.full(shape, -1, dtype=np.int32)             # packed: from_n, saturated, from_c, from_mask

        # first stint: no stop
        for ci, c in enumerate(self.comps):
            if self.st.compound is not None and c != self.st.compound:
                continue
            L = self.max_len(0)
            L = min(L, self.cap[ci])
            if L < 1:
                continue
            lens = np.arange(1, L + 1)
            costs, _ = self.stint_cost(c, 0, self.st.age, lens)
            if self.st.first_len:
                costs = np.where(lens == self.st.first_len, costs, np.inf)
            mask1 = self.used0 | self.bit(c)
            best[1:L + 1, ci, mask1, 0] = costs
            ok = lens[np.isfinite(costs)]
            back[ok, ci, mask1, 0] = FIRST
        step = 1
        if self.n > 300 and self.burn <= 0 and all(v == 0.0 for v in self.m.deg.values()):
            step = self.n // 150          # nothing depends on where a stop falls: a coarse grid is enough
        # One array operation per starting lap: (stint length, compound, mask, stops).
        stop = np.array([[self.r.pit_loss_s + (0.0 if self.keeps_tyres(p, c) else self.change_s)
                          for p in self.comps] for c in self.comps])
        mask_of = np.arange(masks, dtype=np.int32)[None, :, None]
        cache: dict = {}
        for n0 in range(step, self.n, step):
            L = self.max_len(n0)
            here = best[n0]                                   # (previous compound, mask, stops)
            if L < 1 or not np.isfinite(here).any():
                continue
            key = (self.carry(n0) if self.burn > 0 else 0.0, L)     # all a later stint's cost depends on
            costs = cache.get(key)
            if costs is None:
                costs = np.full((L, nc), np.inf)
                lens = np.arange(1, L + 1)
                for ci, c in enumerate(self.comps):
                    cost, add = self.stint_cost(c, n0, 0, lens)
                    Lc = min(L, self.cap[ci])
                    costs[:Lc, ci] = (cost + (add / self.r.refuel_rate if self.burn > 0 else 0.0))[:Lc]
                cache[key] = costs
            # keeping the tyres is only allowed with no drop-off, so their age costs nothing
            src = here[None, :, :, :] + stop[:, :, None, None]     # (next, previous, mask, stops)
            from_c = src.argmin(axis=1).astype(np.int32)           # first compound wins a tie
            value = src.min(axis=1)
            packed = (from_c << 8) | mask_of
            for ci, c in enumerate(self.comps):                    # fold in the compound now being used
                bit = self.bit(c)
                if not bit:
                    continue
                low = np.array([m for m in range(masks) if not m & bit])
                high = low | bit
                take = value[ci, high] < value[ci, low]
                value[ci, high] = np.where(take, value[ci, high], value[ci, low])
                packed[ci, high] = np.where(take, packed[ci, high], packed[ci, low])
                value[ci, low] = np.inf
            row = np.full(value.shape, np.inf)                     # one more stop than it came from
            code = np.zeros(packed.shape, dtype=np.int32)
            row[:, :, 1:] = value[:, :, :smax]
            code[:, :, 1:] = packed[:, :, :smax]
            if not exact:                                          # saturated: stays at the cap
                take = value[:, :, smax] < row[:, :, smax]
                row[:, :, smax] = np.where(take, value[:, :, smax], row[:, :, smax])
                code[:, :, smax] = np.where(take, packed[:, :, smax] | (1 << 11), code[:, :, smax])
            code |= n0 << 12
            for ci in range(nc):                                   # each only as long as that compound needs
                Lc = min(L, self.cap[ci])
                cand = costs[:Lc, ci, None, None] + row[ci]
                tgt = best[n0 + 1:n0 + Lc + 1, ci]
                better = cand < tgt
                np.copyto(back[n0 + 1:n0 + Lc + 1, ci], code[ci], where=better)
                np.minimum(tgt, cand, out=tgt)
        self.best, self.back = best, back
        return best

    def trace(self, n, ci, mask, s) -> list:
        out = []
        while True:
            code = int(self.back[n, ci, mask, s])
            if code == FIRST:
                out.append((self.comps[ci], 0, n, -1))
                return out[::-1]
            n0, saturated, pi = code >> 12, (code >> 11) & 1, (code >> 8) & 7
            out.append((self.comps[ci], n0, n - n0, pi))
            n, ci, mask, s = n0, pi, code & 255, s - (0 if saturated else 1)

    def build(self, path) -> Strategy:
        m, r = self.m, self.r
        stints = []
        bd = {"base": 0.0, "tyres": 0.0, "fuel weight": 0.0, "pit lane": 0.0, "refuelling": 0.0, "tyre changes": 0.0,
              "cold tyres": 0.0}
        for i, (c, n0, L, _pi) in enumerate(path):
            have = self.start if n0 == 0 else self.carry(n0)
            load = 0.0
            if self.burn > 0:
                load = have if n0 == 0 else max(have, self.burn * L + self.reserve)
            add = load - have if (n0 > 0 and self.burn > 0) else 0.0
            change = i > 0 and not self.keeps_tyres(path[i - 1][0], c)
            if i == 0:
                age = self.st.age
            elif change:
                age = 0
            else:
                age = stints[-1].start_age + stints[-1].laps
            times = [m.predict(c, age + k, max(0.0, load - self.burn * (k + 0.5)) if self.burn > 0 else 0.0)
                     for k in range(L)]
            stints.append(Stint(c, L, age, load, add, change, times))
            bd["base"] += m.base[c] * L
            bd["tyres"] += m.deg[c] * (L * age + L * (L - 1) / 2.0)
            bd["fuel weight"] += sum(times) - m.base[c] * L - m.deg[c] * (L * age + L * (L - 1) / 2.0)
            if i > 0:
                bd["pit lane"] += r.pit_loss_s
                bd["refuelling"] += add / r.refuel_rate if self.burn > 0 else 0.0
                bd["tyre changes"] += r.tyre_change_s if change else 0.0
                bd["cold tyres"] += m.out_lap_s if change else 0.0
        return Strategy(stints, sum(s.laps for s in stints), sum(bd.values()), len(stints) - 1, bd)


def _validate(model: Model, rules: Rules, state: State) -> str:
    if not model.compounds:
        return "No clean race laps to plan from. Record a race first."
    if rules.laps <= 0 and rules.minutes <= 0:
        return "Set the race length in laps or minutes."
    missing = [c for c in rules.required if c not in model.compounds and c not in state.used]
    if missing:
        return f"No recorded laps on {', '.join(missing)}: drive some first, I won't guess the pace."
    if state.compound is not None and state.compound not in model.compounds:
        return f"No recorded laps on {state.compound}."
    if rules.refuel_rate <= 0:
        return "Refuel rate must be above zero."
    if len(model.compounds) > 8 or len(rules.required) > 8:
        return "At most eight compounds."
    if model.fuel_per_lap > 0 and model.fuel_per_lap * (1 + rules.reserve_laps) > rules.capacity:
        return "One lap needs more fuel than the tank holds."
    return ""


def _finishers(search: _Search, exact_smax):
    """{(stops, mask): (laps, time, (n, c, mask, s))} for every complete way of finishing."""
    best, rules, st = search.best, search.r, search.st
    T = rules.minutes * 60.0 - st.elapsed_s
    out = {}
    nc = len(search.comps)
    for mask in range(search.full_mask + 1):
        if mask != search.full_mask:
            continue
        for s in range(search.need_stops, exact_smax + 1):
            col = best[:, :, mask, s]
            mins = col.min(axis=1)
            if rules.laps > 0:
                n = search.n
            else:
                # the last lap is the one during which the clock runs out
                ok = [n for n in range(1, search.n + 1)
                      if math.isfinite(mins[n]) and mins[n] - _lap_guess(search, mins[n], n) < T]
                n = ok[-1] if ok else 0
            if n < 1 or not math.isfinite(mins[n]):
                continue
            ci = next(i for i in range(nc) if col[n, i] == mins[n])
            out[(s, mask)] = (n, float(mins[n]), (n, ci, mask, s))
    return out


def _lap_guess(search, total, n):
    return total / n


def _terms(strategy: Strategy, model: Model):
    """A strategy's time as sums: laps per compound, tyre-age laps per compound, fuel-laps and fixed pit time. Summed
    once, so thousands of simulated races stay cheap even with hundreds of stops."""
    laps = {c: 0.0 for c in model.compounds}
    ages = {c: 0.0 for c in model.compounds}
    fuel = 0.0
    for s in strategy.stints:
        L = s.laps
        laps[s.compound] += L
        ages[s.compound] += L * s.start_age + L * (L - 1) / 2.0
        if model.fuel_per_lap > 0:
            fuel += L * s.fuel_load - model.fuel_per_lap * L * L / 2.0
    b = strategy.breakdown
    return laps, ages, fuel, b["pit lane"] + b["refuelling"] + b["tyre changes"] + b["cold tyres"]


def _times(terms, model: Model, params: dict) -> float:
    laps, ages, fuel, pits = terms
    t = 0.0
    for c in model.compounds:
        t += params.get(f"base:{c}", model.base[c]) * laps[c]
        t += max(0.0, params.get(f"deg:{c}", model.deg[c])) * ages[c]
    return t + max(0.0, params.get("fuel", model.fuel_coef)) * fuel + pits


def _cholesky(a):
    n = len(a)
    low = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1):
            v = a[i][j] - sum(low[i][k] * low[j][k] for k in range(j))
            if i == j:
                low[i][j] = math.sqrt(max(v, 0.0))
            else:
                low[i][j] = v / low[j][j] if low[j][j] > 1e-12 else 0.0
    return low


def win_probabilities(strategies: list, model: Model, rules: Rules, seed=SEED, sims=SIMS) -> list:
    """Share of simulated races each strategy wins: the fitted numbers are redrawn from their uncertainty (shared by
    all strategies) and each strategy gets its own lap-to-lap scatter."""
    if len(strategies) < 2:
        return [1.0] * len(strategies)
    rng = Rng(seed)
    low = _cholesky(model.cov)
    mean = [model.base[n.split(":")[1]] if n.startswith("base:") else
            model.deg[n.split(":")[1]] if n.startswith("deg:") else model.fuel_coef for n in model.names]
    most = max(s.laps for s in strategies)
    wins = [0] * len(strategies)
    k = len(model.names)
    terms = [_terms(s, model) for s in strategies]
    for _ in range(sims):
        z = [rng.normal() for _ in range(k)]
        params = {name: mean[i] + sum(low[i][j] * z[j] for j in range(i + 1)) for i, name in enumerate(model.names)}
        scores = []
        for s, term in zip(strategies, terms):
            t = _times(term, model, params)
            lap = t / s.laps
            scores.append(t + model.sigma * math.sqrt(s.laps) * rng.normal() + (most - s.laps) * lap * 10.0)
        wins[scores.index(min(scores))] += 1
    return [w / sims for w in wins]


def explain(strategies: list, rules: Rules) -> str:
    if not strategies:
        return ""
    a = strategies[0]
    if len(strategies) == 1:
        return "Only one way to run this race within the rules."
    b = strategies[1]
    if a.laps != b.laps:
        return f"It completes {a.laps - b.laps} more lap(s) than the next best."
    diffs = sorted(((b.breakdown[k] - a.breakdown[k], k) for k in a.breakdown), key=lambda d: -abs(d[0]))
    gains = [f"{v:.1f}s on {k}" for v, k in diffs if v > 0.05][:2]
    costs = [f"{-v:.1f}s on {k}" for v, k in diffs if v < -0.05][:1]
    text = f"{b.total_s - a.total_s:.1f}s quicker than {b.label()}"
    if gains:
        text += ": saves " + " and ".join(gains)
    if costs:
        text += f", gives back {costs[0]}"
    return text + "."


def plan(model: Model, rules: Rules, state: State | None = None, top: int = 3, sims: int = SIMS) -> Plan:
    state = state or State()
    bad = _validate(model, rules, state)
    if bad:
        return Plan(False, bad)
    if rules.laps > 0:
        max_laps = rules.laps
    else:
        left = rules.minutes * 60.0 - state.elapsed_s
        if left <= 0:
            return Plan(False, "The clock has run out: this is the last lap.")
        fastest = min(model.base.values())
        max_laps = int(left / max(1.0, fastest)) + 2
    if max_laps > 3000:
        return Plan(False, "Race is too long to plan (over 3000 laps).")
    search = _Search(model, rules, state, max_laps)
    need = search.need_stops
    if need > max_laps - 1:
        return Plan(False, "More mandatory stops than laps.")

    # pass 1: the best plan with any number of stops, to learn how many stops are sensible
    search.run(need, exact=False)
    end = search.best[max_laps, :, search.full_mask, need]
    if not np.isfinite(end).any():
        return Plan(False, "No legal strategy: check the fuel, stops and required compounds.")
    ci = int(np.argmin(end))
    opt = search.trace(max_laps, ci, search.full_mask, need)
    opt_stops = len(opt) - 1

    # pass 2: exact stop counts around the optimum, for the alternatives
    smax = max(opt_stops, need) + EXTRA_STOPS
    search.run(smax, exact=True)
    found = _finishers(search, smax)
    if not found:
        return Plan(False, "No legal strategy: check the fuel, stops and required compounds.")
    ranked = sorted(found.items(), key=lambda kv: (-kv[1][0], kv[1][1], kv[0]))
    strategies, seen = [], set()
    pointless = model.fuel_per_lap <= 0 and all(v == 0.0 for v in model.deg.values())
    for _key, (_n, _t, at) in ranked:
        s = search.build(search.trace(*at))
        sig = s.label()
        if sig in seen or (pointless and strategies and s.stops > need):
            continue
        seen.add(sig)
        strategies.append(s)
        if len(strategies) == top:
            break
    odds = win_probabilities(strategies, model, rules, sims=sims) if sims else [0.0] * len(strategies)
    for s, p in zip(strategies, odds):
        s.win_prob = p
    conf = model.confidence()
    notes = list(model.notes)
    beyond = [s for s in strategies[0].stints if s.start_age + s.laps - 1 > model.max_age[s.compound]
              and model.deg[s.compound] > 0]
    if beyond:
        conf = "low"
        notes.append("Some stints run longer than any tyre stint recorded so far.")
    return Plan(True, "", strategies, explain(strategies, rules), conf, notes)
