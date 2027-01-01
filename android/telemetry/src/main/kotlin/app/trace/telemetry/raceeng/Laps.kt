package app.trace.telemetry.raceeng

import app.trace.telemetry.numOf

/** raceeng/data.py: one row per complete race lap. */
data class Lap(
    val lap: Int, val timeS: Double, val fuelStart: Double, val fuelUsed: Double, val compound: String,
    val age: Int, val stint: Int, val first: Boolean = false, val pit: Boolean = false, val outLap: Boolean = false,
    val inLap: Boolean = false,         // ended in the pit lane: the box was just past the line
) {
    fun usable() = !(first || pit || outLap || inLap) && timeS > 0
}

object Laps {
    private const val STOP_KMH = 5.0
    private const val STOP_MIN_S = 1.5
    private const val REFUEL_MIN_JUMP = 0.5
    const val DEFAULT_COMPOUND = "Medium"

    private fun f(s: Map<String, Any?>, k: String) = numOf(s[k])

    private const val LATE_STOP = 0.25      // a stop this early in the lap belongs to the way in on the lap before

    /** ("fuel" | "still", when) if fuel rose (up to and including [after]) or the car stood still, else null. */
    private fun findStop(rows: List<Map<String, Any?>>, after: Map<String, Any?>): Pair<String, Double>? {
        var low = f(rows[0], "fuel_remaining")
        var stillSince: Double? = null
        var firstStill: Double? = null
        for (s in rows) {
            val fuel = f(s, "fuel_remaining")
            low = minOf(low, fuel)
            if (fuel - low >= REFUEL_MIN_JUMP) return "fuel" to f(s, "t")
            if (f(s, "speed_kmh") < STOP_KMH) {
                val since = stillSince
                if (since == null) stillSince = f(s, "t") else if (f(s, "t") - since >= STOP_MIN_S && firstStill == null) firstStill = since
            } else stillSince = null
        }
        if (f(after, "fuel_remaining") - low >= REFUEL_MIN_JUMP) return "fuel" to f(after, "t")
        return firstStill?.let { "still" to it }
    }

    fun fromSamples(samples: List<Map<String, Any?>>, compounds: List<String> = emptyList()): List<Lap> {
        val names = compounds.filter { it.isNotEmpty() }.ifEmpty { listOf(DEFAULT_COMPOUND) }
        val groups = ArrayList<ArrayList<Map<String, Any?>>>()
        val nums = ArrayList<Int>()
        for (s in samples) {
            val n = f(s, "lap_number").toInt()
            if (nums.isEmpty() || n != nums.last()) { nums.add(n); groups.add(ArrayList()) }
            groups.last().add(s)
        }
        val out = ArrayList<Lap>()
        var stint = 0
        var age = 0
        var afterStop = false
        var kind: String? = null
        for (i in 0 until groups.size - 1) {
            val n = nums[i]
            val rows = groups[i]
            if (n < 1 || nums[i + 1] != n + 1) continue
            val next = groups[i + 1][0]
            var dur = f(next, "t") - f(rows[0], "t")
            if (dur <= 0) continue
            if (f(next, "last_lap_ms") > 0) dur = f(next, "last_lap_ms") / 1000.0          // GT7's own time; older files don't have it
            val span = f(next, "t") - f(rows[0], "t")
            val before = kind
            val found = if (n > 1) findStop(rows, next) else null
            kind = found?.first
            val stop = found != null
            val last = out.lastOrNull()
            val late = found != null && found.second - f(rows[0], "t") < LATE_STOP * span && last != null && last.lap == n - 1
            if (late) {
                if (last!!.pit && before == "still") out[out.size - 1] = last.copy(pit = false, inLap = true)   // rolling through the pit lane reads as standing
                else { stint++; out[out.size - 1] = last.copy(inLap = true) }
                age = 0; afterStop = false
            }
            val fuel0 = f(rows[0], "fuel_remaining")
            val used = fuel0 - f(next, "fuel_remaining")
            out.add(Lap(n, Py.round(dur, 3), Py.round(fuel0, 4), Py.round(maxOf(0.0, used), 4),
                names[minOf(stint, names.size - 1)], age, stint, first = n == 1, pit = stop, outLap = afterStop))
            age++
            afterStop = stop && !late
            if (afterStop) { stint++; age = 0 }
        }
        return out
    }
}
