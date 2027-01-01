package app.trace.telemetry

import org.json.JSONArray
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.zip.GZIPInputStream
import java.util.zip.GZIPOutputStream

/** challenge.py: send a friend your lap as a small file, and chase a lap (a friend's, or a replay you recorded) with the live DELTA. */
object Challenge {
    const val EXT = ".tracelap"
    const val FOLDER = "challenges"                 // subfolder of a track's folder; never counted as your laps
    private const val KIND = "trace-challenge"
    const val MAX_FILE = 4_000_000
    private const val MAX_OPEN = 12_000_000         // a phone has less memory than a PC; the longest lap is far smaller
    private const val MAX_SAMPLES = 60_000
    private const val NAME_LEN = 24
    val KEEP = listOf("t", "track_position", "world_x", "world_y", "world_z", "speed_kmh", "throttle", "brake", "steering", "gear", "rpm", "max_rpm", "heading",
        "vel_x", "vel_y", "vel_z", "ang_x", "ang_y", "ang_z", "lap_number")
    private val HEAD = listOf("track", "car", "track_display", "car_display")
    private val WHOLE = setOf("gear", "lap_number", "max_rpm")

    class Target(val path: File, val who: String, val timeS: Double, val at: String, val track: String, val car: String, val currentEra: Boolean)

    private fun printable(s: String) = s.filter { !it.isISOControl() && Character.getType(it) != Character.FORMAT.toInt() }
    fun cleanName(s: String?) = printable(s.orEmpty().replace(Regex("\\s"), " ")).split(" ").filter { it.isNotEmpty() }.joinToString(" ").take(NAME_LEN)
    private fun num(v: Double): Double { require(v.isFinite()); return Math.round(v * 1e4) / 1e4 }
    private fun text(v: Double) = if (v == Math.rint(v) && Math.abs(v) < 1e15) v.toLong().toString() else v.toBigDecimal().toPlainString()

    /** The challenge file for one saved lap. */
    fun pack(file: File, who: String): ByteArray {
        val raw = JsonColumns.read(file) { it in KEEP }
        val m = raw.meta
        require(!m.truthy("replay") && !m.truthy("challenge")) { "That lap isn't yours. Pick one you drove." }
        require(!m.truthy("incomplete")) { "That lap isn't complete." }
        val sb = StringBuilder("{\"kind\":\"$KIND\",\"version\":1,\"from\":").append(JSONObject.quote(cleanName(who).ifEmpty { "A friend" }))
            .append(",\"lap_time_s\":").append(text(num(numOf(m["lap_time_s"])))).append(",\"recorded_at\":").append(JSONObject.quote(m["recorded_at"]?.toString().orEmpty().take(15)))
            .append(",\"physics_era\":").append(JSONObject.quote(m["physics_era"]?.toString().orEmpty()))
            .append(",\"gear_ratios\":[").append((m["gear_ratios"] as? List<*>).orEmpty().take(12).joinToString(",") { text(num(numOf(it))) }).append("]")
        for (k in HEAD) sb.append(",\"$k\":").append(JSONObject.quote(m[k]?.toString().orEmpty().take(120)))
        sb.append(",\"samples\":{")
        for ((i, k) in KEEP.withIndex()) {
            val c = raw.nums[k]
            sb.append(if (i > 0) "," else "").append("\"$k\":[")
            for (j in 0 until raw.n) sb.append(if (j > 0) "," else "").append(text(num(c?.get(j)?.takeIf { it.isFinite() } ?: 0.0)))
            sb.append("]")
        }
        val out = ByteArrayOutputStream()
        GZIPOutputStream(out).use { it.write(sb.append("}}").toString().toByteArray()) }
        return out.toByteArray()
    }

