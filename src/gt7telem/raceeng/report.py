"""A plan as text, shared by the planner window, the command line and the Kotlin fixtures."""

from __future__ import annotations


def clock(s: float) -> str:
    h, rest = divmod(int(round(s * 1000)), 3_600_000)
    m, ms = divmod(rest, 60_000)
    return (f"{h}:{m:02d}:{ms / 1000:06.3f}") if h else f"{m}:{ms / 1000:06.3f}"


def stint_lines(strategy, fuel_on: bool) -> list:
    out, lap = [], 0
    for i, s in enumerate(strategy.stints):
        parts = [f"Stint {i + 1}: laps {lap + 1}-{lap + s.laps}", s.compound]
        if i:
            parts.append("new tyres" if s.change_tyres else "tyres stay on")
            if fuel_on:
                parts.append(f"add {s.fuel_add:.1f} fuel")
        out.append(", ".join(parts))
        lap += s.laps
    return out


def format_plan(plan, fuel_on: bool) -> str:
    if not plan.ok:
        return plan.msg
    out = [f"Confidence: {plan.confidence}"]           # why and notes first: they must not scroll out of sight
    if plan.why:
        out.append("Why #1: " + plan.why)
    out += ["Note: " + n for n in plan.notes]
    for n, s in enumerate(plan.strategies, 1):
        out.append(f"\n#{n}  {s.stops} stop(s)  {s.laps} laps in {clock(s.total_s)}  win {s.win_prob:.0%}")
        lines = stint_lines(s, fuel_on)
        if len(lines) > 12:
            lines = lines[:6] + [f"... {len(lines) - 9} more stints ..."] + lines[-3:]
        out += ["  " + line for line in lines]
    return "\n".join(out)
