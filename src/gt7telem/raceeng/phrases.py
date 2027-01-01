"""What the engineer says. Each key has several wordings, used in turn so it doesn't sound like a recording.

Original wording for TRACE. Kotlin reads the same table (tools/gen_raceeng_kotlin.py).
"""

PHRASES = {
    "radio_check": ["Radio check. I'm with you.", "Okay, radio's good. I'm with you.", "Loud and clear. Let's go racing."],
    "ask_wear": ["Is tyre wear on today?", "Quick one. Tyre wear on?"],
    "wear_on": ["Copy, tyre wear's on.", "Understood, I'll watch the tyres."],
    "wear_off": ["Copy, no tyre wear.", "Understood, tyres won't wear."],
    "both_off": ["No fuel or tyre worries today, just drive."],
    "fuel_off": ["Fuel's not being used, so forget about it."],
    "fuel_ok": ["Okay, fuel's good. Push for {n} laps.", "Fuel is fine. You've got {n} laps to push.",
                "Good on fuel. Push for the next {n}."],
    "plan": ["Plan is {stops}. First stop lap {lap}.", "We're on a {stops}, box lap {lap}."],
    "plan_none": ["Plan is no stops. Bring it home.", "No stop needed. Keep it tidy."],
    "replan": ["Change of plan. Box lap {lap} now.", "New numbers. We'll box on lap {lap}."],
    "replan_none": ["Change of plan. No more stops.", "New numbers. We stay out to the end."],
    "box_next": ["Box next lap. {service}", "Next time by, box. {service}", "Heads up, box at the end of next lap. {service}"],
    "box_now": ["Box, box. Box this lap. {service}", "Box this lap, box, box. {service}", "Box, box. In this lap. {service}"],
    "box_remind": ["Box, box. Pit entry coming.", "Box now, box.", "Don't miss it. Box, box."],
    "missed": ["You've stayed out. I'm replanning.", "Okay, we missed that one. Working on a new plan."],
    "early": ["Copy, early stop. Replanning.", "Okay, you're in early. New plan coming."],
    "stopped": ["Good stop. {n} laps to go.", "Out you go. {n} to run."],
    "tyres_on": ["Copy, new tyres on.", "Got it, fresh tyres."],
    "boxing": ["Copy, box this lap. {service}", "Understood, in this lap. {service}"],
    "boxing_off": ["Copy, staying out.", "Okay, no stop this lap."],
    "dry": ["You won't make it on this fuel. Box this lap.", "Fuel critical. Box, box."],
    "save": ["We're short on fuel. {how} Target {target} a lap.", "Need to save. {how} {target} a lap is the number."],
    "save_ok": ["On target. Keep that up.", "That's the number. Good saving.", "Fuel saving's working."],
    "save_over": ["Still over, {used} against {target}. Lift a bit earlier.", "Bit more. {used} used, {target} needed."],
    "save_done": ["Fuel's back in hand. Race it.", "Saving done. You can push again."],
    "tyres_going": ["Tyres are going off, about {loss} a lap now.", "Pace is dropping, {loss} down on your best."],
    "hot": ["{end} tyres are running hot. Ease off the slides.", "Watch the {end_l} temps, they keep overheating."],
    "lockup": ["You keep locking the fronts. Brake a touch earlier.", "Front lock-ups again. Softer on the pedal."],
    "spin": ["Rears keep spinning. Gentle on the exit.", "Too much wheelspin. Feed the throttle in."],
    "purple": ["Purple lap.", "That's your best. Purple.", "Purple. Lovely lap."],
    "corner": ["Losing {tenths} into turn {turn}.", "Turn {turn} is costing {tenths}.", "{tenths} going into turn {turn}."],
    "gain": ["Position up. P{p}.", "Nice move, P{p}."],
    "lost": ["Lost a place. P{p}.", "You're P{p} now."],
    "halfway": ["That's halfway.", "Halfway there. Keep the rhythm."],
    "five": ["Five laps to go.", "Five to go, keep it clean."],
    "last": ["Last lap. Bring it home.", "Final lap, one more good one."],
    "flag": ["Chequered flag. Good job. Cool it down.", "That's the flag. Nice work, cool down lap now."],
    "target_push": ["Target {t} this stint. You can push.", "The number this stint is {t}. Go for it."],
    "target_long": ["Target {t} this stint. It's a long one, look after the tyres.",
                    "The number is {t}. Long stint, be kind to the tyres."],
    "pace_up": ["{d} a lap up on plan. Nice.", "You're {d} a lap quicker than plan."],
    "pace_down": ["{d} a lap down on plan.", "We're {d} a lap off the plan."],
    "pace_on": ["Right on plan.", "Right where we want it."],
    "low": ["Low confidence on that, not much data yet."],
}


class Phraser:
    def __init__(self, table=None):
        self.table = table or PHRASES
        self.used: dict[str, int] = {}

    def say(self, key: str, **kw) -> str:
        i = self.used.get(key, 0)
        self.used[key] = i + 1
        lines = self.table[key]
        return lines[i % len(lines)].format(**kw).strip()
