package app.trace.telemetry.raceeng

/** raceeng/live.py: watches the race, keeps a plan, decides what to say. Feed it snapshots with a monotonic time. */
data class Setup(
    val laps: Int = 0, val minutes: Double = 0.0, val tyreWear: Boolean? = null, val compound: String = "Medium",
    val pitLossS: Double = 20.0, val refuelRate: Double = 10.0, val tyreChangeS: Double = 4.0,
    val mandatoryStops: Int = 0, val required: List<String> = emptyList(), val chattiness: String = "normal",
)

/** (turn that cost most or null, seconds lost there, turns ordered by speed scrubbed off) */
class CornerNote(val turn: Int?, val lossS: Double, val turns: List<Int>)

typealias CornerFn = (List<Map<String, Any?>>, List<Map<String, Any?>>) -> CornerNote?

private class Events(var lockup: Int = 0, var spin: Int = 0, var hotF: Int = 0, var hotR: Int = 0, var n: Int = 0)

private const val STOP_KMH = 5.0
private const val STOP_MIN_S = 2.0
private const val PIT_LANE_KMH = 80.0
private const val PIT_LANE_TOL_KMH = 2.0
private const val PIT_LANE_HOLD_S = 2.0
private const val PIT_LANE_TO_BOX_S = 5.0
private const val FRESH_SAME_C = 0.5     // a new set: all four at one temperature,
private const val FRESH_JUMP_C = 3.0     // from one look to the next
private const val PIT_MENU_M = 100.0     // leaving a stop from this far away: GT7 showed the pit menu and is still driving you to the box
private const val RESET_M = 40.0         // the car jumps this far and is standing: GT7 put it back on the track
private const val STILL_S = 4.0          // called in, and standing this long with no pedal down: that is the stop
private const val REWIND_S = 1.0
private const val HYSTERESIS_S = 2.0
private const val CONFIRM_LAPS = 2
private const val SAVE_MAX_PCT = 12.0
private const val REMIND_AT = 0.65
private const val LOCK_SLIP = 0.80
private const val SPIN_SLIP = 1.12
private const val HOT_C = 100.0
private const val EVENTS_PER_LAP = 2
private const val SAVE_NOT_STOP = 0.04          // short by less than this at the flag: saving it beats a stop
private const val PIT_EXIT_S = 15.0             // places still settle this long after leaving the box
private const val DRY_LAPS = 2.05
private const val CORNER_LOSS_S = 0.2
private const val TIRE_LOSS_CALL_S = 0.4
private const val LONG_STINT_LOSS_S = 1.0
private const val PACE_BAND_S = 0.15

