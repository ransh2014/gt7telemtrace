package app.trace.telemetry

import app.trace.telemetry.raceeng.*
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test
import java.io.File
import java.util.zip.GZIPInputStream

/**
 * The driving half of the engineer, reviews, setup lab, garage and driver level against the desktop's Python.
 * Regenerate the fixture with tools/gen_phone_fixtures.py.
 */
class PhoneGoldenTest {
    private val root = JSONObject(GZIPInputStream(File("src/test/resources/phone.json.gz").inputStream()).bufferedReader().readText())

    private fun near(what: String, exp: Double, act: Double, tol: Double = 1e-6) = assertEquals(what, exp, act, tol * maxOf(1.0, Math.abs(exp)))
    private fun objs(a: JSONArray) = List(a.length()) { a.getJSONObject(it) }
    private fun strs(a: JSONArray?) = if (a == null) emptyList() else List(a.length()) { a.getString(it) }
    private fun ints(a: JSONArray) = List(a.length()) { a.getInt(it) }
    private fun dbls(o: JSONObject): Map<String, Double> = o.keySet().associateWith { o.getDouble(it) }
    private fun optS(o: JSONObject, k: String) = if (o.isNull(k)) null else o.getString(k)

    /** Whole sessions: the same words, at the same snapshot, at the same priority, and the same answers. */
    @Test fun sessionsMatch() {
        val keys = strs(root.getJSONArray("keys"))
        for (s in objs(root.getJSONArray("sessions"))) {
            val tag = s.getString("name")
            val o = s.getJSONObject("setup")
            val eng = LiveEngineer(Setup(minutes = o.optDouble("minutes", 0.0), tyreWear = o.getBoolean("tyre_wear"), refuelRate = o.optDouble("refuel_rate", 10.0),
                chattiness = o.optString("chattiness", "normal")))
            val x = Extras(eng)
            val d = Drive(eng, x)
            val mine = s.getJSONObject("mine").let { m -> m.keySet().associateWith { strs(m.getJSONArray(it)) } }
            val (a, b) = Personality.tables(s.getString("style"), mine)
            eng.say.table = a; x.say.table = b
            if (s.getJSONObject("on").optBoolean("quali")) d.quali = true
            d.turn = s.getInt("turn"); d.target = s.getDouble("target")
            val events = s.getJSONArray("events").let { e -> List(e.length()) { e.getJSONArray(it) } }
            val deltas = s.getJSONArray("deltas").let { e -> List(e.length()) { e.getJSONArray(it) } }.associateBy { it.getInt(0) }
            val frames = s.getJSONArray("frames")
            val times = s.getJSONArray("times")
            val got = ArrayList<String>()
            fun ask(i: Int) {
                for (e in events.filter { it.getInt(0) == i }) {
                    val q = e.getString(1)
                    if (q in Drive.QUESTIONS || q in Drive.COMMANDS) assertEquals("$tag $q", e.getString(2), d.answer(q)) else eng.answer(q)
                }
            }
            for (i in 0 until frames.length()) {
                ask(i)
                val row = frames.getJSONArray(i)
                val snap = HashMap<String, Any?>()
                for ((k, name) in keys.withIndex()) if (!row.isNull(k)) snap[name] = row.get(k)
                val now = times.getDouble(i)
                eng.feed(snap, now); x.feed(snap, now); d.feed(snap, now)
                while (x.commands.isNotEmpty()) x.commands.removeAt(0).let { if (it in setOf("box_now", "box", "fuel")) eng.answer(it) }
                deltas[i]?.let { if (it.isNull(1)) assertNull("$tag $i", x.gap) else near("$tag gap $i", it.getDouble(1), x.gap!!) }
                eng.tick(now, snap)?.let { got.add("$i p${it.priority} ${it.text}") }
            }
            ask(frames.length())
            val calls = s.getJSONArray("calls").let { c -> List(c.length()) { c.getJSONArray(it) } }
            assertEquals(tag, calls.map { "${it.getInt(0)} p${it.getInt(2)} ${it.getString(1)}" }, got)
            assertEquals("$tag debrief", s.getString("debrief"), eng.debrief)
        }
    }

