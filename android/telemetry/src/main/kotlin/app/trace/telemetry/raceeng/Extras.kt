package app.trace.telemetry.raceeng

import app.trace.telemetry.Coach
import app.trace.telemetry.Corners
import app.trace.telemetry.LiveCoach
import app.trace.telemetry.Np
import app.trace.telemetry.numOf
import kotlin.math.abs

typealias Snap = Map<String, Any?>

internal fun Snap.f(k: String, default: Double = 0.0): Double = numOf(this[k], default)

/**
 * raceeng/extras.py: high beam questions, the pit box helper, push mode, the live lap delta and the corner heads-up.
 * Watches the same snapshots right after the engineer and speaks through the same radio.
 */
class Extras(val e: LiveEngineer) {
    var flash = true
    var pit = true
    var push = true
    var delta = true
    var headsUp = true
    var flashDoes: Map<Int, String> = FLASH_DEFAULTS
    val say = Phraser(EXTRA_PHRASES)
    /** Flashes turned into questions, for the controller to run. */
    val commands = ArrayList<String>()
    var beamOn = false
        private set
    private var beamCount: Int? = null
    var flashes = 0
        private set
    private var flashAt = 0.0
    /** Gets every full lap, before the best lap is updated. */
    var onLap: ((lap: Int, seconds: Double, samples: List<Snap>, clean: Boolean, best: Double?) -> Unit)? = null
    /** Seconds against your best at this spot, for the race screen. */
    var gap: Double? = null
        private set
    var lastFlashes = 0
        private set

    private var race: Boolean? = null
    private var lap: Int? = null
    private var lapT0 = 0.0
    private var samples = ArrayList<Snap>()
    private var full = false
    private var spoilt = false
    private var lineAt: Pair<Double, Double>? = null       // where this lap began
    var bestS: Double? = null
        private set
    var bestSamples: List<Snap>? = null
        private set
    /** Positions and times of the best lap. */
    var bestLine: Pair<DoubleArray, DoubleArray>? = null
        private set
    private var told = HashSet<Double>()
    private var slow: List<List<Coach.Tip>> = emptyList()
    private var cues = LiveCoach()
    private var cuedLap = -9
    private var plan: Plan? = null
    private var planBox: Int? = null
    private var inStop = false
    private var want: Double? = null
    private var fuel0 = 0.0
    private var riseAt: Double? = null
    private var toldFive = false
    private var pushed = false
    private var pausedAt: Double? = null

    /** A new race, track or car. */
    fun reset() {
        race = null; lap = null; lapT0 = 0.0; samples = ArrayList(); full = false; spoilt = false; lineAt = null
        told = HashSet(); cues = LiveCoach(); cuedLap = -9; plan = null; planBox = null; inStop = false; want = null
        fuel0 = 0.0; riseAt = null; toldFive = false; pushed = false; pausedAt = null
        forgetBest()
    }

    private fun forgetBest() { bestS = null; bestSamples = null; bestLine = null; slow = emptyList(); cues.setTips(emptyList()) }

    fun call(key: String, priority: Int, ttl: Double, radioKey: String = "", vararg kw: Pair<String, Any>) {
        val text = say.say(key, *kw)
        e.rawCall(text.replaceFirstChar { it.uppercaseChar() }, priority, radioKey.ifEmpty { key }, ttl)
    }

    /** Call after LiveEngineer.feed with the same snapshot. */
    fun feed(d: Snap, now: Double) {
        if (d.isEmpty() || d.f("loading") != 0.0) return
        watchFlashes(d, now)
        if (d.f("paused") != 0.0) { if (pausedAt == null) pausedAt = now; return }
        pausedAt?.let { lapT0 += now - it; pausedAt = null }
        val racing = e.lap > 0 && !e.finished
        if (racing != race) {            // a race and a practice lap are not compared: different fuel, different traffic
            if (race != null) { forgetBest(); full = false }
            race = racing; pushed = false
        }
        watchLap(d, now)
        if (racing) { watchPits(now); headsUp(d) }
        liveDelta(d, now)
    }

    // -- high beams -----------------------------------------------------------------------------
    /** high_beam_count is counted on every packet: a quick flash can fall between two snapshots. */
    private fun watchFlashes(d: Snap, now: Double) {
        val on = d.f("high_beams") != 0.0
        val count = (d["high_beam_count"] as? Number)?.toInt()
        val fresh = if (count == null) (if (on && !beamOn) 1 else 0) else {
            val n = beamCount?.let { maxOf(0, count - it) } ?: 0
            beamCount = count
            n
        }
        beamOn = on
        if (fresh > 0) {
            if (now - flashAt > FLASH_GAP_S) flashes = 0
            flashes += fresh
            flashAt = now
        } else if (flashes > 0 && now - flashAt > FLASH_GAP_S) {
            val n = flashes
            flashes = 0
            lastFlashes = n
            val does = flashDoes[n] ?: "none"
            if (flash && does != "none" && e.lap > 0 && !e.finished) commands.add(does)
        }
    }

