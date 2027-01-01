package app.trace.telemetry

import org.junit.Assert.*
import org.junit.Before
import org.junit.Test

class StrayTest {
    @Before fun shapes() { TrackShape.source = { java.io.File("../app/src/main/assets/track_shapes.bin").inputStream() } }

    @Test fun aPitLaneIsStillTheTrack() {
        val s = Stray()
        val way = TrackShape.path("Circuit Gilles-Villeneuve")!!
        assertTrue(way.x.indices.none { s.feed("Circuit Gilles-Villeneuve", way.x[it] + 40.0, way.z[it], 200.0, it + 1.0) })
    }

    @Test fun anotherTrackIsNoticedInFiveSeconds() {
        val s = Stray()
        assertEquals(8, (0 until 12).indexOfFirst { s.feed("Autumn Ring - GP", 9000.0, 9000.0, 200.0, 1000.0 + it * 0.5) })
        assertFalse(s.feed("a track nobody surveyed", 9000.0, 9000.0, 200.0, 2000.0))
    }
}
