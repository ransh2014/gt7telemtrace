package app.trace.telemetry

import org.json.JSONObject
import java.io.File
import java.time.LocalDateTime
import java.time.format.DateTimeFormatter
import kotlin.math.abs
import kotlin.math.max
import kotlin.math.sqrt

/** setup_lab.py: one tuning change at a time, a few laps, then keep it or put it back. The table is SetupLabTable. */
object SetupLab {
    const val NEED = 3
    const val MORE = 2
    private const val MAX_LAPS = 7
    private const val SLOW = 1.03
    private const val MIN_GAIN_S = 0.05
    private const val SURE = 1.3
    private const val MAX_STEPS = 3

    class L(val t: Double, val m: Map<String, Double>)
    class Idea(val problem: String, val setting: String, val way: Int, val why: String)
    class Tried(val idea: Idea, val result: String, val delta: Double?, val text: String)
    class Verdict(val result: String, val delta: Double?, val sure: Boolean, val text: String)

    fun problemText(key: String) = SetupLabTable.PROBLEMS[key] ?: "Nothing's badly wrong, so we're looking for free speed"
    fun words(setting: String, way: Int) = SetupLabTable.SETTINGS.getValue(setting).let { if (way > 0) it.up else it.down }
    private fun resolve(s: String, driven: String) = if (s.endsWith("_d")) s.dropLast(1) + (if (driven == "front") "f" else "r") else s
    private fun s(n: Int) = if (n != 1) "s" else ""

    // -- reading laps ---------------------------------------------------------------------------
    /** Which wheels put the power down, from which ones run faster than the road under full throttle. */
    fun guessDriven(df: Frame): String {
        fun slip(k: String) = SetupAdvisor.col(df, "tyre_slip_$k", 1.0)
        val thr = SetupAdvisor.col(df, "throttle"); val v = SetupAdvisor.col(df, "speed_kmh"); val brk = SetupAdvisor.col(df, "brake")
        val rows = (0 until df.n).filter { thr[it] > 0.9 && v[it] > 40 && brk[it] < 0.05 }
        if (rows.size < 20) return "rear"
        fun end(a: DoubleArray, b: DoubleArray) = Np.percentile(DoubleArray(rows.size) { max(a[rows[it]], b[rows[it]]) }, 80.0) - 1.0
        val f = end(slip("fl"), slip("fr"))
        val r = end(slip("rl"), slip("rr"))
        if (max(f, r) < 0.01) return "rear"
        return if (minOf(f, r) > 0.5 * max(f, r)) "all" else if (f > r) "front" else "rear"
    }

    /** {problem: share of the driving where it shows} for one lap. */
    fun measure(df: Frame, driven: String = "rear"): Map<String, Double> {
        val res = SetupAdvisor.diagnose(df)
        if (!res.ok) return emptyMap()
        val out = LinkedHashMap<String, Double>()
        for ((ph, b) in res.balance) { out["under_$ph"] = b.under; out["over_$ph"] = b.over }
        for (f in res.findings) if (f.key == "lockup" || f.key == "bottoming") out[f.key] = f.share
        val v = SetupAdvisor.col(df, "speed_kmh"); val thr = SetupAdvisor.col(df, "throttle"); val brk = SetupAdvisor.col(df, "brake")
        val acc = (0 until df.n).filter { v[it] > 30 && thr[it] > 0.6 && brk[it] < 0.05 }
        if (acc.size >= 20) {
            val ends = when (driven) { "front" -> listOf("f"); "all" -> listOf("f", "r"); else -> listOf("r") }
                .map { SetupAdvisor.col(df, "tyre_slip_${it}l", 1.0) to SetupAdvisor.col(df, "tyre_slip_${it}r", 1.0) }
            fun spins(a: DoubleArray, i: Int) = a[i] > SetupAdvisor.SPIN
            var one = 0
            var both = 0
            for (i in acc) if (ends.any { (l, r) -> spins(l, i) && spins(r, i) }) both++ else if (ends.any { (l, r) -> spins(l, i) != spins(r, i) }) one++
            out["spin_both"] = both.toDouble() / acc.size
            out["spin_one"] = one.toDouble() / acc.size
        }
        return out.mapValues { fixed(it.value, 4).toDouble() }
    }

    fun average(laps: List<L>): Map<String, Double> {
        val ms = laps.map { it.m }.filter { it.isNotEmpty() }
        return ms.flatMap { it.keys }.distinct().associateWith { k -> ms.sumOf { it[k] ?: 0.0 } / ms.size }
    }

    /** Laps that say something about the car: not the ones with a big mistake. */
    fun good(laps: List<L>): List<L> { val best = laps.minOfOrNull { it.t } ?: return emptyList(); return laps.filter { it.t <= best * SLOW } }

