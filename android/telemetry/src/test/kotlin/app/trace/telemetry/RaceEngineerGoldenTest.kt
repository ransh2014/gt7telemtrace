package app.trace.telemetry

import app.trace.telemetry.raceeng.*
import app.trace.telemetry.raceeng.Planner          // not the lap analyst's Planner in this package
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test
import java.io.File
import java.util.zip.GZIPInputStream

/** The Kotlin race engineer against the Python one. Regenerate the fixture with tools/gen_raceeng_fixtures.py. */
class RaceEngineerGoldenTest {
    private val root = JSONObject(GZIPInputStream(File("src/test/resources/raceeng.json.gz").inputStream())
        .bufferedReader().readText())

    private fun near(what: String, exp: Double, act: Double, tol: Double = 1e-6) =
        assertEquals(what, exp, act, tol * maxOf(1.0, Math.abs(exp)))

    private fun objects(a: JSONArray) = List(a.length()) { a.getJSONObject(it) }
    private fun strings(a: JSONArray?) = if (a == null) emptyList() else List(a.length()) { a.getString(it) }

    private fun lap(o: JSONObject) = Lap(o.getInt("lap"), o.getDouble("time_s"), o.getDouble("fuel_start"),
        o.getDouble("fuel_used"), o.getString("compound"), o.getInt("age"), o.getInt("stint"),
        o.getBoolean("first"), o.getBoolean("pit"), o.getBoolean("out"))

    private fun map(o: JSONObject): Map<String, Any?> = o.keySet().associateWith { o.get(it) }

    private fun rules(o: JSONObject) = Rules(
        laps = o.optInt("laps", 0), minutes = o.optDouble("minutes", 0.0),
        mandatoryStops = o.optInt("mandatory_stops", 0), required = strings(o.optJSONArray("required")),
        startFuel = if (o.has("start_fuel")) o.getDouble("start_fuel") else null)

    private fun state(o: JSONObject) = State(
        compound = if (o.has("compound")) o.getString("compound") else null, age = o.optInt("age", 0),
        used = strings(o.optJSONArray("used")), stops = o.optInt("stops", 0), firstLen = o.optInt("first_len", 0))

    @Test fun randomStreamMatches() {
        val exp = root.getJSONObject("rng")
        val a = Rng(Planner.SEED)
        val u = exp.getJSONArray("uniform")
        for (i in 0 until u.length()) assertEquals(u.getDouble(i), a.uniform(), 0.0)
        val b = Rng(Planner.SEED)
        val n = exp.getJSONArray("normal")
        for (i in 0 until n.length()) near("normal $i", n.getDouble(i), b.normal(), 1e-12)
    }

    @Test fun plansMatch() {
        for (case in objects(root.getJSONArray("plans"))) {
            val tag = case.getString("name")
            val laps = objects(case.getJSONArray("laps")).map { lap(it) }
            val wear = case.getBoolean("tyre_wear")
            val fuelOn = if (case.isNull("fuel_on")) null else case.getBoolean("fuel_on")
            val m = Fit.fit(laps, tyreWear = wear, fuelOn = fuelOn)
            val em = case.getJSONObject("model")
            for (c in m.compounds) {
                near("$tag base $c", em.getJSONObject("base").getDouble(c), m.base.getValue(c))
                near("$tag deg $c", em.getJSONObject("deg").getDouble(c), m.deg.getValue(c))
            }
            near("$tag fuel coef", em.getDouble("fuel_coef"), m.fuelCoef)
            near("$tag fuel per lap", em.getDouble("fuel_per_lap"), m.fuelPerLap)
            near("$tag out lap", em.getDouble("out_lap_s"), m.outLapS)
            near("$tag sigma", em.getDouble("sigma"), m.sigma)
            assertEquals("$tag notes", strings(em.getJSONArray("notes")), m.notes.toList())

            val plan = Planner.plan(m, rules(case.getJSONObject("rules")), state(case.getJSONObject("state")))
            val ep = case.getJSONObject("plan")
            assertEquals("$tag ok", ep.getBoolean("ok"), plan.ok)
            assertEquals("$tag msg", ep.getString("msg"), plan.msg)
            assertEquals("$tag why", ep.getString("why"), plan.why)
            assertEquals("$tag confidence", ep.getString("confidence"), plan.confidence)
            val es = objects(ep.getJSONArray("strategies"))
            assertEquals("$tag strategy count", es.size, plan.strategies.size)
            for ((e, s) in es.zip(plan.strategies)) {
                assertEquals("$tag label", e.getString("label"), s.label())
                near("$tag total", e.getDouble("total_s"), s.totalS, 1e-9)
                assertEquals("$tag win", e.getDouble("win"), s.winProb, 0.005)
            }
            assertEquals("$tag text", ep.getString("text"), Report.format(plan, m.fuelPerLap > 0))

            val bt = Fit.backtest(laps, tyreWear = wear)
            val eb = case.getJSONObject("backtest").getJSONObject("lap_time_s")
            assertEquals("$tag backtest n", eb.getInt("n"), bt.lapTime.n)
            if (!eb.isNull("mae")) near("$tag backtest mae", eb.getDouble("mae"), bt.lapTime.mae!!)
        }
    }

    @Test fun lapSplittingMatches() {
        val d = root.getJSONObject("data")
        val got = Laps.fromSamples(objects(d.getJSONArray("samples")).map { map(it) }, strings(d.getJSONArray("compounds")))
        assertEquals(objects(d.getJSONArray("laps")).map { lap(it) }, got)
    }

