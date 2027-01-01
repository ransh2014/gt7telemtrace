package app.trace.telemetry

import org.json.JSONObject
import java.io.InputStream
import java.util.zip.GZIPInputStream
import kotlin.math.abs
import kotlin.math.atan2
import kotlin.math.hypot
import kotlin.math.max
import kotlin.math.min

/**
 * trackshape.py: what GT7's layouts look like, from the same file (track_shapes.bin in the app: Android unpacks .gz assets by itself). A lap's own shape says which layout it was
 * driven on; from there come the real corner numbers, the corners' names and the road's edges.
 */
object TrackShape {
    /** Same road and finish line, another pit lane: a lap can't say which of the two. */
    val SAME_ROAD = mapOf("Spa 24h Layout" to "Circuit de Spa-Francorchamps")
    fun sameRoad(a: String, b: String) = (SAME_ROAD[a] ?: a) == (SAME_ROAD[b] ?: b)
    private const val STEP_M = 20.0
    private const val FIT_POINTS = 240
    private const val FIT_MEAN_M = 12.0
    private const val FIT_FAR_M = 30.0
    private const val LENGTH_TOL = 0.06
    private const val BEND_M = 15.0
    private const val EDGE_FAR_M = 25.0
    private const val CORNER_REACH_M = 60.0
    private val TURN = Regex("\\b([Tt])urn (\\d+)\\b")

    class Known(val number: Int, val x: Double, val z: Double)
    /** A known corner on one lap: how far into the lap it is. */
    class OnLap(val at: Double, val number: Int, val name: String)
    class Line(val x: DoubleArray, val z: DoubleArray)
    class Start(val name: String, val x: Double, val z: Double, val heading: Double)
    private class Row(val path: Line?, val corners: List<Known>, val names: Map<Int, String>, val edges: List<Line>, val edgesOf: String?)

    /** Set once by whoever has the file (the app's assets, or a test). Read on first use, off the packed copy. */
    @Volatile var source: (() -> InputStream)? = null
        set(v) { field = v; rows = null; synchronized(seen) { seen.clear() } }
    @Volatile private var rows: Map<String, Row>? = null
    private val seen = object : LinkedHashMap<List<Double>, String?>(16, 0.75f, true) {
        override fun removeEldestEntry(eldest: MutableMap.MutableEntry<List<Double>, String?>?) = size > 64
    }

    @Synchronized private fun shapes(): Map<String, Row> = rows ?: load().also { rows = it }

    private fun load(): Map<String, Row> = try {
        val all = JSONObject(GZIPInputStream(source!!()).bufferedReader().use { it.readText() }).getJSONObject("layouts")
        all.keys().asSequence().associateWith { name ->
            val o = all.getJSONObject(name)
            val p = o.optJSONArray("path")
            val c = o.optJSONArray("corners")
            val n = o.optJSONObject("names")
            val e = o.optJSONArray("edges")
            Row(p?.let { a -> Line(DoubleArray(a.length() / 2) { a.getDouble(2 * it) }, DoubleArray(a.length() / 2) { a.getDouble(2 * it + 1) }) },
                List(c?.length() ?: 0) { i -> c!!.getJSONArray(i).let { Known(it.getInt(0), it.getDouble(1), it.getDouble(2)) } },
                n?.keys()?.asSequence()?.associate { it.toInt() to n.getString(it) } ?: emptyMap(),
                List(e?.length() ?: 0) { i ->
                    val a = e!!.getJSONArray(i)
                    var x = 0; var z = 0
                    val xs = DoubleArray(a.length() / 2); val zs = DoubleArray(xs.size)
                    for (k in xs.indices) { x += a.getInt(2 * k); z += a.getInt(2 * k + 1); xs[k] = x / 10.0; zs[k] = z / 10.0 }
                    Line(xs, zs)
                }, if (e == null) o.optString("edges").ifEmpty { null } else null)
        }.toSortedMap()
    } catch (_: Exception) { emptyMap() }

    private fun row(name: String?): Row? = if (name == null) null else shapes()[name]     // sorted by name, which has no place for null
    fun names(): Set<String> = shapes().keys
    fun path(name: String?): Line? = row(name)?.path
    fun corners(name: String?): List<Known> = row(name)?.corners.orEmpty()
    fun cornerNames(name: String?): Map<Int, String> = row(name)?.names.orEmpty()
    fun edges(name: String?): List<Line> = row(name)?.let { r -> r.edgesOf?.let { row(it)?.edges } ?: r.edges }.orEmpty()

