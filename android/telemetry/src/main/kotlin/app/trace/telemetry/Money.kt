package app.trace.telemetry

import org.json.JSONObject
import java.io.File
import java.util.Locale

/** money.py: credits per hour. You type once what a race pays; the time comes from the races TRACE recorded. GT7 doesn't send credits. */
object Money {
    private const val MAX_PAY = 100_000_000.0
    class Grind(val track: String, val laps: Int, val races: Int, val avgS: Double, val pay: Int, val perHour: Double, val earned: Long)

    fun key(track: String, laps: Int) = track.split(Regex("\\s+")).filter { it.isNotEmpty() }.joinToString(" ").lowercase() + "|$laps"

    fun pays(f: File): Map<String, Int> = try {
        val o = JSONObject(f.readText())
        o.keys().asSequence().mapNotNull { k -> (o.opt(k) as? Int)?.takeIf { it in 1..MAX_PAY.toInt() }?.let { k to it } }.toMap()
    } catch (_: Exception) { emptyMap() }

    /** "825,000", "825k" and "1.2m" all work. 0 when there is no number. */
    fun number(text: String): Int {
        val t = text.trim().lowercase().replace(",", "").replace(" ", "").removePrefix("cr.").removePrefix("cr")
        val times = when (t.lastOrNull()) { 'k' -> 1_000.0; 'm' -> 1_000_000.0; else -> 1.0 }
        val body = if (times > 1) t.dropLast(1) else t
        if (!Regex("[+-]?(\\d+\\.?\\d*|\\.\\d+)").matches(body)) return 0
        return Math.rint(body.toDouble() * times).coerceIn(0.0, MAX_PAY).toInt()
    }

    fun setPay(f: File, track: String, laps: Int, credits: Int): Map<String, Int> {
        val now = LinkedHashMap(pays(f))
        if (credits > 0) now[key(track, laps)] = minOf(credits, MAX_PAY.toInt()) else now.remove(key(track, laps))
        writeWhole(f, JSONObject(now as Map<*, *>).toString())
        return now
    }

    /** One row per track and number of laps, best paid per hour first, then the ones with no pay typed in yet. */
    fun grinds(races: List<Garage.Race>, paid: Map<String, Int>): List<Grind> {
        class G(val track: String, val laps: Int) { val secs = ArrayList<Double>() }
        val groups = LinkedHashMap<String, G>()
        for (r in races) {
            val times = r.times.filter { it > 0 }
            if (times.isNotEmpty() && r.track.isNotEmpty()) groups.getOrPut(key(r.track, times.size)) { G(r.track, times.size) }.secs.add(times.sum())
        }
        return groups.map { (k, g) ->
            val avg = g.secs.average(); val pay = paid[k] ?: 0
            Grind(g.track, g.laps, g.secs.size, avg, pay, if (pay > 0) pay * 3600.0 / avg else 0.0, pay.toLong() * g.secs.size)
        }.sortedWith(compareBy({ -it.perHour }, { -it.races }, { it.track.lowercase() }))
    }

    fun credits(n: Double): String = if (n >= 1e6) "Cr. ${fixed(n / 1e6, 2)}M" else "Cr. " + String.format(Locale.ROOT, "%,d", Math.rint(n).toLong())
}
