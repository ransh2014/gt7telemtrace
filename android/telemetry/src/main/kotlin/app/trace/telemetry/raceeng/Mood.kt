package app.trace.telemetry.raceeng

import kotlin.math.abs

/**
 * raceeng/mood.py: notices when your driving gets ragged and helps instead of nagging. It only looks at the driving and
 * never claims to know how you feel.
 */
class Mood(private val e: LiveEngineer, private val say: (key: String, priority: Int, ttl: Double, radioKey: String) -> Unit) {
    private class L(val s: Double, val clean: Boolean, val mistakes: Int, val saw: Double)

    var on = true
    private var laps: List<L> = emptyList()
    private var starts: List<Double> = emptyList()
    private var total = 0
    private var told = -GAP_LAPS
    private var words = 0
    /** Laps it still keeps its tips to itself. */
    var left = 0
        private set

    init { reset() }

    fun reset() { unhush(); laps = emptyList(); starts = emptyList(); total = 0; told = -GAP_LAPS; words = 0 }

    private fun hush() { left = QUIET_LAPS; e.radio.chattiness = "quiet" }
    private fun unhush() { left = 0; e.radio.chattiness = e.setup.chattiness }

    /** 0 is calm, 1 is very ragged. */
    private fun score(): Double {
        val last = laps.takeLast(2)
        var points = minOf(0.6, 0.2 * last.sumOf { it.mistakes })
        val clean = laps.dropLast(2).filter { it.clean && it.mistakes == 0 }.takeLast(12)
        if (clean.size >= MIN_LAPS) {
            val pace = Py.median(clean.map { it.s })
            val saw = Py.median(clean.map { it.saw })
            points += 0.2 * last.count { it.s > OFF_PACE * pace }
            if (saw != 0.0 && last.all { it.saw > SAWING * saw }) points += 0.3
        }
        return minOf(1.0, points)
    }

    fun lap(seconds: Double, samples: List<Snap>, clean: Boolean, mistakes: Int) {
        total++
        laps = (laps + L(seconds, clean, mistakes, corrections(samples))).takeLast(40)
        if (left > 0 && --left == 0) unhush()
        if (!on || laps.size < 2) return
        val s = score()
        if (s >= MESSY && total - told >= GAP_LAPS) {
            words++
            val again = words > 1 || s >= BAD
            speak(if (again && (words > 1 || e.lap == 0)) "take_break" else "calm")
        } else if (words > 0 && s < 0.2) {
            words = 0
            unhush()
            say("settled", Priority.INFO, 20.0, "mood")
        }
    }

    private fun speak(key: String) { told = total; say(key, Priority.INFO, 25.0, "mood"); hush() }

    /** The lap count went back before you finished: three times in ten minutes is frustration. */
    fun restarted(now: Double) {
        starts = starts.filter { now - it < RESTART_WINDOW_S } + now
        if (on && starts.size >= RESTARTS) { starts = emptyList(); speak("restarts") }
    }

    /** For "how am I doing?". */
    fun wordsNow(): String {
        if (laps.size < 2) return "Too early to say. Give me a couple of laps."
        val n = laps.takeLast(2).sumOf { it.mistakes }
        val times = laps.takeLast(6).filter { it.clean }.map { it.s }
        val spread = if (times.size >= 3) times.max() - times.min() else Double.POSITIVE_INFINITY
        if (score() >= MESSY) return if (n > 0) "It's been messy. $n moment${if (n != 1) "s" else ""} in two laps. Slow in, tidy out, and it comes back."
            else "You're off your usual pace. Breathe, hit your marks, and it comes back."
        if (spread <= 0.5) return "Really tidy. Your last ${times.size} clean laps are within ${Py.fx(maxOf(0.1, spread), 1)} seconds."
        return "You're doing fine. Nice and clean."
    }

    companion object {
        private const val MESSY = 0.5
        private const val BAD = 0.8
        private const val OFF_PACE = 1.015
        private const val SAWING = 1.5
        private const val QUIET_LAPS = 2
        private const val GAP_LAPS = 3
        private const val RESTARTS = 3
        private const val RESTART_WINDOW_S = 600.0
        private const val MIN_LAPS = 3

        /** Changes of direction on the wheel and pedals per kilometre: how much you're fighting the car. */
        fun corrections(s: List<Snap>): Double {
            if (s.size < 20) return 0.0
            val km = (s.last().f("track_position") - s.first().f("track_position")) / 1000.0
            if (km <= 0.2) return 0.0
            var n = 0
            for ((key, step) in listOf("steering" to 0.08, "throttle" to 0.25, "brake" to 0.25)) {
                var turn = s[0].f(key)
                var way = 0
                for (x in s) {
                    val v = x.f(key)
                    if (abs(v - turn) >= step && (way == 0 || (v > turn) != (way > 0))) { n++; way = if (v > turn) 1 else -1; turn = v }
                    else if ((v > turn) == (way > 0)) turn = v
                }
            }
            return n / km
        }
    }
}
