"""How the engineer talks: chill, hype or strict, plus your own lines on top.

Every personality and every line of yours keeps the engineer's facts: the {numbers} are filled in by the same code, and a
line that can't be filled in is thrown away in favour of the original.
"""

from __future__ import annotations

import json
import string
from pathlib import Path

from .extras import PHRASES as EXTRA
from .phrases import PHRASES as MAIN

NAMES = ("standard", "chill", "hype", "strict")
STYLES = {
    "chill": {
        "radio_check": ["Hey, radio's good. Take it easy out there.", "I'm with you. No stress."],
        "box_next": ["Pit stop next lap, no rush. {service}", "We'll come in next time round. {service}"],
        "box_now": ["Come on in this lap. {service}", "This is the one, bring it in. {service}"],
        "box_remind": ["Pit entry coming up.", "Nearly there, pits this lap."],
        "missed": ["No worries, you stayed out. I'll sort a new plan."],
        "purple": ["Nice one, that's your best.", "Smooth. Best lap yet."],
        "corner": ["Turn {turn} cost {tenths}. All good, get it next time."],
        "lockup": ["Fronts are locking a bit. Brake a touch earlier."],
        "spin": ["Bit of wheelspin. Ease the throttle in."],
        "save": ["Fuel's a bit short. {how} {target} a lap will do it."],
        "save_over": ["Just over, {used} against {target}. Lift a little earlier."],
        "tyres_going": ["Tyres are fading, about {loss} a lap. Look after them."],
        "halfway": ["Halfway. Looking good."], "five": ["Five to go. Keep it smooth."], "last": ["Last lap. Enjoy it."],
        "flag": ["That's the flag. Lovely drive."], "stopped": ["Nice stop. {n} to go, settle in."],
        "go": ["That's the fuel in. Off you go."], "push": ["You've got {n} of fuel spare. Use it if you fancy."],
        "gain": ["Nice move. P{p}."], "lost": ["Lost one, no stress. P{p}."],
        "calm": ["Hey, all good. Roll through the next few corners and enjoy it."], "take_break": ["Grab a drink, stretch, come back fresh."],
        "settled": ["There it is. Smooth again."], "restarts": ["Let this one run, yeah? No pressure."],
    },
    "hype": {
        "radio_check": ["Radio check! Let's go racing!", "I'm here! Big race, let's have it!"],
        "box_next": ["Box next lap! Get ready! {service}", "Big in-lap coming, box next lap! {service}"],
        "box_now": ["Box box box! In this lap! {service}", "This is it, box this lap! {service}"],
        "box_remind": ["Box now! Nail the entry!", "Pit entry! Box, box!"],
        "missed": ["You stayed out! Fine, we'll make it work. New plan coming!"],
        "purple": ["Purple! Get in!", "That is your best lap! Massive!", "Oh yes! Purple!"],
        "corner": ["Turn {turn}, {tenths} in it! Go and get it!"],
        "lockup": ["Fronts are locking! Brake earlier and let it roll!"],
        "spin": ["Rears are lighting up! Squeeze that throttle!"],
        "save": ["Short on fuel, but we've got this! {how} {target} a lap!"],
        "save_ok": ["Yes! That's the number! Keep it up!"], "save_done": ["Fuel's back! Send it!"],
        "tyres_going": ["Tyres are going, {loss} a lap! Hang on to it!"],
        "halfway": ["Halfway! Keep it coming!"], "five": ["Five to go! Everything you've got!"], "last": ["Last lap! Empty the tank!"],
        "flag": ["Chequered flag! What a drive!", "That's the flag! Brilliant!"], "stopped": ["Great stop! {n} laps, let's go!"],
        "go": ["Fuel's in! Go go go!"], "push": ["{n} of fuel spare! Send it, full send!"],
        "gain": ["Yes! P{p}! Next one!", "What a move! P{p}!"], "lost": ["P{p}. Go and get it back!"],
        "calm": ["Shake it off! One clean corner, then another! You've got this!"], "take_break": ["Timeout! Quick break, then we come back swinging!"],
        "settled": ["That's it! You're back!"], "restarts": ["No more restarts! This one's the one, let it run!"],
    },
    "strict": {
        "radio_check": ["Radio check. Focus."],
        "box_next": ["Box next lap. {service}"], "box_now": ["Box this lap. {service}"], "box_remind": ["Box. Now."],
        "missed": ["You missed the stop. That costs us time. Replanning."],
        "purple": ["Best lap. Do it again."], "corner": ["Turn {turn}. {tenths} lost. Fix it."],
        "lockup": ["Stop locking the fronts. Brake earlier."], "spin": ["Too much throttle. Less wheelspin."],
        "save": ["Fuel is short. {how} {target} a lap. No more."], "save_ok": ["Correct. Hold that."],
        "save_over": ["{used}. I said {target}. Lift earlier."], "save_done": ["Fuel is fine. Push."],
        "tyres_going": ["Tyres down {loss} a lap. Stop sliding."],
        "halfway": ["Halfway. No mistakes."], "five": ["Five laps. Concentrate."], "last": ["Last lap. No mistakes."],
        "flag": ["Chequered flag. Cool the car."], "stopped": ["{n} laps to go. Push."],
        "go": ["Fuel in. Go."], "push": ["{n} of fuel spare. Push now."], "gain": ["P{p}. Next."], "lost": ["P{p}. Take it back."],
        "calm": ["Too many mistakes. Slow down one lap. Clean only."], "take_break": ["Stop. Five minutes. Then again."],
        "settled": ["Better. Keep it."], "restarts": ["Enough restarts. Finish this one."],
    },
}
# what the "write your own lines" window calls each situation, in the order it lists them
TITLES = {
    "radio_check": "Start of the race", "box_next": "Pit stop next lap", "box_now": "Pit stop this lap", "box_remind": "Pit entry reminder",
    "missed": "You missed the stop", "fill": "In the pit box", "stopped": "Leaving the pits", "go": "Fuel is in", "cold": "Cold tyres after a stop", "tyres_on": "New tyres are on", "boxing": "You said you're boxing", "boxing_off": "You took that back",
    "save": "Start saving fuel", "save_ok": "Fuel saving on target", "save_over": "Fuel saving not enough", "save_done": "Stop saving fuel",
    "push": "Fuel to spare", "dry": "Fuel critical", "tyres_going": "Tyres dropping off", "hot": "Tyres too hot",
    "lockup": "Locking the fronts", "spin": "Wheelspin", "purple": "Best lap", "corner": "A corner cost you time",
    "gain": "Gained a place", "lost": "Lost a place", "up": "Ahead of your best lap", "down": "Behind your best lap",
    "calm": "Messy laps", "take_break": "Time for a break", "restarts": "Lots of restarts", "settled": "Tidy again",
    "halfway": "Halfway", "five": "Five laps to go", "last": "Last lap", "flag": "Chequered flag",
}


