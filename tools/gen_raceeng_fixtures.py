#!/usr/bin/env python3
"""Fixtures the Kotlin tests replay, made from the Python engineer.   python tools/gen_raceeng_fixtures.py

Planner inputs and outputs, lap splitting, and whole synthetic races: every snapshot fed in and every call that came out.
"""

import gzip
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT / "src", ROOT / "tests", ROOT / "tools"):
    sys.path.insert(0, str(p))
OUT = ROOT / "android/telemetry/src/test/resources/raceeng.json.gz"
KEYS = ("lap_number", "total_laps", "track_position", "speed_kmh", "throttle", "brake", "steering", "ang_y",
        "fuel_remaining", "fuel_capacity", "tyre_temp_fl", "tyre_temp_fr", "tyre_temp_rl", "tyre_temp_rr",
        "tyre_slip_fl", "tyre_slip_fr", "tyre_slip_rl", "tyre_slip_rr", "last_lap_ms", "current_position", "total_positions", "paused",
        "loading")


def rng_case():
    from gt7telem.raceeng.rng import Rng
    a, b = Rng(1700), Rng(1700)
    return {"uniform": [a.uniform() for _ in range(8)], "normal": [b.normal() for _ in range(9)]}


def plan_cases():
    from _race_sim import laps

    from gt7telem.raceeng import model as M
    from gt7telem.raceeng import planner as P
    from gt7telem.raceeng.report import format_plan
    three = ("Medium", "Hard", "Soft")
    cases = [
        ("one compound", dict(n=30, stint=10), dict(laps=40), {}, True, None),
        ("three compounds, required", dict(n=36, compounds=three), dict(laps=40, mandatory_stops=1,
         required=["Medium", "Hard"]), {}, True, None),
        ("no fuel", dict(n=30, stint=10, burn=0.0, compounds=three), dict(laps=45), {}, True, False),
        ("no wear", dict(n=30, stint=10), dict(laps=50), {}, False, None),
        ("neither", dict(n=30, stint=10, burn=0.0), dict(laps=600, mandatory_stops=2), {}, False, False),
        ("timed", dict(n=36, compounds=three), dict(minutes=45.0), {}, True, None),
        ("replan", dict(n=36, compounds=three), dict(laps=20, start_fuel=31.0, mandatory_stops=2),
         dict(compound="Hard", age=6, used=["Medium", "Hard"], stops=1, first_len=4), True, None),
        ("24 hours", dict(n=36, compounds=three), dict(minutes=1440.0), {}, True, None),
        ("missing compound", dict(n=24), dict(laps=20, required=["Hard"]), {}, True, None),
    ]
    out = []
    for name, lap_args, rules, state, wear, fuel_on in cases:
        data = laps(**lap_args)
        m = M.fit(data, tyre_wear=wear, fuel_on=fuel_on)
        r = P.Rules(**{k: tuple(v) if k == "required" else v for k, v in rules.items()})
        s = P.State(**{k: tuple(v) if k == "used" else v for k, v in state.items()})
        plan = P.plan(m, r, s)
        out.append({
            "name": name, "laps": data, "rules": rules, "state": state, "tyre_wear": wear, "fuel_on": fuel_on,
            "model": {"base": m.base, "deg": m.deg, "fuel_coef": m.fuel_coef, "fuel_per_lap": m.fuel_per_lap,
                      "out_lap_s": m.out_lap_s,
                      "sigma": m.sigma, "notes": m.notes},
            "plan": {"ok": plan.ok, "msg": plan.msg, "why": plan.why, "confidence": plan.confidence,
                     "text": format_plan(plan, m.fuel_per_lap > 0),
                     "strategies": [{"label": x.label(), "total_s": x.total_s, "win": x.win_prob}
                                    for x in plan.strategies]},
            "backtest": M.backtest(data, tyre_wear=wear),
        })
    return out


def data_case():
    from gt7telem.raceeng import data as D
    samples, t, fuel = [], 0.0, 100.0
    for lap in range(1, 9):
        for i in range(40):
            stopped = lap == 4 and 20 <= i < 26
            if lap == 4 and i == 24:
                fuel = 100.0
            samples.append({"lap_number": lap, "t": t, "speed_kmh": 0.0 if stopped else 180.0,
                            "fuel_remaining": round(fuel, 3)})
            t += 2.0 + 0.001 * lap
            fuel -= 0.11
    compounds = ["Soft", "Hard"]
    return {"samples": samples, "compounds": compounds,
            "laps": [x.as_dict() for x in D.laps_from_samples(samples, compounds)]}


def race_case(name, race_args, setup_args, answers=()):
    from race_replayer import Race

    from gt7telem.raceeng.live import Engineer, Setup

    frames, events, times, calls = [], [], [], []
    eng = Engineer(Setup(**setup_args))
    feed, tick = eng.feed, eng.tick

    def recorded_feed(snap, now):        # wraps the engineer, so dropped packets are not recorded as received
        for at, question in answers:     # driver asks something / answers the wear question
            if len(frames) == at:
                if question in ("yes", "no"):
                    eng.set_wear(question == "yes")
                else:
                    eng.answer(question)
                events.append([at, question])
        frames.append([snap[k] for k in KEYS])
        times.append(now)
        feed(snap, now)

    def recorded_tick(now, d=None, speaking=False):
        call = tick(now, d, speaking)
        if call:
            calls.append([len(frames) - 1, call.text, call.priority])
        return call

    eng.feed, eng.tick = recorded_feed, recorded_tick
    Race(**race_args).run(eng)
    return {"name": name, "setup": setup_args, "times": times, "frames": frames, "events": events, "calls": calls,
            "debrief": eng.debrief, "learned": eng.learned}