    private fun same(tag: String, e: JSONObject, r: Reviews.Review) {
        for ((k, v) in mapOf("kind" to r.kind, "big" to r.big, "headline" to r.headline, "line" to r.line, "car" to r.car, "track" to r.track, "when" to r.whenText,
            "good" to r.good, "fix" to r.fix)) assertEquals("$tag $k", e.getString(k), v)
        assertEquals("$tag spoken", strs(e.getJSONArray("spoken")), r.spoken)
        assertEquals("$tag map", if (e.isNull("parts")) null else e.getInt("parts"), r.map?.parts?.size)
        val items = objs(e.getJSONArray("items"))
        assertEquals("$tag items", items.map { listOf(it.getString("title"), it.getString("cost"), it.getString("text"), if (it.isNull("turn")) null else it.getInt("turn")) },
            r.items.map { listOf(it.title, it.cost, it.text, it.turn) })
        for ((a, b) in items.zip(r.items)) if (!a.isNull("span")) a.getJSONArray("span").let { near("$tag span", it.getDouble(0), b.span!!.first); near("$tag span", it.getDouble(1), b.span!!.second) }
    }

    @Test fun reviewsMatch() {
        val r = root.getJSONObject("reviews")
        val laps = objs(r.getJSONArray("files")).map { LapLoader.loadText(it.toString()) }
        fun time(l: LapFile) = numOf(l.meta["lap_time_s"])
        for ((n, p) in objs(r.getJSONArray("pairs")).withIndex()) {
            val a = laps[p.getInt("a")]
            val b = if (p.isNull("b")) null else laps[p.getInt("b")]
            same("lap $n", p.getJSONObject("out"), Reviews.lap(a.frame, a.meta, b?.frame, time(a), b?.let { time(it) } ?: 0.0, p.getString("versus")))
            if (p.isNull("view")) continue
            val v = p.getJSONObject("view")
            val got = Reviews.cornerView(a.frame, b!!.frame, v.getJSONArray("span").let { it.getDouble(0) to it.getDouble(1) })!!
            assertEquals(v.getBoolean("map"), got.hasMap)
            near("from", v.getDouble("from"), got.from); near("to", v.getDouble("to"), got.to)
            for ((i, side) in listOf(got.you, got.best).withIndex()) {
                near("view $n end", v.getJSONArray("end").getDouble(i), side.t.last())
                near("view $n speed", v.getJSONArray("speed").getDouble(i), side.speed.minOrNull()!!)
            }
        }
        for (p in objs(r.getJSONArray("perfect"))) {
            val got = Reviews.perfectLap(ints(p.getJSONArray("laps")).map { it.toString() to laps[it].frame })
            if (p.isNull("out")) { assertNull(got); continue }
            val e = p.getJSONObject("out")
            assertEquals(e.getString("text"), got!!.text)
            near("perfect", e.getDouble("time_s"), got.timeS); near("gap", e.getDouble("gap_s"), got.gapS, 1e-5); near("turn s", e.getDouble("turn_s"), got.turnS, 1e-5)
            assertEquals(if (e.isNull("turn")) null else e.getInt("turn"), got.turn)
        }
        for (f in objs(r.getJSONArray("fixed"))) {
            val e = f.getJSONArray("out").let { a -> List(a.length()) { a.getJSONArray(it) } }
            val got = Reviews.cornersFixed(laps[f.getInt("first")].frame, laps[f.getInt("best")].frame)
            assertEquals(e.map { it.getInt(0) }, got.map { it.first })
            for ((x, y) in e.zip(got)) near("fixed", x.getDouble(1), y.second, 1e-5)
        }
        for ((n, c) in objs(r.getJSONArray("races")).withIndex()) {
            val race = RaceLoader.load(JsonColumns.parse(c.getJSONObject("file").toString()))
            same("race $n", c.getJSONObject("out"), Reviews.race(race.frame, race.meta))
        }
    }

    private fun row(o: JSONObject) = LapIndex.Row(File("p"), o.getString("car"), o.getString("track"), "", "", o.getDouble("time_s"), o.getString("recorded_at"),
        o.getBoolean("incomplete"), o.getBoolean("current_era"), 0, o.getDouble("distance_m"))

