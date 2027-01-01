package app.trace.telemetry

import org.json.JSONArray
import org.json.JSONObject
import java.io.File

/** driver_level.py: driver level and badges, counted from the laps and races already on the phone. */
object DriverLevel {
    private const val LAP_XP = 10
    private const val BEST_XP = 25
    private const val RACE_XP = 100
    private const val CLEAN_RACE_XP = 50
    private const val STEADY_S = 0.3
    private val RANKS = listOf(1 to "Rookie", 5 to "Club racer", 10 to "Regular", 15 to "Quick", 20 to "Expert", 30 to "Pro", 40 to "Elite", 50 to "Legend")

    private class Rule(val key: String, val name: String, val what: String, val need: Int)
    private val BADGES = listOf(Rule("first_lap", "First lap", "Save a full lap", 1), Rule("laps_100", "Century", "Save 100 laps", 100),
        Rule("laps_1000", "Lap machine", "Save 1000 laps", 1000), Rule("track_100", "Local", "100 laps at one track", 100),
        Rule("tracks_10", "Tourist", "Lap 10 different tracks", 10), Rule("cars_10", "Garage", "Lap 10 different cars", 10),
        Rule("steady", "Metronome", "10 laps in a row within 0.3 s", 10), Rule("bests_25", "Faster and faster", "Beat your own best 25 times", 25),
        Rule("race_1", "First finish", "Record a race", 1), Rule("races_25", "Racer", "Record 25 races", 25),
        Rule("clean", "Clean sheet", "A race of 5 laps or more with no big mistakes", 1), Rule("days_7", "All week", "Drive on 7 different days", 7))

    class LapRow(val at: String, val track: String, val car: String, val timeS: Double)
    class RaceRow(val laps: Int, val clean: Boolean)
    class Badge(val key: String, val name: String, val what: String, val have: Int, val need: Int) { val got get() = have >= need }
    class Summary(val xp: Int, val level: Int, val rank: String, val from: Int, val to: Int, val laps: Int, val races: Int, val bests: Int, val badges: List<Badge>)

    fun xpFor(level: Int) = 50 * level * (level - 1)
    fun levelOf(xp: Int): Int { var l = 1; while (xp >= xpFor(l + 1)) l++; return l }
    fun rank(level: Int) = RANKS.last { level >= it.first }.second
    fun lapId(r: LapIndex.Row) = "${r.recordedAt}|${r.track.lowercase()}|${r.car.lowercase()}|${fixed(r.timeS, 3)}"

    private fun read(f: File): JSONObject = try {
        val r = RaceLoader.load(f)
        val n = Reviews.raceLaps(r.frame).size
        JSONObject().put("laps", n).put("clean", n >= 5 && Reviews.race(r.frame, r.meta).items.none { it.title == "Mistakes" })
    } catch (_: Exception) { JSONObject().put("laps", 0).put("clean", false) }

    /** Count anything new under the laps folder. Laps stay counted after you tidy the files away. [read] = null leaves new races for later (reading one is slow). */
    fun update(folder: File, store: File, read: ((File) -> JSONObject)? = ::read): Summary {
        val book = try { JSONObject(store.readText()) } catch (_: Exception) { JSONObject() }
        val laps = book.optJSONObject("laps") ?: JSONObject()
        val races = book.optJSONObject("races") ?: JSONObject()
        val before = laps.length() to races.length()
        for (r in LapIndex.scanAll(folder)) if (!r.incomplete) {
            val id = lapId(r)
            if (!laps.has(id)) laps.put(id, JSONArray(listOf(r.recordedAt, r.track, r.car, fixed(r.timeS, 3).toDouble())))
        }
        for (f in raceFiles(folder)) if (read != null && !races.has(raceName(f))) races.put(raceName(f), read(f))
        if (laps.length() to races.length() != before) try { writeWhole(store, JSONObject().put("laps", laps).put("races", races).toString()) } catch (_: Exception) {}
        return summary(laps.keys().asSequence().toList().mapNotNull { laps.optJSONArray(it) }.map { LapRow(it.getString(0), it.getString(1), it.getString(2), it.getDouble(3)) },
            races.keys().asSequence().toList().mapNotNull { races.optJSONObject(it) }.map { RaceRow(it.optInt("laps"), it.optBoolean("clean")) })
    }

    /** The longest run of laps in a row, same car, track and day, all within STEADY_S of each other. */
    private fun steady(laps: List<LapRow>): Int {
        var best = 0
        for (g in laps.groupBy { Triple(it.at.take(8), it.track, it.car) }.values) for (i in g.indices) {
            var lo = g[i].timeS; var hi = lo; var n = 0
            for (j in i until g.size) {
                lo = minOf(lo, g[j].timeS); hi = maxOf(hi, g[j].timeS)
                if (hi - lo > STEADY_S + 1e-9) break
                n++
            }
            best = maxOf(best, n)
        }
        return best
    }

    fun summary(all: Collection<LapRow>, raceRows: Collection<RaceRow>): Summary {
        val laps = all.sortedBy { it.at }
        val best = HashMap<Pair<String, String>, Double>()
        val perTrack = HashMap<String, Int>()
        var improved = 0
        for (l in laps) {
            val k = l.track.lowercase() to l.car.lowercase()
            val b = best[k]
            if (b != null && l.timeS < b) improved++
            best[k] = minOf(l.timeS, b ?: l.timeS)
            perTrack[k.first] = (perTrack[k.first] ?: 0) + 1
        }
        val races = raceRows.filter { it.laps >= 1 }
        val clean = races.count { it.clean }
        val xp = LAP_XP * laps.size + BEST_XP * improved + RACE_XP * races.size + CLEAN_RACE_XP * clean
        val have = mapOf("first_lap" to laps.size, "laps_100" to laps.size, "laps_1000" to laps.size, "track_100" to (perTrack.values.maxOrNull() ?: 0),
            "tracks_10" to perTrack.size, "cars_10" to best.keys.map { it.second }.toSet().size, "steady" to steady(laps), "bests_25" to improved,
            "race_1" to races.size, "races_25" to races.size, "clean" to clean, "days_7" to laps.map { it.at.take(8) }.toSet().size)
        val level = levelOf(xp)
        return Summary(xp, level, rank(level), xpFor(level), xpFor(level + 1), laps.size, races.size, improved,
            BADGES.map { Badge(it.key, it.name, it.what, minOf(have.getValue(it.key), it.need), it.need) })
    }
}