    private fun setup(o: JSONObject) = Setup(
        minutes = o.optDouble("minutes", 0.0), tyreWear = if (o.has("tyre_wear")) o.getBoolean("tyre_wear") else null,
        pitLossS = o.optDouble("pit_loss_s", 20.0), refuelRate = o.optDouble("refuel_rate", 10.0), mandatoryStops = o.optInt("mandatory_stops", 0),
        required = strings(o.optJSONArray("required")), chattiness = o.optString("chattiness", "normal"))

    private fun same(tag: String, e: JSONObject, got: Map<String, Double>) {
        assertEquals("$tag keys", e.keySet().toSet(), got.keys.toSet())
        for ((k, v) in got) near("$tag $k", e.getDouble(k), v)
    }

    @Test fun timedStopsMatch() {
        val pits = root.getJSONObject("pits")
        val all = ArrayList<Map<String, Double>>()
        for ((i, c) in objects(pits.getJSONArray("stops")).withIndex()) {
            val w = StopWatch()
            val rows = c.getJSONArray("rows")
            for (r in 0 until rows.length()) rows.getJSONArray(r).let { w.feed(it.getDouble(0), it.getDouble(1), it.getDouble(2)) }
            val got = Pits.measure(w.result()!!, if (c.isNull("lost")) null else c.getDouble("lost"),
                if (c.isNull("tyres")) null else c.getBoolean("tyres"))
            same("stop $i", c.getJSONObject("got"), got)
            all.add(got)
        }
        same("typical", pits.getJSONObject("typical"), Pits.typical(all))
    }

    @Test fun practicePlansMatch() {
        for (c in objects(root.getJSONArray("practice"))) {
            val g = c.getJSONObject("longest")
            assertEquals(strings(c.getJSONArray("steps")), Practice.plan(objects(c.getJSONArray("laps")).map { lap(it) },
                strings(c.getJSONArray("compounds")), c.getBoolean("wear"), g.keySet().associateWith { g.getInt(it) }, c.getBoolean("pits")))
        }
    }

    /** Every snapshot of the synthetic races: the same words, at the same moment, at the same priority. */
    @Test fun racesMatch() {
        val keys = strings(root.getJSONArray("keys"))
        for (race in objects(root.getJSONArray("races"))) {
            val tag = race.getString("name")
            val eng = LiveEngineer(setup(race.getJSONObject("setup")))
            val frames = race.getJSONArray("frames")
            val times = race.getJSONArray("times")
            val events = race.getJSONArray("events").let { a -> List(a.length()) { a.getJSONArray(it) } }
                .associate { it.getInt(0) to it.getString(1) }
            val got = ArrayList<String>()
            for (i in 0 until frames.length()) {
                events[i]?.let { if (it == "yes" || it == "no") eng.setWear(it == "yes") else eng.answer(it) }
                val row = frames.getJSONArray(i)
                val d = HashMap<String, Any?>()
                for ((k, name) in keys.withIndex()) d[name] = row.get(k)
                eng.feed(d, times.getDouble(i))
                eng.tick(times.getDouble(i), d)?.let { got.add("$i p${it.priority} ${it.text}") }
            }
            val calls = race.getJSONArray("calls").let { a -> List(a.length()) { a.getJSONArray(it) } }
            assertEquals(tag, calls.map { "${it.getInt(0)} p${it.getInt(2)} ${it.getString(1)}" }, got)
            same("$tag learned", race.getJSONObject("learned"), eng.learned)
            assertEquals("$tag debrief", race.getString("debrief"), eng.debrief)
        }
    }

    @Test fun twentyFourHoursPlansInUnderTwoSeconds() {
        val case = objects(root.getJSONArray("plans")).first { it.getString("name") == "24 hours" }
        val m = Fit.fit(objects(case.getJSONArray("laps")).map { lap(it) })
        val start = System.nanoTime()
        assertTrue(Planner.plan(m, Rules(minutes = 1440.0)).ok)
        assertTrue((System.nanoTime() - start) / 1e9 < 2.0)
    }

    /** tests/test_raceeng_live.py: a new set is 60.0 degrees on all four. */
    @Test fun newTyresAreSeenInTheBoxAndNowhereElse() {
        fun go(still: Boolean, temps: List<Double> = List(4) { 60.0 }, lap: Int = 4, reset: Boolean = false): LiveEngineer {
            val e = LiveEngineer(Setup(tyreWear = true)); var t = 0.0
            fun feed(secs: Int, v: Double, tyres: List<Double>, n: Int, x: Double = 0.0) = repeat(secs * 10) {
                e.feed(mapOf("lap_number" to n, "total_laps" to 9, "track_position" to 3000.0, "speed_kmh" to v, "throttle" to 0.5, "brake" to 0.0, "fuel_remaining" to 50.0,
                    "fuel_capacity" to 100.0, "world_x" to x, "world_z" to 0.0, "tyre_temp_fl" to tyres[0], "tyre_temp_fr" to tyres[1], "tyre_temp_rl" to tyres[2], "tyre_temp_rr" to tyres[3]), t)
                t += 0.1
            }
            val used = listOf(80.3, 78.5, 76.0, 75.8)
            for (n in 1 until lap) feed(90, 200.0, used, n)
            feed(if (lap > 1) 20 else 1, if (lap > 1) 200.0 else 0.0, used, lap)
            feed(3, if (still) 0.0 else 150.0, used, lap, if (reset) 300.0 else 0.0)
            feed(3, if (still) 0.0 else 150.0, temps, lap, if (reset) 300.0 else 0.0)
            return e
        }
        go(true).let { assertEquals(1, it.tyreSets); assertEquals(1, it.stops); assertEquals(true, it.stopTyres) }
        for (o in listOf(go(false), go(true, listOf(70.0, 69.0, 66.0, 66.0)), go(true, lap = 1), go(true, reset = true))) { assertEquals(0, o.tyreSets); assertEquals(0, o.stops) }
    }
}
