package app.trace.telemetry

import app.trace.telemetry.raceeng.Laps
import app.trace.telemetry.raceeng.Py
import app.trace.telemetry.raceeng.Say
import java.io.File
import java.time.LocalDate
import java.time.format.DateTimeFormatter
import java.util.Locale
import kotlin.math.abs
import kotlin.math.max
import kotlin.math.min

/** reviews.py: lap, race and progress reviews, the answer first in plain words. Same limits and wording as the desktop. */
object Reviews {
    const val SHOW_S = 0.05
    private const val MATCHED_S = 0.03
    private const val MAX_ITEMS = 3
    private const val SLOW_LAP_S = 1.0
    private const val WIDE_M = 1.0
    private const val FIXED_S = 0.1

    data class Item(val title: String, val cost: String, val text: String, val turn: Int? = null, val span: Pair<Double, Double>? = null)
    class Track(val x: DoubleArray, val z: DoubleArray, val parts: List<Pair<DoubleArray, DoubleArray>>)
    class Review(val kind: String, var big: String, var headline: String, val car: String, val track: String, val whenText: String) {
        var line = ""
        var items: List<Item> = emptyList()
        var good = ""
        var perfect = ""
        var fix = ""
        var map: Track? = null
        var spoken: List<String> = emptyList()
    }

    private class Found(val s: Double, val item: Item, val todo: String?)

    /** 0.28 -> "0.3 s"; small ones keep two decimals so they never read as zero. */
    fun secs(s: Double) = if (s >= 0.095) "${fixed(s, 1)} s" else "${fixed(s, 2)} s"
    fun shortTime(t: Double) = LapMath.fmtTime(t, 1)

    private fun str(m: Meta, vararg keys: String): String? = keys.firstNotNullOfOrNull { k -> m[k]?.toString()?.takeIf { it.isNotEmpty() } }

    private fun make(kind: String, big: String, headline: String, m: Meta): Review {
        val day = try {
            LocalDate.parse(m["recorded_at"].toString().take(8), DateTimeFormatter.BASIC_ISO_DATE).format(DateTimeFormatter.ofPattern("dd MMM yyyy", Locale.ENGLISH))
        } catch (_: Exception) { "" }
        return Review(kind, big, headline, str(m, "car_display", "car") ?: "Unknown car",
            str(m, "track_display") ?: pyTitle((str(m, "track") ?: "Unknown track").replace("_", " ")), day)
    }

    private fun trackMap(df: Frame, spans: List<Pair<Double, Double>>): Track? {
        if (!df.has("world_x") || !df.has("world_z") || df.n < 3 || Np.std(df["world_x"]) < 1 || Np.std(df["world_z"]) < 1) return null
        val pos = df["track_position"]; val x = df["world_x"]; val z = df["world_z"]
        val parts = spans.map { (a, b) -> pos.indices.filter { pos[it] in a..b } }.filter { it.size > 1 }
            .map { i -> DoubleArray(i.size) { k -> x[i[k]] } to DoubleArray(i.size) { k -> z[i[k]] } }
        return Track(x, z, parts)
    }

    fun span(c: Corners.Corner): Pair<Double, Double> = listOfNotNull(c.brakePos, c.start).min() to listOfNotNull(c.throttlePos, c.end).max()

    private fun lower(s: String) = s.replaceFirstChar { it.lowercaseChar() }

