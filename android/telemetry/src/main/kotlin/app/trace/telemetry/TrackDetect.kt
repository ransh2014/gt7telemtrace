package app.trace.telemetry

import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import kotlin.math.abs
import kotlin.math.atan2
import kotlin.math.ceil
import kotlin.math.hypot

/** trackdetect.Stray: notices that the car isn't on the chosen track any more (the box still says last race's track). */
class Stray {
    private var name: String? = null
    private var count = 0
    private var at = 0.0

    fun feed(chosen: String, x: Double, z: Double, speed: Double, now: Double): Boolean {
        if (chosen != name) { name = chosen; count = 0 }
        if (speed < 30.0 || (x == 0.0 && z == 0.0) || now - at < EVERY_S) return false
        at = now
        val way = TrackShape.path(chosen) ?: return false
        val far = way.x.indices.minOf { hypot(way.x[it] - x, way.z[it] - z) } > FAR_M
        count = if (far) count + 1 else 0
        return count >= CHECKS
    }

    private companion object { const val FAR_M = 100.0; const val CHECKS = 5; const val EVERY_S = 1.0 }
}

/**
 * trackdetect.Follow: tells the layout from the road you take. Every layout whose road runs under the car is a candidate, and a turn it
 * doesn't have crosses it out. Many layouts share a start line, so that alone can't say which one it is.
 */
class Follow(private val td: TrackDetect) {
    private class Road(val name: String, val x: DoubleArray, val z: DoubleArray)
    private class Spot(val road: Road, val at: Int, val lag: Double)
    private val roads by lazy { td.layoutNames().filter { it !in TrackShape.SAME_ROAD }.mapNotNull { n -> TrackShape.path(n)?.let { ring(n, it) } } }
    private var at: Pair<Double, Double>? = null
    private var alive = emptyList<Spot>()
    private var driven = 0.0
    private var alone: String? = null
    private var aloneM = 0.0

    /** The way round as a closed loop with even steps: some surveys skip a few hundred metres near the finish line. */
    private fun ring(name: String, way: TrackShape.Line): Road {
        val n = way.x.size
        val d = DoubleArray(n + 1)
        for (i in 1..n) d[i] = d[i - 1] + hypot(way.x[i % n] - way.x[i - 1], way.z[i % n] - way.z[i - 1])
        val m = ceil((d[n] - STEP_M / 2) / STEP_M).toInt()
        val x = DoubleArray(m); val z = DoubleArray(m)
        var k = 0
        for (i in 0 until m) {
            while (k + 1 < n && d[k + 1] <= i * STEP_M) k++
            val f = if (d[k + 1] > d[k]) (i * STEP_M - d[k]) / (d[k + 1] - d[k]) else 0.0
            x[i] = way.x[k] + (way.x[(k + 1) % n] - way.x[k]) * f; z[i] = way.z[k] + (way.z[(k + 1) % n] - way.z[k]) * f
        }
        return Road(name, x, z)
    }

    /** The layout, once only one is left; else null. Call with every look at the car. */
    fun feed(x: Double, z: Double): String? {
        if (x == 0.0 && z == 0.0) return null
        val was = at
        if (was == null || hypot(was.first - x, was.second - z) > JUMP_M) { at = x to z; alive = emptyList(); alone = null; return null }      // first look, or moved by the game
        val moved = hypot(was.first - x, was.second - z)
        if (moved < MOVE_M) return null
        at = x to z
        if (alive.isEmpty()) {
            alive = roads.flatMap { r -> r.x.indices.filter { hypot(r.x[it] - x, r.z[it] - z) <= NEAR_M }.map { Spot(r, it, 0.0) } }
            driven = 0.0; alone = null; aloneM = 0.0
            return null
        }
        driven += moved
        val ahead = ceil(moved / STEP_M).toInt() + 1
        val still = LinkedHashMap<Pair<String, Int>, Spot>()
        for (s in alive) {
            val n = s.road.x.size
            var best = 0; var off = Double.MAX_VALUE
            for (k in -1..ahead) { val j = Math.floorMod(s.at + k, n); val o = hypot(s.road.x[j] - x, s.road.z[j] - z); if (o < off) { off = o; best = k } }
            // driving the other way, or standing on a road that only crosses this one: it doesn't move along at your speed
            val lag = s.lag * 0.98 + best - moved / STEP_M
            if (off > NEAR_M || abs(lag) > LAG) continue
            val key = s.road.name to Math.floorMod(s.at + best, n)
            val old = still[key]
            if (old == null || abs(lag) < abs(old.lag)) still[key] = Spot(s.road, key.second, lag)
        }
        alive = still.values.toList()
        val one = alive.map { it.road.name }.distinct().singleOrNull()
        aloneM = if (one != null && one == alone) aloneM + moved else 0.0
        alone = one
        return one?.takeIf { driven >= SURE_M && aloneM >= SURE_M / 4 && !td.hasUnmappedTwin(it) }
    }