    @Test fun garageAndProgressMatch() {
        for ((n, c) in objs(root.getJSONArray("garage")).withIndex()) {
            val rows = objs(c.getJSONArray("rows")).map { row(it) }
            val races = objs(c.getJSONArray("races")).map { o -> Garage.Race(o.getString("car"), o.getString("track"), o.getString("when"),
                o.getJSONArray("times").let { t -> List(t.length()) { t.getDouble(it) } }, o.getDouble("lap_m")) }
            val cars = Garage.cars(rows, races)
            val want = objs(c.getJSONArray("cars"))
            assertEquals("cars $n", want.map { listOf(it.getString("car"), it.getInt("laps"), it.getInt("races"), it.getString("tier"), it.getString("story"), strs(it.getJSONArray("quickest"))) },
                cars.map { listOf(it.car, it.laps, it.races, it.tier, it.story, it.quickest) })
            for ((e, g) in want.zip(cars)) near("km", e.getDouble("km"), g.km)
            val finder = Garage.finder(rows)
            for ((e, g) in objs(c.getJSONArray("finder")).also { assertEquals(it.size, finder.size) }.zip(finder)) {
                assertEquals(e.getString("track"), g.track)
                assertEquals(objs(e.getJSONArray("cars")).map { listOf(it.getString("car"), it.getInt("laps"), it.getBoolean("sure")) }, g.cars.map { listOf(it.car, it.laps, it.sure) })
                val ideas = objs(e.getJSONArray("ideas"))
                assertEquals("ideas ${g.track}", ideas.map { it.getString("car") }, g.ideas.map { it.car })
                for ((x, y) in ideas.zip(g.ideas)) near("idea", x.getDouble("time"), y.timeS)
            }
            val p = Reviews.progress(rows)
            assertEquals(objs(c.getJSONArray("progress")).map { listOf(it.getString("car"), it.getString("track"), it.getInt("laps"), it.getJSONArray("days").length(), it.getString("words")) },
                p.map { listOf(it.car, it.track, it.laps, it.days.size, Reviews.progressWords(it)) })
        }
    }

    @Test fun setupLabMatches() {
        val lab = root.getJSONObject("lab")
        for ((n, c) in objs(lab.getJSONArray("frames")).withIndex()) {
            val df = Golden4Test.frameOf(c.getJSONObject("cols"))
            assertEquals("driven $n", c.getString("guess"), SetupLab.guessDriven(df))
            val got = SetupLab.measure(df, c.getString("driven"))
            val e = dbls(c.getJSONObject("out"))
            assertEquals(e.keys, got.keys)
            for ((k, v) in e) near("$n $k", v, got.getValue(k))
        }
        for ((n, r) in objs(lab.getJSONArray("runs")).withIndex()) {
            var l = SetupLab.Lab("Car", "Track", r.getString("driven"), strs(r.getJSONArray("parts")), "20261224_100000")
            for ((i, s) in objs(r.getJSONArray("steps")).withIndex()) {
                val tag = "run $n step $i"
                when (s.getString("do")) {
                    "skip" -> l.skip()
                    "changed" -> l.changed("20261224_100000")
                    else -> assertEquals(tag, s.getString("said"), l.addLap("$i.json", s.getDouble("t"), dbls(s.getJSONObject("m"))))
                }
                assertEquals(tag, s.getString("stage"), l.stage)
                assertEquals(tag, ints(s.getJSONArray("now")), l.lapsNow().toList())
                assertEquals(tag, optS(s, "setting"), l.idea?.setting)
                if (l.idea != null) assertEquals(tag, s.getInt("way"), l.idea!!.way)
                if (i % 5 == 0) l = SetupLab.Lab.of("Car", "Track", plain(JSONObject(l.toMap())) as Map<*, *>)          // saved and opened again
            }
            assertEquals(r.getJSONArray("kept").let { a -> List(a.length()) { strs(a.getJSONArray(it)) } }, l.kept().map { it.toList() })
            if (r.isNull("total")) assertNull(l.total()) else near("total", r.getDouble("total"), l.total()!!)
            assertEquals(r.getString("words"), l.totalText())
        }
    }

    @Test fun driverLevelMatches() {
        for (c in objs(root.getJSONArray("level"))) {
            val laps = c.getJSONArray("laps").let { a -> List(a.length()) { a.getJSONArray(it) } }.map { DriverLevel.LapRow(it.getString(0), it.getString(1), it.getString(2), it.getDouble(3)) }
            val s = DriverLevel.summary(laps, objs(c.getJSONArray("races")).map { DriverLevel.RaceRow(it.getInt("laps"), it.getBoolean("clean")) })
            val e = c.getJSONObject("out")
            assertEquals(listOf("xp", "level", "from", "to", "laps", "races", "bests").map { e.getInt(it) }, listOf(s.xp, s.level, s.from, s.to, s.laps, s.races, s.bests))
            assertEquals(e.getString("rank"), s.rank)
            assertEquals(objs(e.getJSONArray("badges")).map { listOf(it.getString("key"), it.getString("name"), it.getString("what"), it.getInt("have"), it.getInt("need"), it.getBoolean("got")) },
                s.badges.map { listOf(it.key, it.name, it.what, it.have, it.need, it.got) })
        }
    }

