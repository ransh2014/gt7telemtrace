package app.trace.telemetry.raceeng

import app.trace.telemetry.Coach
import app.trace.telemetry.Corners
import app.trace.telemetry.Frame
import app.trace.telemetry.LiveCoach
import app.trace.telemetry.Np
import app.trace.telemetry.Reviews
import kotlin.math.abs

/**
 * raceeng/drive.py: corner trainer, qualifying mode, target time, mistakes, overtakes, tyre life and long races. Gets each
 * finished lap from Extras and speaks through the same radio.
 */
class Drive(private val e: LiveEngineer, private val x: Extras) {
    class Mistake(val lap: Int, val kind: String, val turn: Int?, val cost: Double)

    val mood = Mood(e) { key, priority, ttl, radioKey -> x.call(key, priority, ttl, radioKey) }
    var quali = false
    var overtakesOn = true
    var tyreLifeOn = true
    var mistakesOn = true
    var enduranceOn = true
    /** Corner being trained; 0: none. */
    var turn = 0
        set(n) { if (n != field) { field = n; ref = null; span = null; cornerBest = null; cornerLast = 0.0; cue.setTips(emptyList()) } }
    /** Lap time to hit; 0: none. */
    var target = 0.0
        set(s) { if (s != field) { field = s; toldUnreachable = false } }

    private var drivingSince = 0.0
    private var seenAt: Double? = null
    private var breaks = 0

    private var recent: List<Frame> = emptyList()
    private var flat = 0
    private var pushed = false
    private var burn: Double? = null
    private var fuelAt: Double? = null
    private var fuelNow = 0.0
    private var toldUnreachable = false
    private var ref: Frame? = null
    private var span: Pair<Double, Double>? = null
    private var cornerBest: Pair<Double, Frame>? = null
    private var cornerLast = 0.0
    private val cue = LiveCoach()
    private var lapLen = 0.0

    private var raceLap = 0
    private val places = ArrayList<Pair<Int, Int>>()
    private var startPos = 0
    private var moved = false                    // the game keeps the position live
    private val waiting = ArrayList<Pair<Int, Int>>()      // places changed while standing: a pit stop, or just bad luck?
    private var pitPlaces = 0                    // won (+) or lost (-) around the stops
    private var pos = 0
    private var events = ArrayList<Pair<Double, String>>()
    val mistakes = ArrayList<Mistake>()
    private var locked: Double? = null
    private var spinning: Double? = null
    private val toldTyres = HashSet<Int>()
    private var stint = 0
    private var hours = 0
    private var done = false

    init { x.onLap = ::lap }

    /** A new track or car. */
    fun reset() {
        recent = emptyList(); flat = 0; pushed = false; burn = null; fuelAt = null; toldUnreachable = false
        ref = null; span = null; cornerBest = null; cornerLast = 0.0; cue.setTips(emptyList()); lapLen = 0.0
        mood.reset()
        newRace()
    }

    private fun newRace() {
        raceLap = 0; places.clear(); waiting.clear(); startPos = 0; pos = 0; moved = false; pitPlaces = 0; events = ArrayList(); mistakes.clear(); locked = null; spinning = null
        toldTyres.clear(); stint = 0; hours = 0; done = false
    }

    private fun speak(parts: List<String>, priority: Int = Priority.COACH, key: String = "lap_end", ttl: Double = 20.0) {
        val text = parts.filter { it.isNotEmpty() }.joinToString(" ")
        if (text.isNotEmpty()) e.rawCall(text, priority, key, ttl)
    }

    /** Call after Extras.feed with the same snapshot. */
    fun feed(d: Snap, now: Double) {
        if (d.isEmpty() || d.f("loading") != 0.0 || d.f("paused") != 0.0) return
        if (e.lap != 0 && e.lap < raceLap) {                      // restarted
            if (!done) mood.restarted(now)
            newRace()
        }
        if (e.finished) {
            if (!done && raceLap > 0) { done = true; recap() }
            return
        }
        if (e.lap != 0 && done) newRace()
        val speed = d.f("speed_kmh")
        val at = d.f("track_position")
        breakTime(speed, now)
        if (e.lap != 0) {
            raceLap = e.lap
            watchPlaces(d)
            watchMistakes(d, speed, at, now)
            if (e.stops != stint) { stint = e.stops; toldTyres.clear() }
        } else {
            fuelNow = d.f("fuel_remaining")
            watchMistakes(d, speed, at, now)
            if (quali && !pushed && lapLen > 0 && at > 0.85 * lapLen && x.bestS == null) {
                pushed = true
                speak(listOf("Get ready. Push from the line."), key = "quali", ttl = 8.0)
            }
        }
        val c = cue.update(at, speed)
        if (c != null && e.saving == null) e.rawCall("$c.", Priority.COACH, "heads_up", 1.5)
    }