class LiveEngineer(
    setup: Setup = Setup(), var history: List<Lap> = emptyList(), private val cornerFn: CornerFn? = null,
) {
    /** The race rules; the controller swaps them when the planner saves something. */
    var setup: Setup = setup
        internal set
    val radio = Radio(setup.chattiness)
    val say = Phraser()

    /** Pits.typical(): measured stops, used instead of the typed settings. */
    var learned: Map<String, Double> = emptyMap()
    /** New measurements for whoever stores them. */
    val measured = ArrayList<Map<String, Double>>()

    var now = 0.0
    private var t0: Double? = null
    var lap = 0
        private set
    var total = setup.laps
        private set
    var finished = false
    private var beforeBoxing: Pair<Int?, Plan?>? = null
        private set
    var debrief = ""
        internal set
    var fuel = 0.0
        private set
    var capacity = 100.0
        private set
    var fuelOn: Boolean? = null
        private set
    var wear: Boolean? = setup.tyreWear
        private set
    var compound = setup.compound
        private set
    var age = 0
        private set
    val used = linkedSetOf(setup.compound)
    var stops = 0
        private set
    val liveLaps = ArrayList<Lap>()
    private var lapFuel0: Double? = null
    private var lapT0 = 0.0
    private var lapClean = true
    private var lapStopped = false
    private var afterStop = false
    private var samples = ArrayList<Map<String, Any?>>()
    private var bestS: Double? = null
    var bestSamples: List<Map<String, Any?>>? = null; private set
    private var turns: List<Int> = emptyList()
    private var lapLen = 0.0
    private var pitEntry: Double? = null
    private var slowPos: Double? = null
    var plan: Plan? = null
        private set
    var boxLap: Int? = null
        private set
    private val plannedBoxes = ArrayList<Int>()
    val actualBoxes = ArrayList<Int>()
    private var pending: Pair<Int, Int>? = null
    private val said = HashSet<String>()
    var saving: Double? = null
        private set
    private var stillSince: Double? = null
    private var lastAt: Triple<Double, Double, Double>? = null
    /** When GT7 last put the car back on the track. */
    var resetAt: Double? = null
        private set
    private var putBack = false                // standing because of that, not in the box
    private var missCheck: Int? = null
    var lateStop = false
        private set
    var stopFuel = 0.0
        private set
    private var limiterSince: Double? = null
    private var pitLaneAt: Double? = null
    private var rewindSince: Double? = null
    private var watch = StopWatch()
    private var stopInfo: StopWatch.Stop? = null
    var stopTyres: Boolean? = null
        private set
    private val stopLog = ArrayList<Triple<Int, Double, Double>>()       // lap, seconds lost, seconds the plan allowed
    private val costs = HashMap<Int, Pair<Double, Double>>()             // lap -> stopping early on it, missing its stop
    private var pitsLost = 0.0
    val saveLaps = HashSet<Int>()
    private val turnLoss = HashMap<Int, Pair<Int, Double>>()
    private var targets: Map<Int, Double>? = null
    private var positions = 0
    private var temps: Pair<Double, Double>? = null
    var inStop = false
    private var toBox = false
    private var stopX = 0.0
    private var stopZ = 0.0
        private set
    private var stopEnd: Double? = null          // when the car last left the box
    var spareTold = false                        // already said there is fuel to spare
    private var position = 0
    private var events = Events()
    private var prevEvents = Events()
    private var streakLockup = false
    private var streakSpin = false
    private val cooldown = HashMap<String, Int>()
    private var lockups = 0
    private var spins = 0
    private var pausedSince: Double? = null
    private var maskLoadingSince: Double? = null

    fun reset() {
        radio.clear()
        now = 0.0; t0 = null; lap = 0; total = setup.laps; counted = false; finished = false; debrief = ""
        fuel = 0.0; capacity = 100.0; fuelOn = null; wear = setup.tyreWear; compound = setup.compound; age = 0
        used.clear(); used.add(setup.compound); stops = 0; liveLaps.clear(); lapFuel0 = null; lapT0 = 0.0
        lapClean = true; lapStopped = false; afterStop = false; samples = ArrayList(); bestS = null; bestSamples = null
        turns = emptyList(); lapLen = 0.0; pitEntry = null; slowPos = null; plan = null; boxLap = null
        plannedBoxes.clear(); actualBoxes.clear(); pending = null; said.clear(); saving = null; stillSince = null; lastAt = null; resetAt = null; putBack = false
        four = null; beforeBoxing = null; missCheck = null; lateStop = false; stopFuel = 0.0; limiterSince = null; pitLaneAt = null; rewindSince = null; watch = StopWatch(); stopInfo = null; stopTyres = null
        stopLog.clear(); costs.clear(); pitsLost = 0.0; saveLaps.clear(); turnLoss.clear(); targets = null; positions = 0; temps = null
        inStop = false; toBox = false; stopEnd = null; spareTold = false; position = 0
        events = Events(); prevEvents = Events(); streakLockup = false; streakSpin = false; cooldown.clear()
        lockups = 0; spins = 0; pausedSince = null; maskLoadingSince = null
    }

    private fun f(d: Map<String, Any?>, k: String, default: Double = 0.0): Double {
        val v = when (val x = d[k]) {
            is Number -> x.toDouble()
            is Boolean -> if (x) 1.0 else 0.0
            is String -> x.trim().toDoubleOrNull() ?: return default
            else -> return default
        }
        return if (v.isFinite()) v else default
    }

    private fun call(phrase: String, priority: Int, key: String = "", ttl: Double = 12.0, vararg kw: Pair<String, Any>) {
        val text = say.say(phrase, *kw)
        radio.push(Call(text, priority, key.ifEmpty { phrase }, now + ttl, now))
    }

    fun rawCall(text: String, priority: Int, key: String, ttl: Double = 12.0) =
        radio.push(Call(text, priority, key, now + ttl, now))

    /** In the box or just out of it: places change because of the stop, not the driving. */
    val pitting: Boolean get() = stopPlaces || standing

    /** Places won or lost right now are down to a pit stop. */
    val stopPlaces: Boolean get() = inStop || (stopEnd?.let { now - it < PIT_EXIT_S } ?: false)

    /** Standing still, and it isn't known yet whether that is a pit stop. */
    val standing: Boolean get() = stillSince != null && lap > 1 && !putBack && !stopPlaces

    /** " Low confidence ...", once a race: the numbers are always thin early on. */
    private fun low(p: Plan?): String {
        if (p == null || (p.confidence != "low" && p.confidence != "none") || "low" in said) return ""
        said.add("low")
        return " " + say.say("low")
    }

    fun strategyNeeded() = fuelOn == true || wear != false || setup.mandatoryStops > 0
    /** GT7 says how many laps: the minutes are left over from another race. */
    private var counted = false
    fun timed() = setup.minutes > 0 && !counted
    fun elapsed() = t0?.let { now - it } ?: 0.0

    private fun burnsOf(laps: List<Lap>) =
        laps.filter { !it.pit && !it.outLap && it.fuelUsed >= Fit.FUEL_OFF_BELOW }.map { it.fuelUsed }

    fun fuelPerLap(): Double {
        val burns = burnsOf(liveLaps).takeLast(5)
        if (burns.isNotEmpty()) return Py.median(burns)
        val old = burnsOf(history)
        return if (old.isEmpty()) 0.0 else Py.median(old)
    }

    /** Laps still to run including the current one; null if unknown. */
    fun lapsLeft(): Int? {
        if (timed()) {
            var clean = liveLaps.filter { it.usable() }.map { it.timeS }.takeLast(5)
            if (clean.isEmpty()) clean = history.filter { it.usable() }.map { it.timeS }
            if (clean.isEmpty()) return null
            val left = setup.minutes * 60.0 - (lapT0 - (t0 ?: 0.0))
            return maxOf(1, Math.ceil(left / Py.median(clean)).toInt())
        }
        if (total <= 0 || lap <= 0) return null
        return maxOf(0, total - lap + 1)
    }

    fun buildModel(): Model? {
        val m = Fit.fit(history + liveLaps, tyreWear = wear != false, fuelOn = fuelOn)
        var times = liveLaps.filter { it.usable() }.map { it.timeS }
        val fpl = if (fuelOn != false) fuelPerLap() else 0.0
        if (compound !in m.compounds) {
            if (times.isEmpty()) times = liveLaps.filter { !it.pit && !it.outLap }.map { it.timeS }
            if (times.isEmpty() && m.compounds.isEmpty()) return null
            val pace = if (times.isNotEmpty()) Py.median(times.takeLast(5)) else Py.median(m.base.values.toList())
            m.compounds = (m.compounds + compound).sorted()
            m.base[compound] = pace
            m.deg[compound] = 0.0
            m.nLaps[compound] = times.size
            m.maxAge[compound] = age
            m.names = m.compounds.map { "base:$it" }
            m.cov = Array(m.names.size) { i -> DoubleArray(m.names.size) { j -> if (i == j) 0.25 else 0.0 } }
            for (c in m.compounds) m.deg[c] = 0.0
            m.fuelCoef = 0.0
            m.sigma = maxOf(m.sigma, 0.5)
        }
        for (c in setup.required) {            // must be used but never recorded: assume this car's pace, and say it's rough
            if (c in m.compounds || c in used) continue
            m.compounds = (m.compounds + c).sorted()
            m.base[c] = m.base.getValue(compound)
            m.deg[c] = m.deg.getValue(compound)
            m.nLaps[c] = 0
            m.maxAge[c] = 0
            m.notes.add("No laps on $c yet: assumed to run like $compound.")
        }
        m.fuelPerLap = fpl
        return m
    }

    /** Fuel on board as the planner should see it: once the tank reaches the flag with a small margin, dipping into the
     *  reserve beats an extra stop. */
    private fun planningFuel(left: Int): Double {
        val fpl = fuelPerLap()
        if (fuelOn != true || fpl <= 0) return fuel
        val full = Rules().reserveLaps
        if (fpl * left * (1.0 - SAVE_NOT_STOP) <= fuel && fuel < fpl * (left + full)) return fpl * (left + full)   // short: fuelChecks asks for the saving
        return fuel
    }

    private fun pit(key: String) = learned[key] ?: when (key) {
        Pits.LOSS -> setup.pitLossS
        Pits.RATE -> setup.refuelRate
        else -> setup.tyreChangeS
    }

    private fun rules(left: Int) = Rules(
        laps = if (timed()) 0 else left, minutes = setup.minutes, pitLossS = pit(Pits.LOSS),
        refuelRate = pit(Pits.RATE), tyreChangeS = pit(Pits.TYRE), mandatoryStops = setup.mandatoryStops,
        required = setup.required, capacity = capacity, startFuel = planningFuel(left))

    private fun state(firstLen: Int) = State(
        compound = compound, age = age, used = used.toList(), stops = stops,
        elapsedS = if (timed()) maxOf(0.0, lapT0 - (t0 ?: 0.0)) else 0.0, firstLen = firstLen)

    private fun makePlan(firstLen: Int = 0, sims: Int = 300): Plan? {
        val left = lapsLeft()
        val m = buildModel()
        if (m == null || left == null || left == 0) return null
        if (wear == false) for (c in m.deg.keys.toList()) m.deg[c] = 0.0
        val p = Planner.plan(m, rules(left), state(firstLen), sims = sims)
        return if (p.ok) p else null
    }

    private fun nextBox(p: Plan): Int? {
        val s = p.strategies[0]
        return if (s.stints.size > 1) lap - 1 + s.stints[0].laps else null
    }

    private fun reachable(box: Int?): Boolean {
        if (fuelOn != true || box == null) return true
        return fuel >= fuelPerLap() * (box - lap + 1) * 0.99
    }

    private fun replan(announce: Boolean = true, force: Boolean = false) {
        if (!strategyNeeded() || finished) return
        val new = makePlan() ?: return
        val box = nextBox(new)
        if (plan == null) {
            plan = new
            boxLap = box
            if (announce) announcePlan(new, box)
            return
        }
        if (box == boxLap) {
            plan = new
            pending = null
            return
        }
        val current = boxLap
        val gone = current != null && current < lap
        val impossible = !reachable(current) || (current == null && !canFinish())
        if (!(force || gone || impossible)) {
            val keepLen = if (current == null) lapsLeft() else current - lap + 1
            val kept = if (keepLen != null && keepLen > 0) makePlan(firstLen = keepLen, sims = 0) else null
            if (kept != null) {
                val a = kept.strategies[0]
                val b = new.strategies[0]
                val margin = maxOf(HYSTERESIS_S, 0.5 * sigma() * Math.sqrt(maxOf(1, b.laps).toDouble()))
                if (a.laps >= b.laps && a.totalS - b.totalS < margin) {
                    plan = kept
                    pending = null
                    return
                }
                val p = pending
                val count = if (p != null && Math.abs(p.first - (box ?: 0)) <= 1) p.second + 1 else 1
                pending = (box ?: 0) to count
                if (count < CONFIRM_LAPS) return
            }
        }
        val changedBy = Math.abs((box ?: 0) - (boxLap ?: 0))
        plan = new
        boxLap = box
        pending = null
        if (announce && changedBy != 0) {
            radio.cancel("box_next")
            if (box == null) call("replan_none", Priority.STRATEGY, "plan", 40.0)
            else if (box > lap + 1) call("replan", Priority.STRATEGY, "plan", 40.0, "lap" to box)
        }
    }

    private fun sigma() = buildModel()?.sigma ?: 0.5

    private fun canFinish(): Boolean {
        val left = lapsLeft()
        return fuelOn != true || left == null || fuel >= fuelPerLap() * left
    }

    private fun announcePlan(p: Plan, box: Int?) {
        val text = if (box == null) say.say("plan_none")
        else say.say("plan", "stops" to stopsWord(p.strategies[0].stops), "lap" to box)
        rawCall(text + low(p), Priority.STRATEGY, "plan", 60.0)
    }

    /** "Fuel to 62, mediums." for the next stop. */
    fun service(other: Plan? = null): String {
        val p = other ?: plan ?: return ""
        if (p.strategies[0].stints.size < 2) return ""
        val nxt = p.strategies[0].stints[1]
        val parts = ArrayList<String>()
        if (fuelOn == true && nxt.fuelAdd > 0.5) parts.add("fuel to ${minOf(capacity.toInt(), Math.ceil(nxt.fuelLoad).toInt())}")
        else if (fuelOn == true) parts.add("no fuel")
        if (nxt.changeTyres && (wear != false || nxt.compound != compound)) parts.add("${nxt.compound.lowercase()}s")
        val text = parts.joinToString(", ")
        return if (text.isEmpty()) "" else text.substring(0, 1).uppercase() + text.substring(1) + "."
    }

    fun setWear(on: Boolean) {
        val changed = wear != on
        wear = on
        radio.cancel("ask_wear")
        call(if (on) "wear_on" else "wear_off", Priority.INFO, "wear")
        if (changed) { plan = null; boxLap = null }
    }

    /** controller._race_rules: the planner saved something, so use it from now on. */
    fun raceRules(new: Setup, at: Double) {
        setup = new
        if (lap == 0) {
            wear = new.tyreWear
            compound = new.compound
            used.clear()
            used.add(new.compound)
        } else if (!finished) {
            now = maxOf(now, at)
            replan(force = true)
        }
    }

    private fun setCompound(name: String) { compound = name; used.add(name) }

    /** One telemetry snapshot. */
    fun feed(d: Map<String, Any?>, at: Double) {
        now = at
        if (d.isEmpty() || d["loading"] == true) {
            if (maskLoadingSince == null) maskLoadingSince = at
            return
        }
        if (d["paused"] == true) {
            if (pausedSince == null) { pausedSince = at; radio.clear() }
            return
        }
        pausedSince?.let { since ->
            val gap = at - since
            pausedSince = null
            t0 = t0?.plus(gap)
            lapT0 += gap
            stillSince = null
            watch.clear()
        }
        val newLap = f(d, "lap_number").toInt()
        val totalLaps = f(d, "total_laps").toInt()
        counted = totalLaps > 0
        val racing = totalLaps > 0 || timed()
        if (!racing || newLap <= 0) {
            if (lap != 0 && maskLoadingSince != null) reset()
            return
        }
        maskLoadingSince = null
        if (lap != 0 && (newLap < lap || (totalLaps != 0 && total != 0 && totalLaps != total && setup.laps == 0))) {
            val since = rewindSince ?: at
            rewindSince = since
            if (at - since < REWIND_S) return      // one late packet, or the first of a restart: wait and see
            reset()
            now = since
        }
        rewindSince = null
        val level = f(d, "fuel_remaining")
        val tank = f(d, "fuel_capacity")
        capacity = if (tank != 0.0) tank else 100.0
        fuel = level
        if (!timed() && setup.laps == 0) total = totalLaps
        if (finished) return
        if (lap == 0) { startRace(d, newLap); now = at } else if (newLap != lap) endLap(d, newLap)
        if (finished) return
        watchReset(d)
        watchStop(d)
        watchTyres(d)
        watchMissed(d)
        watchDriving(d)
        watchPitEntry(d)
    }

    /** GT7 put the car back on the track: it jumps and stands still. Not a stop, and not a lap to learn from. */
    private fun watchReset(d: Map<String, Any?>) {
        val x = f(d, "world_x")
        val z = f(d, "world_z")
        val before = lastAt
        lastAt = Triple(now, x, z)
        if (before != null && !inStop && now - before.first < 1.0 && f(d, "speed_kmh") < STOP_KMH && Math.hypot(x - before.second, z - before.third) > RESET_M) {
            resetAt = now
            putBack = true
            lapClean = false
            stillSince = null
            watch.clear()
        }
    }

    private fun startRace(d: Map<String, Any?>, first: Int) {
        lap = first
        t0 = now
        lapT0 = now
        lapFuel0 = fuel
        lapClean = first == 1
        position = f(d, "current_position").toInt()
        call("radio_check", Priority.CHAT, ttl = 20.0)
        if (wear == null) call("ask_wear", Priority.STRATEGY, ttl = 60.0)
        if (first > 1) said.add("late")
    }

    private fun endLap(d: Map<String, Any?>, newLap: Int) {
        val skipped = newLap != lap + 1
        val lastMs = f(d, "last_lap_ms")
        val timeS = if (lastMs > 0 && !skipped) lastMs / 1000.0 else now - lapT0
        val fuel0 = lapFuel0
        val burnt = if (fuel0 != null) fuel0 - fuel else 0.0
        val crossed = inStop               // the line is between the pit menu and the box: a stop just after the line
        val stopped = lapStopped && !crossed
        val late = lateStop
        lateStop = false
        val rec = Lap(lap, timeS, fuel0 ?: 0.0, maxOf(0.0, burnt), compound, age, stops, first = lap == 1,
            pit = stopped || !lapClean, outLap = afterStop)
        if (!skipped) {
            liveLaps.add(rec)
            if (stopped) timeStop(rec, late)
        }
        if (fuelOn == null && !stopped && !skipped && fuel0 != null) {
            fuelOn = burnt >= Fit.FUEL_OFF_BELOW
            afterFuelKnown()
        }
        val lapSamples = samples
        samples = ArrayList()
        if (lapSamples.isNotEmpty()) lapLen = maxOf(lapLen, lapSamples.maxOf { f(it, "track_position") })
        val clean = rec.usable() && !skipped
        val target = boxLap
        val due = target != null && lap >= target && !stopped
        val finishedLap = lap
        afterStop = stopped && !late
        age = if (stopped && !late) 0 else age + (newLap - lap)
        lap = newLap
        lapT0 = now
        lapFuel0 = fuel
        lapClean = !skipped
        lapStopped = crossed
        if (crossed) {
            age = 0
            lateStop = true
            if (!skipped) liveLaps[liveLaps.size - 1] = rec.copy(inLap = true)
        }
        for (k in listOf("box_next", "box_now", "box_remind")) radio.cancel(k)

        if (checkFinish()) return
        milestones()
        if (due) missCheck = boxLap else if (finishedLap >= 1 && !crossed) replan(announce = true)
        if (!due && !crossed) {
            fuelChecks(rec)
            boxCalls()
            priceStops()
        }
        if (saving != null) saveLaps.add(lap)
        stintTalk(rec, clean)
        if (clean) lapFeedback(rec, lapSamples)
        drivingCalls()
    }

    private fun afterFuelKnown() {
        if (fuelOn != true && wear == false) call("both_off", Priority.STRATEGY, ttl = 60.0)
        else if (fuelOn != true) call("fuel_off", Priority.INFO, ttl = 60.0)
    }

    private fun checkFinish(): Boolean {
        val over = if (timed()) lapT0 - (t0 ?: 0.0) >= setup.minutes * 60.0 else total > 0 && lap > total
        if (!over) return false
        finished = true
        radio.clear()
        call("flag", Priority.PIT, ttl = 30.0)
        debrief = makeDebrief()
        return true
    }

    private fun milestones() {
        if (timed()) {
            val gone = lapT0 - (t0 ?: 0.0)
            val whole = setup.minutes * 60.0
            if (gone >= whole / 2 && "half" !in said) {
                said.add("half")
                call("halfway", Priority.INFO, ttl = 20.0)
            }
            val lapS = liveLaps.lastOrNull()?.timeS ?: 0.0
            if (lapS != 0.0 && whole - gone <= lapS && "last" !in said) {
                said.add("last")
                call("last", Priority.PIT, ttl = 30.0)
            }
            return
        }
        val left = lapsLeft() ?: return
        if (left == 1) call("last", Priority.PIT, ttl = 30.0)
        else if (left == 5 && total > 6) call("five", Priority.INFO, ttl = 20.0)
        else if (total >= 6 && lap == total / 2 + 1) call("halfway", Priority.INFO, ttl = 20.0)
    }

    private fun fuelChecks(rec: Lap) {
        if (fuelOn != true) return
        val fpl = fuelPerLap()
        val left = lapsLeft()
        if (fpl <= 0 || left == null) return
        if (plan == null && saving == null && strategyNeeded()) {
            // no plan: don't guess at saving, but never let the tank run out in silence
            if (fuel < fpl * DRY_LAPS && fuel < fpl * left) {
                boxLap = lap
                call("dry", Priority.URGENT, "box_now", 30.0)
            }
            return
        }
        val target = boxLap
        val cover = if (target == null) left else maxOf(0, target - lap + 1)
        if (cover <= 0) return
        val need = fpl * cover
        val goal = saving
        if (goal != null) {
            if (fuel >= need * 1.01) {
                saving = null
                if (left > 1) call("save_done", Priority.STRATEGY, "save", 30.0)
            } else {
                val next = fuel / cover
                saving = next
                if (rec.fuelUsed <= next * 1.01) call("save_ok", Priority.STRATEGY, "save", 30.0)
                else call("save_over", Priority.STRATEGY, "save", 30.0, "used" to Py.fx(rec.fuelUsed, 1),
                    "target" to Py.fx(next, 1))
            }
            return
        }
        if (fuel < fpl * 1.05 && left > 1 && (target == null || target > lap)) {
            boxLap = lap
            call("dry", Priority.URGENT, "box_now", 30.0)
        } else if (fuel < need) {
            val pct = (1.0 - fuel / need) * 100.0
            if (pct <= SAVE_MAX_PCT) {
                val next = fuel / cover
                saving = next
                call("save", Priority.PIT, "save", 40.0, "how" to howToSave(pct), "target" to Py.fx(next, 1))
            }
        } else if (target == null && left >= 3 && age % 8 == 2 && fuel >= need + fpl && !spareTold) {
            call("fuel_ok", Priority.CHAT, ttl = 20.0, kw = arrayOf("n" to minOf(left, 5)))
        }
    }

    private fun howToSave(pct: Double): String {
        val how = mutableListOf("Short shift.")
        if (pct > 3.0) {
            val pick = turns.take(if (pct <= 7.0) 2 else 3).sorted()
            if (pick.isNotEmpty()) {
                val names = if (pick.size < 3) pick.joinToString(" and ")
                else pick.dropLast(1).joinToString(", ") + " and ${pick.last()}"
                how.add("Lift and coast into turn${if (pick.size > 1) "s" else ""} $names.")
            } else how.add("Lift and coast into the big braking zones.")
        }
        return how.joinToString(" ")
    }

    private fun boxCalls() {
        val target = boxLap ?: return
        if (plan == null || !strategyNeeded()) return
        if (lap == target) {
            radio.cancel("box_now")
            radio.cancel("plan")
            call("box_now", Priority.URGENT, "box_now", 25.0, "service" to service())
            if (plannedBoxes.lastOrNull() != lap) plannedBoxes.add(lap)
        } else if (lap == target - 1) {
            val text = say.say("box_next", "service" to service()) + low(plan)
            rawCall(text, Priority.PIT, "box_next", 45.0)
        }
    }

    private fun watchPitEntry(d: Map<String, Any?>) {
        if (boxLap != lap || lapStopped || "remind:$lap" in said) return
        val pos = f(d, "track_position")
        if (lapLen <= 0) return
        val entry = pitEntry
        val at = if (entry != null && entry != 0.0) maxOf(0.0, entry - 350.0) else lapLen * REMIND_AT
        if (pos >= at) {
            said.add("remind:$lap")
            call("box_remind", Priority.URGENT, "box_remind", 6.0)
        }
    }

    private fun watchMissed(d: Map<String, Any?>) {
        if (missCheck == null) return
        if (f(d, "track_position") > 0.25 * (if (lapLen != 0.0) lapLen else 1e9) && f(d, "speed_kmh") > 100) {
            missCheck = null
            pitsLost += costs[lap - 1]?.second ?: 0.0
            call("missed", Priority.PIT, ttl = 25.0)
            boxLap = null
            plan = null
            replan(announce = false, force = true)
            boxCalls()
            priceStops()
        }
    }

    private fun watchStop(d: Map<String, Any?>) {
        val speed = f(d, "speed_kmh")
        val handsOff = f(d, "throttle") <= 0.02 && f(d, "brake") <= 0.02
        watch.feed(now, speed, fuel, handsOff)
        if (watch.laneAt == now) pitLaneAt = now
        val other = learned[Pits.LIMITER] ?: PIT_LANE_KMH
        if (minOf(Math.abs(speed - PIT_LANE_KMH), Math.abs(speed - other)) <= PIT_LANE_TOL_KMH) {
            val since = limiterSince ?: now
            limiterSince = since
            if (now - since >= PIT_LANE_HOLD_S) pitLaneAt = now
        } else limiterSince = null
        if (speed < 90 && slowPos == null) slowPos = f(d, "track_position")
        if (speed > 100 && !inStop) slowPos = null
        if (lap <= 1 && now - (t0 ?: now) < 30) return
        if (speed < STOP_KMH) {
            val still = stillSince ?: now
            if (stillSince == null) { stillSince = still; stopFuel = fuel; stopX = f(d, "world_x"); stopZ = f(d, "world_z") }
            val fuelUp = fuel - stopFuel > 0.5
            val lane = pitLaneAt
            val inLane = lane != null && still - lane <= PIT_LANE_TO_BOX_S
            // on the lap it was called in, any steady limiter will do: not every pit lane is 80
            val target = boxLap
            val called = target != null && lap - target in 0..1 && (watch.lane != null || (handsOff && now - still >= STILL_S))
            if (!inStop && now - still >= STOP_MIN_S && (fuelUp || (!putBack && (inLane || called))))
                pitted(pos = f(d, "track_position"))
        } else if (speed > 30) {
            val wasStill = stillSince
            stillSince = null
            putBack = false
            if (inStop && speed < 100) {
                if (wasStill != null && now - wasStill >= STOP_MIN_S) toBox = Math.hypot(stopX - f(d, "world_x"), stopZ - f(d, "world_z")) > PIT_MENU_M
                if (toBox) { watch.clear(); return }         // still the same stop
            }
            toBox = false
            if (inStop) {
                inStop = false
                stopEnd = now
                stopInfo = watch.result()
                val left = lapsLeft()
                if (left != null && left != 0) call("stopped", Priority.INFO, ttl = 20.0, kw = arrayOf("n" to left))
            }
            watch.clear()
        }
    }

    private var four: List<Double>? = null      // all four tyre temperatures, at the last look
    /** How often new tyres went on. */
    var tyreSets = 0
        private set

    /** New tyres all come at the same temperature. Only counts while standing in a race, so the grid and a reset can't look like it. */
    private fun watchTyres(d: Map<String, Any?>) {
        val before = four
        val t = listOf("tyre_temp_fl", "tyre_temp_fr", "tyre_temp_rl", "tyre_temp_rr").map { f(d, it) }
        four = t
        if (before == null || stillSince == null || putBack || (before + t).min() <= 0) return
        if (t.max() - t.min() > FRESH_SAME_C || before.max() - before.min() <= FRESH_SAME_C || before.indices.any { Math.abs(before[it] - t[it]) < FRESH_JUMP_C }) return
        if (!inStop) pitted(pos = f(d, "track_position"))
        stopTyres = true
        newTyres()
    }

    /** A stop happened (detected, or the driver said so). */
    fun pitted(manual: Boolean = false, pos: Double? = null) {
        val late = lapLen > 0 && lap > 1 && (if (pos != null) pos < 0.25 * lapLen else missCheck != null)
        val counted = if (late) lap - 1 else lap
        val target = boxLap
        val early = target != null && counted < target && missCheck == null
        stopTyres = null
        stopInfo = null
        targets = null
        if (early) pitsLost += costs[counted]?.first ?: 0.0
        val nextStint = plan?.strategies?.get(0)?.stints?.getOrNull(1)
        val nextCompound = nextStint?.compound
        stopTyres = nextStint?.changeTyres
        inStop = !manual
        lapStopped = true
        lateStop = late
        if (late) {
            age = 0
            liveLaps.lastOrNull()?.let { if (it.lap == lap - 1) liveLaps[liveLaps.size - 1] = it.copy(inLap = true) }
        }
        stops++
        actualBoxes.add(counted)
        missCheck = null
        val slow = slowPos
        if (slow != null && lapLen != 0.0 && slow > lapLen * 0.5) pitEntry = slow
        if (nextCompound != null) setCompound(nextCompound)
        saving = null
        boxLap = null
        plan = null
        pending = null
        beforeBoxing = null
        for (k in listOf("box_next", "box_now", "box_remind", "save", "plan", "position", "driving", "lap")) radio.cancel(k)
        if (early) call("early", Priority.STRATEGY, ttl = 30.0)
    }

    /** The driver is coming in this lap, whatever the plan was. Saying it again takes it back. */
    fun boxing() {
        if (lap == 0 || finished || inStop || lapStopped) return
        for (k in listOf("box_next", "box_now", "box_remind", "plan", "boxing")) radio.cancel(k)
        beforeBoxing?.let {
            boxLap = it.first
            plan = it.second
            beforeBoxing = null
            call("boxing_off", Priority.PIT, "boxing", 10.0)
            return
        }
        beforeBoxing = boxLap to plan
        val fuelNow = fuel
        val left = lapsLeft()
        fuel = lapFuel0 ?: fuel                 // plans count whole laps, from the start of this one
        try { plan = if (left == null || left > 1) makePlan(firstLen = 1, sims = 0) else null } finally { fuel = fuelNow }
        boxLap = lap
        pending = null
        call("boxing", Priority.URGENT, "boxing", 15.0, "service" to service())
    }

    /** The driver says fresh tyres are on: a stop that wasn't seen, or one that was. */
    fun newTyres() {
        if (lap == 0 || finished) return
        val seen = inStop || lapStopped || (actualBoxes.lastOrNull()?.let { lap - it <= 1 } ?: false)
        if (!seen) pitted(manual = true)
        age = 0
        tyreSets++
        call("tyres_on", Priority.PIT, ttl = 10.0)
    }

    private fun watchDriving(d: Map<String, Any?>) {
        val speed = f(d, "speed_kmh")
        val brk = f(d, "brake")
        val thr = f(d, "throttle")
        val sample = HashMap<String, Any?>()
        for (k in listOf("speed_kmh", "throttle", "brake", "steering", "ang_y", "world_x", "world_z", "gear", "rpm")) sample[k] = d[k]
        sample["track_position"] = f(d, "track_position")
        val t = now - lapT0
        sample["t"] = t
        if (samples.isEmpty() || t - f(samples.last(), "t") >= 0.095) samples.add(sample)
        val fl = f(d, "tyre_slip_fl", 1.0)
        val fr = f(d, "tyre_slip_fr", 1.0)
        val rl = f(d, "tyre_slip_rl", 1.0)
        val rr = f(d, "tyre_slip_rr", 1.0)
        val lock = speed > 30 && brk > 0.3 && minOf(fl, fr) < LOCK_SLIP
        val spin = speed > 30 && thr > 0.6 && brk < 0.05 && maxOf(rl, rr) > SPIN_SLIP
        if (lock && !streakLockup) { events.lockup++; lockups++ }
        streakLockup = lock
        if (spin && !streakSpin) { events.spin++; spins++ }
        streakSpin = spin
        events.n++
        if (maxOf(f(d, "tyre_temp_fl"), f(d, "tyre_temp_fr")) > HOT_C) events.hotF++
        if (maxOf(f(d, "tyre_temp_rl"), f(d, "tyre_temp_rr")) > HOT_C) events.hotR++
        positions = f(d, "total_positions").toInt()
        temps = (f(d, "tyre_temp_fl") + f(d, "tyre_temp_fr")) / 2.0 to (f(d, "tyre_temp_rl") + f(d, "tyre_temp_rr")) / 2.0
        val pos = f(d, "current_position").toInt()
        if (pos > 0 && position > 0 && pos != position && lap > 1 && !pitting)
            call(if (pos < position) "gain" else "lost", Priority.INFO, "position", 10.0, "p" to pos)
        position = pos
    }

    /** Only things that keep happening: two laps in a row. */
    private fun drivingCalls() {
        val cur = events
        val prev = prevEvents
        prevEvents = cur
        events = Events()
        var found: String? = null
        var end = ""
        if (cur.lockup >= EVENTS_PER_LAP && prev.lockup >= EVENTS_PER_LAP) found = "lockup"
        else if (cur.spin >= EVENTS_PER_LAP && prev.spin >= EVENTS_PER_LAP) found = "spin"
        fun hot(a: Int, b: Int) = cur.n > 0 && prev.n > 0 && a.toDouble() / cur.n > 0.25 && b.toDouble() / prev.n > 0.25
        if (found == null && hot(cur.hotF, prev.hotF)) { found = "hot"; end = "Front" }
        if (found == null && hot(cur.hotR, prev.hotR)) { found = "hot"; end = "Rear" }
        val key = found ?: return
        if (lap >= (cooldown[key] ?: 0)) {
            cooldown[key] = lap + 3
            if (key == "hot") call(key, Priority.COACH, "driving", 40.0, "end" to end, "end_l" to end.lowercase())
            else call(key, Priority.COACH, "driving", 40.0)
        }
    }

    private fun lapFeedback(rec: Lap, lapSamples: List<Map<String, Any?>>) {
        val t = rec.timeS
        val pace = liveLaps.filter { it.usable() && it.stint == stops }.map { it.timeS }
        if (wear != false && pace.size >= 5 && lapsLeft() != 1 && lap >= (cooldown["tyres"] ?: 0)) {
            val loss = Py.median(pace.takeLast(3)) - pace.min()
            val m = buildModel()
            if (loss >= TIRE_LOSS_CALL_S && m != null && (m.deg[compound] ?: 0.0) > 0) {
                cooldown["tyres"] = lap + 5
                call("tyres_going", Priority.STRATEGY, "tyres", 30.0, "loss" to tenths(loss))
            }
        }
        val record = bestS
        val best = record == null || t < record - 0.001
        if (best) {
            if (record != null) call("purple", Priority.COACH, "lap", 20.0)
            bestS = t
        }
        if (cornerFn != null && lapSamples.isNotEmpty()) {
            val note = cornerFn.invoke(lapSamples, bestSamples?.takeIf { it.isNotEmpty() } ?: lapSamples)
            if (note != null) {
                if (note.turns.isNotEmpty()) turns = note.turns
                val turn = note.turn
                if (!best && turn != null && turn != 0 && note.lossS >= CORNER_LOSS_S) {
                    val was = turnLoss[turn] ?: (0 to 0.0)
                    turnLoss[turn] = was.first + 1 to was.second + note.lossS
                }
                if (!best && turn != null && turn != 0 && note.lossS >= CORNER_LOSS_S)
                    call("corner", Priority.COACH, "lap", 20.0, "turn" to turn, "tenths" to tenths(note.lossS))
            }
        }
        if (best) bestSamples = lapSamples
    }

    fun tick(at: Double, d: Map<String, Any?>? = null, speaking: Boolean = false): Call? {
        now = maxOf(now, at)
        return radio.next(at, d, speaking)
    }

    /** One of QUESTIONS: always answered, whatever the chattiness. */
    fun answer(question: String): String {
        val left = lapsLeft()
        val text: String = when (question) {
            "fuel" -> {
                val fpl = fuelPerLap()
                if (fuelOn == false) "Fuel isn't being used today."
                else if (fuelOn == null || fpl <= 0) "Ask me after a full lap, I haven't got a burn rate yet."
                else {
                    val have = fuel / fpl
                    var t = "Fuel ${Py.fx(fuel, 0)}, about ${Py.fx(have, 1)} laps."
                    if (left != null) t += if (have >= left) " Enough to finish." else " ${Py.fx(left - have, 1)} laps short without a stop."
                    t
                }
            }
            "laps" -> if (left == null) "I don't know the race length."
                else if (timed()) {
                    val mins = maxOf(0.0, setup.minutes * 60.0 - elapsed()) / 60.0
                    "About $left laps, ${Py.fx(mins, 0)} minutes left."
                } else "$left lap${if (left != 1) "s" else ""} to go, counting this one."
            "box" -> {
                val target = boxLap
                if (!strategyNeeded()) "No stop needed. Just drive."
                else if (target != null) {
                    val n = target - lap
                    val whenText = if (n <= 0) "this lap" else if (n == 1) "next lap" else "in $n laps"
                    "Box lap $target, that's $whenText. ${service()}".trim()
                } else if (plan == null) "I haven't got a plan yet." else "No stop planned."
            }
            in WHAT_IF -> whatIf(question)
            else -> fact(question)
        }
        radio.busyUntil = minOf(radio.busyUntil, now)
        radio.push(Call(text, Priority.URGENT, "answer", now + 15.0, now))
        return text
    }

    // -- timing stops, pricing choices ----------------------------------------------------------
    /** The lap with the stop in it is over: what did it really cost? */
    private fun timeStop(rec: Lap, late: Boolean) {
        val info = stopInfo ?: return
        stopInfo = null
        val before = liveLaps.filter { it.usable() && it.lap != rec.lap && it.lap != rec.lap - 1 }.map { it.timeS }.takeLast(5)
        var lost: Double? = null
        if (before.size >= 2) {
            val pace = Py.median(before)
            var l = rec.timeS - pace
            if (late) for (lp in liveLaps) if (lp.lap == rec.lap - 1) l += maxOf(0.0, lp.timeS - pace)
            lost = l
            val fuelS = if (pit(Pits.RATE) > 0) info.added / pit(Pits.RATE) else 0.0
            stopLog.add(Triple(actualBoxes.lastOrNull() ?: rec.lap, l,
                pit(Pits.LOSS) + fuelS + (if (stopTyres == false) 0.0 else pit(Pits.TYRE))))
        }
        val got = Pits.measure(info, lost, stopTyres)
        if (got.isNotEmpty()) { learned = learned + got; measured.add(got) }
    }

    /** Seconds lost by making this stint `firstLen` laps, or null if it can't be done or costs a lap. */
    private fun costOf(firstLen: Int): Double? {
        val p = makePlan(firstLen = firstLen, sims = 0) ?: return null
        val now = plan ?: return null
        if (p.strategies[0].laps < now.strategies[0].laps) return null
        return maxOf(0.0, p.strategies[0].totalS - now.strategies[0].totalS)
    }

    /** For the debrief: what an early stop this lap, or missing this lap's stop, would cost. */
    private fun priceStops() {
        val left = lapsLeft()
        val target = boxLap
        if (plan == null || target == null || left == null || left == 0) return
        if (target > lap) costs[lap] = (costOf(1) ?: 0.0) to 0.0
        else if (left > 2) costs[lap] = 0.0 to (costOf(2) ?: 0.0)
    }

    /** A lap time to aim for, then how it is going. */
    private fun stintTalk(rec: Lap, clean: Boolean) {
        val left = lapsLeft()
        val p = plan ?: return
        if (saving != null || left == null || left == 0 || !(fuelOn == true || wear != false)) return
        val goal = targets
        if (goal == null) {
            val st = p.strategies[0].stints[0]
            if (p.confidence == "low" || p.confidence == "none" || st.laps < 4) return
            val times = st.lapTimes
            targets = times.indices.associate { lap + it to times[it] }
            val going = wear != false && times.last() - times[0] >= LONG_STINT_LOSS_S
            call(if (going) "target_long" else "target_push", Priority.INFO, "target", 40.0, "t" to lapWords(Py.sum(times) / times.size))
            return
        }
        val diffs = targetDiffs()
        if (clean && rec.lap in goal && diffs.size % 5 == 3 && lap != boxLap) {
            val d = Py.median(diffs.takeLast(3))
            if (Math.abs(d) < PACE_BAND_S) call("pace_on", Priority.INFO, "target", 20.0)
            else {
                val text = say.say(if (d > 0) "pace_down" else "pace_up", "d" to tenths(Math.abs(d)))
                rawCall(text.substring(0, 1).uppercase() + text.substring(1), Priority.INFO, "target", 20.0)
            }
        }
    }

    private fun targetDiffs(): List<Double> {
        val goal = targets ?: return emptyList()
        return liveLaps.filter { it.usable() && it.lap in goal }.map { it.timeS - goal.getValue(it.lap) }
    }

    // -- questions ------------------------------------------------------------------------------
    /** The planner's answer to "what if I ...", in seconds against the best plan from here. */
    private fun whatIf(kind: String): String {
        val left = lapsLeft()
        if (lap == 0 || finished || left == null) return "Ask me once we're racing."
        if (left <= 1) return "It's the last lap. Stay out."
        val fuelNow = fuel
        val atLine = lapFuel0
        if (atLine != null && !lapStopped) fuel = atLine       // plans count whole laps, from the start of this one
        try { return whatIf(kind, left) } finally { fuel = fuelNow }
    }

    private fun whatIf(kind: String, left: Int): String {
        val best = makePlan(sims = 0) ?: return "I haven't got the numbers yet. Give me a couple of laps."
        val n = WHAT_IF.getValue(kind)
        val first: Int
        val lead: String
        if (kind == "box_now") { first = 1; lead = "Boxing now" }
        else if (kind == "stay_out") {
            first = left; lead = "Staying out"
            if (stops < setup.mandatoryStops || !used.containsAll(setup.required)) return "No. The rules still need a stop from us."
        } else {
            val box = boxLap ?: nextBox(best) ?: return "No stop planned, so there's nothing to stretch."
            first = minOf(left, maxOf(1, box - lap + 1) + n)
            lead = "$n more lap${if (n > 1) "s" else ""}"
        }
        if (fuelOn == true && first > 1) {
            val fpl = fuelPerLap()
            val short = if (fpl > 0) (1.0 - fuel / (fpl * first)) * 100.0 else 0.0
            if (short > SAVE_MAX_PCT) {
                val have = (fuel / fpl).toInt()
                return "No. We've got fuel for $have lap${if (have != 1) "s" else ""}, counting this one."
            }
            if (short > 0) return "Only if you save ${Math.ceil(short).toInt()} percent on fuel."
        }
        val p = makePlan(firstLen = first, sims = 0) ?: return "Only just. You'd come in with next to nothing in the tank."
        val a = p.strategies[0]
        val b = best.strategies[0]
        val lost = a.totalS - b.totalS
        var text = if (a.laps < b.laps) "$lead costs us a lap."
            else if (lost < 0.5) "$lead is fine, there's no real time in it."
            else "$lead costs ${secondsWords(lost)}."
        if (kind == "box_now") text = "$text ${service(p)}".trim()
        if (p.confidence == "low" || p.confidence == "none") text += " " + say.say("low")
        return text
    }

    private fun fact(question: String): String {
        val done = liveLaps.filter { it.timeS > 0 }
        val best = bestS
        return when (question) {
            "last" -> {
                val t = done.lastOrNull()?.timeS ?: return "No full lap yet."
                val off = if (best != null) t - best else null
                "Last lap ${lapWords(t)}" + (if (off == null) "." else if (off < 0.05) ", that's your best." else ", ${tenths(off)} off your best.")
            }
            "best" -> if (best == null) "No clean lap yet."
                else "Best is ${lapWords(best)}, on lap ${done.first { Math.abs(it.timeS - best) < 1e-9 }.lap}."
            "position" -> if (position <= 0) "The game isn't sending me your position."
                else "P$position" + (if (positions > 0) " of $positions." else ".")
            "tyres" -> {
                val t = temps
                ((if (t != null) "Fronts ${Py.fx(t.first, 0)} degrees, rears ${Py.fx(t.second, 0)}." else "") +
                    " They've done $age lap${if (age != 1) "s" else ""}." + (if (wear == false) " Wear is off." else "")).trim()
            }
            "pace" -> {
                val diffs = targetDiffs()
                if (diffs.isEmpty()) "No target yet. I need more clean laps."
                else {
                    val d = Py.median(diffs.takeLast(3))
                    val size = tenths(Math.abs(d))
                    if (Math.abs(d) < PACE_BAND_S) "Right on plan."
                    else "${size.substring(0, 1).uppercase()}${size.substring(1)} a lap ${if (d > 0) "down" else "up"} on plan."
                }
            }
            "practice" -> practice()[0]
            else -> "Say again?"
        }
    }

    private fun practice(): List<String> {
        val laps = history + liveLaps
        val comps = (listOf(compound) + setup.required + laps.map { it.compound }).distinct().sorted()
        val longest = HashMap<String, Int>()
        for (s in plan?.strategies?.get(0)?.stints.orEmpty()) longest[s.compound] = maxOf(longest[s.compound] ?: 0, s.laps)
        return Practice.plan(laps, comps, wear != false, longest, learned.isNotEmpty())
    }

    /** Seconds each lap was slower than its tyres and fuel explain, so worn tyres don't count as mistakes. */
    private fun overExpected(clean: List<Lap>): List<Double> {
        val m = Fit.fit(liveLaps.filter { it.lap !in saveLaps }, tyreWear = wear != false)
        val med = Py.median(clean.map { it.timeS })
        return clean.map { it.timeS - (if (it.compound in m.base) m.predict(it.compound, it.age, it.fuelStart - it.fuelUsed / 2.0) else med) }
    }

    /** The single thing that cost most. */
    private fun oneFix(slow: List<Lap>, slowS: Double, savingS: Double): String {
        val worst = turnLoss.entries.maxWithOrNull(compareBy<Map.Entry<Int, Pair<Int, Double>>> { it.value.second }.thenBy { -it.key })
        val turn = worst?.key ?: 0
        val (n, turnS) = worst?.value ?: (0 to 0.0)
        val found = listOf(
            pitsLost to "box on the lap I call. Going off the plan cost about ${Py.fx(pitsLost, 1)}s.",
            savingS to "put a little more fuel in at the stop. Saving it cost about ${Py.fx(savingS, 1)}s.",
            slowS to "cut the big mistakes. ${slow.size} slow lap${if (slow.size != 1) "s" else ""} cost ${Py.fx(slowS, 1)}s.",
            turnS to "turn $turn. It cost about ${Py.fx(turnS, 1)}s over $n lap${if (n != 1) "s" else ""}.")
        val top = found.maxByOrNull { it.first }!!
        if (top.first >= 0.5) return top.second
        if (maxOf(lockups, spins) > maxOf(3, liveLaps.size))
            return if (lockups >= spins) "brake a touch earlier, the fronts keep locking." else "easier on the throttle, the rears keep spinning."
        return "nothing big. Do that again."
    }

    private fun lapWords(s: Double) = Say.lapWords(s)

    private fun secondsWords(s: Double): String {
        val n = maxOf(1, Math.floor(s + 0.5).toInt())
        return if (n == 1) "about 1 second" else "about $n seconds"
    }

    private fun makeDebrief(): String {
        val clean = liveLaps.filter { it.usable() }
        val out = mutableListOf("Race debrief: ${liveLaps.size} lap${if (liveLaps.size != 1) "s" else ""} recorded.")
        val good = ArrayList<String>()
        val lost = ArrayList<String>()
        var slow: List<Lap> = emptyList()
        var slowS = 0.0
        var savingS = 0.0
        if (clean.isNotEmpty()) {
            var best = clean[0]
            for (lp in clean) if (lp.timeS < best.timeS) best = lp
            val avg = Py.sum(clean.size) { clean[it].timeS } / clean.size
            val sd = Math.sqrt(Py.sum(clean.size) { (clean[it].timeS - avg) * (clean[it].timeS - avg) } / clean.size)
            if (clean.size == 1) out.add("Best lap ${Py.fx(best.timeS, 3)}s (lap ${best.lap}).")
            else out.add("Best lap ${Py.fx(best.timeS, 3)}s (lap ${best.lap}), average clean lap ${Py.fx(avg, 3)}s, spread ${Py.fx(sd, 2)}s.")
            if (sd < 0.5 && clean.size > 2) good.add("Consistent: clean laps within ${Py.fx(sd, 2)}s of each other.")
            val over = overExpected(clean)
            val at = clean.indices.filter { over[it] > 1.0 && clean[it].lap !in saveLaps }
            val saved = clean.indices.filter { clean[it].lap in saveLaps }
            slow = at.map { clean[it] }
            slowS = Py.sum(at.size) { over[at[it]] }
            savingS = maxOf(0.0, Py.sum(saved.size) { over[saved[it]] })
            if (slow.isNotEmpty())
                lost.add("Slow laps: ${slow.take(6).joinToString(", ") { it.lap.toString() }}, " +
                    "${Py.fx(slowS, 1)}s in all.")
        }
        for ((count, label) in listOf(lockups to "front lock-ups", spins to "wheelspin moments"))
            if (count > maxOf(3, liveLaps.size)) lost.add("$count $label.")
        if (fuelOn == true) out.add("Fuel: ${Py.fx(fuelPerLap(), 2)} a lap.")
        val planned = plannedBoxes.joinToString(", ").ifEmpty { "none" }
        val actual = actualBoxes.joinToString(", ").ifEmpty { "none" }
        if (plannedBoxes.isNotEmpty() || actualBoxes.isNotEmpty()) {
            out.add("Stops: planned on lap $planned; made on lap $actual.")
            if (plannedBoxes == actualBoxes) good.add("Every stop was on the planned lap.")
        }
        for ((at, took, allowed) in stopLog) out.add("Stop on lap $at cost ${Py.fx(took, 1)}s, the plan allowed ${Py.fx(allowed, 1)}s.")
        if (pitsLost >= 0.5) lost.add("About ${Py.fx(pitsLost, 1)}s from stopping off the plan.")
        if (savingS >= 0.5) lost.add("About ${Py.fx(savingS, 1)}s saving fuel.")
        out.add("Went well: " + good.joinToString(" ").ifEmpty { "nothing stood out." })
        out.add("Cost time: " + lost.joinToString(" ").ifEmpty { "nothing stood out." })
        out.add("Fix next race: " + oneFix(slow, slowS, savingS))
        return out.joinToString("\n")
    }

    private fun tenths(s: Double) = Say.tenths(s)

    private fun stopsWord(n: Int) = when (n) { 1 -> "one stop"; 2 -> "two stop"; 3 -> "three stop"; else -> "$n stop" }

    companion object {
        val WHAT_IF = linkedMapOf("box_now" to 0, "stretch1" to 1, "stretch2" to 2, "stretch3" to 3, "stay_out" to 0)
        val QUESTIONS = listOf("fuel", "laps", "box", "last", "best", "position", "tyres", "pace", "practice") + WHAT_IF.keys
    }
}