    // -- laps -----------------------------------------------------------------------------------
    private fun watchLap(d: Snap, now: Double) {
        val n = d.f("lap_number").toInt()
        val was = lap
        if (n != was) {
            val crossed = was != null && n == was + 1
            val hereX = d.f("world_x"); val hereZ = d.f("world_z")
            val from = lineAt
            if (was == 1 && from != null && Math.hypot(hereX - from.first, hereZ - from.second) > ROLLING_START_M) spoilt = true   // a rolling start goes green past the line: not a whole lap
            lineAt = hereX to hereZ
            if (was != null && n < was) pushed = false            // restarted
            if (crossed && full) {
                val lastMs = d.f("last_lap_ms")
                val seconds = if (lastMs > 0) lastMs / 1000.0 else now - lapT0
                onLap?.invoke(was!!, seconds, samples, !spoilt && samples.size >= 50 && seconds > 0, bestS)
                lapDone(seconds)
            }
            lap = n; lapT0 = now; samples = ArrayList()
            full = crossed && n > 0
            spoilt = false
            told = HashSet()
            if (crossed && race == true) pushMode()
        }
        if (d.f("speed_kmh") < 5.0) spoilt = true
        if (e.resetAt == now) cues.setTips(emptyList())      // after a jump the metres driven no longer say where the corners are
        val t = now - lapT0
        if (samples.isEmpty() || t - (samples.last()["t"] as Double) >= 0.095) {
            val s = HashMap<String, Any?>()
            for (k in KEYS) s[k] = d.f(k)
            s["t"] = t
            samples.add(s)
        }
    }

    private fun lapDone(seconds: Double) {
        val s = samples
        if (spoilt || s.size < 50 || seconds <= 0) {
            slow = (slow + listOf(emptyList())).takeLast(3)
            cues.setTips(emptyList())
            return
        }
        if (race == true) findSlowCorner(s)
        val best = bestS
        if (best == null || seconds < best) {
            bestS = seconds; bestSamples = s
            bestLine = line(s)
        }
    }

    /** The corner that cost time on this lap and at least one of the two before it. */
    private fun findSlowCorner(s: List<Snap>) {
        var tips: List<Coach.Tip> = emptyList()
        val best = bestSamples
        if (best != null) {
            val a = Corners.frameFromSamples(s)
            val b = Corners.frameFromSamples(best)
            if (a != null && b != null) tips = Coach.analyse(a, b, 5).filter { it.timeS >= CORNER_LOSS_S }
        }
        val again = tips.filter { t -> slow.takeLast(2).any { old -> old.any { abs(it.apex - t.apex) <= SAME_CORNER_M } } }
        slow = (slow + listOf(tips)).takeLast(3)
        val lapNow = e.lap
        val quiet = e.saving != null || e.boxLap == lapNow || lapNow - cuedLap < 2
        cues.setTips(if (quiet || !headsUp) emptyList() else again.take(1))
    }

    private fun headsUp(d: Snap) {
        val cue = cues.update(d.f("track_position"), d.f("speed_kmh")) ?: return
        if (e.saving != null) return
        cuedLap = e.lap
        e.rawCall("$cue.", Priority.COACH, "heads_up", 1.5)       // useless once you are in the corner
    }

    /** Twice a lap in practice, once in a race (and only when chatty). */
    private fun liveDelta(d: Snap, now: Double) {
        gap = null
        val (pos, times) = bestLine ?: return
        if (!full || spoilt) return
        val end = pos.last()
        val at = if (end > 0) d.f("track_position") / end else 0.0
        val here = (now - lapT0) - Np.interp(d.f("track_position"), pos, times)
        gap = if (abs(here) < 60.0) here else null
        if (!delta) return
        for (mark in if (race == true) RACE_MARKS else FREE_MARKS) {
            if (mark in told || !(mark <= at && at < mark + 0.1)) continue
            told.add(mark)
            val off = (now - lapT0) - Np.interp(at * end, pos, times)
            if (abs(off) <= DELTA_MAX_S) {
                val key = if (abs(off) < LEVEL_S) "level" else if (off > 0) "down" else "up"
                call(key, if (race == true) Priority.CHAT else Priority.COACH, 5.0, "delta", "d" to Say.tenths(abs(off)))
            }
        }
    }

    // -- fuel and pits --------------------------------------------------------------------------
    private fun pushMode() {
        // what flat-out laps burn: laps spent saving would make the tank look fuller than it is
        val hard = e.liveLaps.filter { !it.pit && !it.outLap && it.lap !in e.saveLaps }.map { it.fuelUsed }
        val left = e.lapsLeft()
        val burn = maxOf(e.fuelPerLap(), hard.maxOrNull() ?: 0.0)
        if (!push || pushed || e.fuelOn != true || burn <= 0 || left == null || left !in 2..PUSH_LAPS || e.boxLap != null || e.saving != null
            || e.stops < e.setup.mandatoryStops || !e.used.containsAll(e.setup.required)) return
        val spare = e.fuel / burn - left
        if (spare >= if (hard.size > 1) PUSH_SPARE_LAPS else PUSH_SPARE_ONE_LAP) {
            pushed = true
            e.spareTold = true
            e.radio.cancel("fuel_ok")
            call("push", Priority.STRATEGY, 40.0, "", "n" to spareWords(spare))
        }
    }