    private fun breakTime(speed: Double, now: Double) {
        if (speed < 5.0) return
        val seen = seenAt
        if (seen == null || now - seen > GAP_S) { drivingSince = now; breaks = 0 }
        seenAt = now
        val n = Math.floor((now - drivingSince) / BREAK_EVERY_S).toInt()
        if (enduranceOn && n > breaks) {
            breaks = n
            speak(listOf("You've been driving for ${2 * n} hours. Take a break " +
                if (e.lap == 0) "when it's safe." else "at the next stop if you can."), Priority.INFO, "break", 120.0)
        }
    }

    // -- places ---------------------------------------------------------------------------------
    /** Some races send only your grid slot, so places can also be tapped in (place_up / place_down). */
    private fun watchPlaces(d: Snap) {
        val p = d.f("current_position").toInt()
        if (p <= 0) return
        if (startPos == 0) startPos = p
        else if (pos != 0 && p != pos) {
            moved = true
            repeat(abs(pos - p)) { waiting.add(e.lap to if (p < pos) 1 else -1) }
        }
        pos = p
        if (waiting.isEmpty()) return
        if (e.stopPlaces) { pitPlaces += waiting.sumOf { it.second }; waiting.clear() }
        else if (!e.standing) { places.addAll(waiting); waiting.clear() }
    }

    private fun tapPlace(step: Int): String {
        if (e.lap == 0 || e.finished) return "Tell me about places during a race."
        places.add(e.lap to step)
        val net = places.sumOf { it.second }
        val where = if (startPos != 0 && pos == startPos) " P${maxOf(1, startPos - net)}." else ""
        return (if (step > 0) "Place gained." else "Place lost.") + where
    }

    fun overtakes(): String {
        val up = places.filter { it.second > 0 }.map { it.first }
        val down = places.filter { it.second < 0 }.map { it.first }
        if (up.isEmpty() && down.isEmpty() && !moved) return "No places gained or lost that I know of. GT7 may not send them: tap plus or minus one place."
        val net = if (moved) startPos - pos else up.size - down.size
        var text = if (net > 0) "Up $net" else if (net < 0) "Down ${-net}" else "Level"
        text += if (net != 0) " place${if (abs(net) != 1) "s" else ""} overall." else " on places overall."
        if (startPos != 0) text = "Started P$startPos, now P${maxOf(1, startPos - net)}. $text"
        fun on(nums: List<Int>) = nums.distinct().sorted().let { if (it.size <= PLACE_LAPS) " on " + Say.lapsWords(it) else "" }
        if (up.isNotEmpty()) text += " Gained ${up.size}${on(up)}."
        if (down.isNotEmpty()) text += " Lost ${down.size}${on(down)}."
        if (pitPlaces != 0) {
            val n = abs(pitPlaces)
            text += " Pit stops ${if (pitPlaces < 0) "cost" else "gained"} you $n place${if (n != 1) "s" else ""}."
        }
        return text
    }

    // -- mistakes -------------------------------------------------------------------------------
    private fun watchMistakes(d: Snap, speed: Double, at: Double, now: Double) {
        fun add(kind: String) {
            if (events.takeLast(3).none { it.second == kind && at - it.first <= 150.0 }) events.add(at to kind)
        }
        if (e.resetAt == now && e.lap != 0) { events.add(at to "reset"); cue.setTips(emptyList()) }
        if (wheelsOff(d["surface_type"]) >= 2 && speed > 30) add("off")
        if (abs(d.f("ang_y")) > SPIN_YAW && speed > 15) {
            val since = spinning ?: now
            spinning = since
            if (now - since >= SPIN_S) add("spin")
        } else spinning = null
        if (d.f("brake") > 0.3 && speed > 40 && minOf(d.f("tyre_slip_fl", 1.0), d.f("tyre_slip_fr", 1.0)) < LOCK_SLIP) {
            val since = locked ?: now
            locked = since
            if (now - since >= LOCK_S) add("lock-up")
        } else locked = null
    }

