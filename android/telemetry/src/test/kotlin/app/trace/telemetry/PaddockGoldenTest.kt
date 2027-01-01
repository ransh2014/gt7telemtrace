package app.trace.telemetry

import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.io.ByteArrayOutputStream
import java.io.File
import java.time.LocalDate
import java.util.Base64
import java.util.zip.GZIPInputStream
import java.util.zip.GZIPOutputStream

/** The Paddock on the phone gives the same answers as the PC (tools/gen_paddock_fixtures.py). */
class PaddockGoldenTest {
    @get:Rule val tmp = TemporaryFolder()
    private fun asset(n: String) = listOf("../app/src/main/assets/$n", "app/src/main/assets/$n").map(::File).first { it.isFile }
    @Before fun shapes() { TrackShape.source = { asset("track_shapes.bin").inputStream() } }

    private val all by lazy { JSONObject(GZIPInputStream(javaClass.getResourceAsStream("/paddock.json.gz")!!).bufferedReader().readText()) }
    private fun JSONArray.objects() = List(length()) { getJSONObject(it) }
    private fun JSONArray.arrays() = List(length()) { getJSONArray(it) }
    private val demo by lazy { DemoLaps(asset("demo_laps.bin").inputStream()) }

    @Test fun theRoadNamesTheTrack() {
        val td = TrackDetect(asset("course_ids.csv").readText())
        for (o in all.getJSONArray("roads").objects()) {
            val f = Follow(td); val p = o.getJSONArray("points"); val said = ArrayList<Pair<Int, String>>()
            for (i in 0 until p.length() / 2) f.feed(p.getDouble(2 * i), p.getDouble(2 * i + 1))?.let { if (said.lastOrNull()?.second != it) said.add(i to it) }
            assertEquals(o.getString("name"), o.getJSONArray("said").arrays().map { it.getInt(0) to it.getString(1) }, said)
            assertEquals(o.getBoolean("twin"), td.hasUnmappedTwin(o.getString("name")))
        }
    }

    @Test fun aSharedStartLineIsNoAnswer() {
        val td = TrackDetect(asset("course_ids.csv").readText())
        fun start(n: String) = TrackShape.starts().first { it.name == n }.let { TrackDetect.Print(it.x, it.z, it.heading) }
        td.add("Autumn Ring - GP", start("Autumn Ring - GP"))
        assertEquals("Autumn Ring - GP", td.match(start("Autumn Ring - GP")).first())
        assertNull(td.only(start("Autumn Ring - GP")))
        assertEquals("Circuit Gilles-Villeneuve", td.only(start("Circuit Gilles-Villeneuve")))
    }

    @Test fun shame() {
        for (o in all.getJSONArray("shame").objects()) {
            val got = Shame.moments(JsonColumns.parse("{\"samples\":${o.getJSONArray("samples")}}"))
            val want = o.getJSONArray("moments").arrays()
            assertEquals(want.map { it.getString(0) }, got.map { it.kind })
            for ((w, g) in want.zip(got)) { assertEquals(w.getDouble(1), g.x, 0.01); assertEquals(w.getDouble(2), g.z, 0.01) }
        }
    }

    @Test fun shameCountsOnceAndOnlyYourOwn() {
        val folder = tmp.newFolder("laps"); val files = demo.write(folder)
        File(folder, "autumn_ring_mini/replays").mkdirs()
        files[0].copyTo(File(folder, "autumn_ring_mini/replays/x.json"))
        val store = File(tmp.root, "shame.json")
        val first = Shame.load(folder, store)
        assertEquals(2, first.size)
        assertTrue(store.isFile)
        assertEquals(Shame.summary(first).total, Shame.summary(Shame.load(folder, store)).total)
        assertEquals("Nothing here yet. Save some laps first.", Shame.verdict(Shame.summary(emptyList())))
    }