    private companion object {
        const val NEAR_M = 40.0; const val STEP_M = 20.0; const val SURE_M = 400.0; const val MOVE_M = 10.0; const val LAG = 4.0; const val JUMP_M = 180.0
    }
}

/**
 * trackdetect.py: GT7 doesn't send the track, but the road you take gives the layout away, and so does where a lap starts when only
 * one layout starts there. It learns starts from laps saved on a known layout.
 */
class TrackDetect(courseCsv: String, private val store: File? = null, private val sharedStore: File? = null) {
    class Print(val x: Double, val z: Double, val heading: Double)
    private class Layout(val id: Int?, val length: Double, val reverse: Boolean, val base: String)

    private val layouts = LinkedHashMap<String, Layout>()
    private var local = read(store)
    private var shared = read(sharedStore)

    init {
        val rows = NameDb.parse(courseCsv.removePrefix("\uFEFF"))
        val head = rows.firstOrNull().orEmpty()
        fun List<String>.cell(name: String) = getOrNull(head.indexOf(name))?.trim() ?: ""
        for (r in rows.drop(1)) {
            val len = r.cell("Length").toDoubleOrNull() ?: continue
            if (r.cell("Name").isNotEmpty() && len > 0) layouts[r.cell("Name")] = Layout(r.cell("ID").toIntOrNull(), len, r.cell("IsReverse") == "1", r.cell("Base"))
        }
    }

    fun courseId(name: String) = layouts[name]?.id

    /** The one layout that is this one driven the other way, or null when there isn't exactly one. */
    private fun twin(name: String): String? {
        val l = layouts[name] ?: return null
        if (l.base.isEmpty()) return null
        return layouts.filter { (n, o) -> n != name && o.base == l.base && o.reverse != l.reverse && abs(o.length - l.length) <= 0.005 * l.length }.keys.singleOrNull()
    }

    /** Layouts whose official length fits the measured lap, closest first. */
    fun shortlist(lengthM: Double): List<String> = if (lengthM <= 0) emptyList() else
        layouts.map { (n, o) -> abs(o.length - lengthM) / o.length to n }.filter { it.first <= LEN_TOL }.sortedWith(compareBy({ it.first }, { it.second })).take(6).map { it.second }

    fun canLearn(name: String, samples: List<Map<String, Any?>>): Boolean {
        val l = layouts[name] ?: return false
        val n = length(samples)
        return n > 0 && abs(n - l.length) / l.length <= LEARN_LEN_TOL
    }

    /** Remembers one start for a layout. True when it was new. */
    @Synchronized fun add(name: String, p: Print): Boolean {
        val all = local[name].orEmpty()
        if (all.any { hypot(it.x - p.x, it.z - p.z) <= 5.0 && angle(it.heading, p.heading) <= 10.0 }) return false
        local = local + (name to (all + p).takeLast(MAX_OBS))
        write(store, local)
        return true
    }

    /** Rows of the shared table: layout_name, x, z, heading. */
    @Synchronized fun setShared(rows: JSONArray) {
        val out = LinkedHashMap<String, List<Print>>()
        for (i in 0 until rows.length()) try {
            val r = rows.getJSONObject(i)
            val n = r.getString("layout_name")
            out[n] = out[n].orEmpty() + Print(r.getDouble("x"), r.getDouble("z"), r.getDouble("heading"))
        } catch (_: Exception) {}
        shared = out
        write(sharedStore, out)
    }

    /** Layouts whose learned start fits, best first. */
    @Synchronized fun match(p: Print?): List<String> {
        if (p == null) return emptyList()
        val best = LinkedHashMap<String, Double>()
        fun see(name: String, o: Print) {
            val d = hypot(o.x - p.x, o.z - p.z)
            if (d <= POS_TOL_M && angle(o.heading, p.heading) <= HEADING_TOL_DEG) best[name] = minOf(d, best[name] ?: d)
        }
        for (src in listOf(local, shared)) for ((name, obs) in src) for (o in obs) {
            see(name, o)
            twin(name)?.let { see(it, Print(o.x, o.z, (o.heading + 180.0) % 360.0)) }
        }
        if (best.isEmpty())                 // never driven here: the surveyed finish lines, when only one layout starts like this
            return TrackShape.starts().filter { hypot(it.x - p.x, it.z - p.z) <= SURVEY_TOL_M && angle(it.heading, p.heading) <= HEADING_TOL_DEG }.map { it.name }.takeIf { it.size == 1 }.orEmpty()
        return best.entries.sortedBy { it.value }.map { it.key }
    }

    // -- watching the car ----------------------------------------------------------------------
    private var lap: Int? = null
    private var start: Pair<Double, Double>? = null
    private val refused = HashSet<String>()

    fun refuse(name: String) { refused.add(name) }

