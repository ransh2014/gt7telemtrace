package app.trace.telemetry

import java.time.DayOfWeek
import java.time.LocalDate
import java.time.format.DateTimeFormatter

/** weekly.py: what you drove last week and what got faster. Monday to Sunday, counted from saved laps. */
object Weekly {
    class Faster(val track: String, val car: String, val timeS: Double, val oldS: Double?)
    class Recap(val start: LocalDate, val laps: Int, val before: Int, val days: Int, val km: Double, val faster: List<Faster>, val new: Int, val most: Triple<String, String, Int>?)

    private val DAY = DateTimeFormatter.ofPattern("yyyyMMdd")
    fun monday(d: LocalDate): LocalDate = d.minusDays((d.dayOfWeek.value - 1).toLong())

    /** The seven days from [start]. [rows]: LapIndex.scanAll. Incomplete laps don't count. */
    fun recap(rows: List<LapIndex.Row>, start: LocalDate): Recap {
        val end = start.plusDays(7)
        val laps = rows.filter { !it.incomplete }.mapNotNull { r ->
            try { Triple(LocalDate.parse(r.recordedAt.take(8), DAY), r.recordedAt, r) } catch (_: Exception) { null }
        }.sortedBy { it.second }
        val week = laps.filter { it.first >= start && it.first < end }
        val best = HashMap<Triple<String, String, Boolean>, Double>()
        val faster = LinkedHashMap<Triple<String, String, Boolean>, Faster>()
        for ((day, _, r) in laps) {
            if (day >= end) break
            val key = Triple(r.track.lowercase(), r.car.lowercase(), r.currentEra)
            val old = best[key]
            if (old != null && r.timeS >= old) continue
            best[key] = r.timeS
            if (day >= start) faster[key] = Faster(r.track, r.car, r.timeS, if (key in faster) faster[key]!!.oldS else old)
        }
        val most = week.groupBy { it.third.track to it.third.car }.maxByOrNull { it.value.size }?.let { Triple(it.key.first, it.key.second, it.value.size) }
        return Recap(start, week.size, laps.count { it.first >= start.minusDays(7) && it.first < start }, week.map { it.first }.distinct().size, week.sumOf { it.third.distanceM } / 1000.0,
            faster.values.filter { it.oldS != null }.sortedBy { it.timeS - it.oldS!! }, faster.values.count { it.oldS == null }, most)
    }

    fun lastWeek(rows: List<LapIndex.Row>, today: LocalDate = LocalDate.now()) = recap(rows, monday(today).minusDays(7))

    private fun n(count: Int, word: String) = "$count $word${if (count == 1) "" else "s"}"

    /** The recap in plain sentences. */
    fun lines(r: Recap): List<String> {
        if (r.laps == 0) return listOf("No laps saved that week.")
        val diff = r.laps - r.before
        val out = arrayListOf("${n(r.laps, "lap")} on ${n(r.days, "day")}, ${fixed(r.km, 0)} km." +
            when { r.before == 0 -> ""; diff > 0 -> " $diff more than the week before."; diff < 0 -> " ${-diff} fewer than the week before."; else -> " The same as the week before." })
        r.most?.let { (track, car, count) -> out.add("Most driven: $track in the $car, ${n(count, "lap")}.") }
        if (r.new > 0) out.add("First time in ${n(r.new, "car and track pair")}.")
        if (r.faster.isEmpty()) out.add("No old best was beaten.")
        return out
    }

    /** One line for the menu, only on a Monday after a week with laps. */
    fun mondayLine(rows: List<LapIndex.Row>, today: LocalDate = LocalDate.now()): String {
        if (today.dayOfWeek != DayOfWeek.MONDAY) return ""
        val r = lastWeek(rows, today)
        if (r.laps == 0) return ""
        return "Last week: ${n(r.laps, "lap")}" + if (r.faster.isEmpty()) "." else ", ${n(r.faster.size, "best")} beaten."
    }
}