    @Test fun cheatSheet() {
        val s = CheatSheet.make(demo.write(tmp.newFolder())[0])
        val o = all.getJSONObject("sheet")
        assertEquals(o.getString("track"), s.track)
        val want = o.getJSONArray("rows").arrays()
        assertEquals(want.size, s.rows.size)
        for ((w, r) in want.zip(s.rows)) {
            assertEquals(w.getInt(0), r.number); assertEquals(w.getString(1), r.name)
            assertEquals(w.opt(2).takeIf { it != JSONObject.NULL }, r.gear); assertEquals(w.getString(6), CheatSheet.brakeWords(r))
            assertEquals(w.getDouble(5), r.slowKmh, 0.01)
        }
    }

    @Test fun challengeFromThePc() {
        val o = all.getJSONObject("challenge")
        val lap = Challenge.unpack(Base64.getDecoder().decode(o.getString("file")))
        val want = o.getJSONObject("lap")
        for (k in want.keys()) if (k != "samples" && k != "gear_ratios") assertEquals(k, want.get(k).toString().removeSuffix(".0"), lap.get(k).toString().removeSuffix(".0"))
        val a = want.getJSONArray("samples"); val b = lap.getJSONArray("samples")
        assertEquals(a.length(), b.length())
        for (i in 0 until a.length() step 13) for (k in Challenge.KEEP) assertEquals(k, a.getJSONObject(i).getDouble(k), b.getJSONObject(i).getDouble(k), 1e-3)
        for (r in o.getJSONArray("results").arrays()) assertEquals(r.getString(3), Challenge.result(r.getDouble(0), r.getString(1), r.getDouble(2)))
    }

    @Test fun challengeThereAndBack() {
        val folder = tmp.newFolder("laps"); val mine = demo.write(folder)[0]
        val raw = Challenge.pack(mine, "  Ransh\n ")
        assertTrue(raw.size < 60_000)
        val got = Challenge.receive(raw, folder)
        assertEquals("challenges", got.parentFile!!.name)
        assertEquals("a friend's lap is not one of yours", 2, LapIndex.scanAll(folder).size)
        val t = Challenge.targets(folder).single()
        assertEquals("Ransh", t.who); assertEquals(39.785, t.timeS, 0.0); assertEquals("Autumn Ring - Mini", t.track)
        assertThrows(IllegalArgumentException::class.java) { Challenge.pack(got, "me") }
        assertEquals(398, LapLoader.load(got).frame.n)
        val c = Challenge.curve(got)
        val s = JsonColumns.read(mine)
        assertEquals(1.5, c.gap(s.nums["track_position"]!![200], s.nums["t"]!![200] + 1.5)!!, 0.01)
        assertNull(c.gap(1e6, 1.0))
    }

    @Test fun brokenChallengesAreRefused() {
        fun zip(s: String) = ByteArrayOutputStream().also { o -> GZIPOutputStream(o).use { it.write(s.toByteArray()) } }.toByteArray()
        val good = JSONObject(GZIPInputStream(Base64.getDecoder().decode(all.getJSONObject("challenge").getString("file")).inputStream()).bufferedReader().readText())
        fun with(f: (JSONObject) -> Unit) = zip(JSONObject(good.toString()).also(f).toString())
        val bad = listOf(ByteArray(0), "hello".toByteArray(), zip("[]"), zip("[".repeat(100_000)), zip("0".repeat(13_000_000)), with { it.put("kind", "x") }, with { it.getJSONObject("samples").remove("t") },
            with { it.getJSONObject("samples").getJSONArray("t").remove(0) }, with { it.put("lap_time_s", 0.1) }, with { it.put("samples", JSONArray()) }, ByteArray(Challenge.MAX_FILE + 1))
        for ((i, b) in bad.withIndex()) assertEquals("case $i", "That isn't a TRACE challenge file.", assertThrows(IllegalArgumentException::class.java) { Challenge.unpack(b) }.message)
        val folder = tmp.newFolder("laps")
        val out = Challenge.receive(with { it.put("track_display", "../../evil"); it.put("from", "../../../x") }, folder)
        assertTrue(out.canonicalPath.startsWith(folder.canonicalPath + File.separator))
    }