    /** Call with every look at the car while no track is set. Gives a layout to offer once the car is 20 m past the line. */
    fun watch(lapNumber: Int, x: Double, z: Double): String? {
        val was = lap
        lap = lapNumber
        if (was != null && lapNumber == was + 1) start = if (x == 0.0 && z == 0.0) null else x to z
        else if (was != null && lapNumber != was) start = null
        val s = start ?: return null
        if (hypot(x - s.first, z - s.second) < MIN_DRIVE_M) return null
        start = null
        return only(Print(s.first, s.second, heading(s.first, s.second, x, z)))?.takeIf { it !in refused }    }

    /** A layout with no surveyed shape (Nurburgring Sprint): the only one at the same venue as long as this lap, or null. */
    fun byLength(points: List<Pair<Double, Double>>, chosen: String): String? {
        val lay = layouts[chosen] ?: return null
        val steps = points.zipWithNext { a, b -> hypot(b.first - a.first, b.second - a.second) }
        if (lay.base.isEmpty() || steps.any { it > MAX_STEP_M }) return null      // put back on the track, or missing packets
        val n = steps.sum()
        if (abs(n - lay.length) / lay.length <= LEARN_LEN_TOL) return null
        return layouts.filter { (_, o) -> o.base == lay.base && o.reverse == lay.reverse && abs(o.length - n) / o.length <= LEN_TOL }.keys.singleOrNull()
    }

    fun layoutNames(): Set<String> = layouts.keys

    /** The one layout that starts here, or null when several do (they often share a line, and people have only taught TRACE some of them). */
    fun only(p: Print?): String? {
        if (p == null) return null
        val names = match(p).toSet() + TrackShape.starts().filter { hypot(it.x - p.x, it.z - p.z) <= SURVEY_TOL_M && angle(it.heading, p.heading) <= HEADING_TOL_DEG }.map { it.name }
        return names.singleOrNull()?.takeIf { it !in layouts || !hasUnmappedTwin(it) }
    }

    private val twins = HashMap<String, Boolean>()
    /** Another layout here goes the same way and was never surveyed: only a whole lap can tell the two apart.
     *  One as long as a surveyed layout is that road under a second name (Route X 400, Nordschleife Tourist), so it doesn't count. */
    @Synchronized fun hasUnmappedTwin(name: String): Boolean = twins.getOrPut(name) {
        val me = layouts[name] ?: return@getOrPut false
        val here = layouts.filter { (_, o) -> o.base == me.base && o.reverse == me.reverse }
        val mapped = here.filter { TrackShape.path(it.key) != null }.map { it.value.length }
        here.any { (n, o) -> TrackShape.path(n) == null && mapped.none { abs(o.length - it) <= 0.01 * it } }
    }

    fun isLayout(name: String) = name in layouts
    fun refused(name: String) = name in refused

    companion object {
        private const val POS_TOL_M = 15.0
        private const val SURVEY_TOL_M = 25.0
        private const val HEADING_TOL_DEG = 30.0
        private const val MIN_DRIVE_M = 20.0
        private const val LEN_TOL = 0.02
        private const val LEARN_LEN_TOL = 0.05
        private const val MAX_STEP_M = 60.0
        private const val MAX_OBS = 8

        private fun angle(a: Double, b: Double) = abs(mod(a - b + 180.0) - 180.0)
        private fun mod(v: Double) = ((v % 360.0) + 360.0) % 360.0
        private fun heading(x0: Double, z0: Double, x: Double, z: Double) = fixed(mod(Math.toDegrees(atan2(z - z0, x - x0))), 1).toDouble()
        private fun Map<String, Any?>.xz() = numOf(this["world_x"]) to numOf(this["world_z"])

        /** The start of a lap, or null when the car hasn't moved far enough or has no position. */
        fun fingerprint(samples: List<Map<String, Any?>>): Print? {
            val (x0, z0) = samples.firstOrNull()?.xz() ?: return null
            if (x0 == 0.0 && z0 == 0.0) return null
            for (s in samples) { val (x, z) = s.xz(); if (hypot(x - x0, z - z0) >= MIN_DRIVE_M) return Print(fixed(x0, 1).toDouble(), fixed(z0, 1).toDouble(), heading(x0, z0, x, z)) }
            return null
        }

        fun length(samples: List<Map<String, Any?>>): Double =
            samples.zipWithNext().sumOf { (a, b) -> val (x, z) = a.xz(); val (u, v) = b.xz(); hypot(u - x, v - z) }

        private fun read(f: File?): Map<String, List<Print>> = try {
            val o = JSONObject(f!!.readText())
            o.keys().asSequence().associateWith { k -> val a = o.getJSONArray(k); List(a.length()) { i -> a.getJSONObject(i).let { Print(it.getDouble("x"), it.getDouble("z"), it.getDouble("heading")) } } }
        } catch (_: Exception) { emptyMap() }

        private fun write(f: File?, m: Map<String, List<Print>>) {
            if (f != null) try { writeWhole(f, JSONObject(m.mapValues { (_, v) -> v.map { mapOf("x" to it.x, "z" to it.z, "heading" to it.heading) } }).toString()) } catch (_: Exception) {}
        }
    }
}