    // -- choosing and judging -------------------------------------------------------------------
    /** The next change. One that was put back is not offered again, one that helped can be repeated, its opposite never. */
    fun choose(shares: Map<String, Double>, tried: List<Tried>, driven: String, parts: Collection<String>): Idea? {
        val ranked = SetupLabTable.PROBLEMS.keys.filter { (shares[it] ?: 0.0) >= SetupAdvisor.MILD }.sortedByDescending { shares.getValue(it) }
        for (problem in ranked + "speed") for (c in SetupLabTable.CURES.getValue(problem)) {
            val set = resolve(c.setting, driven)
            val part = SetupLabTable.SETTINGS.getValue(set).part
            if (part.isNotEmpty() && part !in parts) continue
            val here = tried.filter { it.idea.setting == set }
            if (here.any { it.result != "skip" && it.idea.way != c.way }) continue
            val same = here.filter { it.idea.way == c.way }
            if (same.any { it.result != "keep" } || same.size >= MAX_STEPS) continue
            return Idea(problem, set, c.way, c.why)
        }
        return null
    }

    fun verdict(before: List<L>, after: List<L>, problem: String): Verdict {
        val a = good(before); val b = good(after)
        if (a.size < NEED || b.size < NEED) return Verdict("more", null, false, "")
        val ta = a.map { it.t }.toDoubleArray(); val tb = b.map { it.t }.toDoubleArray()
        val d = Np.median(tb) - Np.median(ta)
        val sa = Np.std(ta); val sb = Np.std(tb)
        val se = max(0.05, sqrt((sa * sa + sb * sb) / 2)) * sqrt(1.0 / ta.size + 1.0 / tb.size)
        val was = average(a)[problem] ?: 0.0
        val calmer = was >= SetupAdvisor.MILD && (average(b)[problem] ?: 0.0) <= 0.75 * was
        val sure = abs(d) >= 2 * se
        val how = if (sure) "" else " It's close, so don't bet the house on it."
        val left = NEED + MORE - b.size
        return when {
            d <= -max(MIN_GAIN_S, SURE * se) -> Verdict("keep", d, sure, "Keep it. ${fixed(-d, 2)} s a lap quicker.$how")
            d >= max(MIN_GAIN_S, SURE * se) -> Verdict("drop", d, sure, "Put it back. ${fixed(d, 2)} s a lap slower.$how")
            left > 0 -> Verdict("more", d, sure, "Too close to call. $left more lap${s(left)}.")
            calmer && d <= MIN_GAIN_S -> Verdict("keep", d, sure, "Keep it. No quicker, but the car behaves better.")
            else -> Verdict("drop", d, sure, "Put it back. It made no real difference.")
        }
    }

    // -- a session ------------------------------------------------------------------------------
    /** One car at one track. [stage]: base (first laps), change (go and change it), test (driving it), back (put it back), done. */
    class Lab(val car: String, val track: String, var driven: String = "rear", var parts: List<String> = emptyList(), var since: String = "") {
        var stage = "base"
        val used = LinkedHashSet<String>()
        var base: List<L> = emptyList()
        var test: List<L> = emptyList()
        var idea: Idea? = null
        val tried = ArrayList<Tried>()
        var last = ""
        var startT: Double? = null

        fun matches(r: LapIndex.Row) = !r.incomplete && r.car.equals(car, true) && r.track.equals(track, true) && started(r) >= since && r.path.name !in used

        /** A lap was saved. Returns what the engineer should say, or "". */
        fun addLap(name: String, seconds: Double, shares: Map<String, Double>): String {
            used.add(name)
            val lap = L(fixed(seconds, 3).toDouble(), shares)
            if (stage == "base") { base = base + lap; return if (good(base).size >= NEED) next() else "" }
            if (stage != "test") return ""
            test = test + lap
            var v = verdict(base, test, idea!!.problem)
            if (v.result == "more" && test.size >= MAX_LAPS) v = Verdict("drop", v.delta, v.sure, "Put it back. Your laps are too different to tell.")
            last = v.text
            if (v.result == "more") return v.text
            tried.add(Tried(idea!!, v.result, v.delta, v.text))
            if (v.result == "keep") { base = good(test); test = emptyList(); return "${v.text} ${next()}" }
            stage = "back"; test = emptyList()
            return "${v.text} ${backText()}"
        }

        private fun next(): String {
            if (startT == null && base.isNotEmpty()) startT = Np.median(good(base).map { it.t }.toDoubleArray())
            test = emptyList()
            idea = choose(average(good(base)), tried, driven, parts)
            stage = if (idea != null) "change" else "done"
            return if (idea != null) ideaText() else "That's everything I'd try. ${totalText()}"
        }

        fun ideaText() = idea?.let { "${SetupLabTable.SETTINGS.getValue(it.setting).name}: ${words(it.setting, it.way)}." } ?: ""
        fun backText() = idea?.let { "${SetupLabTable.SETTINGS.getValue(it.setting).name}: back to where it was." } ?: ""

        /** You made the change (or put it back) and are about to drive. */
        fun changed(now: String) {
            if (stage == "change") { stage = "test"; test = emptyList(); since = now; last = "" }
            else if (stage == "back") { since = now; next() }
        }

        fun skip() { if (stage == "change") { tried.add(Tried(idea!!, "skip", null, "Skipped.")); next() } }
        fun finish() { stage = "done" }

