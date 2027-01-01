package app.trace.telemetry

/** core/timed.py: a race on time. GT7 sends no race length for one, so you say how long it is: then it starts and ends by itself. */
class TimedRace {
    @Volatile var minutes = 0.0          // the length, 0 when nobody said
    private var answered = false
    @Volatile var skipped = false; private set
    @Volatile var done = false; private set
    var finished = false; private set    // true for the packet that crosses the line after time is up
    private var t0: Double? = null
    private var pausedAt: Double? = null
    private var lap = 0
    private var leftSince: Double? = null
    private var askSince: Double? = null

    /** Out of the session, or started again. */
    fun leave() { answered = false; skipped = false; done = false; finished = false; t0 = null; pausedAt = null; lap = 0; leftSince = null; askSince = null }
    fun answer(m: Double) { minutes = m; answered = true; skipped = false }
    /** It isn't a race on time. */
    fun skip() { skipped = true }
    /** Samples a second to record now. */
    fun rate(hz: Int, p: Packet) = if (racing(p)) rate(hz, minutes) else hz

    private fun n(p: Packet, k: String) = (p[k] as? Number)?.toInt() ?: 0
    private fun here(p: Packet) = n(p, "total_laps") == 0 && p["car_on_track"] == true && p["loading"] != true && n(p, "lap_number") >= 0

    /** This is a race on time of a known length. A place in the field tells it from a time trial. */
    fun racing(p: Packet) = here(p) && minutes > 0 && !done && !skipped && (answered || n(p, "current_position") > 0)

    /** Nobody said how long this race is, and GT7 doesn't know either. */
    fun ask(p: Packet, now: Double): Boolean {
        if (!(here(p) && minutes <= 0 && !done && !skipped && n(p, "current_position") > 0)) { askSince = null; return false }
        val since = askSince ?: now.also { askSince = it }
        return now - since >= ASK_S
    }

    /** Call once per packet. */
    fun feed(p: Packet, now: Double) {
        finished = false
        val newLap = n(p, "lap_number"); val loading = p["loading"] == true
        if (n(p, "total_laps") > 0 || newLap < 0 || newLap < lap || loading) {
            val since = leftSince
            if (since == null) leftSince = now
            else if (now - since >= (if (loading && newLap >= lap) LOADING_S else LEFT_S)) leave()
            return
        }
        leftSince = null
        if (p["paused"] == true) { if (pausedAt == null) pausedAt = now; return }
        pausedAt?.let { at -> t0 = t0?.plus(now - at); pausedAt = null }
        if (newLap >= 1 && t0 == null && p["car_on_track"] == true) t0 = now
        val crossed = newLap > lap && lap >= 1
        lap = newLap
        val from = t0
        if (crossed && racing(p) && from != null && now - from >= minutes * 60.0 + LATE_S) { done = true; finished = true }
    }

    companion object {
        val PRESETS = listOf(30, 60)     // minutes, one tap each
        private const val LATE_S = 2.0   // GT7's own timer starts a moment before the first lap does
        private const val ASK_S = 1.0
        private const val LEFT_S = 0.15
        private const val LOADING_S = 1.0
        private const val MOST_SAMPLES = 380_000
        private val LENGTH = Regex("(?:(\\d+)\\s*(?:h|:)\\s*)?(?:(\\d+)\\s*(?:m|min|mins|minutes)?)?")

        /** 90, 1:30, 1h30 or 24h as minutes, or null when it isn't a length from 1 minute to 24 hours. */
        fun minutesOf(text: String): Int? {
            val m = LENGTH.matchEntire(text.trim().lowercase(java.util.Locale.ROOT)) ?: return null
            val (h, min) = m.destructured
            if (h.isEmpty() && min.isEmpty()) return null
            val n = (if (h.isEmpty()) 0L else h.toLongOrNull() ?: return null) * 60 + (if (min.isEmpty()) 0L else min.toLongOrNull() ?: return null)
            return n.toInt().takeIf { n in 1..1440 }
        }

        /** Samples a second for a race this long: fewer for one of many hours, so all of it fits in the recording. */
        fun rate(hz: Int, minutes: Double) = if (minutes > 0) minOf(hz, maxOf(1, (MOST_SAMPLES / (minutes * 60.0)).toInt())) else hz
    }
}
