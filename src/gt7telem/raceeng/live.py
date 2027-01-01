"""The live engineer: watches the race, keeps a plan, decides what to say.

Feed it every telemetry snapshot with a monotonic time. It never reads a clock, a file or the network, so the replayer
in tools/race_replayer.py can drive it through any race. Calls go to `self.radio`; `tick()` returns the one to speak.

GT7 sends no tyre wear, no compound, no pit-lane flag and no gaps. Wear is asked, compound is chosen by the driver,
a stop is inferred (fuel rising, or the car standing still) and gaps or rivals are never mentioned.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from . import model as M
from . import planner as P
from . import radio as R
from .phrases import Phraser
from .pits import StopWatch, measure
from .practice import practice_plan

FUEL_OFF_BELOW = M.FUEL_OFF_BELOW
STOP_KMH = 5.0
STOP_MIN_S = 2.0
PIT_LANE_KMH = 80.0         # the limiter: held for PIT_LANE_HOLD_S, the car is in the pit lane
PIT_LANE_TOL_KMH = 2.0
PIT_LANE_HOLD_S = 2.0
STILL_S = 4.0               # called in, and standing this long with no pedal down: that is the stop, whatever the lane looked like
FRESH_SAME_C, FRESH_JUMP_C = 0.5, 3.0      # a new set: all four at one temperature, from one look to the next
PIT_MENU_M = 100.0           # leaving a stop from this far away: GT7 showed the pit menu and is still driving you to the box
RESET_M = 40.0               # the car jumps this far and is standing: GT7 put it back on the track
PIT_LANE_TO_BOX_S = 5.0     # longest gap between the limiter and standing in the box
REWIND_S = 1.0              # a real restart stays restarted; a late packet is gone by the next one
HYSTERESIS_S = 2.0
CONFIRM_LAPS = 2
SAVE_MAX_PCT = 12.0         # more than this can't be saved by driving: it needs a stop
REMIND_AT = 0.65            # fraction of the lap for the "box now" reminder when the pit entry isn't known
LOCK_SLIP, SPIN_SLIP, HOT_C = 0.80, 1.12, 100.0     # setup_advisor's LOCK / SPIN, udp's TYRE_HOT_C
EVENTS_PER_LAP = 2
SAVE_NOT_STOP = 0.04         # short by less than this at the flag: saving it beats a stop
PIT_EXIT_S = 15.0            # places still settle this long after leaving the box
DRY_LAPS = 2.05              # with no plan to lean on, box while there is still a lap in hand
CORNER_LOSS_S = 0.2
TIRE_LOSS_CALL_S = 0.4
LONG_STINT_LOSS_S = 1.0      # tyres expected to lose this much by the end: look after them
PACE_BAND_S = 0.15           # closer to the target than this is "on plan"
WHAT_IF = {"box_now": 0, "stretch1": 1, "stretch2": 2, "stretch3": 3, "stay_out": 0}
QUESTIONS = ("fuel", "laps", "box", "last", "best", "position", "tyres", "pace", "practice", *WHAT_IF)


@dataclass
class Setup:
    laps: int = 0                    # 0: take GT7's lap count
    minutes: float = 0.0             # timed race
    tyre_wear: bool | None = None    # None: ask
    compound: str = "Medium"         # on the car at the start
    pit_compounds: tuple = ()        # chosen by the driver when fitting; empty = whatever the plan says
    pit_loss_s: float = 20.0
    refuel_rate: float = 10.0
    tyre_change_s: float = 4.0
    mandatory_stops: int = 0
    required: tuple = ()
    chattiness: str = "normal"


def _f(d, k, default=0.0):
    try:
        v = float(d.get(k))
        return v if math.isfinite(v) else default
    except (TypeError, ValueError):
        return default


def tenths(s: float) -> str:
    n = max(1, int(round(s * 10)))
    if n >= 10:
        return f"{s:.1f} seconds"
    return "a tenth" if n == 1 else f"{n} tenths"


def lap_words(s: float) -> str:
    """91.24 -> "1 31.2", which a voice reads as one thirty-one point two."""
    n = math.floor(s * 10 + 0.5)
    m, r = divmod(n, 600)
    return f"{m} {r // 10:02d}.{r % 10}" if m else f"{r // 10}.{r % 10}"


def seconds_words(s: float) -> str:
    n = max(1, math.floor(s + 0.5))
    return "about 1 second" if n == 1 else f"about {n} seconds"


def stops_word(n: int) -> str:
    return {1: "one stop", 2: "two stop", 3: "three stop"}.get(n, f"{n} stop")


class Engineer:
    def __init__(self, setup: Setup | None = None, history: list | None = None, corner_fn=None):
        """`history`: lap dicts from recorded races (data.Lap.as_dict()). `corner_fn(lap_samples, best_samples)`
        returns (turn, seconds lost, [turns by braking effort]); None turns corner talk off."""
        self.setup = setup or Setup()
        self.history = list(history or [])
        self.corner_fn = corner_fn
        self.radio = R.Radio(self.setup.chattiness)
        self.say = Phraser()
        self.learned: dict = {}        # pits.typical(): measured stops, used instead of the typed settings
        self.measured: list = []       # new measurements for whoever stores them
        self.reset()

    # -- state ----------------------------------------------------------------------------------
    def reset(self):
        self.radio.clear()
        self.now = 0.0
        self.t0 = None
        self.lap = 0
        self.total = self.setup.laps
        self.counted = False
        self.finished = False
        self.debrief = ""
        self.fuel = 0.0
        self.capacity = 100.0
        self.fuel_on = None
        self.wear = self.setup.tyre_wear
        self.compound = self.setup.compound
        self.age = 0
        self.used = {self.setup.compound}
        self.stops = 0
        self.before_boxing = None      # (box lap, plan) from before the driver said "I'm boxing", to take it back
        self.tyre_sets = 0             # times new tyres went on
        self.live_laps: list = []
        self.lap_fuel0 = None
        self.lap_t0 = 0.0
        self.lap_clean = True
        self.lap_stopped = False
        self.after_stop = False
        self.samples: list = []
        self.best_s = None
        self.best_samples = None
        self.turns: list = []
        self.lap_len = 0.0
        self.pit_entry = None
        self.slow_pos = None
        self.plan = None
        self.box_lap = None            # box at the end of this lap
        self.planned_boxes: list = []
        self.actual_boxes: list = []
        self.pending = None            # (box_lap, laps in a row) waiting to be confirmed
        self.said: set = set()
        self.saving = None             # target fuel per lap while in save mode
        self.still_since = None
        self.miss_check = None         # box lap just ended with no stop yet: the pit box may be past the line
        self.late_stop = False         # the stop on this lap came just after the line
        self.stop_fuel = 0.0
        self.limiter_since = None      # when the car settled at the pit limiter speed
        self.watch = StopWatch()
        self.stop_info = None          # the stop just made: StopWatch.result()
        self.stop_tyres = None         # were tyres changed at it? None: unknown
        self.stop_log: list = []       # (lap, seconds lost, seconds the plan allowed)
        self.costs: dict = {}          # lap -> (cost of stopping early on it, cost of missing its stop)
        self.pits_lost = 0.0
        self.save_laps: set = set()
        self.turn_loss: dict = {}      # turn -> [laps, seconds]
        self.targets = None            # lap -> planned lap time, fixed when the stint starts
        self.positions = 0
        self.temps = None              # front, rear average
        self.four = None               # all four, at the last look
        self.pit_lane_at = None        # last moment it was known to be in the pit lane
        self.rewind_since = None       # first packet of what may be a restart
        self.in_stop, self.to_box, self.stop_at = False, False, (0.0, 0.0)
        self.last_at = None            # (time, x, z) of the last snapshot
        self.reset_at = None           # when GT7 last put the car back on the track
        self.put_back = False          # standing because of that, not in the box
        self.stop_end = None           # when the car last left the box
        self.spare_told = False        # already said there is fuel to spare
        self.position = 0
        self.events = {"lockup": 0, "spin": 0, "hotF": 0, "hotR": 0, "n": 0}
        self.prev_events = dict(self.events)
        self.streak = {"lockup": False, "spin": False}
        self.cooldown: dict = {}
        self.counts = {"lockup": 0, "spin": 0}
        self.paused_since = None
        self.mask_loading_since = None

    # -- helpers --------------------------------------------------------------------------------
    def call(self, key_phrase, priority, key="", ttl=12.0, **kw):
        text = self.say.say(key_phrase, **kw)
        self.radio.push(R.Call(text, priority, key or key_phrase, self.now + ttl, self.now))
        return text

    def raw_call(self, text, priority, key, ttl=12.0):
        self.radio.push(R.Call(text, priority, key, self.now + ttl, self.now))

    @property
    def pitting(self) -> bool:
        """In the box or just out of it: places change because of the stop, not the driving."""
        return self.stop_places or self.standing

    def low(self, plan) -> str:
        """" Low confidence ...", once a race: the numbers are always thin early on."""
        if plan is None or plan.confidence not in ("low", "none") or "low" in self.said:
            return ""
        self.said.add("low")
        return " " + self.say.say("low")

    def strategy_needed(self) -> bool:
        return bool(self.fuel_on) or self.wear is not False or self.setup.mandatory_stops > 0

    def timed(self) -> bool:
        return self.setup.minutes > 0 and not self.counted

    def elapsed(self) -> float:
        return 0.0 if self.t0 is None else self.now - self.t0

    def fuel_per_lap(self):
        burns = [lp["fuel_used"] for lp in self.live_laps
                 if not lp["pit"] and not lp["out"] and lp["fuel_used"] >= FUEL_OFF_BELOW][-5:]
        if burns:
            return M.median(burns)
        old = [lp["fuel_used"] for lp in self.history
               if not lp["pit"] and not lp["out"] and lp["fuel_used"] >= FUEL_OFF_BELOW]
        return M.median(old) if old else 0.0

    def laps_left(self):
        """Laps still to run including the current one; None if unknown."""
        if self.timed():
            clean = [lp["time_s"] for lp in self.live_laps if M.usable(lp)][-5:]
            clean = clean or [lp["time_s"] for lp in self.history if M.usable(lp)]
            if not clean:
                return None
            lap_s = M.median(clean)
            left = self.setup.minutes * 60.0 - (self.lap_t0 - (self.t0 or 0.0))
            return max(1, int(math.ceil(left / lap_s)))
        if self.total <= 0 or self.lap <= 0:
            return None
        return max(0, self.total - self.lap + 1)

    # -- the plan -------------------------------------------------------------------------------
    def build_model(self):
        laps = self.history + self.live_laps
        m = M.fit(laps, tyre_wear=self.wear is not False, fuel_on=None if self.fuel_on is None else self.fuel_on)
        times = [lp["time_s"] for lp in self.live_laps if M.usable(lp)]
        fpl = self.fuel_per_lap() if self.fuel_on is not False else 0.0
        if self.compound not in m.compounds:
            if not times:          # only the start lap so far: rough, and the plan says so
                times = [lp["time_s"] for lp in self.live_laps if not lp["pit"] and not lp["out"]]
            if not times and not m.compounds:
                return None
            pace = M.median(times[-5:]) if times else M.median(list(m.base.values()))
            m.compounds = sorted([*m.compounds, self.compound])
            m.base[self.compound] = pace
            m.deg[self.compound] = 0.0
            m.n_laps[self.compound] = len(times)
            m.max_age[self.compound] = self.age
            m.names = [f"base:{c}" for c in m.compounds]
            m.cov = [[0.25 if i == j else 0.0 for j in range(len(m.names))] for i in range(len(m.names))]
            for c in m.compounds:
                m.deg[c] = 0.0
            m.fuel_coef = 0.0
            m.sigma = max(m.sigma, 0.5)
        for c in self.setup.required:          # must be used but never recorded: assume this car's pace, and say it's rough
            if c not in m.compounds and c not in self.used:
                m.compounds = sorted([*m.compounds, c])
                m.base[c], m.deg[c] = m.base[self.compound], m.deg[self.compound]
                m.n_laps[c] = m.max_age[c] = 0
                m.notes.append(f"No laps on {c} yet: assumed to run like {self.compound}.")
        m.fuel_per_lap = fpl
        return m

    def planning_fuel(self, left):
        """Fuel on board as the planner should see it. The full reserve is for choosing how much to put in; once the tank
        reaches the flag, or falls so little short that saving covers it, dipping into the reserve beats an extra stop."""
        fpl = self.fuel_per_lap()
        if not self.fuel_on or fpl <= 0:
            return self.fuel
        full = P.Rules.reserve_laps
        if fpl * left * (1.0 - SAVE_NOT_STOP) <= self.fuel < fpl * (left + full):
            return fpl * (left + full)          # short of the flag: fuel_checks asks for the saving
        return self.fuel

    def pit(self, key):
        return self.learned.get(key, getattr(self.setup, key))

    def rules(self, left):
        s = self.setup
        return P.Rules(laps=left if not self.timed() else 0, minutes=s.minutes, pit_loss_s=self.pit("pit_loss_s"),
                       refuel_rate=self.pit("refuel_rate"), tyre_change_s=self.pit("tyre_change_s"), mandatory_stops=s.mandatory_stops,
                       required=tuple(s.required), capacity=self.capacity, start_fuel=self.planning_fuel(left))

    def state(self, first_len=0):
        return P.State(compound=self.compound, age=self.age, used=tuple(self.used), stops=self.stops,
                       elapsed_s=max(0.0, self.lap_t0 - (self.t0 or 0.0)) if self.timed() else 0.0,
                       first_len=first_len)

    def make_plan(self, first_len=0, sims=300):
        left = self.laps_left()
        m = self.build_model()
        if m is None or not left:
            return None
        if self.wear is False:
            for c in m.deg:
                m.deg[c] = 0.0
        plan = P.plan(m, self.rules(left), self.state(first_len), sims=sims)
        return plan if plan.ok else None

    def next_box(self, plan):
        s = plan.strategies[0]
        return (self.lap - 1 + s.stints[0].laps) if len(s.stints) > 1 else None

    def reachable(self, box_lap) -> bool:
        if not self.fuel_on or box_lap is None:
            return True
        return self.fuel >= self.fuel_per_lap() * (box_lap - self.lap + 1) * 0.99

    def replan(self, announce=True, force=False):
        if not self.strategy_needed() or self.finished:
            return
        new = self.make_plan()
        if new is None:
            return
        box = self.next_box(new)
        first = self.plan is None
        if first:
            self.plan, self.box_lap = new, box
            if announce:
                self.announce_plan(new, box)
            return
        if box == self.box_lap:
            self.plan, self.pending = new, None
            return
        gone = self.box_lap is not None and self.box_lap < self.lap
        impossible = not self.reachable(self.box_lap) or (self.box_lap is None and not self.can_finish())
        if not (force or gone or impossible):
            keep_len = (self.laps_left() if self.box_lap is None else self.box_lap - self.lap + 1)
            kept = self.make_plan(first_len=keep_len, sims=0) if keep_len and keep_len > 0 else None
            if kept is not None:
                a, b = kept.strategies[0], new.strategies[0]
                margin = max(HYSTERESIS_S, 0.5 * self.sigma() * math.sqrt(max(1, b.laps)))
                if a.laps >= b.laps and a.total_s - b.total_s < margin:
                    self.plan, self.pending = kept, None
                    return
                count = self.pending[1] + 1 if self.pending and abs(self.pending[0] - (box or 0)) <= 1 else 1
                self.pending = (box or 0, count)
                if count < CONFIRM_LAPS:
                    return
        changed_by = abs((box or 0) - (self.box_lap or 0))
        self.plan, self.box_lap, self.pending = new, box, None
        if announce and changed_by:
            self.radio.cancel("box_next")
            if box is None:
                self.call("replan_none", R.STRATEGY, "plan", ttl=40)
            elif box > self.lap + 1:
                self.call("replan", R.STRATEGY, "plan", ttl=40, lap=box)

    def sigma(self):
        m = self.build_model()
        return m.sigma if m else 0.5

    def can_finish(self):
        left = self.laps_left()
        return not self.fuel_on or left is None or self.fuel >= self.fuel_per_lap() * left

    def announce_plan(self, plan, box):
        if box is None:
            text = self.say.say("plan_none")
        else:
            text = self.say.say("plan", stops=stops_word(plan.strategies[0].stops), lap=box)
        self.raw_call(text + self.low(plan), R.STRATEGY, "plan", ttl=60)

    def service(self, plan=None) -> str:
        """"Fuel to 62, mediums." for the next stop."""
        plan = plan or self.plan
        if not plan or len(plan.strategies[0].stints) < 2:
            return ""
        nxt = plan.strategies[0].stints[1]
        parts = []
        if self.fuel_on and nxt.fuel_add > 0.5:
            parts.append(f"fuel to {min(int(self.capacity), int(math.ceil(nxt.fuel_load)))}")
        elif self.fuel_on:
            parts.append("no fuel")
        if nxt.change_tyres and (self.wear is not False or nxt.compound != self.compound):
            parts.append(f"{nxt.compound.lower()}s")
        text = ", ".join(parts)
        return (text[0].upper() + text[1:] + ".") if text else ""

    # -- input ----------------------------------------------------------------------------------
    def set_wear(self, on: bool):
        changed = self.wear != on
        self.wear = on
        self.radio.cancel("ask_wear")
        self.call("wear_on" if on else "wear_off", R.INFO, "wear")
        if changed:
            self.plan = None
            self.box_lap = None

    def set_compound(self, name: str):
        self.compound = name
        self.used.add(name)

    def feed(self, d: dict, now: float):
        """One telemetry snapshot."""
        self.now = now
        if not d or d.get("loading"):
            if self.mask_loading_since is None:
                self.mask_loading_since = now
            return
        if d.get("paused"):
            if self.paused_since is None:
                self.paused_since = now
                self.radio.clear()
            return
        if self.paused_since is not None:
            gap = now - self.paused_since
            self.paused_since = None
            if self.t0 is not None:
                self.t0 += gap
            self.lap_t0 += gap
            self.still_since = None
            self.watch.clear()
        lap, total = int(_f(d, "lap_number")), int(_f(d, "total_laps"))
        self.counted = total > 0      # GT7 says how many laps: the minutes are left over from another race
        racing = total > 0 or self.timed()
        if not racing or lap <= 0:
            if self.lap and self.mask_loading_since is not None:
                self.reset()          # quit to the menu
            return
        self.mask_loading_since = None
        if self.lap and (lap < self.lap or (total and self.total and total != self.total and not self.setup.laps)):
            if self.rewind_since is None:
                self.rewind_since = now
            if now - self.rewind_since < REWIND_S:
                return                # one late packet, or the first of a restart: wait and see
            since = self.rewind_since
            self.reset()              # restart, or a different race: it began when the count went back
            self.now = since
        self.rewind_since = None
        fuel = _f(d, "fuel_remaining")
        self.capacity = _f(d, "fuel_capacity") or 100.0
        self.fuel = fuel
        if not self.timed() and not self.setup.laps:
            self.total = total
        if self.finished:
            return
        if self.lap == 0:
            self.start_race(d, lap)
            self.now = now
        elif lap != self.lap:
            self.end_lap(d, lap)
        if self.finished:
            return
        self.watch_reset(d)
        self.watch_stop(d)
        self.watch_tyres(d)
        self.watch_missed(d)
        self.watch_driving(d)
        self.watch_pit_entry(d)

    def watch_reset(self, d):
        """GT7 put the car back on the track: it jumps and stands still. Not a stop, and not a lap to learn from."""
        here, before = (self.now, _f(d, "world_x"), _f(d, "world_z")), self.last_at
        self.last_at = here
        if before and not self.in_stop and here[0] - before[0] < 1.0 and _f(d, "speed_kmh") < STOP_KMH and math.dist(here[1:], before[1:]) > RESET_M:
            self.reset_at, self.put_back, self.lap_clean = self.now, True, False
            self.still_since = None
            self.watch.clear()

    @property
    def stop_places(self) -> bool:
        """Places won or lost right now are down to a pit stop."""
        return self.in_stop or (self.stop_end is not None and self.now - self.stop_end < PIT_EXIT_S)

    @property
    def standing(self) -> bool:
        """Standing still, and it isn't known yet whether that is a pit stop."""
        return self.still_since is not None and self.lap > 1 and not self.put_back and not self.stop_places

    def start_race(self, d, lap):
        self.lap, self.t0, self.lap_t0 = lap, self.now, self.now
        self.lap_fuel0 = self.fuel
        self.lap_clean = lap == 1
        self.position = int(_f(d, "current_position"))
        self.call("radio_check", R.CHAT, ttl=20)
        if self.wear is None:
            self.call("ask_wear", R.STRATEGY, ttl=60)
        if lap > 1:                    # joined late
            self.said.add("late")

    def end_lap(self, d, new_lap):
        skipped = new_lap != self.lap + 1
        last_ms = _f(d, "last_lap_ms")
        time_s = last_ms / 1000.0 if last_ms > 0 and not skipped else self.now - self.lap_t0
        used = (self.lap_fuel0 - self.fuel) if self.lap_fuel0 is not None else 0.0
        crossed = self.in_stop             # the line is between the pit menu and the box: a stop just after the line
        stopped = self.lap_stopped and not crossed
        late, self.late_stop = self.late_stop, False
        rec = {"lap": self.lap, "time_s": time_s, "fuel_start": self.lap_fuel0 or 0.0, "fuel_used": max(0.0, used),
               "compound": self.compound, "age": self.age, "stint": self.stops, "first": self.lap == 1,
               "pit": stopped or not self.lap_clean, "out": self.after_stop}
        if not skipped:
            self.live_laps.append(rec)
            if stopped:
                self.time_stop(rec, late)
        if self.fuel_on is None and not stopped and not skipped and self.lap_fuel0 is not None:
            self.fuel_on = used >= FUEL_OFF_BELOW
            self.after_fuel_known()
        lap_samples, self.samples = self.samples, []
        if lap_samples:
            self.lap_len = max(self.lap_len, max(s["track_position"] for s in lap_samples))
        clean = M.usable(rec) and not skipped
        due = self.box_lap is not None and self.lap >= self.box_lap and not stopped
        finished_lap = self.lap
        self.after_stop = stopped and not late
        # a stop just after the line was on fresh tyres for this whole lap
        self.before_boxing = None
        self.age = 0 if (stopped and not late) else self.age + (new_lap - self.lap)
        self.lap, self.lap_t0 = new_lap, self.now
        self.lap_fuel0 = self.fuel
        self.lap_clean, self.lap_stopped = not skipped, crossed
        if crossed:
            self.age, self.late_stop, rec["inlap"] = 0, True, True
        for k in ("box_next", "box_now", "box_remind"):
            self.radio.cancel(k)

        if self.check_finish(rec):
            return
        self.milestones()
        if due:
            self.miss_check = self.box_lap
        elif finished_lap >= 1 and not crossed:
            self.replan(announce=True)
        if not due and not crossed:
            self.fuel_checks(rec)
            self.box_calls()
            self.price_stops()
        if self.saving is not None:
            self.save_laps.add(self.lap)
        self.stint_talk(rec, clean)
        if clean:
            self.lap_feedback(rec, lap_samples)
        self.driving_calls()

    def after_fuel_known(self):
        if not self.fuel_on and self.wear is False:
            self.call("both_off", R.STRATEGY, ttl=60)
        elif not self.fuel_on:
            self.call("fuel_off", R.INFO, ttl=60)

    def check_finish(self, rec) -> bool:
        over = False
        if self.timed():
            over = self.lap_t0 - self.t0 >= self.setup.minutes * 60.0
        elif self.total > 0:
            over = self.lap > self.total
        if not over:
            return False
        self.finished = True
        self.radio.clear()
        self.call("flag", R.PIT, ttl=30)
        self.debrief = self.make_debrief()
        return True

    def milestones(self):
        if self.timed():
            gone, T = self.lap_t0 - self.t0, self.setup.minutes * 60.0
            if gone >= T / 2 and "half" not in self.said:
                self.said.add("half")
                self.call("halfway", R.INFO, ttl=20)
            lap_s = (self.live_laps[-1]["time_s"] if self.live_laps else 0.0)
            if lap_s and T - gone <= lap_s and "last" not in self.said:
                self.said.add("last")
                self.call("last", R.PIT, ttl=30)
            return
        left = self.laps_left()
        if left is None:
            return
        if left == 1:
            self.call("last", R.PIT, ttl=30)
        elif left == 5 and self.total > 6:
            self.call("five", R.INFO, ttl=20)
        elif self.total >= 6 and self.lap == self.total // 2 + 1:
            self.call("halfway", R.INFO, ttl=20)

    def fuel_checks(self, rec):
        if not self.fuel_on:
            return
        fpl, left = self.fuel_per_lap(), self.laps_left()
        if fpl <= 0 or left is None:
            return
        if self.plan is None and self.saving is None and self.strategy_needed():
            # no plan: don't guess at saving, but never let the tank run out in silence
            if self.fuel < fpl * DRY_LAPS and self.fuel < fpl * left:
                self.box_lap = self.lap
                self.call("dry", R.URGENT, "box_now", ttl=30)
            return
        cover = left if self.box_lap is None else max(0, self.box_lap - self.lap + 1)
        if cover <= 0:
            return
        need = fpl * cover
        if self.saving is not None:
            if self.fuel >= need * 1.01:
                self.saving = None
                if left > 1:
                    self.call("save_done", R.STRATEGY, "save", ttl=30)
            else:
                self.saving = self.fuel / cover
                if rec["fuel_used"] <= self.saving * 1.01:
                    self.call("save_ok", R.STRATEGY, "save", ttl=30)
                else:
                    self.call("save_over", R.STRATEGY, "save", ttl=30, used=f"{rec['fuel_used']:.1f}",
                              target=f"{self.saving:.1f}")
            return
        if self.fuel < fpl * 1.05 and left > 1 and (self.box_lap is None or self.box_lap > self.lap):
            self.box_lap = self.lap
            self.call("dry", R.URGENT, "box_now", ttl=30)
        elif self.fuel < need:
            pct = (1.0 - self.fuel / need) * 100.0
            if pct <= SAVE_MAX_PCT:
                self.saving = self.fuel / cover
                self.call("save", R.PIT, "save", ttl=40, how=self.how_to_save(pct), target=f"{self.saving:.1f}")
        elif self.box_lap is None and left >= 3 and self.age % 8 == 2 and self.fuel >= need + fpl and not self.spare_told:
            self.call("fuel_ok", R.CHAT, ttl=20, n=min(left, 5))

    def how_to_save(self, pct) -> str:
        how = ["Short shift."]
        if pct > 3.0:
            turns = self.turns[: 2 if pct <= 7.0 else 3]
            if turns:
                names = " and ".join(str(t) for t in sorted(turns)) if len(turns) < 3 else \
                    ", ".join(str(t) for t in sorted(turns)[:-1]) + f" and {sorted(turns)[-1]}"
                how.append(f"Lift and coast into turn{'s' if len(turns) > 1 else ''} {names}.")
            else:
                how.append("Lift and coast into the big braking zones.")
        return " ".join(how)

    def box_calls(self):
        if self.box_lap is None or self.plan is None or not self.strategy_needed():
            return
        if self.lap == self.box_lap:
            self.radio.cancel("box_now")
            self.radio.cancel("plan")
            self.call("box_now", R.URGENT, "box_now", ttl=25, service=self.service())
            if not self.planned_boxes or self.planned_boxes[-1] != self.lap:
                self.planned_boxes.append(self.lap)
        elif self.lap == self.box_lap - 1:
            text = self.say.say("box_next", service=self.service()) + self.low(self.plan)
            self.raw_call(text, R.PIT, "box_next", ttl=45)

    def watch_pit_entry(self, d):
        if self.box_lap != self.lap or self.lap_stopped or ("remind", self.lap) in self.said:
            return
        pos = _f(d, "track_position")
        if self.lap_len <= 0:
            return
        at = max(0.0, self.pit_entry - 350.0) if self.pit_entry else self.lap_len * REMIND_AT
        if pos >= at:
            self.said.add(("remind", self.lap))
            self.call("box_remind", R.URGENT, "box_remind", ttl=6)

    def watch_missed(self, d):
        if self.miss_check is None:
            return
        if _f(d, "track_position") > 0.25 * (self.lap_len or 1e9) and _f(d, "speed_kmh") > 100:
            self.miss_check = None
            self.pits_lost += (self.costs.get(self.lap - 1) or (0.0, 0.0))[1]
            self.call("missed", R.PIT, ttl=25)
            self.box_lap, self.plan = None, None
            self.replan(announce=False, force=True)
            self.box_calls()
            self.price_stops()

    def watch_stop(self, d):
        speed = _f(d, "speed_kmh")
        hands_off = _f(d, "throttle") <= 0.02 and _f(d, "brake") <= 0.02
        self.watch.feed(self.now, speed, self.fuel, hands_off)
        if self.watch.lane_at == self.now:
            self.pit_lane_at = self.now
        if min(abs(speed - v) for v in (PIT_LANE_KMH, self.learned.get("limiter_kmh", PIT_LANE_KMH))) <= PIT_LANE_TOL_KMH:
            if self.limiter_since is None:
                self.limiter_since = self.now
            if self.now - self.limiter_since >= PIT_LANE_HOLD_S:
                self.pit_lane_at = self.now
        else:
            self.limiter_since = None
        if speed < 90 and self.slow_pos is None:
            self.slow_pos = _f(d, "track_position")
        if speed > 100 and not self.in_stop:
            self.slow_pos = None
        if self.lap <= 1 and self.now - self.t0 < 30:
            return
        if speed < STOP_KMH:
            if self.still_since is None:
                self.still_since, self.stop_fuel = self.now, self.fuel
                self.stop_at = (_f(d, "world_x"), _f(d, "world_z"))
            fuel_up = self.fuel - self.stop_fuel > 0.5
            in_lane = self.pit_lane_at is not None and self.still_since - self.pit_lane_at <= PIT_LANE_TO_BOX_S
            # on the lap it was called in, any steady limiter will do: not every pit lane is 80
            called = self.box_lap is not None and 0 <= self.lap - self.box_lap <= 1 and (
                self.watch.lane is not None or (hands_off and self.now - self.still_since >= STILL_S))
            if not self.in_stop and self.now - self.still_since >= STOP_MIN_S and (fuel_up or (not self.put_back and (in_lane or called))):
                self.pitted(pos=_f(d, "track_position"))
        elif speed > 30:
            was_still, self.still_since, self.put_back = self.still_since, None, False
            if self.in_stop and speed < 100:
                if was_still is not None and self.now - was_still >= STOP_MIN_S:
                    self.to_box = math.dist(self.stop_at, (_f(d, "world_x"), _f(d, "world_z"))) > PIT_MENU_M
                if self.to_box:
                    self.watch.clear()
                    return                # still the same stop
            self.to_box = False
            if self.in_stop:
                self.in_stop, self.stop_end = False, self.now
                self.stop_info = self.watch.result()
                left = self.laps_left()
                if left:
                    self.call("stopped", R.INFO, ttl=20, n=left)
            self.watch.clear()

    def watch_tyres(self, d):
        """New tyres all come at the same temperature. Only counts while standing in a race, so the grid and a reset can't look like it."""
        before, self.four = self.four, [_f(d, k) for k in ("tyre_temp_fl", "tyre_temp_fr", "tyre_temp_rl", "tyre_temp_rr")]
        if before is None or self.still_since is None or self.put_back or min(*before, *self.four) <= 0:
            return
        if max(self.four) - min(self.four) > FRESH_SAME_C or max(before) - min(before) <= FRESH_SAME_C or min(abs(a - b) for a, b in zip(before, self.four)) < FRESH_JUMP_C:
            return
        if not self.in_stop:
            self.pitted(pos=_f(d, "track_position"))
        self.stop_tyres = True
        self.new_tyres()

    def pitted(self, manual=False, pos=None):
        """A stop happened (detected, or the driver said so)."""
        # a stop just after the timing line belongs to the lap that has just ended
        late = self.lap_len > 0 and self.lap > 1 and (
            pos < 0.25 * self.lap_len if pos is not None else self.miss_check is not None)
        counted = self.lap - 1 if late else self.lap
        early = self.box_lap is not None and counted < self.box_lap and self.miss_check is None
        next_compound = self.stop_tyres = self.stop_info = self.targets = None
        if early:
            self.pits_lost += (self.costs.get(counted) or (0.0, 0.0))[0]
        if self.plan and len(self.plan.strategies[0].stints) > 1:
            next_compound = self.plan.strategies[0].stints[1].compound
            self.stop_tyres = self.plan.strategies[0].stints[1].change_tyres
        self.in_stop = not manual
        self.lap_stopped = True
        self.late_stop = late
        if late:
            self.age = 0
            if self.live_laps and self.live_laps[-1]["lap"] == self.lap - 1:
                self.live_laps[-1]["inlap"] = True
        self.stops += 1
        self.actual_boxes.append(counted)
        self.miss_check = None
        if self.slow_pos is not None and self.lap_len and self.slow_pos > self.lap_len * 0.5:
            self.pit_entry = self.slow_pos
        if next_compound:
            self.set_compound(next_compound)
        self.saving = None
        self.box_lap, self.plan, self.pending, self.before_boxing = None, None, None, None
        for k in ("box_next", "box_now", "box_remind", "save", "plan", "position", "driving", "lap"):
            self.radio.cancel(k)
        if early:
            self.call("early", R.STRATEGY, ttl=30)

    def watch_driving(self, d):
        speed, brk, thr = _f(d, "speed_kmh"), _f(d, "brake"), _f(d, "throttle")
        sample = {k: d.get(k) for k in ("track_position", "speed_kmh", "throttle", "brake", "steering", "ang_y",
                                        "world_x", "world_z", "gear", "rpm")}
        sample["track_position"] = _f(d, "track_position")
        sample["t"] = self.now - self.lap_t0
        if not self.samples or sample["t"] - self.samples[-1]["t"] >= 0.095:
            self.samples.append(sample)
        fl, fr = _f(d, "tyre_slip_fl", 1.0), _f(d, "tyre_slip_fr", 1.0)
        rl, rr = _f(d, "tyre_slip_rl", 1.0), _f(d, "tyre_slip_rr", 1.0)
        on = {"lockup": speed > 30 and brk > 0.3 and min(fl, fr) < LOCK_SLIP,
              "spin": speed > 30 and thr > 0.6 and brk < 0.05 and max(rl, rr) > SPIN_SLIP}
        for k, v in on.items():
            if v and not self.streak[k]:
                self.events[k] += 1
                self.counts[k] += 1
            self.streak[k] = v
        self.events["n"] += 1
        if max(_f(d, "tyre_temp_fl"), _f(d, "tyre_temp_fr")) > HOT_C:
            self.events["hotF"] += 1
        if max(_f(d, "tyre_temp_rl"), _f(d, "tyre_temp_rr")) > HOT_C:
            self.events["hotR"] += 1
        self.positions = int(_f(d, "total_positions"))
        self.temps = ((_f(d, "tyre_temp_fl") + _f(d, "tyre_temp_fr")) / 2.0, (_f(d, "tyre_temp_rl") + _f(d, "tyre_temp_rr")) / 2.0)
        pos = int(_f(d, "current_position"))
        if pos > 0 and self.position > 0 and pos != self.position and self.lap > 1 and not self.pitting:
            self.call("gain" if pos < self.position else "lost", R.INFO, "position", ttl=10, p=pos)
        self.position = pos

    def driving_calls(self):
        """Only things that keep happening: two laps in a row."""
        cur, prev = self.events, self.prev_events
        self.prev_events, self.events = cur, {"lockup": 0, "spin": 0, "hotF": 0, "hotR": 0, "n": 0}
        found = None
        for k in ("lockup", "spin"):
            if cur[k] >= EVENTS_PER_LAP and prev[k] >= EVENTS_PER_LAP:
                found = (k, {})
                break
        for k, end in (("hotF", "Front"), ("hotR", "Rear")):
            if not found and cur["n"] and prev["n"] and cur[k] / cur["n"] > 0.25 and prev[k] / prev["n"] > 0.25:
                found = ("hot", {"end": end, "end_l": end.lower()})
        if found and self.lap >= self.cooldown.get(found[0], 0):
            self.cooldown[found[0]] = self.lap + 3
            self.call(found[0], R.COACH, "driving", ttl=40, **found[1])

    def lap_feedback(self, rec, samples):
        t = rec["time_s"]
        pace = [lp["time_s"] for lp in self.live_laps if M.usable(lp) and lp["stint"] == self.stops]
        if self.wear is not False and len(pace) >= 5 and self.laps_left() != 1 and self.lap >= self.cooldown.get("tyres", 0):
            loss = M.median(pace[-3:]) - min(pace)
            m = self.build_model()
            if loss >= TIRE_LOSS_CALL_S and m is not None and m.deg.get(self.compound, 0.0) > 0:
                self.cooldown["tyres"] = self.lap + 5
                self.call("tyres_going", R.STRATEGY, "tyres", ttl=30, loss=tenths(loss))
        best = self.best_s is None or t < self.best_s - 0.001
        if best:
            if self.best_s is not None:
                self.call("purple", R.COACH, "lap", ttl=20)
            self.best_s = t
        turn = None
        if self.corner_fn and samples:
            found = self.corner_fn(samples, self.best_samples or samples)
            if found:
                turn, loss, turns = found
                if turns:
                    self.turns = turns
                if not best and turn and loss >= CORNER_LOSS_S:
                    n, s = self.turn_loss.get(turn, (0, 0.0))
                    self.turn_loss[turn] = (n + 1, s + loss)
                if not best and turn and loss >= CORNER_LOSS_S:
                    self.call("corner", R.COACH, "lap", ttl=20, turn=turn, tenths=tenths(loss))
        if best:
            self.best_samples = samples

    # -- output ---------------------------------------------------------------------------------
    def tick(self, now: float, d: dict | None = None, speaking: bool = False):
        self.now = max(self.now, now)
        return self.radio.next(now, d, speaking)

    def answer(self, question: str) -> str:
        """One of QUESTIONS: always answered, whatever the chattiness."""
        left = self.laps_left()
        if question == "fuel":
            fpl = self.fuel_per_lap()
            if self.fuel_on is False:
                text = "Fuel isn't being used today."
            elif self.fuel_on is None or fpl <= 0:
                text = "Ask me after a full lap, I haven't got a burn rate yet."
            else:
                have = self.fuel / fpl
                text = f"Fuel {self.fuel:.0f}, about {have:.1f} laps."
                if left is not None:
                    text += " Enough to finish." if have >= left else f" {left - have:.1f} laps short without a stop."
        elif question == "laps":
            if left is None:
                text = "I don't know the race length."
            elif self.timed():
                mins = max(0.0, self.setup.minutes * 60.0 - self.elapsed()) / 60.0
                text = f"About {left} laps, {mins:.0f} minutes left."
            else:
                text = f"{left} lap{'s' if left != 1 else ''} to go, counting this one."
        elif question == "box":
            if not self.strategy_needed():
                text = "No stop needed. Just drive."
            elif self.box_lap is not None:
                n = self.box_lap - self.lap
                when = "this lap" if n <= 0 else "next lap" if n == 1 else f"in {n} laps"
                text = f"Box lap {self.box_lap}, that's {when}. {self.service()}".strip()
            elif self.plan is None:
                text = "I haven't got a plan yet."
            else:
                text = "No stop planned."
        elif question in WHAT_IF:
            text = self.what_if(question)
        else:
            text = self.fact(question)
        self.radio.busy_until = min(self.radio.busy_until, self.now)
        self.radio.push(R.Call(text, R.URGENT, "answer", self.now + 15.0, self.now))
        return text

    # -- timing stops, pricing choices ----------------------------------------------------------
    def boxing(self):
        """The driver is coming in this lap, whatever the plan was. Saying it again takes it back."""
        if not self.lap or self.finished or self.in_stop or self.lap_stopped:
            return
        for k in ("box_next", "box_now", "box_remind", "plan", "boxing"):
            self.radio.cancel(k)
        if self.before_boxing:
            (self.box_lap, self.plan), self.before_boxing = self.before_boxing, None
            self.call("boxing_off", R.PIT, "boxing", ttl=10)
            return
        self.before_boxing = (self.box_lap, self.plan)
        fuel_now, left = self.fuel, self.laps_left()
        self.fuel = self.lap_fuel0 if self.lap_fuel0 is not None else self.fuel      # plans count whole laps, from the start of this one
        try:
            self.plan = self.make_plan(first_len=1, sims=0) if left is None or left > 1 else None
        finally:
            self.fuel = fuel_now
        self.box_lap, self.pending = self.lap, None
        self.call("boxing", R.URGENT, "boxing", ttl=15, service=self.service())

    def new_tyres(self):
        """The driver says fresh tyres are on: a stop that wasn't seen, or one that was."""
        if not self.lap or self.finished:
            return
        seen = self.in_stop or self.lap_stopped or (self.actual_boxes and self.lap - self.actual_boxes[-1] <= 1)
        if not seen:
            self.pitted(manual=True)
        self.age = 0
        self.tyre_sets += 1
        self.call("tyres_on", R.PIT, ttl=10)

    def time_stop(self, rec, late):
        """The lap with the stop in it is over: what did it really cost?"""
        info, self.stop_info = self.stop_info, None
        if info is None:
            return
        skip = {rec["lap"], rec["lap"] - 1}
        before = [lp["time_s"] for lp in self.live_laps if M.usable(lp) and lp["lap"] not in skip][-5:]
        lost = None
        if len(before) >= 2:
            pace = M.median(before)
            lost = rec["time_s"] - pace
            if late:                   # the way in was on the lap before
                lost += sum(max(0.0, lp["time_s"] - pace) for lp in self.live_laps if lp["lap"] == rec["lap"] - 1)
            fuel_s = info["added"] / self.pit("refuel_rate") if self.pit("refuel_rate") > 0 else 0.0
            allowed = self.pit("pit_loss_s") + fuel_s + (0.0 if self.stop_tyres is False else self.pit("tyre_change_s"))
            self.stop_log.append((self.actual_boxes[-1] if self.actual_boxes else rec["lap"], lost, allowed))
        got = measure(info, lost, self.stop_tyres)
        if got:
            self.learned = {**self.learned, **got}
            self.measured.append(got)

    def cost_of(self, first_len):
        """Seconds lost by making this stint `first_len` laps, or None if it can't be done or costs a lap."""
        p = self.make_plan(first_len=first_len, sims=0)
        if p is None or self.plan is None or p.strategies[0].laps < self.plan.strategies[0].laps:
            return None
        return max(0.0, p.strategies[0].total_s - self.plan.strategies[0].total_s)

    def price_stops(self):
        """For the debrief: what an early stop this lap, or missing this lap's stop, would cost."""
        left = self.laps_left()
        if self.plan is None or self.box_lap is None or not left:
            return
        if self.box_lap > self.lap:
            self.costs[self.lap] = (self.cost_of(1) or 0.0, 0.0)
        elif left > 2:
            self.costs[self.lap] = (0.0, self.cost_of(2) or 0.0)

    def stint_talk(self, rec, clean):
        """A lap time to aim for, then how it is going."""
        left = self.laps_left()
        if self.plan is None or self.saving is not None or not left or not (self.fuel_on or self.wear is not False):
            return
        if self.targets is None:
            st = self.plan.strategies[0].stints[0]
            if self.plan.confidence in ("low", "none") or st.laps < 4:
                return
            times = [float(t) for t in st.lap_times]
            self.targets = {self.lap + i: t for i, t in enumerate(times)}
            going = self.wear is not False and times[-1] - times[0] >= LONG_STINT_LOSS_S
            self.call("target_long" if going else "target_push", R.INFO, "target", ttl=40,
                      t=lap_words(sum(times) / len(times)))
            return
        diffs = self.target_diffs()
        if clean and rec["lap"] in self.targets and len(diffs) % 5 == 3 and self.lap != self.box_lap:
            d = M.median(diffs[-3:])
            if abs(d) < PACE_BAND_S:
                self.call("pace_on", R.INFO, "target", ttl=20)
            else:
                key = "pace_down" if d > 0 else "pace_up"
                text = self.say.say(key, d=tenths(abs(d)))
                self.raw_call(text[0].upper() + text[1:], R.INFO, "target", ttl=20)

    def target_diffs(self) -> list:
        return [lp["time_s"] - self.targets[lp["lap"]] for lp in self.live_laps
                if self.targets and M.usable(lp) and lp["lap"] in self.targets]

    # -- questions ------------------------------------------------------------------------------
    def what_if(self, kind) -> str:
        """The planner's answer to "what if I ...", in seconds against the best plan from here."""
        left = self.laps_left()
        if not self.lap or self.finished or left is None:
            return "Ask me once we're racing."
        if left <= 1:
            return "It's the last lap. Stay out."
        fuel_now = self.fuel
        if self.lap_fuel0 is not None and not self.lap_stopped:
            self.fuel = self.lap_fuel0          # plans count whole laps, from the start of this one
        try:
            return self._what_if(kind, left)
        finally:
            self.fuel = fuel_now

    def _what_if(self, kind, left) -> str:
        best = self.make_plan(sims=0)
        if best is None:
            return "I haven't got the numbers yet. Give me a couple of laps."
        n = WHAT_IF[kind]
        if kind == "box_now":
            first, lead = 1, "Boxing now"
        elif kind == "stay_out":
            first, lead = left, "Staying out"
            if self.stops < self.setup.mandatory_stops or not set(self.setup.required) <= self.used:
                return "No. The rules still need a stop from us."
        else:
            box = self.box_lap or self.next_box(best)
            if box is None:
                return "No stop planned, so there's nothing to stretch."
            first, lead = min(left, max(1, box - self.lap + 1) + n), f"{n} more lap{'s' if n > 1 else ''}"
        if self.fuel_on and first > 1:
            fpl = self.fuel_per_lap()
            short = (1.0 - self.fuel / (fpl * first)) * 100.0 if fpl > 0 else 0.0
            if short > SAVE_MAX_PCT:
                have = int(self.fuel / fpl)
                return f"No. We've got fuel for {have} lap{'s' if have != 1 else ''}, counting this one."
            if short > 0:
                return f"Only if you save {math.ceil(short)} percent on fuel."
        plan = self.make_plan(first_len=first, sims=0)
        if plan is None:
            return "Only just. You'd come in with next to nothing in the tank."
        a, b = plan.strategies[0], best.strategies[0]
        lost = a.total_s - b.total_s
        if a.laps < b.laps:
            text = f"{lead} costs us a lap."
        elif lost < 0.5:
            text = f"{lead} is fine, there's no real time in it."
        else:
            text = f"{lead} costs {seconds_words(lost)}."
        if kind == "box_now":
            text = f"{text} {self.service(plan)}".strip()
        if plan.confidence in ("low", "none"):
            text += " " + self.say.say("low")
        return text

    def fact(self, question) -> str:
        done = [lp for lp in self.live_laps if lp["time_s"] > 0]
        if question == "last":
            if not done:
                return "No full lap yet."
            t = done[-1]["time_s"]
            off = t - self.best_s if self.best_s is not None else None
            return f"Last lap {lap_words(t)}" + ("." if off is None else ", that's your best." if off < 0.05
                                                 else f", {tenths(off)} off your best.")
        if question == "best":
            if self.best_s is None:
                return "No clean lap yet."
            lap = next(lp["lap"] for lp in done if abs(lp["time_s"] - self.best_s) < 1e-9)
            return f"Best is {lap_words(self.best_s)}, on lap {lap}."
        if question == "position":
            if self.position <= 0:
                return "The game isn't sending me your position."
            return f"P{self.position}" + (f" of {self.positions}." if self.positions > 0 else ".")
        if question == "tyres":
            text = f"Fronts {self.temps[0]:.0f} degrees, rears {self.temps[1]:.0f}." if self.temps else ""
            text += f" They've done {self.age} lap{'s' if self.age != 1 else ''}."
            if self.wear is False:
                text += " Wear is off."
            return text.strip()
        if question == "pace":
            diffs = self.target_diffs()
            if not diffs:
                return "No target yet. I need more clean laps."
            d = M.median(diffs[-3:])
            return "Right on plan." if abs(d) < PACE_BAND_S else \
                f"{tenths(abs(d)).capitalize()} a lap {'down' if d > 0 else 'up'} on plan."
        if question == "practice":
            return self.practice()[0]
        return "Say again?"

    def practice(self) -> list:
        laps = self.history + self.live_laps
        comps = sorted({self.compound, *self.setup.required, *(lp["compound"] for lp in laps)})
        longest = {}
        for s in (self.plan.strategies[0].stints if self.plan else ()):
            longest[s.compound] = max(longest.get(s.compound, 0), s.laps)
        return practice_plan(laps, comps, self.wear is not False, longest, bool(self.learned))

    def make_debrief(self) -> str:
        laps = self.live_laps
        clean = [lp for lp in laps if M.usable(lp)]
        out = [f"Race debrief: {len(laps)} lap{'s' if len(laps) != 1 else ''} recorded."]
        good, lost = [], []
        slow, slow_s, saving_s = [], 0.0, 0.0
        if clean:
            best = min(clean, key=lambda lp: lp["time_s"])
            avg = sum(lp["time_s"] for lp in clean) / len(clean)
            sd = math.sqrt(sum((lp["time_s"] - avg) ** 2 for lp in clean) / len(clean))
            out.append(f"Best lap {best['time_s']:.3f}s (lap {best['lap']}), average clean lap {avg:.3f}s, "
                       f"spread {sd:.2f}s." if len(clean) > 1 else f"Best lap {best['time_s']:.3f}s (lap {best['lap']}).")
            if sd < 0.5 and len(clean) > 2:
                good.append(f"Consistent: clean laps within {sd:.2f}s of each other.")
            over = self.over_expected(clean)
            slow = [lp for lp, x in zip(clean, over) if x > 1.0 and lp["lap"] not in self.save_laps]
            slow_s = sum(x for lp, x in zip(clean, over) if lp in slow)
            saving_s = max(0.0, sum(x for lp, x in zip(clean, over) if lp["lap"] in self.save_laps))
            if slow:
                lost.append(f"Slow laps: {', '.join(str(lp['lap']) for lp in slow[:6])}, "
                            f"{slow_s:.1f}s in all.")
        for k, label in (("lockup", "front lock-ups"), ("spin", "wheelspin moments")):
            if self.counts[k] > max(3, len(laps)):
                lost.append(f"{self.counts[k]} {label}.")
        if self.fuel_on:
            out.append(f"Fuel: {self.fuel_per_lap():.2f} a lap.")
        planned = ", ".join(map(str, self.planned_boxes)) or "none"
        actual = ", ".join(map(str, self.actual_boxes)) or "none"
        if self.planned_boxes or self.actual_boxes:
            out.append(f"Stops: planned on lap {planned}; made on lap {actual}.")
            if self.planned_boxes == self.actual_boxes:
                good.append("Every stop was on the planned lap.")
        for lap, took, allowed in self.stop_log:
            out.append(f"Stop on lap {lap} cost {took:.1f}s, the plan allowed {allowed:.1f}s.")
        if self.pits_lost >= 0.5:
            lost.append(f"About {self.pits_lost:.1f}s from stopping off the plan.")
        if saving_s >= 0.5:
            lost.append(f"About {saving_s:.1f}s saving fuel.")
        out.append("Went well: " + (" ".join(good) or "nothing stood out."))
        out.append("Cost time: " + (" ".join(lost) or "nothing stood out."))
        out.append("Fix next race: " + self.one_fix(slow, slow_s, saving_s))
        return "\n".join(out)

    def over_expected(self, clean) -> list:
        """Seconds each lap was slower than its tyres and fuel explain, so worn tyres don't count as mistakes."""
        m = M.fit([lp for lp in self.live_laps if lp["lap"] not in self.save_laps], tyre_wear=self.wear is not False)
        med = M.median([lp["time_s"] for lp in clean])
        return [lp["time_s"] - (m.predict(lp["compound"], lp["age"], lp["fuel_start"] - lp["fuel_used"] / 2.0)
                                if lp["compound"] in m.base else med) for lp in clean]

    def one_fix(self, slow, slow_s, saving_s) -> str:
        """The single thing that cost most."""
        turn, (n, turn_s) = max(self.turn_loss.items(), key=lambda kv: (kv[1][1], -kv[0]), default=(0, (0, 0.0)))
        found = [(self.pits_lost, f"box on the lap I call. Going off the plan cost about {self.pits_lost:.1f}s."),
                 (saving_s, f"put a little more fuel in at the stop. Saving it cost about {saving_s:.1f}s."),
                 (slow_s, f"cut the big mistakes. {len(slow)} slow lap{'s' if len(slow) != 1 else ''} cost {slow_s:.1f}s."),
                 (turn_s, f"turn {turn}. It cost about {turn_s:.1f}s over {n} lap{'s' if n != 1 else ''}.")]
        cost, text = max(found, key=lambda x: x[0])
        if cost >= 0.5:
            return text
        k = max(("lockup", "spin"), key=self.counts.get)
        if self.counts[k] > max(3, len(self.live_laps)):
            return "brake a touch earlier, the fronts keep locking." if k == "lockup" else "easier on the throttle, the rears keep spinning."
        return "nothing big. Do that again."