    /** [df] against [ref]. Without a reference it says what to do to get one. */
    fun lap(df: Frame, meta: Meta, ref: Frame? = null, lapS: Double = 0.0, refS: Double = 0.0, versus: String = "your best"): Review {
        val r = make("LAP", shortTime(lapS), "", meta)
        r.map = trackMap(df, emptyList())
        if (ref == null || lapS <= 0 || refS <= 0) {
            r.headline = "Your first lap here in this car"
            r.line = "Drive one more and I can show you where the time is."
            r.spoken = listOf("${r.headline}.", r.line)
            return r
        }
        val off = lapS - refS
        r.headline = if (off >= 0.005) "${secs(off)} off $versus" else if (off <= -0.005) "${secs(-off)} quicker than $versus" else "Level with $versus"
        val m = Corners.matchCorners(df, ref)
        val byTurn = m.a.associateBy { it.number }
        val tips = Coach.analyse(df, ref, 99).associateBy { it.corner }
        val timed = m.deltas.filter { it.timeS != null && it.timeS.isFinite() }
        val layout = TrackShape.layoutOf(df)
        val found = ArrayList<Found>()
        for (d in timed) {
            val todo = tips[d.number]?.text?.replace("T${d.number}", "turn ${d.number}")
            found.add(Found(d.timeS!!, Item("Turn ${d.number}", secs(d.timeS), (todo ?: "Slower all the way through, with no single cause.") +
                wide(df, ref, byTurn.getValue(d.number), m.b.first { it.number == d.refNumber }, layout, versus),
                d.number, span(byTurn.getValue(d.number))), todo))
        }
        for ((f, after) in between(df, ref, timed.map { d -> d.number to span(m.b.first { it.number == d.refNumber }) })) {
            val k = found.indexOfFirst { it.item.turn == after && it.s >= SHOW_S }
            if (k < 0) found.add(f)
            else {                       // a slow corner costs you all the way down the next straight: that belongs to the corner
                val total = found[k].s + f.s
                found[k] = Found(total, found[k].item.copy(cost = secs(total)), found[k].todo)
            }
        }
        val lost = found.filter { it.s >= SHOW_S }.sortedByDescending { it.s }.take(MAX_ITEMS)
        r.items = lost.map { it.item }
        if (off >= SHOW_S) r.line = if (lost.isNotEmpty() && lost.sumOf { it.s } >= 0.5 * off) "Most of it went in ${lost.size} place${if (lost.size > 1) "s" else ""}."
            else "It was spread around the lap."
        else if (lost.isNotEmpty()) r.line = "There's still a bit more in it."
        val gained = timed.minByOrNull { it.timeS!! }
        val matched = timed.count { abs(it.timeS!!) <= MATCHED_S }
        if (gained != null && gained.timeS!! <= -SHOW_S) r.good = "Turn ${gained.number} was ${secs(-gained.timeS)} quicker than $versus."
        else if (matched > 0) r.good = "You matched $versus in $matched of ${timed.size} corners."
        r.fix = lost.firstNotNullOfOrNull { f -> f.todo?.takeIf { it.isNotEmpty() } } ?: if (lost.isNotEmpty() || off >= SLOW_LAP_S) "" else "Nothing big. Do that again."
        r.map = trackMap(df, r.items.mapNotNull { it.span })
        val where = r.items.firstOrNull()?.let { " ${it.title} cost the most, ${it.cost.replace(" s", " seconds")}." } ?: ""
        r.spoken = listOf("${Say.lapWords(lapS)}. ${r.headline.replace(" s ", " seconds ")}.$where") +
            if (r.fix.isNotEmpty()) listOf("Next lap: ${lower(r.fix)}") else emptyList()
        return named(r, layout)
    }

    /** Corners by their own names instead of their numbers, where they have one. */
    private fun named(r: Review, layout: String?): Review {
        fun say(s: String) = TrackShape.withNames(s, layout)
        r.line = say(r.line); r.good = say(r.good); r.fix = say(r.fix); r.spoken = r.spoken.map(::say)
        r.items = r.items.map { it.copy(title = say(it.title), text = say(it.text)) }
        return r
    }

    /** How much further from the inside of the corner the car was than on the reference, on a track whose edges are known. */
    private fun wide(df: Frame, ref: Frame, mine: Corners.Corner, theirs: Corners.Corner, layout: String?, versus: String): String {
        if (layout == null) return ""
        val gaps = listOf(df to mine, ref to theirs).map { (f, c) ->
            val d = Corners.prepare(f)?.takeIf { it.has("world_x") && it.has("world_z") } ?: return ""
            TrackShape.insideEdgeM(layout, d["world_x"], d["world_z"], d["track_position"], c.apex) ?: return ""
        }
        return if (gaps[0] - gaps[1] < WIDE_M) "" else " You were ${fixed(gaps[0] - gaps[1], 1)} m wider at the slowest point than on $versus."
    }

    /** Time lost on the stretches between the matched corners. */
    private fun between(df: Frame, ref: Frame, spans: List<Pair<Int, Pair<Double, Double>>>): List<Pair<Found, Int?>> {
        val lap = Corners.prepare(df) ?: return emptyList()
        val best = Corners.prepare(ref) ?: return emptyList()
        val end = min(Np.max(lap["track_position"]), Np.max(best["track_position"]))
        val out = ArrayList<Pair<Found, Int?>>()
        var at = 0.0
        var after: Int? = null
        val all: List<Pair<Int?, Pair<Double, Double>>> = spans.sortedBy { it.second.first } + (null to (end to end))
        for ((turn, ab) in all) {
            val (a, b) = ab
            if (a - at >= 50.0) {
                val s = Corners.timeBetween(lap, at, a) - Corners.timeBetween(best, at, a)
                val name = if (after == null && turn == 1) "The run to turn 1" else if (after != null) "After turn $after" else "Between the corners"
                val where = if (after != null) "the run after turn $after" else "the run to the first corner"
                if (s >= 2 * SHOW_S) out.add(Found(s, Item(name, secs(s), "Slower on this stretch: traffic, a slide, or late on the throttle.", null, at to a),
                    "Look at $where. That's where the time went.") to after)
            }
            at = max(at, b)
            if (turn != null) after = turn
        }
        return out
    }

