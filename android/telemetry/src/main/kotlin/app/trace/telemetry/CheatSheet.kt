package app.trace.telemetry

import java.io.File
import kotlin.math.abs

/** cheatsheet.py: one page for a track in one car, from your best lap there: where to brake, which gear and how slow, corner by corner. */
object CheatSheet {
    private const val BRAKE_STEP_M = 5
    private const val BRAKE_ON = 0.1
    private const val REACH_M = 120.0

    class Row(val number: Int, val name: String, val gear: Int?, val brakeM: Int?, val fromKmh: Double?, val slowKmh: Double, val x: Double?, val z: Double?)
    class Sheet(val track: String, val car: String, val timeS: Double, val rows: List<Row>, val x: DoubleArray?, val z: DoubleArray?)

    /** Every track and car with a full lap, the ones driven most first. */
    fun sheets(rows: List<LapIndex.Row>): List<LapIndex.Record> =
        LapIndex.bestByCarTrack(rows).sortedWith(compareBy({ -it.laps }, { it.track.lowercase() }, { it.car.lowercase() }))

    fun build(meta: Meta, frame: Frame): Sheet {
        val df = frame.sortedBy("track_position")
        val pos = df["track_position"]; val speed = df["speed_kmh"]
        val brake = if (df.has("brake")) df["brake"] else DoubleArray(df.n)
        val there = df.has("world_x") && df.has("world_z")
        val known = if (there) TrackShape.cornersOn(pos, df["world_x"], df["world_z"]).map { Triple(it.at, it.number, it.name) } else emptyList()
        // every corner the game has, or the ones TRACE finds in the lap when nobody has surveyed this layout
        val turns = known.sortedWith(compareBy({ it.first }, { it.second })).ifEmpty { Corners.detectCorners(df).map { Triple(it.apex, it.number, "") } }
        val rows = ArrayList<Row>()
        var floor = pos.firstOrNull() ?: 0.0
        for ((k, turn) in turns.withIndex()) {
            val p = turn.first
            val lo = maxOf(floor, p - REACH_M, if (k > 0) (p + turns[k - 1].first) / 2 else pos[0])
            val hi = minOf(p + REACH_M, if (k + 1 < turns.size) (p + turns[k + 1].first) / 2 else pos.last())
            val near = pos.indices.filter { pos[it] in lo..hi }
            val slow = near.minByOrNull { speed[it] } ?: pos.indices.minByOrNull { abs(pos[it] - p) }!!
            // the last time the brakes went on before the slowest point, and not for the corner before this one
            var on = slow
            while (on > 0 && pos[on] > floor && brake[on] <= BRAKE_ON && pos[slow] - pos[on] < REACH_M) on--
            val braked = brake[on] > BRAKE_ON
            while (braked && on > 0 && brake[on - 1] > BRAKE_ON && pos[on - 1] >= floor) on--
            val gear = if (df.has("gear")) df["gear"][slow].let { if (it.isFinite()) it.toInt() else 0 } else 0
            rows.add(Row(turn.second, turn.third, gear.takeIf { it != 0 }, if (braked) Math.rint((pos[slow] - pos[on]) / BRAKE_STEP_M).toInt() * BRAKE_STEP_M else null,
                if (braked) speed[on] else null, speed[slow], if (there) df["world_x"][slow] else null, if (there) df["world_z"][slow] else null))
            floor = pos[slow]
        }
        fun pick(vararg k: String) = k.firstNotNullOfOrNull { meta[it]?.toString()?.takeIf { v -> v.isNotEmpty() } }.orEmpty()
        return Sheet(pick("track_display", "track"), pick("car_display", "car"), numOf(meta["lap_time_s"]), rows, if (there) df["world_x"] else null, if (there) df["world_z"] else null)
    }

    fun make(file: File): Sheet = LapLoader.load(file).let { build(it.meta, it.frame) }

    fun brakeWords(r: Row) = if (r.brakeM == null) "no brakes" else if (r.brakeM == 0) "a tap" else "${r.brakeM} m before"
}
