package app.trace.telemetry

import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import kotlin.math.max

/** motec.py: a lap as a MoTeC .ld log, byte for byte the file the PC writes. */
object Motec {
    private const val HEADER = 1762
    private const val EVENT = 1154
    private const val CHANNEL = 124
    private const val FIRST = HEADER + EVENT
    private const val FALLBACK_HZ = 10
    private const val MIN_SPAN_S = 0.1

    private class Ch(val name: String, val short: String, val unit: String, val column: String, val scale: Double = 1.0, val whole: Boolean = false)
    private val CHANNELS = listOf(Ch("Speed", "Speed", "km/h", "speed_kmh"), Ch("Engine RPM", "RPM", "rpm", "rpm"), Ch("Gear", "Gear", "", "gear", whole = true),
        Ch("Throttle", "Thr", "%", "throttle", 100.0), Ch("Brake", "Brk", "%", "brake", 100.0), Ch("Steering", "Steer", "", "steering"),
        Ch("G Lat", "GLat", "g", "lat_g"), Ch("G Long", "GLong", "g", "long_g"),
        Ch("Tyre Temp FL", "TTempFL", "C", "tyre_temp_fl"), Ch("Tyre Temp FR", "TTempFR", "C", "tyre_temp_fr"),
        Ch("Tyre Temp RL", "TTempRL", "C", "tyre_temp_rl"), Ch("Tyre Temp RR", "TTempRR", "C", "tyre_temp_rr"),
        Ch("Tyre Slip FL", "SlipFL", "", "tyre_slip_fl"), Ch("Tyre Slip FR", "SlipFR", "", "tyre_slip_fr"),
        Ch("Tyre Slip RL", "SlipRL", "", "tyre_slip_rl"), Ch("Tyre Slip RR", "SlipRR", "", "tyre_slip_rr"),
        Ch("Track Position", "TrkPos", "m", "track_position"), Ch("World X", "WorldX", "m", "world_x"), Ch("World Z", "WorldZ", "m", "world_z"),
        Ch("Fuel", "Fuel", "", "fuel_remaining"), Ch("Lap Time", "LapTime", "s", ""))

    class Result(val bytes: ByteArray, val text: String)

    private fun fill(a: DoubleArray): DoubleArray? {
        val ok = a.indices.filter { a[it].isFinite() }
        if (ok.isEmpty()) return null
        if (ok.size == a.size) return a
        return Np.interp(DoubleArray(a.size) { it.toDouble() }, DoubleArray(ok.size) { ok[it].toDouble() }, DoubleArray(ok.size) { a[ok[it]] })
    }

    private fun ByteBuffer.txt(s: String?, n: Int) {
        val b = ByteArray(n)
        (s ?: "").take(n).forEachIndexed { i, c -> b[i] = if (c.code < 128) c.code.toByte() else '?'.code.toByte() }
        put(b)
    }

