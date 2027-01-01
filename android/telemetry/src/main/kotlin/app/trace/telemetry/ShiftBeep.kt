package app.trace.telemetry

/** sounds.ShiftBeep: once as the revs climb past the target in a gear, then not again until you shift or lift. */
class ShiftBeep {
    private var armed = true
    private var gear: Int? = null

    /** [target]: the rpm to beep at, 0 for GT7's own shift light. */
    fun update(d: Map<String, Any?>, target: Int): Boolean {
        fun n(k: String) = (d[k] as? Number)?.toDouble() ?: 0.0
        val rpm = n("rpm"); val g = n("gear").toInt()
        val at = if (target > 0) target.toDouble() else n("rpm_warning")
        if (g != gear) { gear = g; armed = !(at > 0 && rpm >= at) }          // still falling from the last gear: wait for it to drop first
        if (at <= 0 || g < 1 || d["car_on_track"] != true || d["paused"] == true || d["loading"] == true) return false
        val top = (d["gear_ratios"] as? List<*>)?.count { ((it as? Number)?.toDouble() ?: 0.0) > 0 } ?: 0
        if (top > 0 && g >= top) return false                                // nothing left to shift to
        if (rpm < at * 0.95) { armed = true; return false }
        if (rpm >= at && armed && n("throttle") > 0.5) { armed = false; return true }
        return false
    }
}
