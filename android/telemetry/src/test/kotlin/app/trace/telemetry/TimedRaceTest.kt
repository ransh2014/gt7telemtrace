package app.trace.telemetry

import org.junit.Assert.*
import org.junit.Test

/** The same as tests/test_timed.py. */
class TimedRaceTest {
    private var now = 1000.0
    private val ev = EventDetector { now }
    private val fired = ArrayList<Pair<String, Int>>()
    init { for (n in listOf("race_start", "race_end")) ev.register(n) { fired.add(n + (if (it["race_abandoned"] == true) "!" else "") to it["lap_number"] as Int) } }

    private fun drive(lap: Int, seconds: Double, pos: Int = 20, total: Int = 0, loading: Boolean = false, paused: Boolean = false): Packet {
        val p: Packet = hashMapOf("paused" to paused, "car_on_track" to true, "loading" to loading, "speed_kmh" to 180.0, "lap_number" to lap, "total_laps" to total, "current_position" to pos)
        repeat((seconds * 10).toInt()) { ev.check(p); now += 0.1 }
        return p
    }

    @Test fun whatYouCanType() {
        for ((t, m) in listOf("30" to 30, "90 min" to 90, "1:30" to 90, "1h30" to 90, "24h" to 1440, "1" to 1)) assertEquals(t, m, TimedRace.minutesOf(t))
        for (t in listOf("0", "1441", "24:01", "", "abc", "-5", "1.5", "0:00", "99999999999999999999")) assertNull(t, TimedRace.minutesOf(t))
        for (m in listOf(1, 60, 1440)) assertTrue(TimedRace.rate(60, m.toDouble()) * m * 60 < 400_000)
    }

    @Test fun startsAndEndsByItself() {
        drive(0, 1.0, loading = true)
        val p = drive(0, 10.0)
        assertFalse(ev.timed.ask(p, 1.0)); assertTrue(ev.timed.ask(p, 3.0)); assertTrue(fired.isEmpty())
        ev.timed.answer(60.0)
        drive(0, 5.0)
        for (lap in 1..26) drive(lap, 140.0)
        assertEquals(listOf("race_start" to 0), fired)
        drive(27, 60.0)
        assertEquals(listOf("race_start" to 0, "race_end" to 27), fired)
        assertFalse(ev.timed.ask(p, 9.0) || ev.timed.ask(p, 99.0))
    }

    @Test fun aPauseDoesNotCount() {
        ev.timed.answer(5.0)
        drive(1, 150.0); drive(1, 600.0, paused = true); drive(2, 140.0)
        assertEquals(1, fired.size)
        drive(3, 140.0); drive(4, 5.0)
        assertEquals("race_end" to 4, fired.last())
    }

    @Test fun timeTrialsAndRacesWithLapsAreLeftAlone() {
        ev.timed.minutes = 60.0
        drive(1, 200.0, pos = -1)
        assertTrue(fired.isEmpty())
        drive(-1, 1.0)
        for (lap in 1..4) drive(lap, 90.0, total = 3)
        assertEquals(listOf("race_start" to 1, "race_end" to 4), fired)
    }

    @Test fun aRestartKeepsTheLength() {
        ev.timed.answer(30.0)
        for (lap in 1..3) drive(lap, 140.0)
        drive(1, 5.0)
        assertEquals(listOf("race_start", "race_end!", "race_start"), fired.map { it.first })
        assertEquals(30.0, ev.timed.minutes, 0.0)
    }
}
