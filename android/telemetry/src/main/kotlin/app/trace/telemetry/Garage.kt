package app.trace.telemetry

import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.time.LocalDate
import java.time.format.DateTimeFormatter
import java.util.Locale
import kotlin.math.exp
import kotlin.math.ln

/** garage.py: every car you've driven, how far, where and how quick, plus which of them is quickest at each track. */
object Garage {
    private val TIERS = listOf(5000 to "Legend", 1000 to "Old friend", 500 to "Trusted", 100 to "Broken in", 0 to "New")
    private const val FEW_LAPS = 5

    /** What is kept from one race file. */
    class Race(val car: String, val track: String, val whenAt: String, val times: List<Double>, val lapM: Double)
    class TrackStat(val track: String) { var laps = 0; var best: Double? = null; var first: Double? = null }
    class Car(val car: String) {
        var laps = 0; var km = 0.0; var races = 0; var tier = ""; var story = ""
        var days: List<String> = emptyList(); var tracks: List<TrackStat> = emptyList(); var quickest: List<String> = emptyList()
    }
    class Ranked(val car: String, val best: Double, val gap: Double, val laps: Int, val sure: Boolean)
    class Idea(val car: String, val timeS: Double)
    class TrackCars(val track: String, val cars: List<Ranked>, val ideas: List<Idea>)

    fun key(car: String) = car.trim().split(Regex("\\s+")).joinToString(" ").lowercase()
    fun tier(km: Double) = TIERS.first { km >= it.first }.second

    fun day(stamp: String): String = try {
        LocalDate.parse(stamp.take(8), DateTimeFormatter.BASIC_ISO_DATE).format(DateTimeFormatter.ofPattern("d MMM yyyy", Locale.ENGLISH))
    } catch (_: Exception) { "" }

    private class Acc(val name: String) {
        var laps = 0; var m = 0.0; var races = 0; val days = java.util.TreeSet<String>(); val tracks = LinkedHashMap<String, TrackStat>()
        fun drive(track: String, n: Int, metres: Double, at: String): TrackStat {
            laps += n; m += metres
            if (day(at).isNotEmpty()) days.add(at.take(8))
            return tracks.getOrPut(track.lowercase()) { TrackStat(track) }.also { it.laps += n }
        }
    }

    /** One entry per car, the most driven first. */
    fun cars(rows: List<LapIndex.Row>, races: List<Race>): List<Car> {
        val all = LinkedHashMap<String, Acc>()
        fun acc(name: String) = all.getOrPut(key(name)) { Acc(name) }
        val ordered = rows.sortedBy { it.recordedAt }
        val saved = ordered.map { Triple(key(it.car), it.track.lowercase(), fixed(it.timeS, 2)) }.toSet()
        for (r in ordered) {
            val t = acc(r.car).drive(r.track, if (r.incomplete) 0 else 1, r.distanceM, r.recordedAt)
            if (!r.incomplete && r.currentEra) {
                if (t.first == null) t.first = r.timeS
                if (t.best == null || r.timeS < t.best!!) t.best = r.timeS
            }
        }
        for (race in races) {
            val a = acc(race.car)
            a.races++
            // a race lap that was also saved as a lap is already counted
            val fresh = race.times.count { Triple(key(race.car), race.track.lowercase(), fixed(it, 2)) !in saved }
            a.drive(race.track.ifEmpty { "Unknown track" }, fresh, fresh * race.lapM, race.whenAt)
        }
        val quick = finder(rows).filter { it.cars.size > 1 }.associate { it.track.lowercase() to key(it.cars[0].car) }
        return all.map { (k, a) ->
            Car(a.name).apply {
                laps = a.laps; km = a.m / 1000.0; this.races = a.races; tier = tier(km); days = a.days.toList()
                tracks = a.tracks.values.sortedWith(compareBy<TrackStat> { -it.laps }.thenBy { it.track.lowercase() })
                quickest = tracks.filter { quick[it.track.lowercase()] == k }.map { it.track }
                story = story(this)
            }
        }.sortedWith(compareBy<Car> { -it.km }.thenBy { it.car.lowercase() })
    }

    fun story(c: Car): String {
        val parts = ArrayList<String>()
        fun s(n: Int) = if (n != 1) "s" else ""
        if (c.days.isNotEmpty()) parts.add("First drive ${day(c.days[0])}" + if (c.days.size > 1) ", ${c.days.size} days behind the wheel since." else ".")
        val home = c.tracks.firstOrNull()
        if (home != null && home.laps > 0) {
            val n = c.tracks.size - 1
            parts.add("Home is ${home.track}: ${home.laps} lap${s(home.laps)} there" + if (n > 0) " and $n other track${s(n)}." else ".")
        }
        val gain = c.tracks.filter { it.best != null }.maxByOrNull { it.first!! - it.best!! }
        if (gain != null && gain.first!! - gain.best!! >= 0.1) parts.add("You've found ${fixed(gain.first!! - gain.best!!, 1)} s at ${gain.track}.")
        if (c.quickest.isNotEmpty()) parts.add(if (c.quickest.size == 1) "It's your quickest car at ${c.quickest[0]}." else "It's your quickest car at ${c.quickest.size} tracks.")
        return parts.joinToString(" ")
    }

    // -- from files -----------------------------------------------------------------------------
    class Data(val cars: List<Car>, val tracks: List<TrackCars>)

