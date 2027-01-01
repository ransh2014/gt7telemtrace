package app.trace.telemetry

import app.trace.telemetry.raceeng.Drive
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import kotlin.math.abs
import kotlin.math.hypot

/** shame.py: the hall of shame. Spins, crashes and trips to the grass from every lap and race on this phone, and your most cursed corner. */
object Shame {
    private const val HIT_KMH = 50.0
    private const val HIT_S = 0.25                 // losing this much speed this fast needs a wall
    private const val AGAIN_S = 4.0
    private const val NEAR_M = 150.0
    private const val SPIN_YAW = 1.4
    private const val SPIN_S = 0.3
    private val COLS = setOf("t", "speed_kmh", "world_x", "world_z", "ang_y", "surface_type")

    class Moment(val kind: String, val x: Double, val z: Double)
    class Seen(val track: String, val km: Double, val moments: List<Moment>)
    class Summary(val spin: Int, val crash: Int, val grass: Int, val km: Double, val cursed: Triple<String, String, Int>?, val corners: List<Triple<String, String, Int>>) {
        val total get() = spin + crash + grass
        val everyKm: Double? get() = if (total > 0) km / total else null
    }

    fun moments(raw: JsonColumns.Raw): List<Moment> {
        val out = ArrayList<Moment>()
        val last = HashMap<String, Double>()
        var spinning: Double? = null
        val t = raw.nums["t"] ?: return out
        fun col(k: String) = raw.nums[k]
        val vv = col("speed_kmh"); val xx = col("world_x"); val zz = col("world_z"); val yy = col("ang_y"); val road = raw.strs["surface_type"]
        fun at(c: DoubleArray?, i: Int) = c?.get(i)?.takeIf { it.isFinite() } ?: 0.0
        var from = 0
        for (i in 0 until raw.n) {
            if (!t[i].isFinite()) continue
            val now = t[i]; val v = at(vv, i); val x = at(xx, i); val z = at(zz, i)
            fun add(kind: String) { if (now - (last[kind] ?: -1e9) > AGAIN_S) out.add(Moment(kind, x, z)); last[kind] = now }
            while (from < i && !(t[from].isFinite() && now - t[from] in 0.0..HIT_S)) from++
            // a jump in position is a restart or a reset to the track, not a wall
            for (j in from until i) {
                val was = at(vv, j)
                if (t[j].isFinite() && was - v >= HIT_KMH && hypot(at(xx, j) - x, at(zz, j) - z) < was / 3.6 * HIT_S * 1.5 + 3) { add("crash"); break }
            }
            if (Drive.wheelsOff(road?.get(i)) >= 2 && v > 30) add("grass")
            if (abs(at(yy, i)) > SPIN_YAW && v > 15) { val since = spinning ?: now.also { spinning = it }; if (now - since >= SPIN_S) add("spin") } else spinning = null
        }
        return out
    }

    fun read(raw: JsonColumns.Raw): Seen? {
        if (raw.meta.truthy("replay") || raw.meta.truthy("challenge")) return null
        val x = raw.nums["world_x"]; val z = raw.nums["world_z"]
        var m = 0.0
        if (x != null && z != null) for (i in 1 until raw.n) { val d = hypot(x[i] - x[i - 1], z[i] - z[i - 1]); if (d < 60) m += d }
        val track = listOf("track_display", "track").firstNotNullOfOrNull { raw.meta[it]?.toString()?.takeIf { v -> v.isNotEmpty() } } ?: "Unknown track"
        return Seen(track, fixed(m / 1000.0, 2).toDouble(), moments(raw))
    }

    /** Every lap and race, counted once per file and remembered in [store], because race files are big. */
    fun load(folder: File, store: File): List<Seen> {
        val seen = try { JSONObject(store.readText()) } catch (_: Exception) { JSONObject() }
        var new = false
        for (t in folder.listFiles().orEmpty()) {
            if (!t.isDirectory || t.name == "_session") continue
            for (f in t.listFiles().orEmpty().toList() + File(t, "races").listFiles().orEmpty()) {
                if (f.extension != "json" || f.name.startsWith("reference_") || f.name == "personal_bests.json") continue
                val key = "${t.name}/${f.name}"
                if (seen.has(key)) continue
                new = true
                val got = try { read(JsonColumns.read(f) { it in COLS }) } catch (_: Exception) { null }
                seen.put(key, if (got == null) JSONObject() else JSONObject().put("track", got.track).put("km", got.km)
                    .put("moments", JSONArray(got.moments.map { JSONArray(listOf(it.kind, fixed(it.x, 1).toDouble(), fixed(it.z, 1).toDouble())) })))
            }
        }
        if (new) try { writeWhole(store, seen.toString()) } catch (_: Exception) {}
        return seen.keys().asSequence().toList().mapNotNull { k ->
            val o = seen.optJSONObject(k); val m = o?.optJSONArray("moments") ?: return@mapNotNull null
            Seen(o.optString("track"), o.optDouble("km", 0.0), List(m.length()) { m.getJSONArray(it).let { a -> Moment(a.getString(0), a.getDouble(1), a.getDouble(2)) } })
        }
    }

    private fun corner(track: String, x: Double, z: Double): String? {
        val c = TrackShape.corners(track).minByOrNull { hypot(it.x - x, it.z - z) } ?: return null
        return if (hypot(c.x - x, c.z - z) > NEAR_M) null else TrackShape.cornerNames(track)[c.number] ?: "Turn ${c.number}"
    }

    fun summary(files: List<Seen>): Summary {
        val all = files.flatMap { f -> f.moments.map { f.track to it } }
        val where = all.mapNotNull { (t, m) -> corner(t, m.x, m.z)?.let { t to it } }.groupingBy { it }.eachCount().entries.sortedByDescending { it.value }.map { Triple(it.key.first, it.key.second, it.value) }
        fun n(k: String) = all.count { it.second.kind == k }
        return Summary(n("spin"), n("crash"), n("grass"), files.sumOf { it.km }, where.firstOrNull(), where.take(8))
    }

    fun verdict(s: Summary): String {
        if (s.km == 0.0) return "Nothing here yet. Save some laps first."
        val every = s.everyKm ?: return "Not one mistake on record. Suspicious."
        return if (every < 3) "The walls know you by name." else if (every < 12) "The grass is getting some use." else if (every < 40) "Mostly on the road. Mostly." else "Annoyingly tidy."
    }
}