    /** What each moment cost against your best lap; null when there is nothing to compare with or a stop was made. */
    private fun priceMistakes(lap: Int, samples: List<Snap>): Mistake? {
        val ev = events
        events = ArrayList()
        val line = x.bestLine
        val stopped = e.actualBoxes.any { it == lap || it == lap - 1 }
        if (ev.isEmpty() || line == null || stopped || lap <= 1 || samples.size < 20) return null
        val (p, t) = Extras.line(samples)
        ev.firstOrNull { it.second == "reset" }?.let {        // metres driven are out of step with the track from there: the whole lap is the price
            val cost = t.last() - line.second.last()
            if (cost < MISTAKE_MIN_S) return null
            return Mistake(lap, "reset", turnAt(it.first), cost).also { m -> mistakes.add(m) }
        }
        fun behind(m: Double) = Np.interp(m, p, t) - Np.interp(m, line.first, line.second)
        val found = ArrayList<Mistake>()
        var until = -1.0
        for ((i, one) in ev.withIndex()) {
            val at = one.first
            if (at < until) continue                              // the same moment
            until = at + MISTAKE_AFTER_M
            val kind = ev.drop(i).filter { it.first < until }.map { it.second }.minByOrNull { RANK.getValue(it) }!!
            val cost = behind(minOf(until, p.last())) - behind(maxOf(0.0, at - 30.0))
            if (cost in MISTAKE_MIN_S..MISTAKE_MAX_S) found.add(Mistake(lap, kind, turnAt(at), cost))
        }
        mistakes.addAll(found)
        return found.maxByOrNull { it.cost }
    }

    private fun turnAt(at: Double): Int? {
        val best = x.bestSamples ?: return null
        return Corners.detectCorners(Corners.frameFromSamples(best))
            .firstOrNull { (it.brakePos ?: it.start) - 30.0 <= at && at <= it.end + 100.0 }?.number
    }

    fun mistakesWords(): String {
        val worst = mistakes.maxByOrNull { it.cost } ?: return "No costly mistakes so far."
        val n = mistakes.size
        return "$n mistake${if (n != 1) "s" else ""} cost about ${Py.fx(Py.sum(n) { mistakes[it].cost }, 1)} seconds. The biggest was the ${worst.kind} " +
            "on lap ${worst.lap}${if (worst.turn != null) " at turn ${worst.turn}" else ""}, ${Py.fx(worst.cost, 1)} seconds."
    }

    // -- a lap is over --------------------------------------------------------------------------
    /** From Extras, before it updates the best lap. [best]: best lap time until now, or null. */
    private fun lap(lap: Int, seconds: Double, samples: List<Snap>, clean: Boolean, best: Double?) {
        val racing = e.lap > 0
        val parts = ArrayList<String>()
        mood.lap(seconds, samples, clean, events.size)
        if (samples.isNotEmpty()) lapLen = maxOf(lapLen, samples.last().f("track_position"))
        if (racing && mistakesOn) priceMistakes(lap, samples)?.let {
            parts.add("That ${it.kind}${if (it.turn != null) " at turn ${it.turn}" else ""} cost about ${Py.fx(it.cost, 1)} seconds.")
        } else events = ArrayList()
        val frame = if (clean && samples.isNotEmpty()) Corners.frameFromSamples(samples) else null
        if (!clean) cue.setTips(emptyList())
        else {
            if (!racing && quali) parts.add(qualiWords(seconds, best))
            if (target > 0 && (!racing || lap % 3 == 0)) parts.add(versusTarget(seconds, frame))
            if (turn != 0) parts.add(train(frame))
            if (frame != null) recent = (recent + frame).takeLast(6)
        }
        speak(parts)
        if (racing) {
            if (tyreLifeOn) tyreCall()
            if (enduranceOn) hourly()
        }
    }

