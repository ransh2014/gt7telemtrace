package app.trace.telemetry.raceeng

/** raceeng/pits.py: times one pit stop from the snapshots. */
class StopWatch {
    /** rate and fuelS are null when they could not be timed. */
    class Stop(val stand: Double, val added: Double, val rate: Double?, val fuelS: Double?, val lane: Double?)

    private var holdV: Double? = null
    private var holdT = 0.0
    private var steadyV: Double? = null
    private var steadyT = 0.0
    private var autoV: Double? = null
    private var autoT = 0.0
    /** Last moment GT7 was driving the car down the pit lane. */
    var laneAt: Double? = null
        private set
    private var t0: Double? = null
    private var t1 = 0.0
    var lane: Double? = null
        private set
    private var rise0: Pair<Double, Double>? = null
    private var rise1: Pair<Double, Double>? = null
    private var f0 = 0.0
    private var top = 0.0

    /** Forget the stop (it is over, or a pause spoilt it), not the pit lane. */
    fun clear() { t0 = null; t1 = 0.0; lane = null; rise0 = null; rise1 = null; f0 = 0.0; top = 0.0 }

    fun feed(now: Double, speed: Double, fuel: Double, handsOff: Boolean = false) {
        val v = holdV
        if (v == null || Math.abs(speed - v) > HOLD_TOL_KMH) { holdV = speed; holdT = now }
        else if (now - holdT >= HOLD_S && v in Pits.LANE_LO..Pits.LANE_HI) { steadyV = v; steadyT = now }
        val limit = Math.floor(speed / 10.0 + 0.5) * 10.0
        if (!handsOff || Math.abs(speed - limit) > AUTO_TOL_KMH || limit !in Pits.LANE_LO..Pits.LANE_HI) autoV = null
        else if (autoV != limit) { autoV = limit; autoT = now }
        else if (now - autoT >= AUTO_HOLD_S) { steadyV = limit; steadyT = now; laneAt = now }
        if (speed >= STOP_KMH) return
        if (t0 == null) {
            t0 = now; f0 = fuel; top = fuel
            if (steadyV != null && now - steadyT <= LANE_TO_BOX_S) lane = steadyV
        }
        t1 = now
        if (fuel > top + 0.001) {
            if (rise0 == null) rise0 = now to fuel
            rise1 = now to fuel
            top = fuel
        }
    }

    fun result(): Stop? {
        val start = t0 ?: return null
        val added = top - f0
        var rate: Double? = null
        var fuelS: Double? = null
        val a = rise0
        val b = rise1
        if (added < MIN_FUEL) fuelS = 0.0
        else if (a != null && b != null && b.first - a.first >= RATE_MIN_S && b.second - a.second >= 2.0) {
            rate = (b.second - a.second) / (b.first - a.first)
            fuelS = added / rate
        }
        return Stop(t1 - start, added, rate, fuelS, lane)
    }

    private companion object {
        const val STOP_KMH = 5.0
        const val HOLD_TOL_KMH = 1.5
        const val HOLD_S = 2.0
        const val AUTO_TOL_KMH = 0.4        // GT7 drives down the pit lane itself: no pedals, dead on 60 or 80
        const val AUTO_HOLD_S = 0.6
        const val RATE_MIN_S = 0.7
        const val LANE_TO_BOX_S = 5.0
        const val MIN_FUEL = 0.5
    }
}

object Pits {
    const val LANE_LO = 40.0
    const val LANE_HI = 120.0
    const val LOSS = "pit_loss_s"
    const val RATE = "refuel_rate"
    const val TYRE = "tyre_change_s"
    const val LIMITER = "limiter_kmh"
    const val KEEP = 5
    private val limits = linkedMapOf(LOSS to 3.0..90.0, RATE to 0.1..100.0, TYRE to 0.5..30.0, LIMITER to LANE_LO..LANE_HI)

    fun plausible(m: Map<String, Double>) = m.filter { (k, v) -> limits[k]?.contains(v) == true }

    /** What one stop says about the planner's inputs. Anything implausible is left out, never adjusted. */
    fun measure(stop: StopWatch.Stop, lostS: Double?, tyres: Boolean?): Map<String, Double> {
        val out = LinkedHashMap<String, Double>()
        if (stop.rate != null) {
            out[RATE] = stop.rate
            if (stop.lane != null) out[LIMITER] = Math.floor(stop.lane + 0.5)
        }
        val rest = stop.fuelS?.let { maxOf(0.0, stop.stand - it) }
        if (tyres == true && rest != null) out[TYRE] = rest
        if (lostS != null) out[LOSS] = lostS - stop.stand + (if (tyres == false && rest != null) rest else 0.0)
        val ok = plausible(out)
        return if (LOSS in ok) ok else ok - TYRE   // the two share one stretch of time
    }

    /** Median of each value over the last few stops. */
    fun typical(measured: List<Map<String, Double>>): Map<String, Double> {
        val out = LinkedHashMap<String, Double>()
        for (k in limits.keys) {
            val got = measured.mapNotNull { it[k] }.takeLast(KEEP)
            if (got.isNotEmpty()) out[k] = Py.median(got)
        }
        return out
    }
}