def fields(line: str) -> set | None:
    """The {names} in a line, or None if it can't be used."""
    try:
        got = {f for _t, f, spec, conv in string.Formatter().parse(line) if f is not None and not (spec or conv)}
        bad = any(spec or conv for _t, _f, spec, conv in string.Formatter().parse(line))
    except ValueError:
        return None
    return None if bad else got


def original(key: str) -> list:
    return {**MAIN, **EXTRA}[key]


def allowed(key: str) -> set:
    return set().union(*(fields(x) or set() for x in original(key)))


def problem(key: str, line: str) -> str:
    """Why a line can't be used, or ""."""
    got = fields(line)
    if got is None:
        return "Check the { } brackets."
    extra = got - allowed(key)
    if extra:
        can = ", ".join("{" + n + "}" for n in sorted(allowed(key)))
        return f"{{{sorted(extra)[0]}}} isn't available here." + (f" You can use {can}." if can else " This one has no numbers.")
    return "" if len(line) <= 200 else "That's too long to say during a race."


def usable(mine: dict) -> dict:
    """Only the lines that will work; a situation with none left keeps the original."""
    out = {}
    for key, lines in (mine or {}).items():
        if key in TITLES and isinstance(lines, list):
            good = [x.strip() for x in lines if isinstance(x, str) and x.strip() and not problem(key, x.strip())]
            if good:
                out[key] = good
    return out


def tables(name: str, mine: dict | None = None) -> tuple:
    """(engineer's lines, extras' lines) for a personality with your own lines on top."""
    style, mine = STYLES.get(name, {}), usable(mine or {})
    return tuple({k: mine.get(k) or style.get(k) or v for k, v in base.items()} for base in (MAIN, EXTRA))


def load_mine(path) -> dict:
    try:
        with open(path, encoding="utf-8") as f:
            got = json.load(f)
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


def save_mine(path, mine: dict):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(str(path) + ".part")
    tmp.write_text(json.dumps(usable(mine), indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)