    /** Every layout's finish line, and which way it is crossed. */
    fun starts(): List<Start> = shapes().filterKeys { it !in SAME_ROAD }.mapNotNull { (n, r) ->
        r.path?.let { p -> Start(n, p.x[0], p.z[0], (Math.toDegrees(atan2(p.z[1] - p.z[0], p.x[1] - p.x[0])) + 360.0) % 360.0) }
    }

    /** Mean metres between a whole lap and a layout, null when it isn't that layout or was driven the other way. */
    private fun fit(x: DoubleArray, z: DoubleArray, length: Double, way: Line): Double? {
        val n = way.x.size
        val full = n * STEP_M
        if (abs(length - full) > LENGTH_TOL * full + STEP_M) return null
        val x0 = Np.min(way.x) - FIT_FAR_M; val x1 = Np.max(way.x) + FIT_FAR_M
        val z0 = Np.min(way.z) - FIT_FAR_M; val z1 = Np.max(way.z) + FIT_FAR_M
        if (x.indices.count { x[it] < x0 || x[it] > x1 || z[it] < z0 || z[it] > z1 } > 0.02 * x.size) return null
        val near = IntArray(x.size)
        var sum = 0.0
        var far = 0
        for (i in x.indices) {
            var best = Double.MAX_VALUE
            for (k in 0 until n) {
                val j = (k + 1) % n
                val d = off(x[i], z[i], way.x[k], way.z[k], way.x[j], way.z[j])
                if (d < best) { best = d; near[i] = k }
            }
            sum += best
            if (best > FIT_FAR_M) far++
        }
        if (sum / x.size > FIT_MEAN_M || far > 0.02 * x.size) return null
        var on = 0; var back = 0
        for (i in 1 until near.size) {
            val step = Math.floorMod(near[i] - near[i - 1] + n / 2, n) - n / 2
            if (step > 0) on++ else if (step < 0) back++
        }
        return if (on > 4 * back) sum / x.size else null
    }

    /** Metres from a point to a stretch of line. */
    private fun off(x: Double, z: Double, ax: Double, az: Double, bx: Double, bz: Double): Double {
        val dx = bx - ax; val dz = bz - az
        val t = (((x - ax) * dx + (z - az) * dz) / max(dx * dx + dz * dz, 1e-9)).coerceIn(0.0, 1.0)
        return hypot(ax + t * dx - x, az + t * dz - z)
    }

    /** The layout a whole lap was driven on, from its shape alone. Null when it fits none. */
    fun layoutOf(x: DoubleArray, z: DoubleArray): String? {
        if (x.size < 50 || x.none { abs(it) > 1 }) return null
        val d = DoubleArray(x.size)
        for (i in 1 until x.size) d[i] = d[i - 1] + hypot(x[i] - x[i - 1], z[i] - z[i - 1])
        val length = d.last()
        if (!length.isFinite() || length < 300) return null
        val key = listOf(x.size.toDouble(), length, x[0], z[0], x[x.size / 2], z[z.size / 2])
        synchronized(seen) { if (key in seen) return seen[key] }
        val at = Np.linspace(0.0, length, FIT_POINTS)
        val px = Np.interp(at, d, x); val pz = Np.interp(at, d, z)
        val name = shapes().filterKeys { it !in SAME_ROAD }.mapNotNull { (n, r) -> r.path?.let { fit(px, pz, length, it) }?.let { it to n } }.minWithOrNull(compareBy({ it.first }, { it.second }))?.second
        synchronized(seen) { seen[key] = name }
        return name
    }

    fun layoutOf(df: Frame?): String? = if (df == null || !df.has("world_x") || !df.has("world_z")) null else Corners.prepare(df)?.let { layoutOf(it["world_x"], it["world_z"]) }

    fun layoutOf(samples: List<Map<String, Any?>>): String? =
        layoutOf(DoubleArray(samples.size) { numOf(samples[it]["world_x"]) }, DoubleArray(samples.size) { numOf(samples[it]["world_z"]) })

