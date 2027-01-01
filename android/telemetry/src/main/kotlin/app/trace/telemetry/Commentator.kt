package app.trace.telemetry

import app.trace.telemetry.raceeng.Drive
import kotlin.math.abs
import kotlin.math.hypot
import kotlin.random.Random

/** commentator.py: calls a GT7 replay out loud, like the TV does. Feed it every look; it returns a line to say now, or "". */
class Commentator(private val rng: Random = Random.Default) {
    private class Mark(val name: String, val x: Double, val z: Double, val named: Boolean)
    private val lastWords = HashMap<String, Int>()
    private var track: String? = null
    private var marks = emptyList<Mark>()
    private var lap: Int? = null
    private var bestMs = 0.0
    private var quietUntil = 0.0
    private var corner: String? = null
    private var spinning: Double? = null
    private var flatSince: Double? = null
    private var top: Pair<Double, Double>? = null
    private var wasOff = false
    private var toldFlat = false
    /** What kind of line the last one was (for tests). */
    var kind = ""; private set

    fun reset() {
        track = null; marks = emptyList(); lap = null; bestMs = 0.0; quietUntil = 0.0; corner = null; spinning = null; flatSince = null; top = null; wasOff = false; toldFlat = false
    }

    /** [loud] interrupts the quiet after the last line: a spin can't wait. */
    private fun line(key: String, now: Double, loud: Boolean = false, vararg kw: Pair<String, String>): String {
        if (now < quietUntil && !loud) return ""
        val all = SAY.getValue(key)
        val i = all.indices.filter { it != lastWords[key] }.random(rng)
        lastWords[key] = i; quietUntil = now + GAP_S; kind = key
        return kw.fold(all[i]) { s, (k, v) -> s.replace("{$k}", v) }
    }

    fun feed(d: Map<String, Any?>, onTrack: String, now: Double): String {
        if (d.isEmpty() || d["paused"] == true || d["loading"] == true) return ""
        if (onTrack != track) {
            reset(); track = onTrack
            val names = TrackShape.cornerNames(onTrack)
            marks = TrackShape.corners(onTrack).map { Mark(names[it.number] ?: "turn ${it.number}", it.x, it.z, it.number in names) }
        }
        fun f(k: String) = numOf(d[k]).let { if (it.isFinite()) it else 0.0 }
        val speed = f("speed_kmh"); val x = f("world_x"); val z = f("world_z")
        fun say(v: Double) = fixed(Units.speed(v), 0)
        // a mistake comes before anything else
        if (abs(f("ang_y")) > SPIN_YAW && speed > 15) {
            val since = spinning ?: now.also { spinning = it }
            if (since >= 0 && now - since >= SPIN_S) { spinning = Double.NEGATIVE_INFINITY; return line("spin", now, true) }
        } else spinning = null
        val off = Drive.wheelsOff(d["surface_type"]) >= 3 && speed > 30
        if (off && !wasOff) { wasOff = true; return line("off", now, true) }
        wasOff = off
        val n = f("lap_number").toInt()
        if (n != lap) {
            val crossed = lap != null && n == lap!! + 1
            lap = n
            val ms = f("last_lap_ms")
            if (crossed && ms > 0 && n > 1) {
                val old = bestMs
                bestMs = if (old > 0) minOf(old, ms) else ms
                if (old > 0 && ms < old) return line("faster", now, true, "time" to spokenTime(ms), "gap" to if (old - ms >= 100) "${fixed((old - ms) / 1000, 1)} seconds" else "a whisker")
                return line("lap", now, true, "time" to spokenTime(ms))
            }
            if (n > 0) return line("start", now, true, "lap" to "$n", "track" to onTrack.ifEmpty { "the circuit" })
        }
        // braking: remember the speed it started from, and speak at the slowest point
        val t = top
        if (t == null) { if (f("brake") > 0.3 && speed > 60) top = speed to speed }
        else if (speed > t.second + 3) {
            top = null
            if (t.first - t.second >= BIG_STOP_KMH) line("brake", now, false, "top" to say(t.first), "speed" to say(t.second)).let { if (it.isNotEmpty()) return it }
        } else top = maxOf(t.first, speed) to minOf(t.second, speed)
        // corners: named ones always, the numbered ones only now and then
        val near = marks.minByOrNull { hypot(it.x - x, it.z - z) }
        if (near != null) {
            val m = hypot(near.x - x, near.z - z)
            if (m < NEAR_M) {
                if (near.name != corner) {
                    corner = near.name
                    if (near.named || rng.nextDouble() < 0.25) line("corner", now, false, "corner" to near.name, "speed" to say(speed)).let { if (it.isNotEmpty()) return it.replaceFirstChar { c -> c.uppercase() } }
                }
            } else if (m > 2 * NEAR_M) corner = null
        }
        if (f("throttle") > 0.95 && speed > FAST_KMH) {
            val since = flatSince ?: now.also { flatSince = it }
            if (now - since > FLAT_S && !toldFlat) line("flat", now, false, "speed" to say(speed)).let { if (it.isNotEmpty()) { toldFlat = true; return it } }
        } else { flatSince = null; toldFlat = false }
        return ""
    }

    companion object {
        private const val GAP_S = 3.5
        private const val NEAR_M = 45.0
        private const val FAST_KMH = 180.0
        private const val BIG_STOP_KMH = 90.0
        private const val FLAT_S = 5.0
        private const val SPIN_YAW = 1.4
        private const val SPIN_S = 0.3
        val SAY = mapOf(
            "start" to listOf("And here we go! Lap {lap} is under way at {track}.", "Across the line, and we start lap {lap}.", "Lap {lap}, and the pace is on straight away."),
            "corner" to listOf("Here comes {corner}.", "Into {corner} now.", "{corner} next. Watch the line.", "This is {corner}, taken at {speed}."),
            "brake" to listOf("Huge stop! {top} down to {speed}.", "Hard on the brakes, {top} to {speed}!", "Late on the brakes, and it holds. {speed} at the slowest."),
            "flat" to listOf("Flat out! {speed} and still climbing.", "Foot to the floor, {speed}!", "Look at that speed, {speed}!"),
            "off" to listOf("Oh! Wheels on the grass!", "That's wide, that's very wide!", "Off the road for a moment there!"),
            "spin" to listOf("It's gone! It's all the way round!", "Oh no, a spin!", "The back has let go!"),
            "lap" to listOf("That's the lap: {time}.", "Across the line in {time}.", "{time} on the clock!"),
            "faster" to listOf("{time}! That's quicker, by {gap}!", "Purple all the way! {time}, better by {gap}.", "Oh, that's a lap! {time}, {gap} faster!"),
        )

        fun spokenTime(ms: Double): String {
            val total = Math.rint(ms / 100.0).toInt()
            val m = total / 600; val tenths = total % 600
            val sec = "${tenths / 10} point ${tenths % 10}"
            return if (m > 0) "$m minute${if (m == 1) "" else "s"} $sec" else "$sec seconds"
        }
    }
}