    // -- from files (review_ui.py) --------------------------------------------------------------
    /** Your fastest other saved laps for the same car and track. */
    fun others(meta: Meta, file: File?, folder: File, limit: Int = 10): List<Pair<LapIndex.Row, Frame>> =
        LapIndex.theoryCandidates(LapIndex.scanAll(folder), meta, file, limit).mapNotNull { r -> try { r to LapLoader.load(r.path).frame } catch (_: Exception) { null } }

    class Built(val review: Review, val ref: Frame?, val versus: String)

    /** Against Lap B when one is loaded, else your best other lap. */
    fun build(lap: LapFile, file: File?, folder: File, b: LapFile? = null): Built {
        val pool = others(lap.meta, file, folder)
        val ref = b?.frame ?: pool.firstOrNull()?.second
        val refS = if (b != null) numOf(b.meta["lap_time_s"]) else pool.firstOrNull()?.first?.timeS ?: 0.0
        val versus = if (b != null) (if (b.meta.truthy("replay")) "the replay" else "Lap B") else "your best"
        val r = lap(lap.frame, lap.meta, ref, numOf(lap.meta["lap_time_s"]), refS, versus)
        perfectLap(listOf("this" to lap.frame) + pool.mapIndexed { i, p -> i.toString() to p.second })?.let { r.perfect = it.text }
        return Built(r, ref, versus)
    }

    /** The race's worst lap at that place against its best lap: (item to show, you, best, "lap 4"). */
    class RaceCorner(val item: Item, val you: Frame, val best: Frame, val versus: String)

    fun raceCorner(df: Frame, item: Item): RaceCorner? {
        val (a, b) = item.span ?: return null
        val frames = RaceLoader.raceLapFrames(df)
        val best = frames.minByOrNull { it.frame["t"][it.frame.n - 1] - it.frame["t"][0] } ?: return null
        val refS = Corners.timeBetween(Corners.prepare(best.frame) ?: return null, a, b)
        var worst: RaceLoader.LapFrame? = null
        var cost = 0.0
        for (f in frames) {
            if (f === best) continue
            val lost = Corners.timeBetween(Corners.prepare(f.frame) ?: continue, a, b) - refS
            if (lost > cost && lost <= 3.0) { worst = f; cost = lost }
        }
        val w = worst ?: return null
        return RaceCorner(Item("${item.title}, lap ${w.lap}", secs(cost), item.text, item.turn, item.span), w.frame, best.frame, "lap ${best.lap}")
    }

    class Perfect(val timeS: Double, val gapS: Double, val turn: Int?, val turnS: Double, val text: String, val laps: Int)

    /** Your best bits put together and the corner to nail first. */
    fun perfectLap(laps: List<Pair<String, Frame>>): Perfect? {
        val t = Theoretical.theoreticalBest(laps) ?: return null
        val frame = laps.map { it.second }.filter { Theoretical.usable(it) }.minByOrNull { d -> abs(d["t"][d.n - 1] - d["t"][0] - t.actual) } ?: return null
        var turn: Int? = null
        var there = 0.0
        for (c in Corners.detectCorners(frame)) {
            val (a, b) = span(c)
            var s = 0.0
            for (i in t.loss.indices) if (t.centers[i] in a..b) s += t.loss[i]
            if (s > there) { turn = c.number; there = s }
        }
        var text = "You have a ${shortTime(t.theoretical)} in you, ${secs(t.gap)} quicker than your best lap."
        if (t.gap < 0.02) text = "Your best lap already holds your best corners. Time to find something new."
        else if (turn != null && there >= 0.02) text += " Nail turn $turn first: ${secs(there)} is there."
        return Perfect(t.theoretical, t.gap, turn, there, TrackShape.withNames(text, TrackShape.layoutOf(frame)), t.labels.size)
    }

