package app.trace.telemetry

import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.io.File
import java.util.zip.GZIPInputStream
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream

/** The files TRACE keeps on the phone: garage and driver books, setup lab sessions, backups, and the beam counter. */
class KeepsakesTest {
    @get:Rule val tmp = TemporaryFolder()

    private fun fixture() = JSONObject(GZIPInputStream(File("src/test/resources/phone.json.gz").inputStream()).bufferedReader().readText()).getJSONObject("reviews")

    private fun laps(): File {
        val laps = File(tmp.root, "laps")
        val ring = File(laps, "test_ring").apply { File(this, "races").mkdirs() }
        val r = fixture()
        for (i in 0..1) File(ring, "lap$i.json").writeText(r.getJSONArray("files").getJSONObject(i).put("recorded_at", "2026122${i}_120000").put("lap_distance_m", 3600.0).toString())
        File(ring, "races/race_test_car_1.json").writeText(r.getJSONArray("races").getJSONObject(2).getJSONObject("file").toString())
        return laps
    }

    @Test fun garageAndDriverCountEachFileOnce() {
        val laps = laps()
        val book = File(tmp.root, "garage.json")
        val g = Garage.load(laps, book)
        assertEquals(1, g.cars.size)
        assertEquals("Test Car", g.cars[0].car)
        assertEquals(1, g.cars[0].races)
        assertEquals(7.2, g.cars[0].km, 0.01)
        Garage.loadRaces(laps, book) { fail("read twice"); JSONObject() }

        val levels = File(tmp.root, "driver.json")
        val first = DriverLevel.update(laps, levels)
        assertEquals(listOf(2, 1), listOf(first.laps, first.races))
        assertTrue(first.badges.first { it.key == "clean" }.got)
        laps.deleteRecursively()
        assertEquals(first.xp, DriverLevel.update(laps, levels) { fail("read twice"); JSONObject() }.xp)
        levels.writeText("broken")
        assertEquals(0, DriverLevel.update(laps, levels).xp)
    }

    @Test fun lapReviewPicksYourBestOtherLap() {
        val laps = laps()
        val slow = File(laps, "test_ring/lap1.json")
        val b = Reviews.build(LapLoader.load(slow), slow, laps)
        assertEquals("your best", b.versus)
        assertEquals(2, b.review.items.size)
        assertTrue(b.review.headline.endsWith("off your best"))
        assertTrue(b.review.perfect.isNotEmpty())
        val quick = File(laps, "test_ring/lap0.json")
        assertEquals("Lap B", Reviews.build(LapLoader.load(slow), slow, laps, LapLoader.load(quick)).versus)
    }

    @Test fun raceCornerFindsTheWorstLapThere() {
        val race = RaceLoader.load(JsonColumns.parse(fixture().getJSONArray("races").getJSONObject(0).getJSONObject("file").toString()))
        val item = Reviews.race(race.frame, race.meta).items.first { it.span != null }
        val c = Reviews.raceCorner(race.frame, item)!!
        assertTrue(c.item.title, c.item.title.startsWith("Turn 2, lap "))
        assertTrue(c.versus, c.versus.startsWith("lap "))
        assertNotNull(Reviews.cornerView(c.you, c.best, c.item.span!!))
    }

    @Test fun setupLabCarriesOn() {
        val laps = laps()
        val store = File(tmp.root, "lab.json")
        assertNull(SetupLab.load("Test Car", "Test Ring", store))
        val lab = SetupLab.Lab("Test Car", "Test Ring", "rear", listOf("susp"), "20261219_000000")
        assertEquals(listOf("Test Car" to "Test Ring"), SetupLab.recentPairs(LapIndex.scanAll(laps)))
        val fresh = SetupLab.newLaps(lab, laps)
        assertEquals(2, fresh.size)
        for (f in fresh) lab.addLap(f.name, f.seconds, f.shares)
        assertTrue(SetupLab.save(lab, store))
        val back = SetupLab.load("test car", "TEST RING", store)!!
        assertEquals(lab.toMap(), back.toMap())
        assertTrue(SetupLab.newLaps(back, laps).isEmpty())
        store.writeText("{broken")
        assertNull(SetupLab.load("Test Car", "Test Ring", store))
    }