    /** Every corner of the layout a lap was driven on, in order. Empty when it fits no layout whose corners are known. */
    fun cornersOn(pos: DoubleArray, x: DoubleArray, z: DoubleArray): List<OnLap> {
        val layout = layoutOf(x, z) ?: return emptyList()
        val called = cornerNames(layout)
        return corners(layout).map { c ->
            var k = 0
            var best = Double.MAX_VALUE
            for (i in x.indices) { val d = (x[i] - c.x) * (x[i] - c.x) + (z[i] - c.z) * (z[i] - c.z); if (d < best) { best = d; k = i } }
            OnLap(pos[k], c.number, called[c.number] ?: "")
        }
    }

    /** Real numbers for the corners found in a lap (start, apex, end), 0 for a bend that isn't one of them. Null when most don't fit. */
    fun numberCorners(found: List<Triple<Double, Double, Double>>, known: List<OnLap>): List<Int>? {
        val used = HashSet<Int>()
        val out = found.map { (start, apex, end) ->
            val n = known.filter { it.number !in used && (it.at in start - CORNER_REACH_M / 2..end + CORNER_REACH_M / 2 || abs(it.at - apex) <= CORNER_REACH_M) }
                .minWithOrNull(compareBy({ abs(it.at - apex) }, { it.number }))?.number ?: 0
            used.add(n)
            n
        }
        val fitted = out.count { it > 0 }
        return if (fitted > 0 && 2 * fitted >= min(known.size, found.size)) out else null
    }

    /** The road's edges inside a box, cut where they leave it. */
    fun roadNear(name: String?, x0: Double, x1: Double, z0: Double, z1: Double): List<Line> {
        val out = ArrayList<Line>()
        for (l in edges(name)) {
            var from = -1
            for (i in 0 until l.x.size) {
                val here = i + 1 < l.x.size && min(l.x[i], l.x[i + 1]) <= x1 && max(l.x[i], l.x[i + 1]) >= x0 && min(l.z[i], l.z[i + 1]) <= z1 && max(l.z[i], l.z[i + 1]) >= z0
                if (here && from < 0) from = i
                if (!here && from >= 0) { out.add(Line(l.x.copyOfRange(from, i + 1), l.z.copyOfRange(from, i + 1))); from = -1 }
            }
        }
        return out
    }

    /** Metres from the middle of the car to the road's edge on the inside of the corner. Null without an edge there, or on a straight. */
    fun insideEdgeM(name: String?, x: DoubleArray, z: DoubleArray, pos: DoubleArray, at: Double): Double? {
        val lines = edges(name)
        if (lines.isEmpty()) return null
        val hx = Np.interp(at, pos, x); val hz = Np.interp(at, pos, z)
        val ix = (Np.interp(at - BEND_M, pos, x) + Np.interp(at + BEND_M, pos, x)) / 2 - hx
        val iz = (Np.interp(at - BEND_M, pos, z) + Np.interp(at + BEND_M, pos, z)) / 2 - hz
        val bend = hypot(ix, iz)
        if (bend < 0.4) return null
        var best = Double.MAX_VALUE
        for (l in lines) for (i in 0 until l.x.size - 1) {
            val dx = l.x[i + 1] - l.x[i]; val dz = l.z[i + 1] - l.z[i]
            val t = (((hx - l.x[i]) * dx + (hz - l.z[i]) * dz) / max(dx * dx + dz * dz, 1e-9)).coerceIn(0.0, 1.0)
            val tx = l.x[i] + t * dx - hx; val tz = l.z[i] + t * dz - hz
            val d = hypot(tx, tz)
            if (d < best && (tx * ix + tz * iz) / bend > 0.7 * d) best = d
        }
        return best.takeIf { it <= EDGE_FAR_M }
    }

    /** "Turn 13" as the corner's own name, for text people read or hear. Without a name it stays a number. */
    fun withNames(text: String, name: String?): String {
        val known = cornerNames(name)
        if (known.isEmpty()) return text
        return TURN.replace(text) { m ->
            val called = known[m.groupValues[2].toInt()]
            when { called == null -> m.value; m.groupValues[1] == "T" -> called.replaceFirstChar { it.uppercaseChar() }; else -> called }
        }
    }
}