    // -- qualifying -----------------------------------------------------------------------------
    private fun qualiWords(s: Double, best: Double?): String {
        val was = fuelAt
        fuelAt = fuelNow
        if (was != null && was - fuelNow > 0.05) burn = was - fuelNow
        val laps = burn?.let { fuelNow / it } ?: Double.POSITIVE_INFINITY
        var text = "${Say.lapWords(s)}."
        if (best == null) text += " That's your banker. Go again."
        else if (s < best - 0.001) {
            flat = 0
            text += " New best, by ${Say.tenths(best - s)}. Go again."
        } else {
            flat++
            text += " ${cap(Say.tenths(s - best))} off your best."
            if (flat >= FLAT_LAPS) { text += " You're not getting quicker. Back off for a lap, then go again."; flat = 0 }
            else if (s - best <= CLOSE_S) text += " Close. Go again."
        }
        if (laps < 1.05) text = text.replace(" Go again.", "") + " You're out of fuel for another lap."
        else if (laps < 2.05) text += " Fuel for one more."
        return text
    }

    // -- target ---------------------------------------------------------------------------------
    private fun versusTarget(s: Double, frame: Frame?): String {
        val off = s - target
        if (off <= 0.0005) return if (off < -0.05) "That's your target, by ${Say.tenths(-off)}." else "That's your target."
        var text = "${cap(Say.tenths(off))} off your target."
        val p = Reviews.perfectLap((recent + listOfNotNull(frame)).mapIndexed { i, f -> i.toString() to f })
        if (p != null && p.timeS > target + 0.05 && recent.size >= 3) {
            if (!toldUnreachable) {
                toldUnreachable = true
                text += " Your best corners add up to ${Say.lapWords(p.timeS)}, so you'll need something new for it."
            }
        } else if (p?.turn != null && p.turnS >= 0.1) text += " Turn ${p.turn} has the most in it."
        return text
    }

    // -- one corner -----------------------------------------------------------------------------
    private fun train(frame: Frame?): String {
        if (frame == null) return ""
        if (ref == null) {
            val c = Corners.detectCorners(frame).firstOrNull { it.number == turn } ?: return "I can't find turn $turn on this track."
            ref = frame
            span = Reviews.span(c)
        }
        val (a, b) = span!!
        val d = Corners.prepare(frame)
        if (d == null || Np.max(d["track_position"]) < b) return ""
        val s = Corners.timeBetween(d, a, b)
        cornerLast = s
        val best = cornerBest
        val name = "Turn $turn"
        var tip: Coach.Tip? = null
        if (best != null) {
            val mid = (a + b) / 2
            tip = Coach.analyse(frame, best.second, 99).filter { abs(it.apex - mid) <= maxOf(150.0, b - mid) }.minByOrNull { abs(it.apex - mid) }
                ?.let { Coach.Tip(it.corner, it.apex, it.brakePos, it.kind, it.text, it.cue.replace("Turn ${it.corner}.", "Turn $turn."), it.timeS, it.estS) }
        }
        cue.setTips(listOfNotNull(tip))
        if (best == null || s < best.first) cornerBest = s to frame
        if (best == null) return "$name, ${Py.fx(s, 1)} seconds. That's the one to beat."
        val off = s - best.first
        if (off <= -0.05) return "$name, best yet by ${Say.tenths(-off)}."
        if (off < 0.05) return "$name, same as your best."
        val advice = if (tip != null && ". " in tip.cue) " ${tip.cue.substringAfter(". ")}." else ""
        return "$name, ${Say.tenths(off)} off your best there.$advice"
    }

    // -- tyres ----------------------------------------------------------------------------------
    /** About how many good laps these tyres have left, or null. Only from laps on this compound that show real wear. */
    private fun goodLaps(): Int? {
        if (e.wear == false || e.lap == 0) return null
        val m = e.buildModel() ?: return null
        val deg = m.deg[e.compound] ?: 0.0
        if (deg < 0.01 || (m.nLaps[e.compound] ?: 0) < 6) return null
        return maxOf(0, Math.rint(TYRES_DONE_S / deg).toInt() - e.age)
    }

    fun tyreLife(): String {
        if (e.wear == false) return "Tyre wear is off."
        val n = goodLaps() ?: return "I can't tell yet. I need more laps on these tyres."
        return if (n == 0) "These tyres are about done." else "About $n good lap${if (n != 1) "s" else ""} left in these tyres, going by your pace."
    }

    private fun tyreCall() {
        val n = goodLaps() ?: return
        val left = e.lapsLeft() ?: return
        if (n >= left) return
        val mark = TYRE_CALLS.sorted().firstOrNull { n <= it } ?: return
        if (mark in toldTyres) return
        toldTyres.addAll(TYRE_CALLS.filter { it >= mark })
        speak(listOf(tyreLife()), Priority.INFO, "tyre_life", 40.0)
    }

