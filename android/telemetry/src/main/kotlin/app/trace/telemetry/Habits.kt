package app.trace.telemetry

import org.json.JSONObject
import java.io.File
import java.time.LocalDate
import java.time.format.DateTimeFormatter

/** habits.py: the goal for today, days in a row, and what you drove on this day. Counted from laps you really saved. */
object Habits {
    private val DAY = DateTimeFormatter.ofPattern("yyyyMMdd")
    private val STAMP = Regex("""(\d{8})_\d{6}(?:\.json)?$""")
    class Summary(val streak: Int, val longest: Int, val drivenToday: Boolean, val onThisDay: String)

    /** Two wheels or more on grass, dirt or sand for under 5% of the lap. null when GT7 didn't say what the wheels were on. */
    fun isClean(samples: List<Map<String, Any?>>): Boolean? {
        var total = 0; var off = 0
        for (s in samples) {
            val v = s["surface_type"]?.toString() ?: ""
            if (v.isEmpty()) continue
            total++
            if (v.count { it in "DGSs" } >= 2) off++
        }
        return if (total == 0) null else off.toDouble() / total <= 0.05
    }

    /** Full laps saved today. A lap TRACE couldn't judge counts as clean. */
    fun goalDone(rows: List<LapIndex.Row>, today: LocalDate, cleanOnly: Boolean): Int {
        val day = today.format(DAY)
        return rows.count { it.recordedAt.startsWith(day) && !it.incomplete && !(cleanOnly && it.clean == false) }
    }

    /** (days in a row now, the longest ever). Today not driven yet doesn't end it: there is still time. */
    fun streak(days: Set<LocalDate>, today: LocalDate): Pair<Int, Int> {
        var best = 0
        for (d in days) if (d.minusDays(1) !in days) { var n = 1; while (d.plusDays(n.toLong()) in days) n++; best = maxOf(best, n) }
        val at = if (today in days) today else today.minusDays(1)
        var now = 0
        while (at.minusDays(now.toLong()) in days) now++
        return now to best
    }

    /** One line about the laps you drove on this day years ago, or 6, 3 or 1 months ago; "" when there were none. */
    fun onThisDay(laps: List<DriverLevel.LapRow>, today: LocalDate): String {
        val byDay = laps.groupBy { it.at.take(8) }
        val back = (20 downTo 1).map { 12 * it to if (it == 1) "A year ago today" else "$it years ago today" } +
            listOf(6 to "Six months ago today", 3 to "Three months ago today", 1 to "A month ago today")
        for ((months, whenText) in back) {
            val d = today.minusMonths(months.toLong())
            if (d.dayOfMonth != today.dayOfMonth) continue                    // there was no 31st that month
            val then = byDay[d.format(DAY)] ?: continue
            fun key(l: DriverLevel.LapRow) = l.track.lowercase() to l.car.lowercase()
            val same = then.groupBy(::key).maxByOrNull { it.value.size }!!
            val old = same.value.minByOrNull { it.timeS }!!
            val gain = old.timeS - laps.filter { key(it) == same.key }.minOf { it.timeS }
            val end = if (gain >= 0.05) "You're ${fixed(gain, 1)} s faster there now." else if (gain > 0.0005) "You're a touch faster there now." else "That's still your best there."
            return "$whenText you did a ${LapMath.fmtTime(old.timeS)} at ${old.track} in the ${old.car}. $end"
        }
        return ""
    }

    /** Counts new laps first, so it is right the moment you ask. */
    fun summary(folder: File, store: File, today: LocalDate = LocalDate.now()): Summary {
        DriverLevel.update(folder, store, null)
        val book = try { JSONObject(store.readText()) } catch (_: Exception) { JSONObject() }
        val l = book.optJSONObject("laps") ?: JSONObject()
        val laps = l.keys().asSequence().toList().mapNotNull { l.optJSONArray(it) }.filter { it.length() >= 4 }.map { DriverLevel.LapRow(it.getString(0), it.getString(1), it.getString(2), it.getDouble(3)) }
        val races = (book.optJSONObject("races")?.keys()?.asSequence()?.toList() ?: emptyList()) + raceFiles(folder).map { it.name }
        val days = (laps.map { it.at.take(8) } + races.mapNotNull { STAMP.find(it)?.groupValues?.get(1) })
            .mapNotNull { try { LocalDate.parse(it, DAY) } catch (_: Exception) { null } }.toSet()
        val (now, best) = streak(days, today)
        return Summary(now, best, today in days, onThisDay(laps, today))
    }
}
