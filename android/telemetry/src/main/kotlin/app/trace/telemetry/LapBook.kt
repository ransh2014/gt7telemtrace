package app.trace.telemetry

import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.io.IOException
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/** lapbook.py: favourite laps, the last ten you opened, and deleted laps, which wait 30 days before they are really gone. The files are the same as on the PC. */
class LapBook(private val laps: File, private val home: File = laps.parentFile ?: laps) {
    class Item(val slot: File, val label: String, val days: Int, val at: Double)
    class Recent(val path: File, val label: String)

    private val starFile = File(laps, "stars.json")
    private val recentFile = File(home, "recent_laps.json")
    private val bin = File(home, "deleted_laps")

    private fun list(f: File): List<String> = try { JSONArray(f.readText()).let { a -> List(a.length()) { a.optString(it) } }.filter { it.isNotEmpty() } } catch (_: Exception) { emptyList() }
    private fun obj(f: File): JSONObject = try { JSONObject(f.readText()) } catch (_: Exception) { JSONObject() }
    private fun write(f: File, text: String): Boolean = try { f.parentFile?.mkdirs(); writeWhole(f, text); true } catch (_: Exception) { false }

    // ── stars ──
    fun stars(): Set<String> = list(starFile).toSet()
    fun setStar(id: String, on: Boolean): Boolean {
        val have = stars()
        return (id in have) == on || write(starFile, JSONArray((if (on) have + id else have - id).sorted()).toString())
    }

    // ── recent laps ──
    fun addRecent(f: File) { write(recentFile, JSONArray((listOf(f.absolutePath) + list(recentFile).filter { it != f.absolutePath }).take(RECENT)).toString()) }
    fun recent(): List<Recent> = list(recentFile).map(::File).filter { it.isFile }.mapNotNull { f -> LapIndex.header(f)?.let { Recent(f, label(it::get)) } }

    // ── deleted laps ──
    /** Move a lap to the deleted laps. Returns its place there, for [restore]. */
    fun delete(f: File, now: Double = System.currentTimeMillis() / 1000.0): File {
        if (f.name.startsWith("reference_")) throw IOException("That's the copy TRACE races you against. Delete the lap itself and the copy follows.")
        if (!f.isFile) throw IOException("That file isn't there any more.")
        val head = LapIndex.header(f) ?: emptyMap()
        val base = SimpleDateFormat("yyyyMMdd_HHmmss", Locale.ROOT).format(Date((now * 1000).toLong()))
        var slot = File(bin, base); var n = 1
        while (slot.exists()) slot = File(bin, "${base}_${++n}")
        if (!slot.mkdirs()) throw IOException("Couldn't write to TRACE's folder.")
        val note = JSONObject().put("from", f.absolutePath).put("folder", laps.absolutePath).put("at", now)
        for (k in listOf("recorded_at", "track", "car", "track_display", "car_display", "lap_time_s")) head[k]?.let { note.put(k, it) }
        try {
            if (!write(File(slot, "info.json"), note.toString())) throw IOException("Couldn't write to TRACE's folder.")
            move(f, File(slot, f.name))
        } catch (e: IOException) { if (f.isFile) slot.deleteRecursively(); throw e }
        bestLeft(f.parentFile, head)
        return slot
    }

    private fun slotFile(slot: File) = slot.listFiles()?.firstOrNull { it.extension == "json" && it.name != "info.json" }

    /** What is waiting, newest first. */
    fun deleted(now: Double = System.currentTimeMillis() / 1000.0): List<Item> = (bin.listFiles() ?: emptyArray()).mapNotNull { slot ->
        val info = obj(File(slot, "info.json"))
        if (slotFile(slot) == null || !info.has("at")) null
        else info.optDouble("at").let { at -> Item(slot, label { k -> info.opt(k) }, maxOf(0, KEEP_DAYS - ((now - at) / 86400).toInt()), at) }
    }.sortedByDescending { it.at }

    /** Put a deleted lap back where it was. A file that has taken its name since is never overwritten. */
    fun restore(slot: File): File {
        val info = obj(File(slot, "info.json")); val src = slotFile(slot)
        val from = info.optString("from")
        if (src == null || from.isEmpty()) throw IOException("That lap isn't there any more.")
        var dest = File(from); var n = 1
        while (dest.exists()) dest = File(File(from).parentFile, "${File(from).nameWithoutExtension}_${++n}.json")
        dest.parentFile?.mkdirs()
        move(src, dest)
        slot.deleteRecursively()
        bestBack(dest)
        return dest
    }