    // -- long races -----------------------------------------------------------------------------
    private fun longRace(): Boolean {
        if (e.timed()) return e.setup.minutes * 60.0 >= ENDURANCE_MIN_S
        val times = e.liveLaps.filter { it.usable() }.map { it.timeS }
        return times.isNotEmpty() && e.total * Py.median(times) >= ENDURANCE_MIN_S
    }

    private fun hourly() {
        val n = Math.floor(e.elapsed() / 3600.0).toInt()
        if (n <= hours || !longRace()) return
        hours = n
        val left = e.lapsLeft()
        if (left == null || left <= 2) return
        val parts = arrayListOf("$n hour${if (n != 1) "s" else ""} done, about $left laps to go.")
        val times = e.liveLaps.takeLast(15).filter { it.usable() }.map { it.timeS }
        if (times.isNotEmpty()) parts.add("You're lapping in ${Say.lapWords(Py.median(times))}.")
        parts.add(if (e.boxLap != null) "Next stop, lap ${e.boxLap}." else if (e.plan != null) "No more stops." else "")
        speak(parts, Priority.INFO, "hour", 90.0)
    }

    // -- the end --------------------------------------------------------------------------------
    private fun recap() {
        val lines = ArrayList<String>()
        if ((places.isNotEmpty() || moved) && overtakesOn) lines.add(overtakes().replace(", now P", ", finished P"))
        if (mistakes.isNotEmpty() && mistakesOn) lines.add(mistakesWords())
        if (lines.isEmpty()) return
        e.debrief += "\n" + lines.joinToString("\n")
        speak(lines, Priority.INFO, "recap", 90.0)
    }

    fun answer(q: String): String {
        val text = when (q) {
            "tyre_life" -> tyreLife()
            "overtakes" -> overtakes()
            "mistakes" -> mistakesWords()
            "corner" -> {
                val best = cornerBest
                if (turn == 0) "Pick a corner to train in engineer setup first."
                else if (best == null) "No clean lap through turn $turn yet."
                else {
                    val off = cornerLast - best.first
                    "Turn $turn, " + if (off < 0.05) "last time was your best." else "${Say.tenths(off)} off your best last time."
                }
            }
            "target" -> {
                val best = x.bestS
                if (target <= 0) "No target set." else "Target ${Say.lapWords(target)}." +
                    if (best == null) "" else if (best <= target) " You've done it." else " You're ${Say.tenths(best - target)} away."
            }
            "mood" -> mood.wordsNow()
            in COMMANDS -> tapPlace(if (q == "place_up") 1 else -1)
            else -> "Say again?"
        }
        e.radio.busyUntil = minOf(e.radio.busyUntil, e.now)
        e.radio.push(Call(text, Priority.URGENT, "answer", e.now + 15.0, e.now))
        return text
    }

    private fun cap(s: String) = s.replaceFirstChar { it.uppercaseChar() }

    companion object {
        val QUESTIONS = listOf("tyre_life", "overtakes", "mistakes", "corner", "target", "mood")
        val COMMANDS = listOf("place_up", "place_down")
        private const val CLOSE_S = 0.3
        private const val FLAT_LAPS = 3
        private const val MISTAKE_MIN_S = 0.5
        private const val MISTAKE_MAX_S = 60.0
        private const val MISTAKE_AFTER_M = 500.0
        private const val LOCK_S = 0.4
        private const val LOCK_SLIP = 0.6
        private const val PLACE_LAPS = 4             // name the laps places changed on, up to this many
        private const val SPIN_YAW = 1.4
        private const val SPIN_S = 0.3
        private const val TYRES_DONE_S = 1.5
        private val TYRE_CALLS = listOf(5, 2)
        private const val ENDURANCE_MIN_S = 3600.0
        private const val BREAK_EVERY_S = 7200.0
        private const val GAP_S = 600.0
        private val RANK = mapOf("spin" to 0, "off" to 1, "lock-up" to 2)

        /** How many wheels are on dirt, grass, sand or snow, from GT7's surface letters. */
        fun wheelsOff(v: Any?): Int = when (v) {
            is String -> v.count { it in "DGSs" }
            is List<*> -> v.count { it in setOf("D", "G", "S", "s") }
            else -> 0
        }
    }
}
