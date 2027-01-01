package app.trace.telemetry

import org.json.JSONObject
import org.junit.After
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.io.File
import java.io.IOException
import java.time.LocalDate

/** The same cases as tests/test_small_extras.py. */
class SmallExtrasTest {
    @get:Rule val tmp = TemporaryFolder()
    private val laps by lazy { File(tmp.root, "laps").apply { mkdirs() } }
    private val book by lazy { LapBook(laps) }
    @After fun metric() { Units.imperial = false }

    private fun lap(at: String, t: Double, car: String = "GT-R", track: String = "Suzuka", more: JSONObject.() -> Unit = {}): File {
        val o = JSONObject().put("recorded_at", at).put("track", track).put("car", car).put("lap_time_s", t).put("incomplete", false).put("physics_era", TraceUtil.PHYSICS_ERA).apply(more)
        return File(laps, "$track/${car}_$at.json").apply { parentFile!!.mkdirs(); writeText(o.toString().dropLast(1) + ",\"samples\":[{\"t\":0,\"speed_kmh\":1}]}") }
    }

    @Test fun units() {
        val s = "Carry 5 km/h more, top 250.5 km/h, tyres 85 °C"
        assertEquals(s, Units.text(s))
        Units.imperial = true
        assertEquals("Carry 3 mph more, top 155.7 mph, tyres 185 °F", Units.text(s))
        assertEquals(" 3      75 mph", Units.text(" 3     120 km/h")); assertEquals("+7 mph  -5 mph", Units.text("+12 km/h  -8 km/h"))
        assertEquals("Gear  km/h/1000\n300 km/h", Units.text("Gear  km/h/1000\n300 km/h"))
        assertEquals("Avg Tyre °F" to "176.0", Units.stat("Avg Tyre °C", "80.0"))
        assertEquals("Speed (mph)", Units.label("Speed (km/h)")); assertEquals(0.0, Units.scale("L−R Balance °C").add, 0.0); assertEquals(32.0, Units.scale("°C").add, 0.0); assertTrue(Units.scale("Brake").same)
    }

    private fun pkt(rpm: Int, gear: Int = 3, vararg odd: Pair<String, Any?>): Map<String, Any?> =
        mapOf<String, Any?>("rpm" to rpm, "gear" to gear, "throttle" to 1.0, "rpm_warning" to 7000, "car_on_track" to true, "gear_ratios" to listOf(3.0, 2.0, 1.5, 1.2, 1.0, 0.0)) + odd

    @Test fun shiftBeep() {
        val s = ShiftBeep()
        assertEquals(listOf(false, false, true, false, false, false), listOf(6000, 6900, 7000, 7100, 6950, 7050).map { s.update(pkt(it), 0) })
        assertFalse(s.update(pkt(7050, 4), 0)); assertFalse(s.update(pkt(5200, 4), 0)); assertTrue(s.update(pkt(7001, 4), 0))
        assertFalse(s.update(pkt(5000), 5500)); assertTrue(s.update(pkt(5600), 5500))
        for (odd in listOf("gear" to 5, "gear" to 0, "throttle" to 0.0, "car_on_track" to false, "paused" to true, "loading" to true, "rpm_warning" to 0)) {
            val q = ShiftBeep(); assertFalse(q.update(pkt(3000, 3, odd), 0)); assertFalse(q.update(pkt(8000, 3, odd), 0))
        }
    }

    @Test fun starsAndRecent() {
        val f = lap("20260101_120000", 100.0)
        val id = LapBook.id(LapIndex.scanAll(laps)[0])
        assertEquals("20260101_120000|suzuka|gt-r|100.000", id); assertEquals(id, LapBook.id(LapIndex.header(f)!!))
        assertTrue(book.setStar(id, true)); assertEquals(setOf(id), book.stars()); assertEquals(1, LapIndex.scanAll(laps).size); assertEquals(1, LapIndex.scanPicker(laps).size)
        book.setStar(id, false); assertTrue(book.stars().isEmpty())
        val fs = (0 until 12).map { lap("20260102_1200%02d".format(it), 100.0 + it) }
        (fs + fs[3]).forEach(book::addRecent)
        assertEquals(10, book.recent().size); assertEquals(fs[3].absolutePath, book.recent()[0].path.path); assertTrue("Suzuka" in book.recent()[0].label)
        fs[3].delete(); assertEquals(fs[11].absolutePath, book.recent()[0].path.path)
    }