    /** Really delete what has waited 30 days. */
    fun purge(now: Double = System.currentTimeMillis() / 1000.0): Int = (bin.listFiles() ?: emptyArray()).count { slot ->
        val at = obj(File(slot, "info.json")).optDouble("at")
        !at.isNaN() && now - at >= KEEP_DAYS * 86400.0 && slot.deleteRecursively()
    }

    private fun move(a: File, b: File) {
        if (a.renameTo(b)) return
        try { a.copyTo(b); if (b.length() != a.length()) throw IOException("The copy is not complete.") } catch (e: Exception) { b.delete(); throw IOException("Couldn't move the file.") }
        if (!a.delete()) { b.delete(); throw IOException("Couldn't move the file.") }
    }

    // ── the best time and the reference lap ──
    private fun carSafe(h: Map<String, Any?>) = TraceUtil.sanitize(h["car"]?.toString()?.ifEmpty { null } ?: "unknown")
    private fun time(h: Map<String, Any?>) = maxOf(0.0, numOf(h["lap_time_s"]))
    private fun counts(h: Meta) = !h.truthy("incomplete") && time(h) > 0 && LapMath.isCurrentEra(h)
    private fun entry(h: Map<String, Any?>) = JSONObject().put("lap_time_s", time(h)).put("car_display", (h["car_display"] ?: h["car"])?.toString() ?: "")
        .put("recorded_at", h["recorded_at"]?.toString() ?: "").put("physics_era", h["physics_era"]?.toString() ?: TraceUtil.PHYSICS_ERA)
    private fun copy(a: File, b: File) { val tmp = File(b.parentFile, b.name + ".tmp"); try { a.copyTo(tmp, true); if (!tmp.renameTo(b)) { b.delete(); tmp.renameTo(b) } } catch (_: Exception) { tmp.delete() } }

    private fun bestLeft(dir: File, head: Map<String, Any?>) {
        val stamp = head["recorded_at"]?.toString() ?: ""
        if (stamp.isEmpty()) return
        val car = carSafe(head)
        val book = File(dir, "personal_bests.json"); val ref = File(dir, "reference_$car.json")
        val bests = obj(book)
        val wasBest = bests.optJSONObject(car)?.optString("recorded_at") == stamp
        val wasRef = ref.isFile && LapIndex.header(ref)?.get("recorded_at")?.toString() == stamp
        if (!wasBest && !wasRef) return
        val best = (dir.listFiles() ?: emptyArray()).filter { it.extension == "json" && !it.name.startsWith("reference_") }
            .mapNotNull { f -> LapIndex.header(f)?.let { f to it } }.filter { (_, h) -> counts(h) && carSafe(h) == car }.minByOrNull { (_, h) -> time(h) }
        if (wasBest) { bests.remove(car); if (best != null) bests.put(car, entry(best.second)); write(book, bests.toString()) }
        if (wasRef) { if (best != null) copy(best.first, ref) else ref.delete() }
    }

    private fun bestBack(f: File) {
        val h = LapIndex.header(f) ?: return
        if (!counts(h)) return
        val car = carSafe(h); val t = time(h)
        val book = File(f.parentFile, "personal_bests.json"); val ref = File(f.parentFile, "reference_$car.json")
        val bests = obj(book); val now = bests.optJSONObject(car)
        val old = now?.optDouble("lap_time_s", 0.0) ?: 0.0
        if (now == null || old <= 0 || !TraceUtil.isCurrentEra(now.optString("physics_era"), now.optString("recorded_at")) || t < old) { bests.put(car, entry(h)); write(book, bests.toString()) }
        val rh = if (ref.isFile) LapIndex.header(ref) else null
        if (rh == null || !LapMath.isCurrentEra(rh) || t < time(rh)) copy(f, ref)
    }

    companion object {
        const val KEEP_DAYS = 30
        const val RECENT = 10

        private fun label(get: (String) -> Any?): String {
            fun s(a: String, b: String) = get(a)?.toString()?.ifEmpty { null } ?: get(b)?.toString() ?: ""
            return "${LapMath.fmtTime(numOf(get("lap_time_s")))}  ${s("track_display", "track")}  ·  ${s("car_display", "car")}"
        }

        /** The same lap has the same id wherever its file is. */
        fun id(r: LapIndex.Row) = DriverLevel.lapId(r)
        fun id(m: Meta): String {
            fun s(a: String, b: String, none: String) = (m[a]?.toString()?.ifEmpty { null } ?: m[b]?.toString()?.ifEmpty { null } ?: none).lowercase()
            return "${m["recorded_at"] ?: ""}|${s("track_display", "track", "Unknown track")}|${s("car_display", "car", "Unknown car")}|${fixed(numOf(m["lap_time_s"]), 3)}"
        }
    }
}