ALL_ASKED = ("last", "best", "position", "tyres", "pace", "practice", "box_now", "stretch1", "stretch2", "stretch3", "stay_out",
             "nonsense")


def pit_cases():
    """Stops timed from a plain list of (time, speed, fuel), and what is learned from them."""
    from gt7telem.raceeng.pits import StopWatch, measure, typical
    out = []
    for lane, tyre_s, rate, add, lost, tyres in ((80.0, 5.0, 4.0, 40.0, 40.0, True), (60.0, 3.0, 9.0, 55.0, 35.0, False),
                                                 (80.0, 6.0, 1.0, 0.0, 28.0, True), (130.0, 4.0, 5.0, 20.0, None, None)):
        t, fuel, rows = 0.0, 30.0, []
        for i in range(30 + int((tyre_s + add / rate) * 10) + 1):
            if i >= 30 + tyre_s * 10 and fuel < 30.0 + add:
                fuel = min(30.0 + add, fuel + rate * 0.1)
            rows.append([t, lane if i < 30 else 0.0, fuel])
            t += 0.1
        w = StopWatch()
        for r in rows:
            w.feed(*r)
        out.append({"rows": rows, "lost": lost, "tyres": tyres, "got": measure(w.result(), lost, tyres)})
    return {"stops": out, "typical": typical([o["got"] for o in out])}


def practice_cases():
    from _race_sim import laps

    from gt7telem.raceeng.practice import practice_plan
    cases = [(dict(n=36), ["Hard", "Medium"], True, {"Medium": 20, "Hard": 14}, False), (dict(n=8), ["Medium"], True, {}, True),
             (dict(n=36, burn=0.0), ["Medium"], False, {}, True)]
    return [{"laps": laps(**a), "compounds": c, "wear": w, "longest": g, "pits": k,
             "steps": practice_plan(laps(**a), c, w, g, k)} for a, c, w, g, k in cases]


def race_cases():
    def asked(*at):
        return [(a + i, q) for a in at for i, q in enumerate(ALL_ASKED)]
    return [
        race_case("asks everything", dict(laps=24, seed=23, deg=0.12), dict(tyre_wear=True, refuel_rate=10.0),
                  answers=asked(1200, 4600, 8000, 12000, 16800)),
        race_case("asks everything, tyres only, stop owed", dict(laps=16, seed=29, burn=0.0, limiter=60.0),
                  dict(tyre_wear=True, mandatory_stops=1), answers=asked(1200, 5000, 9000, 11600)),
        race_case("saves fuel, other limiter", dict(laps=13, seed=31, burn=8.05, deg=0.0, limiter=60.0, spin_lap=6),
                  dict(tyre_wear=False, pit_loss_s=60.0)),
        race_case("obey, fuel and wear", dict(laps=12, seed=7), dict(tyre_wear=True, refuel_rate=10.0),
                  answers=((2500, "fuel"), (4000, "box"), (5000, "laps"))),
        race_case("missed stop, asked about wear", dict(laps=12, driver="miss", lockups=True, seed=3),
                  dict(refuel_rate=10.0, chattiness="chatty"), answers=((400, "yes"),)),
        race_case("nothing to manage, one mandatory stop", dict(laps=9, burn=0.0, deg=0.0, seed=5),
                  dict(tyre_wear=False, mandatory_stops=1, refuel_rate=10.0)),
        race_case("early stop, pause, dropped packets", dict(laps=12, early_lap=4, pause_lap=3, drop=0.3, seed=9),
                  dict(tyre_wear=True, refuel_rate=10.0)),
        race_case("required tyres never recorded", dict(laps=14, seed=13),
                  dict(tyre_wear=True, refuel_rate=10.0, required=["Medium", "Hard"])),
        race_case("no plan possible", dict(laps=16, driver="miss", seed=15), dict(tyre_wear=True, refuel_rate=0.0)),
        race_case("tank filled to the reserve", dict(laps=14, seed=17, refuel_rate=5.0), dict(tyre_wear=True)),
        race_case("spin and a late packet", dict(laps=14, seed=19, spin_lap=4, late_packet_lap=6),
                  dict(tyre_wear=True, refuel_rate=10.0)),
        race_case("timed, tyres only", dict(minutes=12.0, burn=0.0, seed=11), dict(minutes=12.0, tyre_wear=True)),
    ]


def build() -> dict:
    return {"keys": list(KEYS), "rng": rng_case(), "plans": plan_cases(), "data": data_case(), "races": race_cases(),
            "pits": pit_cases(), "practice": practice_cases()}


if __name__ == "__main__":
    OUT.write_bytes(gzip.compress(json.dumps(build(), separators=(",", ":")).encode("utf-8"), mtime=0))
    print("wrote", OUT.relative_to(ROOT), OUT.stat().st_size, "bytes")