    @Test fun toolsMatch() {
        val t = root.getJSONObject("tools")
        val laps = objs(t.getJSONArray("files")).map { LapLoader.loadText(it.toString()) }
        for ((n, s) in objs(t.getJSONArray("spreads")).withIndex()) {
            val got = Theoretical.lapSpread(ints(s.getJSONArray("laps")).map { "$it" to laps[it].frame })
            if (s.isNull("out")) { assertNull(got); continue }
            val e = s.getJSONObject("out")
            assertEquals(listOf(e.getInt("n"), e.getInt("skipped")), listOf(got!!.labels.size, got.skipped))
            for ((k, v) in mapOf("pos" to got.pos, "speed_med" to got.med, "speed_lo" to got.lo, "speed_hi" to got.hi, "speed_std" to got.speedStd, "brake_std" to got.brakeStd))
                for (i in v.indices) near("spread $n $k $i", e.getJSONArray(k).getDouble(i), v[i], 1e-5)
            for ((a, b) in objs(e.getJSONArray("zones")).zip(got.zones)) { near("zone", a.getDouble("start"), b.start); near("zone", a.getDouble("std"), b.std) }
        }
        val events = t.getJSONArray("events")
        for (i in laps.indices) {
            val e = events.getJSONArray(i).let { a -> List(a.length()) { a.getJSONArray(it) } }
            val got = ChassisEvents.detect(laps[i].frame)
            assertTrue(got.map { it.kind }.toSet().size == 4)
            assertEquals(e.map { it.getString(0) }, got.map { it.kind })
            for ((a, b) in e.zip(got)) { near("start", a.getDouble(1), b.startM); near("end", a.getDouble(2), b.endM); near("t", a.getDouble(3), b.tS); near("peak", a.getDouble(4), b.peak) }
        }
        for ((i, m) in objs(t.getJSONArray("motec")).withIndex()) {
            val got = Motec.build(laps[i].frame, laps[i].meta, "Ransh")
            assertEquals(m.getString("text"), got.text)
            assertArrayEquals(java.util.Base64.getDecoder().decode(m.getString("b64")), got.bytes)
        }
        val fuel = t.getJSONArray("fuel")
        for (i in 0 until fuel.length()) fuel.getJSONArray(i).let { f ->
            val got = Engineer.fuelAdvice(if (f.isNull(0)) null else f.getDouble(0), f.getInt(1))
            assertEquals(f.getString(3), got.text)
            if (f.isNull(2)) assertNull(got.savePct) else near("save", f.getDouble(2), got.savePct!!)
        }
    }

    @Test fun trackDetectionMatches() {
        val t = root.getJSONObject("tracks")
        val book = File.createTempFile("tracks", ".json").apply { writeText(t.getJSONObject("book").toString()); deleteOnExit() }
        val csv = File("../app/src/main/assets/course_ids.csv").readText()
        val d = TrackDetect(csv, book)
        val asks = t.getJSONArray("asks")
        for (i in 0 until asks.length()) asks.getJSONArray(i).let { a ->
            assertEquals("ask $i", strs(a.getJSONArray(3)), d.match(TrackDetect.Print(a.getDouble(0), a.getDouble(1), a.getDouble(2))))
        }
        val lengths = t.getJSONArray("lengths")
        for (i in 0 until lengths.length()) lengths.getJSONArray(i).let { assertEquals(strs(it.getJSONArray(1)), d.shortlist(it.getDouble(0))) }
        val walk = objs(t.getJSONArray("walk")).map { dbls(it) }
        val p = TrackDetect.fingerprint(walk)!!
        t.getJSONObject("print").let { near("x", it.getDouble("x"), p.x); near("z", it.getDouble("z"), p.z); near("heading", it.getDouble("heading"), p.heading) }
        near("length", t.getDouble("length"), TrackDetect.length(walk))

        // driving over the line offers a learned start once, and never again after "not this"
        val fresh = TrackDetect(csv, File.createTempFile("tracks", ".json").apply { delete(); deleteOnExit() })
        assertTrue(fresh.add("WeatherTech Raceway Laguna Seca", p))
        assertFalse(fresh.add("WeatherTech Raceway Laguna Seca", p))
        fun cross(lap: Int): List<String> = listOfNotNull(fresh.watch(lap, 0.0, 0.0)) + walk.mapNotNull { fresh.watch(lap + 1, it.getValue("world_x"), it.getValue("world_z")) }
        assertEquals(listOf("WeatherTech Raceway Laguna Seca"), cross(0))
        fresh.refuse("WeatherTech Raceway Laguna Seca")
        assertEquals(emptyList<String>(), cross(1))
    }

    @Test fun ownLinesAreCheckedTheSameWay() {
        val a = root.getJSONArray("lines")
        for (i in 0 until a.length()) a.getJSONArray(i).let { assertEquals(it.getString(1), it.getString(2), Personality.problem(it.getString(0), it.getString(1))) }
        assertEquals(LINE_TITLES.keys, LINE_TITLES.keys.filter { Personality.original(it).isNotEmpty() }.toSet())
    }
}
