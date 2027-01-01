package app.trace.telemetry

import kotlin.math.max
import kotlin.math.min

/** chassis_events.py: where on a lap the car locked a wheel, spun the rears, touched the ground or hit a kerb. */
object ChassisEvents {
    private const val MIN_SPEED_KMH = 30.0
    private const val MERGE_GAP_M = 8.0
    private const val MIN_SAMPLES = 2
    val LABELS = linkedMapOf("lockup" to "Front lock-up", "wheelspin" to "Rear wheelspin", "bottoming" to "Bottoming out", "kerb" to "Kerb strike")

    class Event(val kind: String, val startM: Double, val endM: Double, val tS: Double, val peak: Double)

    /** Runs of true, merged when close along the track, single samples dropped. */
    private fun runs(mask: (Int) -> Boolean, pos: DoubleArray, t: DoubleArray, v: DoubleArray, kind: String, lowest: Boolean): List<Event> {
        val groups = ArrayList<ArrayList<Int>>()
        for (i in pos.indices) if (mask(i)) {
            val last = groups.lastOrNull()?.last()
            if (last != null && pos[i] - pos[last] <= MERGE_GAP_M && i - last <= 5) groups.last().add(i) else groups.add(arrayListOf(i))
        }
        return groups.filter { it.size >= MIN_SAMPLES }.map { g -> Event(kind, pos[g.first()], pos[g.last()], t[g.first()], if (lowest) g.minOf { v[it] } else g.maxOf { v[it] }) }
    }

    /** All of them on one lap, in track order. */
    fun detect(df: Frame): List<Event> {
        if (!df.has("track_position") || df.n < 20) return emptyList()
        val pos = Np.cummax(Np.nanToNum(df["track_position"]))
        fun col(k: String, d: Double) = SetupAdvisor.col(df, k, d)
        val t = col("t", 0.0); val v = col("speed_kmh", 0.0); val thr = col("throttle", 0.0); val brk = col("brake", 0.0)
        val fl = col("tyre_slip_fl", 1.0); val fr = col("tyre_slip_fr", 1.0); val rl = col("tyre_slip_rl", 1.0); val rr = col("tyre_slip_rr", 1.0)
        val front = DoubleArray(df.n) { min(fl[it], fr[it]) }
        val rear = DoubleArray(df.n) { max(rl[it], rr[it]) }
        val out = ArrayList<Event>()
        out += runs({ v[it] > MIN_SPEED_KMH && brk[it] > 0.3 && front[it] < SetupAdvisor.LOCK }, pos, t, front, "lockup", true)
        out += runs({ v[it] > MIN_SPEED_KMH && thr[it] > 0.6 && brk[it] < 0.05 && rear[it] > SetupAdvisor.SPIN }, pos, t, rear, "wheelspin", false)
        if (df.has("ride_height_mm")) {
            val rh = col("ride_height_mm", 999.0)
            out += runs({ v[it] > MIN_SPEED_KMH && rh[it] < SetupAdvisor.BOTTOM_MM }, pos, t, rh, "bottoming", true)
        }
        if (df.strs.containsKey("surface_type")) {
            val s = df.str("surface_type")
            val kerbs = DoubleArray(df.n) { i -> s[i].count { it == 'C' }.toDouble() }
            out += runs({ v[it] > MIN_SPEED_KMH && kerbs[it] > 0 }, pos, t, kerbs, "kerb", false)
        }
        return out.sortedBy { it.startM }
    }
}