    @Test fun lastWeek() {
        val o = all.getJSONObject("weekly")
        val rows = o.getJSONArray("rows").objects().map { r -> LapIndex.Row(File("x"), r.getString("car"), r.getString("track"), "", "", r.getDouble("time_s"), r.getString("recorded_at"), r.getBoolean("incomplete"), true, 0, r.getDouble("distance_m")) }
        for (w in o.getJSONArray("weeks").objects()) {
            val day = LocalDate.parse(w.getString("start")); val r = Weekly.recap(rows, day)
            assertEquals(w.getJSONArray("lines").let { a -> List(a.length()) { a.getString(it) } }, Weekly.lines(r))
            assertEquals(w.getJSONArray("faster").arrays().map { Triple(it.getString(0), it.getDouble(1), it.getDouble(2)) }, r.faster.map { Triple(it.track, it.oldS!!, it.timeS) })
            assertEquals(w.getString("monday"), Weekly.mondayLine(rows, day))
        }
        assertEquals("", Weekly.mondayLine(rows, LocalDate.of(2026, 12, 29)))
    }

    @Test fun money() {
        val o = all.getJSONObject("money")
        for (n in o.getJSONArray("numbers").arrays()) if (n.getString(0) != "inf") assertEquals(n.getString(0), n.getInt(1), Money.number(n.getString(0)))
        for (n in o.getJSONArray("credits").arrays()) assertEquals(n.getString(1), Money.credits(n.getDouble(0)))
        val f = File(tmp.root, "payouts.json")
        val races = o.getJSONArray("races").objects().map { r -> r.getJSONArray("times").let { t -> Garage.Race("c", r.getString("track"), "", List(t.length()) { t.getDouble(it) }, 0.0) } }
        val got = Money.grinds(races, Money.setPay(f, "monza ", 2, 100_000))
        for ((w, g) in o.getJSONArray("grinds").arrays().zip(got)) {
            assertEquals(w.getString(0), g.track); assertEquals(w.getInt(1), g.laps); assertEquals(w.getInt(2), g.races); assertEquals(w.getDouble(4), g.perHour, 0.01); assertEquals(w.getLong(5), g.earned)
        }
        assertEquals(1, Money.pays(f).size)
        assertTrue(Money.setPay(f, "Monza", 2, 0).isEmpty() && Money.pays(f).isEmpty())
        f.writeText("[1]"); assertTrue(Money.pays(f).isEmpty())
    }

    @Test fun commentator() {
        val o = all.getJSONObject("commentary")
        for (t in o.getJSONArray("times").arrays()) assertEquals(t.getString(1), Commentator.spokenTime(t.getDouble(0)))
        fun run(track: String): List<Triple<String, Double, String>> {
            val c = Commentator(kotlin.random.Random(1)); val said = ArrayList<Triple<String, Double, String>>(); var t = 0.0
            for ((k, lap) in listOf(demo.laps[1], demo.laps[0], demo.laps[1]).withIndex()) {
                for (i in 0 until lap.n) {
                    val s = lap.cols.mapValues { it.value[i] }; val now = t + numOf(s["t"])
                    val text = c.feed(s + mapOf("lap_number" to k + 1, "last_lap_ms" to listOf(0, 41323, 39785)[k]), track, now)
                    if (text.isNotEmpty()) said.add(Triple(c.kind, now, text))
                }
                t += lap.timeS
            }
            return said
        }
        val said = run("")
        val want = o.getJSONArray("said").arrays()
        assertEquals(want.map { it.getString(0) }, said.map { it.first })
        for ((w, s) in want.zip(said)) assertEquals(w.getDouble(1), s.second, 0.02)
        val here = run("Autumn Ring - Mini")
        assertTrue("${here.size}", here.size in 8..30 && here.none { "{" in it.third })
    }

    @Test fun demoPlaysLikeAConsole() {
        val got = demo.packets().take(2600).filterIndexed { i, _ -> i % 40 == 0 }.toList()
        val want = all.getJSONArray("demo").objects()
        assertEquals(want.size, got.size)
        for ((w, g) in want.zip(got)) for (k in w.keys()) if (w.get(k) is Number) assertEquals(k, w.getDouble(k), numOf(g[k]), (if (k == "current_lap_ms") 1.5 else 0.02) + Math.abs(w.getDouble(k)) * 1e-3) else assertEquals(w.get(k), g[k])
    }
}
