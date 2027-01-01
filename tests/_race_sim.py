"""Synthetic race data with known truth, for the race engineer tests."""
import random

from gt7telem.raceeng.data import Lap


def laps(n=36, stint=12, compounds=("Medium",), base=None, deg=None, fuel_coef=0.03, burn=3.0, noise=0.15, seed=1,
         loads=None):
    base = base or {"Soft": 89.2, "Medium": 90.0, "Hard": 90.9}
    deg = deg or {"Soft": 0.14, "Medium": 0.08, "Hard": 0.04}
    rnd = random.Random(seed)
    out, fuel, lap = [], 100.0, 1
    si = age = 0
    while lap <= n:
        c = compounds[si % len(compounds)]
        pit = age == stint - 1 and lap < n
        used = burn * (1 + rnd.gauss(0, 0.02)) if burn else 0.0
        t = base[c] + deg[c] * age + fuel_coef * ((fuel - used / 2) if burn else 0.0) + rnd.gauss(0, noise)
        first, out_lap = lap == 1, age == 0 and si > 0
        t += (6.0 if first else 0.0) + (18.0 if pit else 0.0) + (3.0 if out_lap else 0.0)
        out.append(Lap(lap, t, fuel, used, c, age, si, first=first, pit=pit, out=out_lap).as_dict())
        fuel -= used
        lap += 1
        age += 1
        if pit:
            si, age = si + 1, 0
            fuel = (loads[si % len(loads)] if loads else 100.0) if burn else 100.0
    return out