    /** Throws IllegalArgumentException for a lap that can't be exported. */
    fun build(df: Frame, meta: Meta, driver: String = ""): Result {
        require(df.n >= 2) { "This lap has too few samples to export." }
        val t = if (df.has("t")) df["t"] else null
        var hz = FALLBACK_HZ
        var grid = DoubleArray(df.n) { it / FALLBACK_HZ.toDouble() }
        var src = grid
        if (t != null && t.all { it.isFinite() } && Np.max(t) - Np.min(t) >= MIN_SPAN_S) {
            src = Np.cummax(t)
            val span = src.last() - src[0]
            if (span >= MIN_SPAN_S) {
                val dt = Np.diffN(src).filter { it > 1e-4 }.toDoubleArray()
                hz = (if (dt.isNotEmpty()) Math.rint(1.0 / Np.median(dt)).toInt() else FALLBACK_HZ).coerceIn(1, 200)
                grid = DoubleArray((span * hz).toInt() + 1) { src[0] + it.toDouble() / hz }
            }
        }
        val spd = if (df.has("speed_kmh")) df["speed_kmh"] else null
        fun derived(k: String): DoubleArray? = when {
            spd == null -> null
            k == "lat_g" && df.has("ang_y") -> DoubleArray(df.n) { (Np.nanToNum(df["ang_y"])[it] * Np.nanToNum(spd)[it] / 3.6 / 9.81).coerceIn(-4.0, 4.0) }
            k == "long_g" && df.n > 1 -> { val v = Np.nanToNum(spd); DoubleArray(df.n) { i ->
                val dt = max(if (i == 0) src[0] - (src[0] - 0.05) else src[i] - src[i - 1], 1e-3)
                ((if (i == 0) 0.0 else v[i] / 3.6 - v[i - 1] / 3.6) / dt / 9.81).coerceIn(-4.0, 4.0) } }
            else -> null
        }
        val cols = ArrayList<Pair<Ch, DoubleArray>>()
        val skipped = ArrayList<String>()
        for (c in CHANNELS) {
            if (c.column.isEmpty()) { cols.add(c to DoubleArray(grid.size) { grid[it] - grid[0] }); continue }
            val raw = if (df.has(c.column)) df[c.column] else derived(c.column)
            if (raw == null) { skipped.add("${c.name} (not in this lap)"); continue }
            val f = fill(raw)
            if (f == null) { skipped.add("${c.name} (no valid values)"); continue }
            cols.add(c to if (c.whole) DoubleArray(grid.size) { Math.rint(f[Np.searchsorted(src, grid[it], false).coerceIn(0, f.size - 1)]) }
                else Np.interp(grid, src, f).let { y -> DoubleArray(y.size) { y[it] * c.scale } })
        }
        val dataPos = FIRST + CHANNEL * cols.size
        val total = dataPos + cols.sumOf { (c, v) -> v.size * if (c.whole) 2 else 4 }
        val b = ByteBuffer.allocate(total).order(ByteOrder.LITTLE_ENDIAN)
        val at = try { SimpleDateFormat("yyyyMMdd_HHmmss", Locale.ROOT).parse(meta["recorded_at"].toString())!! } catch (_: Exception) { Date() }
        fun pick(vararg k: String) = k.firstNotNullOfOrNull { meta[it]?.toString()?.takeIf { v -> v.isNotEmpty() } } ?: ""
        val track = pick("track_display", "track")
        b.putInt(0, 64); b.putInt(8, FIRST); b.putInt(12, dataPos); b.putInt(36, HEADER)
        b.position(64)
        b.putShort(1); b.putInt(1_000_000); b.putInt(12007); b.txt("ADL", 8); b.putShort(420); b.putShort(128); b.putInt(cols.size)
        b.position(94); b.txt(SimpleDateFormat("dd/MM/yyyy", Locale.ROOT).format(at), 16)
        b.position(126); b.txt(SimpleDateFormat("HH:mm:ss", Locale.ROOT).format(at), 16)
        b.position(158); b.txt(driver, 64); b.txt(pick("car_display", "car"), 64)
        b.position(350); b.txt(track, 64)
        val lap = (meta["lap_time_s"] as? Number)?.toDouble() ?: 0.0
        b.position(HEADER); b.txt(track, 64); b.txt("TRACE", 64); b.txt("Exported from TRACE" + if (lap != 0.0) " - lap ${fixed(lap, 3)} s" else "", 1024)
        var pos = dataPos
        for ((i, one) in cols.withIndex()) {
            val (c, v) = one
            val size = if (c.whole) 2 else 4
            b.position(FIRST + CHANNEL * i)
            b.putInt(if (i == 0) 0 else FIRST + CHANNEL * (i - 1)); b.putInt(if (i == cols.size - 1) 0 else FIRST + CHANNEL * (i + 1)); b.putInt(pos); b.putInt(v.size)
            for (s in listOf(0x2EE1 + i, if (c.whole) 3 else 7, size, hz, 0, 1, 1, 0)) b.putShort(s.toShort())
            b.txt(c.name, 32); b.txt(c.short, 8); b.txt(c.unit, 12)
            b.position(pos)
            for (x in v) if (c.whole) b.putShort(x.coerceIn(-32768.0, 32767.0).toInt().toShort()) else b.putFloat(x.toFloat())
            pos += v.size * size
        }
        return Result(b.array(), "${cols.size} channels, ${grid.size} samples at $hz Hz" + if (skipped.isEmpty()) "" else "; skipped: ${skipped.joinToString(", ")}")
    }
}