        /** Good laps so far and laps wanted for the step you're on. */
        fun lapsNow(): Pair<Int, Int> {
            val n = good(if (stage == "base") base else test).size
            return n to if (stage == "base" || n < NEED) NEED else NEED + MORE
        }

        fun kept(): List<Pair<String, String>> = tried.filter { it.result == "keep" }.groupBy { it.idea.setting to it.idea.way }
            .map { (k, v) -> SetupLabTable.SETTINGS.getValue(k.first).name to words(k.first, k.second) + if (v.size > 1) ", ${v.size} times" else "" }

        fun total(): Double? { val t = startT; return if (t == null || base.isEmpty()) null else t - Np.median(good(base).map { it.t }.toDoubleArray()) }

        fun totalText(): String {
            if (kept().isEmpty()) return "None of it beat the setup you came with."
            val g = total()
            return if (g != null && g > 0) "You're ${fixed(g, 2)} s a lap quicker than when you started." else "The car behaves better than when you started."
        }

        fun toMap(): Map<String, Any?> = mapOf("driven" to driven, "parts" to parts, "stage" to stage, "since" to since, "used" to used.toList(),
            "base" to base.map { row(it) }, "test" to test.map { row(it) }, "idea" to idea?.let { row(it) }, "last" to last, "start_t" to startT,
            "tried" to tried.map { row(it.idea) + mapOf("result" to it.result, "delta" to it.delta, "text" to it.text) })

        companion object {
            private fun row(l: L) = mapOf("t" to l.t, "m" to l.m)
            private fun row(i: Idea) = mapOf("problem" to i.problem, "setting" to i.setting, "way" to i.way, "why" to i.why)
            private fun idea(m: Map<*, *>) = Idea(m["problem"].toString(), m["setting"].toString(), numOf(m["way"]).toInt(), m["why"].toString())
            private fun laps(v: Any?) = (v as? List<*>).orEmpty().filterIsInstance<Map<*, *>>().map { l ->
                L(numOf(l["t"]), (l["m"] as? Map<*, *>).orEmpty().entries.associate { it.key.toString() to numOf(it.value) })
            }

            fun of(car: String, track: String, m: Map<*, *>): Lab {
                val lab = Lab(car, track, m["driven"].toString(), (m["parts"] as? List<*>).orEmpty().map { it.toString() }, m["since"].toString())
                lab.stage = m["stage"].toString()
                (m["used"] as? List<*>).orEmpty().forEach { lab.used.add(it.toString()) }
                lab.base = laps(m["base"]); lab.test = laps(m["test"])
                lab.idea = (m["idea"] as? Map<*, *>)?.let { idea(it) }
                for (t in (m["tried"] as? List<*>).orEmpty().filterIsInstance<Map<*, *>>())
                    lab.tried.add(Tried(idea(t), t["result"].toString(), (t["delta"] as? Number)?.toDouble(), t["text"].toString()))
                lab.last = m["last"]?.toString() ?: ""
                lab.startT = (m["start_t"] as? Number)?.toDouble()
                return lab
            }
        }
    }

    // -- keeping it -----------------------------------------------------------------------------
    private fun key(car: String, track: String) = "${track.lowercase()}|${car.lowercase()}"
    private fun all(store: File): JSONObject = try { JSONObject(store.readText()) } catch (_: Exception) { JSONObject() }

    fun load(car: String, track: String, store: File): Lab? = try {
        all(store).optJSONObject(key(car, track))?.let { Lab.of(car, track, plain(it) as Map<*, *>) }
    } catch (_: Exception) { null }

    fun save(lab: Lab, store: File) = try { writeWhole(store, all(store).put(key(lab.car, lab.track), JSONObject(lab.toMap())).toString()); true } catch (_: Exception) { false }

    /** Laps saved since the last change, oldest first: name, seconds and what the car did on each. */
    class Fresh(val name: String, val seconds: Double, val shares: Map<String, Double>)
    fun newLaps(lab: Lab, folder: File): List<Fresh> = LapIndex.scanAll(folder).filter { lab.matches(it) }.sortedBy { it.recordedAt }.mapNotNull { r ->
        try { Fresh(r.path.name, r.timeS, measure(LapLoader.load(r.path).frame, lab.driven)) } catch (_: Exception) { null }
    }

    /** (car, track) pairs you've driven, the latest first. */
    fun recentPairs(rows: List<LapIndex.Row>): List<Pair<String, String>> =
        rows.filter { !it.incomplete }.sortedByDescending { it.recordedAt }.distinctBy { it.car.lowercase() to it.track.lowercase() }.map { it.car to it.track }

    private val STAMP = DateTimeFormatter.ofPattern("yyyyMMdd_HHmmss")
    fun stamp(): String = LocalDateTime.now().format(STAMP)

    /** When the lap began: one you were already on when you made the change doesn't count. */
    fun started(r: LapIndex.Row): String = try {
        LocalDateTime.parse(r.recordedAt.take(15), STAMP).minusNanos(((r.timeS - 2) * 1e9).toLong()).format(STAMP)
    } catch (_: Exception) { "" }
}