    private fun read(f: File): JSONObject = try {
        val r = RaceLoader.load(f)
        fun pick(vararg k: String) = k.firstNotNullOfOrNull { r.meta[it]?.toString()?.takeIf { v -> v.isNotEmpty() } }
        JSONObject().put("car", pick("car_display", "car") ?: "Unknown car").put("track", pick("track_display", "track") ?: "").put("when", pick("recorded_at") ?: "")
            .put("times", JSONArray(Reviews.raceLaps(r.frame).map { fixed(it.timeS, 3).toDouble() })).put("lap_m", fixed(Np.max(r.frame["track_position"]), 1).toDouble())
    } catch (_: Exception) { JSONObject() }

    /** What each race holds, read once per file and kept in [store]. */
    fun loadRaces(folder: File, store: File, read: (File) -> JSONObject = ::read): List<Race> {
        val seen = readOnce(folder, store, read)
        return seen.keys().asSequence().toList().mapNotNull { k ->
            val o = seen.optJSONObject(k) ?: return@mapNotNull null
            if (o.optString("car").isEmpty()) return@mapNotNull null
            val t = o.optJSONArray("times") ?: JSONArray()
            Race(o.optString("car"), o.optString("track"), o.optString("when"), List(t.length()) { t.getDouble(it) }, o.optDouble("lap_m", 0.0))
        }
    }

    fun load(folder: File, store: File): Data { val rows = LapIndex.scanAll(folder); return Data(cars(rows, loadRaces(folder, store)), finder(rows)) }

    /** The file name a car's photo is kept under. */
    fun photoName(car: String) = car.lowercase().replace(Regex("[^a-z0-9]+"), "_").trim('_').ifEmpty { "car" }

    // -- car finder -----------------------------------------------------------------------------
    /** Your cars at each track, quickest first, and cars worth trying there. Those times are worked out, not driven. */
    fun finder(rows: List<LapIndex.Row>): List<TrackCars> {
        val best = LinkedHashMap<Pair<String, String>, Pair<Double, Int>>()
        val carName = HashMap<String, String>()
        val trackName = HashMap<String, String>()
        for (r in rows) {
            if (r.incomplete || !r.currentEra) continue
            val k = r.track.lowercase() to key(r.car)
            carName[k.second] = r.car; trackName[k.first] = r.track
            val b = best[k]
            best[k] = if (b == null) r.timeS to 1 else minOf(b.first, r.timeS) to b.second + 1
        }
        val guess = model(best)
        return best.keys.map { it.first }.distinct().sorted().map { t ->
            val here = best.filterKeys { it.first == t }.map { (k, b) -> Triple(b.first, k.second, b.second) }.sortedWith(compareBy({ it.first }, { it.second }))
            val lead = here[0].first
            val driven = here.map { it.second }.toSet()
            TrackCars(trackName.getValue(t), here.map { (s, c, n) -> Ranked(carName.getValue(c), s, s - lead, n, n >= FEW_LAPS) },
                guess.filter { (k, s) -> k.first == t && k.second !in driven && s < lead }.map { (k, s) -> s to k.second }.sortedWith(compareBy({ it.first }, { it.second }))
                    .take(3).map { (s, c) -> Idea(carName.getValue(c), s) })
        }
    }

    /** log(time) = track + car, least squares over pairs with two laps or more; only for cars that connect through shared tracks. */
    private fun model(best: Map<Pair<String, String>, Pair<Double, Int>>): Map<Pair<String, String>, Double> {
        val enough = best.filterValues { it.second >= 2 }
        val shared = enough.keys.groupBy { it.first }.filterValues { it.size >= 2 }.keys
        val pairs = enough.filterKeys { it.first in shared }
        if (shared.size < 2) return emptyMap()
        val track = HashMap<String, Double>().apply { for (t in shared) this[t] = 0.0 }
        val car = HashMap<String, Double>().apply { for ((_, c) in pairs.keys) this[c] = 0.0 }
        // alternating least squares: the same answer as solving it in one go, for the sums that are used
        for (step in 0 until 5000) {
            var move = 0.0
            for (t in shared) { val v = pairs.filterKeys { it.first == t }.map { (k, b) -> ln(b.first) - car.getValue(k.second) }.average(); move = maxOf(move, Math.abs(v - track.getValue(t))); track[t] = v }
            for (c in car.keys.toList()) { val v = pairs.filterKeys { it.second == c }.map { (k, b) -> ln(b.first) - track.getValue(k.first) }.average(); move = maxOf(move, Math.abs(v - car.getValue(c))); car[c] = v }
            if (move < 1e-12) break
        }
        val group = HashMap<String, Int>()               // which tracks and cars hang together
        var n = 0
        for (t in shared.sorted()) if ("t$t" !in group) {
            val todo = ArrayDeque(listOf("t$t"))
            while (todo.isNotEmpty()) {
                val x = todo.removeFirst()
                if (group.putIfAbsent(x, n) != null) continue
                for ((a, b) in pairs.keys) { if (x == "t$a") todo.add("c$b"); if (x == "c$b") todo.add("t$a") }
            }
            n++
        }
        val out = HashMap<Pair<String, String>, Double>()
        for (t in shared) for ((c, v) in car) if ((t to c) !in best && pairs.keys.count { it.second == c } >= 2 && group["t$t"] == group["c$c"]) out[t to c] = exp(track.getValue(t) + v)
        return out
    }
}
