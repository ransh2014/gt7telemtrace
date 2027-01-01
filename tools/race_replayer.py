#!/usr/bin/env python3
"""A pretend console: drives synthetic races through the race engineer, so it can be tested without a PS5.

    python tools/race_replayer.py --laps 14 --fuel on --wear on --driver obey
    python tools/race_replayer.py --driver miss --drop 0.2 --pause-lap 4 --restart-lap 6

The car, track and numbers are invented. It proves the engineer's logic, not how real GT7 data behaves.
"""

from __future__ import annotations

import argparse
import math
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from gt7telem.raceeng.live import Engineer, Setup  # noqa: E402

LAP_M = 4000.0
CORNERS = ((700.0, 850.0, 100.0), (1900.0, 2030.0, 130.0), (3100.0, 3280.0, 85.0))     # start, end, min km/h
BRAKE_M = 140.0
STRAIGHT_KMH = 240.0
DT = 0.1


def shape(pos):
    """(speed km/h, throttle, brake, cornering) at this distance."""
    for start, end, vmin in CORNERS:
        if start - BRAKE_M <= pos < start:
            f = (pos - (start - BRAKE_M)) / BRAKE_M
            return STRAIGHT_KMH - (STRAIGHT_KMH - vmin) * f, 0.0, 0.8, False
        if start <= pos < end:
            return vmin, 0.4, 0.0, True
    return STRAIGHT_KMH, 1.0, 0.0, False


def _reference_lap_s():
    t, pos = 0.0, 0.0
    while pos < LAP_M:
        pos += shape(pos)[0] / 3.6 * DT
        t += DT
    return t


REF_S = _reference_lap_s()


