package app.trace.telemetry

import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test
import java.io.File
import java.io.StringWriter
import kotlin.random.Random

/** tests/test_samplelog.py, on the phone's recorder. */
class SampleLogTest {
    private val dir = File.createTempFile("trace", "").let { it.delete(); it.mkdirs(); it }
    private var now = 0.0
    private val rec = Recorder(dir, {}, { now })

    private fun samples(n: Int): List<Map<String, Any?>> {
        val r = Random(3)
        return List(n) { i ->
            now = i / 30.0
            rec.sampleDict(mapOf("world_x" to r.nextDouble(-3000.0, 3000.0), "speed_kmh" to r.nextDouble(300.0), "rpm" to r.nextDouble(9000.0), "track_position" to i * 7.77,
                "lap_number" to i / 50 + 1, "gear" to i % 8, "in_pit" to (i % 7 == 0), "surface_type" to listOf("T", "C", "", "G"), "car_category" to "GR3", "fuel_remaining" to 100.0 - i / 100.0,
                "steering_source" to if (i % 3 == 0) "wheel" else "heading", "wheel_steering_angle" to listOf(0.1234567, -0.2),
                "torque_vectors" to if (i % 90 == 0) emptyList<Double>() else List(4) { r.nextFloat().toDouble() }), 0.0)
        }
    }

    @Test fun everyValueComesBack() {
        val src = samples(4200); val log = SampleLog(); src.forEach { log.add(it) }
        assertEquals(src.size, log.size); assertEquals(src, log.toList())
        for (i in listOf(0, 89, 90, 2047, 2048, 4199)) { assertEquals(src[i], log[i]); assertEquals(src[i].keys.toList(), log[i].keys.toList()); for ((k, v) in src[i]) assertEquals(v?.javaClass?.takeIf { v !is List<*> }, log[i][k]?.javaClass?.takeIf { v !is List<*> }) }
        assertNull(log[0]["nope"]); assertFalse("nope" in log[0]); assertTrue(SampleLog().isEmpty())
        assertThrows(IndexOutOfBoundsException::class.java) { log[4200] }
    }

    @Test fun whatDoesNotPackIsKept() {
        val a = samples(2)[0]
        val src = listOf(a, a + ("rpm" to Double.POSITIVE_INFINITY), a + ("speed_kmh" to 1.0 / 3), a + ("car_category" to null), mapOf("lap_number" to 1), emptyMap(), a + ("rpm" to 3e9)) + List(200) { a }
        val log = SampleLog(); src.forEach { log.add(it) }
        assertEquals(src, log.toList()); assertEquals(src, List(src.size) { log[it] })
    }

    @Test fun theFileIsTheSameAsFromPlainMaps() {
        val src = samples(300); val log = SampleLog(); src.forEach { log.add(it) }
        val meta = JSONObject().put("track", "tr\u00e4ck \"x\"").put("total_samples", 300)
        fun text(s: List<Map<String, Any?>>, m: JSONObject = meta) = StringWriter().also { SampleLog.write(it, m, s) }.toString()
        assertEquals(text(src), text(log))
        val back = JSONObject(text(log)); assertEquals("tr\u00e4ck \"x\"", back.getString("track"))
        for (i in listOf(0, 1, 299)) for ((k, v) in src[i]) if (v is Number) assertEquals(k, v.toDouble(), back.getJSONArray("samples").getJSONObject(i).getDouble(k), 0.0)
        assertEquals("{\"samples\":[]}", text(emptyList(), JSONObject()))
    }

    @Test fun aSkippedColumnTakesNothingAndTheRestIsTheSame() {
        val src = samples(200); val f = File(dir, "r.json"); f.bufferedWriter().use { SampleLog.write(it, JSONObject().put("track", "x"), src) }
        val all = JsonColumns.read(f); val some = JsonColumns.read(f) { it == "t" || it == "surface_type" }
        assertEquals(setOf("t", "surface_type"), some.nums.keys.toSet()); assertEquals(200, some.n); assertEquals("x", some.meta["track"])
        assertArrayEquals(all.nums["t"], some.nums["t"], 0.0); assertArrayEquals(all.strs["surface_type"], some.strs["surface_type"])
        val race = RaceLoader.load(f).frame; val full = RaceLoader.load(all).frame
        for (c in race.cols.keys) assertArrayEquals(c, full[c], race[c], 0.0)
    }

    @Test fun anHourAtFullRateFits() {
        val src = samples(500); val log = SampleLog()
        System.gc(); val rt = Runtime.getRuntime(); val before = rt.totalMemory() - rt.freeMemory()
        repeat(216_000) { log.add(src[it % 500]) }
        System.gc(); val mb = (rt.totalMemory() - rt.freeMemory() - before) / 1048576.0
        println("1 h at 60 Hz: %.0f MB".format(mb)); assertTrue("$mb MB", mb < 100); assertEquals(216_000, log.size)
    }
}

/** Saves handed to another thread: the next lap is recorded without a gap, and each file gets its own lap. */
class BackgroundSaveTest {
    @Test fun recordingGoesOnWhileALapIsWritten() {
        val dir = File.createTempFile("trace", "").let { it.delete(); it.mkdirs(); it }
        var now = 0.0; val jobs = ArrayList<() -> Unit>(); val laps = ArrayList<Recorder.LapMeta>(); var raceOk: Boolean? = null
        val rec = Recorder(dir, {}, { now }, onLapSaved = { laps.add(it) }, onRaceSaved = { raceOk = it }, background = { jobs.add(it) })
        val ctx = Recorder.Ctx("Test Ring", "Car", emptyList()); rec.recordRate = 10; rec.startLap(0); rec.startRace()
        for (lap in 1..3) for (i in 0 until 150) { now += 0.1; rec.tick(mapOf("lap_number" to lap, "speed_kmh" to 100.0, "track_position" to i * 5.0, "last_lap_ms" to -1), true, ctx) }
        assertEquals(2, jobs.size); assertTrue(laps.isEmpty()); assertTrue(rec.recording)
        rec.stopRace(false, ctx); jobs.forEach { it() }
        assertEquals(listOf(1, 2), laps.map { it.lapNum }); for (l in laps) assertEquals(15.0, l.lapTimeS, 0.2)
        assertEquals(true, raceOk); assertEquals(1, rec.sessionSummary.size)
        assertEquals(450, RaceLoader.load(dir.walkTopDown().first { it.name.startsWith("race_") }).frame.n)
    }
}