    @Test fun backups() {
        val laps = laps()
        val zip = File(tmp.root, Backups.name(false))
        assertEquals(3, Backups.write(laps, zip.outputStream()))
        val gone = File(laps, "test_ring/lap0.json").apply { delete() }
        assertEquals("Put back 1 file. 2 files you already had stayed as they were.", Backups.describe(Backups.restore(zip, laps)))
        assertTrue(gone.exists())
        assertEquals("Nothing was missing, so nothing was put back. 3 files you already had stayed as they were.", Backups.describe(Backups.restore(zip, laps)))
        val bad = File(tmp.root, "bad.zip")
        ZipOutputStream(bad.outputStream()).use { z -> for (n in listOf("../evil.json", "/evil.json", "ok/new.json")) { z.putNextEntry(ZipEntry(n)); z.write(1); z.closeEntry() } }
        val n = Backups.restore(bad, laps)
        assertEquals(listOf(1, 0, 2), listOf(n.added, n.kept, n.failed))
        assertFalse(File(tmp.root, "evil.json").exists())
        for (what in listOf(File(tmp.root, "x.zip").apply { writeText("nope") }, File(tmp.root, "y.zip").apply { ZipOutputStream(outputStream()).use { it.putNextEntry(ZipEntry("a.txt")); it.closeEntry() } }))
            try { Backups.restore(what, laps); fail() } catch (_: IllegalArgumentException) {}
    }

    @Test fun automaticBackupRunsOnlyWhenThereIsSomethingNew() {
        val laps = laps()
        val day = 24 * 3600 * 1000L
        val now = System.currentTimeMillis()
        fun have(vararg at: Long) = Backups.list(at.map { Backups.name(true, it) } + listOf("holiday.zip", "laps_auto_nonsense.zip"))
        assertFalse(Backups.due(0, laps, emptyList()))
        assertTrue(Backups.due(1, laps, emptyList()))
        assertFalse(Backups.due(7, laps, have(now - 2 * day)))
        assertTrue(Backups.due(1, laps, have(now - 2 * day)))
        assertFalse(Backups.due(1, laps, have(now + 5000), now + 9 * day))
        assertFalse(Backups.due(1, File(tmp.root, "none"), emptyList()))
        val seven = have(*LongArray(7) { now - it * day })
        assertEquals(seven.drop(5).map { it.name }, Backups.old(seven).map { it.name })
        assertTrue(Backups.old(Backups.list(List(9) { Backups.name(false, now - it * day) })).isEmpty())
    }

    @Test fun referenceLapIsReplacedAndTheOldOneKept() {
        val laps = laps()
        fun use(name: String) = File(laps, "test_ring/$name").let { ReferenceLap.use(it, LapLoader.load(it).meta, laps) }
        assertTrue(use("lap0.json"), use("lap0.json").startsWith("The reference here"))
        assertTrue(use("lap1.json").startsWith("The reference here"))
        fun time(n: String) = JSONObject(File(laps, "test_ring/$n").readText()).getDouble("lap_time_s")
        assertEquals(time("lap1.json"), time("reference_test_car.json"), 0.0)
        assertEquals(time("lap0.json"), time("reference_test_car.previous.json"), 0.0)
        assertTrue(ReferenceLap.use(null, emptyMap(), laps).startsWith("Save this lap"))
    }

    @Test fun forwardingCopiesPacketsAndRefusesALoop() {
        val (ok, bad) = Forwarder.parse(listOf("127.0.0.1:40001", "127.0.0.1:40001", "nope", "127.0.0.1:0", "127.0.0.1:${TelemetryClient.RECV_PORT}"))
        assertEquals(listOf(1, 3), listOf(ok.size, bad.size))
        java.net.DatagramSocket(0, java.net.InetAddress.getByName("127.0.0.1")).use { s ->
            s.soTimeout = 3000
            val f = Forwarder()
            assertTrue(f.set(listOf("127.0.0.1:${s.localPort}")).isEmpty())
            f.send(byteArrayOf(1, 2, 3))
            val p = java.net.DatagramPacket(ByteArray(10), 10)
            s.receive(p)
            assertEquals(listOf<Byte>(1, 2, 3), p.data.take(p.length))
        }
    }

    @Test fun beamsAreCountedOnEveryPacket() {
        val b = BeamCounter()
        assertEquals(listOf(0, 1, 1, 1, 2, 2), listOf(false, true, true, false, true, false).map { b.feed(it) })
    }
}