    private fun watchPits(now: Double) {
        if (!e.inStop) {
            if (inStop) {
                inStop = false
                e.radio.cancel("five_s")
                e.radio.cancel("go")
                if (pit && e.wear != false && e.stopTyres == true) call("cold", Priority.INFO, 15.0)
            }
            plan = e.plan; planBox = e.boxLap                     // pitted() clears these the moment it sees the stop
            return
        }
        if (!inStop) {
            inStop = true; pushed = false
            fuel0 = e.stopFuel; riseAt = null; toldFive = false
            want = fuelWanted()
            want?.let { if (pit) call("fill", Priority.URGENT, 5.0, "", "n" to "%.0f".format(java.util.Locale.ROOT, it)) }
        }
        val w = want ?: return
        if (!pit) return
        val since = riseAt
        if (since == null) {
            if (e.fuel > fuel0 + 0.01) { riseAt = now; fuel0 = e.fuel }
            return
        }
        if (e.fuel >= w - 0.05) {
            want = null
            e.radio.cancel("five_s")
            call("go", Priority.URGENT, 4.0)
        } else if (now - since >= 1.0 && !toldFive) {
            val rate = (e.fuel - fuel0) / (now - since)
            val leftS = if (rate > 0) (w - e.fuel) / rate else Double.POSITIVE_INFINITY
            if (leftS <= COUNTDOWN_S) {
                toldFive = true
                if (leftS > COUNTDOWN_S - 1.5 && (w - fuel0) / rate >= COUNTDOWN_MIN_S) call("five_s", Priority.URGENT, 1.5)
            }
        }
    }

    /** The planned fill; more if the stop came early, and enough for the flag if there was no plan. */
    private fun fuelWanted(): Double? {
        val burn = e.fuelPerLap()
        if (e.fuelOn != true || burn <= 0) return null
        val stints = plan?.strategies?.get(0)?.stints.orEmpty()
        var load: Double
        if (stints.size > 1) {
            load = stints[1].fuelLoad
            val box = planBox
            val boxed = e.actualBoxes.lastOrNull()
            if (box != null && box != 0 && boxed != null && boxed < box) load += burn * (box - boxed)
        } else {
            val left = e.lapsLeft() ?: return null
            load = burn * (left - (if (e.lateStop) 0 else 1) + RESERVE_LAPS)
        }
        val w = minOf(e.capacity, Math.ceil(load))
        return if (w > e.stopFuel + 0.5) w else null
    }

    companion object {
        const val FLASH_GAP_S = 0.7
        val FLASH_CHOICES = listOf("box_now", "box", "fuel", "laps", "position", "last", "tyres", "pace", "stay_out", "tyre_life", "mistakes",
            "overtakes", "mood", "target", "corner", "place_up", "place_down", "new_tyres", "boxing", "repeat", "mute", "none")
        val FLASH_DEFAULTS = mapOf(2 to "box_now", 3 to "box", 4 to "new_tyres", 5 to "boxing")
        private const val COUNTDOWN_S = 5.0
        private const val COUNTDOWN_MIN_S = 8.0
        private const val PUSH_LAPS = 5
        private const val ROLLING_START_M = 150.0        // a lap that began this far from where it ended is short
        private const val PUSH_SPARE_LAPS = 0.75
        private const val PUSH_SPARE_ONE_LAP = 3.0       // with only the start lap to go on, its burn is a poor guide
        private const val DELTA_MAX_S = 5.0
        private const val LEVEL_S = 0.05
        private const val SAME_CORNER_M = 60.0
        private const val RESERVE_LAPS = 0.5
        private const val CORNER_LOSS_S = 0.2
        private val RACE_MARKS = listOf(0.5)
        private val FREE_MARKS = listOf(1.0 / 3, 2.0 / 3)
        private val KEYS = listOf("track_position", "speed_kmh", "throttle", "brake", "steering", "ang_y")

        fun line(s: List<Snap>): Pair<DoubleArray, DoubleArray> =
            Np.cummax(DoubleArray(s.size) { s[it].f("track_position") }) to DoubleArray(s.size) { s[it].f("t") }

        fun spareWords(laps: Double): String {
            if (laps < 0.95) return "most of a lap"
            if (laps < 1.25) return "a lap"
            val n = Math.floor(laps * 2 + 0.05) / 2
            return (if (n == Math.floor(n)) n.toInt().toString() else n.toString()) + " laps"
        }
    }
}