    /** The lap file in TRACE's own form, or an error with a sentence to show. The file comes from someone else: nothing in it is trusted. */
    fun unpack(raw: ByteArray, now: Date = Date()): JSONObject {
        val bad = IllegalArgumentException("That isn't a TRACE challenge file.")
        if (raw.size > MAX_FILE) throw bad
        try {
            val open = ByteArrayOutputStream()
            GZIPInputStream(raw.inputStream()).use { z ->
                val buf = ByteArray(65536)
                while (true) { val n = z.read(buf); if (n < 0) break; open.write(buf, 0, n); if (open.size() > MAX_OPEN) throw bad }
            }
            val d = JSONObject(open.toString("UTF-8"))
            if (d.opt("kind") != KIND) throw bad
            val s = d.getJSONObject("samples")
            val cols = KEEP.map { k -> val a = s.getJSONArray(k); if (a.length() > MAX_SAMPLES) throw bad; DoubleArray(a.length()) { num(a.getDouble(it)) } }
            val n = cols[0].size
            val lapS = num(d.getDouble("lap_time_s"))
            if (n < 50 || cols.any { it.size != n } || lapS <= 5 || lapS >= 7200) throw bad
            val ratios = d.optJSONArray("gear_ratios") ?: JSONArray()
            val head = HEAD.associateWith { printable(d.optString(it)).take(120) }
            val track = head.getValue("track_display").ifEmpty { head.getValue("track") }.ifEmpty { "Unknown track" }
            val car = head.getValue("car_display").ifEmpty { head.getValue("car") }.ifEmpty { "Unknown car" }
            val rows = JSONArray()
            for (i in 0 until n) { val o = JSONObject(); for ((k, c) in KEEP.zip(cols)) if (k in WHOLE) o.put(k, c[i].toLong()) else o.put(k, c[i]); rows.put(o) }
            return JSONObject().put("recorded_at", SimpleDateFormat("yyyyMMdd_HHmmss", Locale.ROOT).format(now)).put("track", TraceUtil.sanitize(track)).put("car", car)
                .put("track_display", track).put("car_display", car).put("lap_time_s", fixed(lapS, 3).toDouble()).put("lap_distance_m", fixed(cols[1].max(), 1).toDouble())
                .put("total_samples", n).put("incomplete", false).put("physics_era", d.optString("physics_era").filter { it.isLetterOrDigit() || it == '.' }.take(8))
                .put("challenge", cleanName(d.optString("from")).ifEmpty { "A friend" })
                .put("gear_ratios", JSONArray((0 until minOf(12, ratios.length())).map { num(ratios.getDouble(it)) })).put("samples", rows)
        } catch (e: Exception) { throw bad } catch (e: StackOverflowError) { throw bad } catch (e: OutOfMemoryError) { throw bad }
    }

    /** Keeps a friend's lap in <track>/challenges. Returns where it went. */
    fun receive(raw: ByteArray, folder: File): File {
        val lap = unpack(raw)
        val dest = File(File(folder, lap.getString("track")), FOLDER).apply { mkdirs() }
        val out = File(dest, "${TraceUtil.sanitize(lap.getString("challenge"))}_${lap.getString("recorded_at")}.json")
        // the head goes first, so the lists read it without opening the whole lap
        val samples = lap.remove("samples")!!
        writeWhole(out, lap.toString().dropLast(1) + ",\"samples\":" + samples + "}")
        return out
    }

    /** Laps to chase: recorded replays and friends' challenges, newest first. */
    fun targets(folder: File): List<Target> {
        val out = ArrayList<Target>()
        for (t in folder.listFiles().orEmpty()) for ((sub, who) in listOf("replays" to "Replay", FOLDER to "")) for (f in File(t, sub).listFiles().orEmpty()) {
            if (f.extension != "json") continue
            val h = LapIndex.header(f) ?: continue
            val s = numOf(h["lap_time_s"])
            fun pick(vararg k: String) = k.firstNotNullOfOrNull { h[it]?.toString()?.takeIf { v -> v.isNotEmpty() } }.orEmpty()
            if (s > 0) out.add(Target(f, who.ifEmpty { cleanName(h["challenge"]?.toString()).ifEmpty { "A friend" } }, s, pick("recorded_at"), pick("track_display", "track"), pick("car_display", "car"), LapMath.isCurrentEra(h)))
        }
        return out.sortedByDescending { it.at }
    }

    /** What to say after a lap. */
    fun result(lapS: Double, who: String, timeS: Double): String {
        val gap = timeS - lapS
        val name = if (who == "Replay") "the replay" else who
        return if (Math.abs(gap) < 0.0005) "Exactly the same time as $name!" else if (gap > 0) "You beat $name by ${fixed(gap, 3)} s!" else "${fixed(-gap, 3)} s off $name."
    }

    /** The chased lap's clock at every metre. */
    class Curve(private val pos: DoubleArray, private val t: DoubleArray) {
        /** Seconds behind (+) or ahead (-) of it, null outside the lap. */
        fun gap(at: Double, elapsed: Double): Double? {
            if (pos.size < 2 || at < pos[0] || at > pos.last()) return null
            var lo = 0; var hi = pos.size - 1
            while (hi - lo > 1) { val m = (lo + hi) / 2; if (pos[m] <= at) lo = m else hi = m }
            val w = pos[hi] - pos[lo]
            return elapsed - (t[lo] + (t[hi] - t[lo]) * if (w > 0) (at - pos[lo]) / w else 0.0)
        }
    }
    fun curve(file: File): Curve {
        val r = JsonColumns.read(file) { it == "track_position" || it == "t" }
        val p = r.nums["track_position"] ?: DoubleArray(0); val t = r.nums["t"] ?: DoubleArray(0)
        val keep = p.indices.filter { p[it].isFinite() && it < t.size && t[it].isFinite() }.sortedBy { p[it] }
        return Curve(DoubleArray(keep.size) { p[keep[it]] }, DoubleArray(keep.size) { t[keep[it]] })
    }
}