    // -- slow motion through one corner ---------------------------------------------------------
    class Side(val t: DoubleArray, val x: DoubleArray, val z: DoubleArray, val pos: DoubleArray, val speed: DoubleArray, val brake: DoubleArray, val throttle: DoubleArray)
    class CornerView(val you: Side, val best: Side, val hasMap: Boolean, val from: Double, val to: Double, val road: List<TrackShape.Line> = emptyList())

    /** You and the reference through one stretch, on one clock that starts at the same place for both. */
    fun cornerView(df: Frame, ref: Frame, span: Pair<Double, Double>, before: Double = 60.0, after: Double = 60.0): CornerView? {
        val a = max(0.0, span.first - before)
        val b = span.second + after
        fun cut(f: Frame): Side? {
            val s = f.sortedBy("track_position")
            val p0 = s["track_position"]
            val d = s.take((0 until s.n).filter { it == 0 || p0[it] != p0[it - 1] }.toIntArray())
            val pos = d["track_position"]
            if (pos.size < 5 || pos[0] > a + 30 || pos.last() < span.second) return null
            val grid = Np.linspace(a, min(b, pos.last()), 160)
            fun col(k: String) = if (d.has(k)) Np.interp(grid, pos, d[k]) else DoubleArray(grid.size)
            val t = col("t")
            return Side(Np.cummax(DoubleArray(t.size) { t[it] - t[0] }), col("world_x"), col("world_z"), grid, col("speed_kmh"), col("brake"), col("throttle"))
        }
        val you = cut(df) ?: return null
        val best = cut(ref) ?: return null
        fun size(s: Side) = Np.max(s.x) - Np.min(s.x) + Np.max(s.z) - Np.min(s.z)
        val map = size(you) > 5 && size(best) > 5
        val x = you.x + best.x; val z = you.z + best.z
        val road = if (map) TrackShape.roadNear(TrackShape.layoutOf(df), Np.min(x) - 15, Np.max(x) + 15, Np.min(z) - 15, Np.max(z) + 15) else emptyList()
        return CornerView(you, best, map, a, b, road)
    }

    // -- a whole race ---------------------------------------------------------------------------
    fun raceLaps(df: Frame): List<app.trace.telemetry.raceeng.Lap> {
        val cols = listOf("lap_number", "t", "speed_kmh", "fuel_remaining", "last_lap_ms").map { it to if (df.has(it)) df[it] else DoubleArray(df.n) }
        return Laps.fromSamples(List(df.n) { i -> cols.associate { (k, v) -> k to v[i] } })
    }

