"""What to drive in practice so the plan rests on data instead of guesses."""

from __future__ import annotations

from . import model as M

ENOUGH = 12                    # clean laps on a compound for Model.confidence() to say "high"


def _laps(n: int) -> str:
    return f"{n} lap" if n == 1 else f"{n} laps"


def practice_plan(laps, compounds, tyre_wear=True, longest=None, pits_known=False) -> list:
    """Short instructions, most useful first. `longest`: {compound: longest stint the plan asks for}."""
    longest = longest or {}
    good = M.clean_laps(laps)
    out = []
    for c in compounds:
        ages = [lp["age"] for lp in good if lp["compound"] == c]
        want = max(6, min(25, longest.get(c, 10)))
        if not ages:
            out.append(f"{c}: {_laps(want)} in one go. I've got nothing on them yet.")
        elif len(ages) < ENOUGH:
            out.append(f"{c}: {ENOUGH - len(ages)} more lap{'s' if len(ages) < ENOUGH - 1 else ''}. I've only got {len(ages)} clean so far.")
        elif tyre_wear and max(ages) + 1 < want:
            out.append(f"{c}: one run of {_laps(want)}. The longest I've seen is {max(ages) + 1}.")
    if good and tyre_wear:
        m = M.fit(laps, tyre_wear=True)
        if m.fuel_per_lap > 0 and not m.fuel_separable:
            out.append("5 laps on fresh tyres with half a tank, so I can tell fuel weight from tyre wear.")
    if not pits_known:
        out.append("One full pit stop, so I can time it.")
    return out or ["Nothing missing. You're ready to race."]
