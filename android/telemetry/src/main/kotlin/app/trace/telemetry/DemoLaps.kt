package app.trace.telemetry

import org.json.JSONObject
import java.io.File
import java.io.InputStream
import java.util.zip.GZIPInputStream

/** demo.py: TRACE without a console. Two real laps, played as if a console was sending them. */
class DemoLaps(source: InputStream) {
    class Lap(val meta: JSONObject, val cols: Map<String, List<Any?>>, val n: Int) { val timeS = meta.getDouble("lap_time_s") }

    val laps: List<Lap>
    init {
        val d = JSONObject(source.use { s -> val b = s.buffered(); b.mark(2); val zipped = b.read() == 0x1f; b.reset(); (if (zipped) GZIPInputStream(b) else b).bufferedReader().readText() })
        val about = d.getJSONObject("about"); val a = d.getJSONArray("laps")
        laps = List(a.length()) { i ->
            val o = a.getJSONObject(i); val s = o.getJSONObject("samples")
            val cols = s.keys().asSequence().toList().associateWith { k -> val c = s.getJSONArray(k); List(c.length()) { j -> c.get(j).takeIf { v -> v != JSONObject.NULL } } }
            val meta = JSONObject()
            for (k in about.keys()) meta.put(k, about.get(k))
            for (k in o.keys()) if (k != "samples") meta.put(k, o.get(k))
            Lap(meta, cols, cols.values.first().size)
        }
    }

    /** Both laps as saved laps of a temporary folder, the quicker one first. */
    fun write(folder: File): List<File> = laps.map { lap ->
        val f = File(File(folder, lap.meta.getString("track")).apply { mkdirs() }, "${TraceUtil.sanitize(lap.meta.getString("car"))}_${lap.meta.getString("recorded_at")}.json")
        val sb = StringBuilder(lap.meta.toString().dropLast(1)).append(",\"samples\":[")
        for (i in 0 until lap.n) { if (i > 0) sb.append(","); sb.append(JSONObject(lap.cols.mapValues { it.value[i] }.filterValues { it != null }).toString()) }
        writeWhole(f, sb.append("]}").toString())
        f
    }

    /** One look after another, [hz] a second, for ever: the slower lap first, so there is something to beat. */
    fun packets(hz: Int = 30): Sequence<Packet> = sequence {
        var best = 0; var last = 0; var n = 1
        while (true) {
            val lap = laps[1 - (n - 1) % 2]
            val t = lap.cols.getValue("t").map { numOf(it) }
            val ratios = lap.meta.optJSONArray("gear_ratios")?.let { r -> List(r.length()) { r.getDouble(it) } } ?: emptyList()
            var i = 0; var k = 0
            while (k.toDouble() / hz < lap.timeS) {
                val now = k.toDouble() / hz
                while (i + 2 < lap.n && t[i + 1] <= now) i++
                val f = ((now - t[i]) / (t[i + 1] - t[i]).let { if (it == 0.0) 1.0 else it }).coerceIn(0.0, 1.0)
                val d = HashMap<String, Any?>()
                for ((name, c) in lap.cols) if (name != "t") d[name] = if (name in SMOOTH) numOf(c[i]) + (numOf(c[i + 1]) - numOf(c[i])) * f else c[i]
                d.putAll(mapOf("lap_number" to n, "total_laps" to 0, "current_lap_ms" to (now * 1000).toInt(), "last_lap_ms" to (if (last > 0) last else -1), "best_lap_ms" to (if (best > 0) best else -1),
                    "paused" to false, "loading" to false, "car_on_track" to true, "in_pit" to false, "gear_ratios" to ratios, "current_position" to -1, "total_positions" to -1))
                yield(d)
                k++
            }
            last = Math.rint(lap.timeS * 1000).toInt()
            best = if (best == 0) last else minOf(best, last)
            n++
        }
    }

    private companion object {
        val SMOOTH = setOf("world_x", "world_y", "world_z", "track_position", "speed_kmh", "rpm", "throttle", "brake", "steering", "vel_x", "vel_y", "vel_z")
    }
}