    fun race(df: Frame, meta: Meta): Review {
        val laps = raceLaps(df)
        val clean = laps.filter { !it.pit && !it.outLap && !it.first && !it.inLap }
        val r = make("RACE", "--:--.-", "No full laps in this recording", meta)
        if (laps.isEmpty()) {
            r.line = "Record a race of at least two laps."
            r.spoken = listOf("${r.headline}.")
            return r
        }
        val pool = clean.ifEmpty { laps }
        val best = pool.minByOrNull { it.timeS }!!
        val usual = Py.median(pool.map { it.timeS })
        val stops = laps.filter { it.pit }
        r.big = shortTime(best.timeS)
        r.headline = "Best lap, on lap ${best.lap} of ${laps.size}"
        val steady = pool.map { it.timeS }.filter { it - usual <= SLOW_LAP_S }
        val spread = Np.std(steady.toDoubleArray(), 0)
        r.line = if (pool.size >= 3) "Most laps were around ${shortTime(usual)}." else ""
        val found = ArrayList<Found>()
        val slow = clean.filter { it.timeS - usual > SLOW_LAP_S }
        if (slow.isNotEmpty()) {
            val cost = slow.sumOf { it.timeS - usual }
            found.add(Found(cost, Item("Mistakes", secs(cost), Say.lapsWords(slow.take(4).map { it.lap }).replaceFirstChar { it.uppercaseChar() } +
                " ${if (slow.size == 1) "was" else "were"} well off your pace."), "cut out the big mistakes."))
        }
        val cleanNos = clean.map { it.lap }.toSet()
        val slowNos = slow.map { it.lap }.toSet()
        val frames = RaceLoader.raceLapFrames(df).filter { it.lap in cleanNos }
        val ref = frames.firstOrNull { it.lap == best.lap }?.frame
        if (ref != null && frames.size >= 3) {
            val scored = Corners.scoreLaps(frames.filter { it.lap !in slowNos }.map { it.lap to it.frame }, ref)
            val byCorner = LinkedHashMap<Int, ArrayList<Double>>()
            for ((_, deltas) in scored.perLap) for ((turn, d) in deltas) if (d.timeS != null && d.timeS.isFinite()) byCorner.getOrPut(turn) { ArrayList() }.add(d.timeS)
            val worst = byCorner.filter { it.value.size >= 3 }.map { (k, v) -> Triple(v.sum() / v.size, v.size, k) }
                .maxWithOrNull(compareBy<Triple<Double, Int, Int>> { it.first }.thenBy { it.second }.thenBy { it.third })
            if (worst != null && worst.first >= SHOW_S) {
                val (mean, count, turn) = worst
                found.add(Found(mean * count, Item("Turn $turn", secs(mean * count), "About ${secs(mean)} a lap slower than on your best lap.", turn,
                    span(scored.refCorners.first { it.number == turn })), "work on turn $turn. It cost about ${secs(mean)} every lap."))
            }
        }
        if (stops.isNotEmpty()) {
            var cost = 0.0
            for (lp in stops) {
                cost += lp.timeS - usual
                for (o in listOfNotNull(laps.firstOrNull { it.lap == lp.lap - 1 && it.inLap }, laps.firstOrNull { it.lap == lp.lap + 1 && it.outLap })) cost += max(0.0, o.timeS - usual)
            }
            val s = if (stops.size > 1) "s" else ""
            r.line += " ${stops.size} stop$s cost ${fixed(cost, 0)} s, out-lap$s included."
            r.line = r.line.trim()
        }
        found.sortByDescending { it.s }
        r.items = found.take(MAX_ITEMS).map { it.item }
        r.fix = if (found.isNotEmpty() && found[0].s >= 0.5) found[0].todo!!.replaceFirstChar { it.uppercaseChar() } else "Nothing big. Do that again."
        val long = clean.groupBy { it.stint }.values.filter { it.size >= 3 }
        if (long.size > 1) {
            val top = long.minByOrNull { s -> s.sumOf { it.timeS } / s.size }!!
            r.good = "Best stint: laps ${top.first().lap} to ${top.last().lap}, ${shortTime(top.sumOf { it.timeS } / top.size)} on average."
        } else if (steady.size >= 4 && spread <= 0.5) r.good = "Steady: your normal laps were within ${secs(max(spread, 0.01))} of each other."
        r.map = ref?.let { trackMap(it, r.items.mapNotNull { i -> i.span }) }
        r.spoken = listOf("Best lap ${Say.lapWords(best.timeS)}, on lap ${best.lap}.", "Next race: ${lower(r.fix)}")
        return named(r, TrackShape.layoutOf(ref))
    }

    // -- progress at each track -----------------------------------------------------------------
    class Progress(val car: String, val track: String, val laps: Int, val days: List<Pair<String, Double>>, val first: LapIndex.Row, val best: LapIndex.Row) {
        val gain = first.timeS - best.timeS
    }

    /** One entry per car and track, most improved first. */
    fun progress(rows: List<LapIndex.Row>): List<Progress> =
        rows.filter { !it.incomplete && it.currentEra && it.timeS > 0 }.groupBy { it.track.lowercase() to it.car.lowercase() }.values.map { g ->
            val days = java.util.TreeMap<String, LapIndex.Row>()
            for (row in g) { val d = row.recordedAt.take(8); val old = days[d]; if (old == null || row.timeS < old.timeS) days[d] = row }
            val order = days.values.toList()
            val best = g.minByOrNull { it.timeS }!!
            Progress(best.car, best.track, g.size, order.map { it.recordedAt.take(8) to it.timeS }, order[0], best)
        }.sortedWith(compareBy<Progress> { -it.gain }.thenBy { it.track.lowercase() }.thenBy { it.car.lowercase() })

    fun progressWords(p: Progress): String {
        if (p.days.size < 2) return "${p.laps} lap${if (p.laps != 1) "s" else ""} on one day. Come back another day to see your progress."
        if (p.gain < 0.005) return "${p.days.size} days here and your first day is still your best."
        return "${secs(p.gain)} quicker than your first day here, over ${p.days.size} days and ${p.laps} laps."
    }

    /** (turn, seconds gained) between the best lap of your first day and your best lap now, biggest first. */
    fun cornersFixed(first: Frame, best: Frame): List<Pair<Int, Double>> =
        Corners.matchCorners(best, first).deltas.filter { it.timeS != null && it.timeS <= -FIXED_S }.map { it.number to -it.timeS!! }.sortedByDescending { it.second }
}