    @Test fun deleteAndPutBack() {
        val f = lap("20260101_120000", 100.0); val before = f.readText()
        val slot = book.delete(f, 1000.0)
        assertFalse(f.exists()); assertTrue(LapIndex.scanAll(laps).isEmpty()); assertEquals(28, book.deleted(1000.0 + 86400 * 2.5)[0].days)
        f.writeText("{}")
        val back = book.restore(slot)
        assertEquals("GT-R_20260101_120000_2.json", back.name); assertEquals(before, back.readText()); assertEquals("{}", f.readText()); assertTrue(book.deleted().isEmpty())
        val a = book.delete(lap("20260103_120000", 9.0), 5.0); val b = book.delete(lap("20260104_120000", 9.0), 5.0)
        assertNotEquals(a, b); assertEquals(2, book.deleted(5.0).size)
        assertEquals(0, book.purge(5.0 + 86400 * 30 - 1)); assertEquals(2, book.purge(5.0 + 86400 * 30)); assertTrue(book.deleted().isEmpty())
        assertThrows(IOException::class.java) { book.delete(File(laps, "reference_x.json").apply { writeText("{}") }) }
    }

    @Test fun theBestTimeFollows() {
        val fast = lap("20260101_120000", 95.0); val slow = lap("20260102_120000", 99.0)
        lap("20260103_120000", 90.0) { put("incomplete", true) }; lap("20260104_120000", 91.0, "Supra")
        val car = TraceUtil.sanitize("GT-R")
        val pb = File(laps, "Suzuka/personal_bests.json"); val ref = File(laps, "Suzuka/reference_$car.json")
        pb.writeText(JSONObject().put(car, JSONObject().put("lap_time_s", 95.0).put("recorded_at", "20260101_120000").put("physics_era", TraceUtil.PHYSICS_ERA)).toString())
        fast.copyTo(ref); val fastText = fast.readText()
        fun best() = JSONObject(pb.readText()).optJSONObject(car)?.getDouble("lap_time_s")
        val slot = book.delete(fast)
        assertEquals(99.0, best()!!, 0.0); assertEquals(slow.readText(), ref.readText())
        book.restore(slot)
        assertEquals(95.0, best()!!, 0.0); assertEquals(fastText, ref.readText())
        book.delete(slow); assertEquals(95.0, best()!!, 0.0)
        book.delete(fast); assertNull(best()); assertFalse(ref.exists())
    }

    @Test fun cleanAndGoal() {
        fun s(v: String, n: Int) = List(n) { mapOf<String, Any?>("surface_type" to v) }
        assertEquals(true, Habits.isClean(s("TTTT", 95) + s("TTGG", 5))); assertEquals(false, Habits.isClean(s("TTTT", 95) + s("TTGG", 6))); assertNull(Habits.isClean(s("", 50)))
        lap("20260105_100000", 100.0) { put("clean", true) }; lap("20260105_100200", 100.0) { put("clean", false) }; lap("20260105_100400", 100.0)
        lap("20260105_100600", 100.0) { put("incomplete", true) }; lap("20260104_100000", 100.0)
        val rows = LapIndex.scanAll(laps); val day = LocalDate.of(2026, 1, 5)
        assertEquals(2, Habits.goalDone(rows, day, true)); assertEquals(3, Habits.goalDone(rows, day, false)); assertEquals(0, Habits.goalDone(rows, day.plusDays(1), false))
    }

    @Test fun streakAndOnThisDay() {
        fun d(vararg n: Int) = n.map { LocalDate.of(2026, 3, it) }.toSet()
        assertEquals(3 to 3, Habits.streak(d(1, 2, 3), LocalDate.of(2026, 3, 3))); assertEquals(3 to 3, Habits.streak(d(1, 2, 3), LocalDate.of(2026, 3, 4)))
        assertEquals(0 to 3, Habits.streak(d(1, 2, 3, 6), LocalDate.of(2026, 3, 8))); assertEquals(0 to 0, Habits.streak(emptySet(), LocalDate.of(2026, 3, 8)))
        val today = LocalDate.of(2026, 3, 10)
        val year = DriverLevel.LapRow("20250310_180000", "Suzuka", "GT-R", 102.31); val month = DriverLevel.LapRow("20260210_180000", "Monza", "GT-R", 110.0)
        val now = DriverLevel.LapRow("20260301_180000", "suzuka", "GT-R", 99.3)
        assertEquals("A year ago today you did a 1:42.310 at Suzuka in the GT-R. You're 3.0 s faster there now.", Habits.onThisDay(listOf(year, month, now), today))
        assertEquals("A month ago today you did a 1:50.000 at Monza in the GT-R. That's still your best there.", Habits.onThisDay(listOf(month), today))
        assertEquals("", Habits.onThisDay(listOf(now), today))
        lap("20260309_100000", 100.0); File(laps, "Suzuka/races").mkdirs(); File(laps, "Suzuka/races/race_GT-R_20260310_100000.json").writeText("{}")
        val s = Habits.summary(laps, File(tmp.root, "driver.json"), today)
        assertEquals(2, s.streak); assertEquals(2, s.longest); assertTrue(s.drivenToday); assertEquals("", s.onThisDay)
    }
}
