package app.trace.telemetry

import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.io.File
import java.util.zip.GZIPInputStream

/** The same laps through Python (tools/gen_track_fixtures.py) and Kotlin, on the app's own copy of the track shapes. */
class TrackShapeTest {
    @get:Rule val tmp = TemporaryFolder()

    @Before fun shapes() {
        val file = listOf("../app/src/main/assets/track_shapes.bin", "app/src/main/assets/track_shapes.bin").map(::File).first { it.isFile }
        TrackShape.source = { file.inputStream() }
    }

    private val laps: List<JSONObject> by lazy {
        val a = JSONObject(GZIPInputStream(javaClass.getResourceAsStream("/tracks.json.gz")!!).bufferedReader().readText()).getJSONArray("laps")
        List(a.length()) { a.getJSONObject(it) }
    }

    private fun frame(o: JSONObject): Frame {
        val f = Frame(o.getJSONArray("t").length())
        for (k in o.keys()) { val a = o.getJSONArray(k); f[k] = DoubleArray(a.length()) { a.getDouble(it) } }
        return f
    }
    private fun words(a: JSONArray) = List(a.length()) { a.getString(it) }

    @Test fun sameAsThePc() {
        for (o in laps) {
            val lap = frame(o.getJSONObject("lap")); val ref = frame(o.getJSONObject("ref"))
            val name = o.getString("layout")
            assertEquals(name, TrackShape.layoutOf(lap))
            val found = Corners.detectCorners(lap)
            val want = o.getJSONArray("corners")
            assertEquals(name, List(want.length()) { want.getJSONArray(it).getInt(0) }, found.map { it.number })
            for ((i, c) in found.withIndex()) {
                assertEquals(want.getJSONArray(i).getDouble(1), c.start, 1e-6); assertEquals(want.getJSONArray(i).getDouble(3), c.end, 1e-6)
                val d = Corners.prepare(lap)!!
                val gap = TrackShape.insideEdgeM(name, d["world_x"], d["world_z"], d["track_position"], c.apex)
                if (o.getJSONArray("inside").isNull(i)) assertNull(gap) else assertEquals(o.getJSONArray("inside").getDouble(i), gap!!, 1e-6)
            }
            val r = Reviews.lap(lap, emptyMap(), ref, o.getDouble("lap_s"), o.getDouble("ref_s"))
            val items = o.getJSONArray("items")
            assertEquals(List(items.length()) { words(items.getJSONArray(it)) }, r.items.map { listOf(it.title, it.cost, it.text) })
            assertEquals(o.getString("good"), r.good); assertEquals(o.getString("fix"), r.fix); assertEquals(words(o.getJSONArray("spoken")), r.spoken)
            assertEquals(words(o.getJSONArray("cues")), Coach.named(Coach.analyse(lap, ref, 99), lap).map { it.cue })
            r.items.firstNotNullOfOrNull { it.span }?.let { span ->
                val road = o.getJSONArray("road")
                assertEquals(List(road.length()) { road.getInt(it) }, Reviews.cornerView(lap, ref, span)!!.road.map { it.x.size })
            }
        }
    }

    @Test fun everyLayoutIsItself() {
        val detect = TrackDetect("ID,Name,Base,Length,IsReverse\n")
        for (n in TrackShape.names()) {
            val p = TrackShape.path(n) ?: continue
            val x = p.x + p.x[0]; val z = p.z + p.z[0]
            val at = DoubleArray(x.size) { it * 20.0 }
            val fine = Np.linspace(0.0, at.last(), 600)
            assertEquals(TrackShape.SAME_ROAD[n] ?: n, TrackShape.layoutOf(Np.interp(fine, at, x), Np.interp(fine, at, z)))
            val s = TrackShape.starts().firstOrNull { it.name == n } ?: continue
            assertTrue(n, detect.match(TrackDetect.Print(s.x, s.z, s.heading)).let { it.isEmpty() || it == listOf(n) })
        }
        assertTrue(TrackShape.names().size >= 125)
        assertNull(TrackShape.layoutOf(DoubleArray(600), DoubleArray(600)))
    }

    @Test fun namesInASentence() {
        assertEquals("The hairpin cost 0.2 s.", TrackShape.withNames("Turn 12 cost 0.2 s.", "Suzuka Circuit"))
        assertEquals("into 130R.", TrackShape.withNames("into turn 16.", "Suzuka Circuit"))
        assertEquals("turn 13 is next", TrackShape.withNames("turn 13 is next", "Suzuka Circuit")); assertEquals("Turn 12", TrackShape.withNames("Turn 12", null))
    }

    private fun samples(o: JSONObject): List<Map<String, Any?>> = frame(o.getJSONObject("lap")).let { f -> List(f.n) { i -> listOf("t", "world_x", "world_z", "speed_kmh", "track_position").associateWith { f[it][i] } } }

    @Test fun aReplayThatStopsAtTheLine() {
        for ((cut, whole) in listOf(0 to true, 150 to false)) {
            val dir = tmp.newFolder("laps$cut")
            val r = Recorder(dir, {})
            r.replay = true
            val s = samples(laps[0])
            r.saveLap(s.dropLast(cut), null, true, Recorder.Ctx("Suzuka Circuit", "GT-R", emptyList()))
            val files = dir.walkTopDown().filter { it.isFile }.toList()
            assertEquals(1, files.size); assertEquals("replays", files[0].parentFile!!.name)
            val o = JSONObject(files[0].readText())
            assertTrue(o.getBoolean("replay")); assertEquals(!whole, o.getBoolean("incomplete"))
            if (whole) assertEquals(s.last()["t"] as Double, o.getDouble("lap_time_s"), 0.01)
            assertTrue(LapIndex.scanAll(dir).isEmpty())
        }
    }

    @Test fun autoLapFollowsAReplay() {
        assertFalse(AutoLap.inSession(false, false, 5)); assertTrue(AutoLap.inSession(false, false, 5, true)); assertFalse(AutoLap.inSession(true, true, 0, true))
    }

    @Test fun spa24hIsSpaWithAnotherPitLane() {
        val way = TrackShape.path("Spa 24h Layout")!!
        assertEquals("Circuit de Spa-Francorchamps", TrackShape.layoutOf(way.x, way.z))
        assertTrue(TrackShape.sameRoad("Spa 24h Layout", "Circuit de Spa-Francorchamps")); assertFalse(TrackShape.sameRoad("", "Circuit de Spa-Francorchamps"))
    }
}