class Race:
    def __init__(self, laps=14, burn=8.0, deg=0.25, driver="obey", drop=0.0, pause_lap=0, restart_lap=0,
                 early_lap=0, minutes=0.0, seed=7, lockups=False, wear_answer=None, refuel_rate=10.0,
                 corner_slow=None, spin_lap=0, late_packet_lap=0, limiter=80.0, tyre_s=4.0):
        self.laps, self.burn, self.deg, self.driver = laps, burn, deg, driver
        self.drop, self.pause_lap, self.restart_lap, self.early_lap = drop, pause_lap, restart_lap, early_lap
        self.minutes, self.lockups, self.wear_answer = minutes, lockups, wear_answer
        self.refuel_rate, self.corner_slow = refuel_rate, corner_slow
        self.limiter, self.tyre_s = limiter, tyre_s
        self.spin_lap, self.late_packet_lap = spin_lap, late_packet_lap
        self.rnd = random.Random(seed)
        self.said: list = []             # (time, lap, track position, Call)
        self.pits: list = []             # lap numbers at whose end the car stopped
        self.t = 0.0

    def _snap(self, lap, pos, speed, thr, brk, cornering, fuel, temps, last_ms, slip=1.0, paused=False):
        return {"lap_number": lap, "total_laps": 0 if self.minutes else self.laps, "track_position": pos,
                "speed_kmh": speed, "throttle": thr, "brake": brk, "steering": 0.3 if cornering else 0.0,
                "ang_y": (speed / 3.6) / 60.0 if cornering else 0.0, "fuel_remaining": fuel, "fuel_capacity": 100.0,
                "tyre_temp_fl": temps, "tyre_temp_fr": temps, "tyre_temp_rl": temps, "tyre_temp_rr": temps,
                "tyre_slip_fl": slip, "tyre_slip_fr": slip, "tyre_slip_rl": 1.0, "tyre_slip_rr": 1.0,
                "last_lap_ms": last_ms, "current_position": -1, "total_positions": 16, "paused": paused, "loading": False,
                "world_x": pos, "world_z": 0.0, "gear": 4, "rpm": 6000}

    def _feed(self, eng, snap, lap, pos):
        if self.drop and self.rnd.random() < self.drop:
            self.t += DT
            return
        eng.feed(snap, self.t)
        call = eng.tick(self.t, snap)
        if call:
            self.said.append((self.t, lap, pos, call))
        self.t += DT

    def run(self, eng: Engineer):
        fuel, age, last_ms, restarted = 100.0, 0, 0, False
        lap, temps = 1, 75.0
        line_t = None
        end_time = self.minutes * 60.0
        for _ in range(int(3.0 / DT)):
            self._feed(eng, self._snap(1, 0.0, 0.0, 0.0, 0.0, False, fuel, temps, 0), 1, 0.0)
        start = self.t
        while True:
            if not self.minutes and lap > self.laps:
                break
            if self.minutes and self.t - start >= end_time:
                break
            slow = 1.0 + (self.deg * age + self.rnd.gauss(0, 0.08)) / REF_S
            pit_now = (self.driver == "obey" and eng.box_lap == lap) or self.early_lap == lap
            pos, lap_t0, used_this = 0.0, self.t if line_t is None else line_t, 0.0
            line_t = None
            paused_done = late_done = spun = False
            while pos < LAP_M:
                speed, thr, brk, cornering = shape(pos)
                k = slow
                if self.corner_slow and lap == self.corner_slow and 1760 <= pos < 2030:
                    k *= 1.12
                speed /= k
                slip = 0.6 if self.lockups and brk > 0.3 else 1.0
                if self.pause_lap == lap and not paused_done and pos > 2000:
                    for _i in range(int(20 / DT)):
                        self._feed(eng, self._snap(lap, pos, speed, thr, brk, cornering, fuel, temps, last_ms,
                                                   paused=True), lap, pos)
                    lap_t0 += 20.0
                    paused_done = True
                if self.late_packet_lap == lap and not late_done and pos > 100:       # last lap's packet, turning up late
                    self._feed(eng, self._snap(lap - 1, LAP_M - 5, speed, thr, brk, cornering, fuel, temps, last_ms), lap, pos)
                    late_done = True
                if self.spin_lap == lap and not spun and pos > 2000:                 # ten seconds facing the wrong way
                    for _i in range(int(10 / DT)):
                        self._feed(eng, self._snap(lap, pos, 0.0, 0.0, 0.5, False, fuel, temps + 20.0, last_ms), lap, pos)
                    spun = True
                if self.restart_lap == lap and not restarted and pos > 1500:
                    restarted = True
                    self.pits.clear()
                    self.restart_lap = 0
                    return self.run(eng)
                step = speed / 3.6 * DT
                use = self.burn * step / LAP_M
                if eng.saving is not None and use > 0 and self.driver == "obey":
                    use = min(use, eng.saving * step / LAP_M * 0.995)
                fuel = max(0.0, fuel - use)
                used_this += use
                temps = 75.0 + 10.0 * (age % 3)
                self._feed(eng, self._snap(lap, pos, speed, thr, brk, cornering, fuel, temps, last_ms, slip), lap, pos)
                pos += step
            last_ms = int((self.t - lap_t0) * 1000)
            age += 1
            lap += 1
            if pit_now and (self.minutes or lap <= self.laps):
                self.pits.append(lap - 1)
                line_t = self.t
                want = 100.0
                if eng.plan and len(eng.plan.strategies[0].stints) > 1:
                    want = max(fuel, min(100.0, math.ceil(eng.plan.strategies[0].stints[1].fuel_load)))
                for _i in range(int(3 / DT)):                                   # pit lane in
                    self._feed(eng, self._snap(lap, 20.0, self.limiter, 0.3, 0.0, False, fuel, temps, last_ms), lap, 20.0)
                still = 0.0
                while still < self.tyre_s or (self.burn and fuel < want - 0.01):       # tyres, then fuel
                    if self.burn and still >= self.tyre_s:
                        fuel = min(want, fuel + self.refuel_rate * DT)
                    still += DT
                    self._feed(eng, self._snap(lap, 60.0, 0.0, 0.0, 0.0, False, fuel, 60.0, last_ms), lap, 60.0)
                for _i in range(int(3 / DT)):
                    self._feed(eng, self._snap(lap, 80.0, self.limiter, 0.5, 0.0, False, fuel, 60.0, last_ms), lap, 80.0)
                age = 0
        for _i in range(int(30 / DT)):                                          # cool-down lap
            self._feed(eng, self._snap(lap, 10.0 + _i, 120.0, 0.3, 0.0, False, fuel, temps, last_ms), lap, 10.0 + _i)
        return eng

    def texts(self):
        return [c.text for *_x, c in self.said]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--laps", type=int, default=14)
    ap.add_argument("--minutes", type=float, default=0.0)
    ap.add_argument("--fuel", choices=("on", "off"), default="on")
    ap.add_argument("--wear", choices=("on", "off"), default="on")
    ap.add_argument("--driver", choices=("obey", "miss"), default="obey")
    ap.add_argument("--drop", type=float, default=0.0, help="share of packets lost")
    ap.add_argument("--pause-lap", type=int, default=0)
    ap.add_argument("--restart-lap", type=int, default=0)
    ap.add_argument("--early-lap", type=int, default=0)
    ap.add_argument("--spin-lap", type=int, default=0)
    ap.add_argument("--late-packet-lap", type=int, default=0)
    ap.add_argument("--stops", type=int, default=0, help="mandatory stops")
    ap.add_argument("--chattiness", choices=("quiet", "normal", "chatty"), default="normal")
    a = ap.parse_args(argv)
    race = Race(laps=a.laps, minutes=a.minutes, burn=8.0 if a.fuel == "on" else 0.0,
                deg=0.25 if a.wear == "on" else 0.0, driver=a.driver, drop=a.drop, pause_lap=a.pause_lap,
                restart_lap=a.restart_lap, early_lap=a.early_lap,
                spin_lap=a.spin_lap, late_packet_lap=a.late_packet_lap)
    eng = Engineer(Setup(laps=0, minutes=a.minutes, tyre_wear=a.wear == "on", mandatory_stops=a.stops,
                         chattiness=a.chattiness, refuel_rate=10.0))
    race.run(eng)
    for t, lap, pos, call in race.said:
        print(f"{t:7.1f}s  lap {lap:2d}  {pos:6.0f} m  p{call.priority}  {call.text}")
    print(f"\nstops at the end of laps: {race.pits}\n\n{eng.debrief}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
