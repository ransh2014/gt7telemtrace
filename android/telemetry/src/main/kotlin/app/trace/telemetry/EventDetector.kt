package app.trace.telemetry

/** Port of udp._check_events: race start/end and pause/resume detection. Clock is injectable for tests. */
class EventDetector(private val clock: () -> Double = { System.currentTimeMillis() / 1000.0 }) {
    val timed = TimedRace()                      // races on time: GT7 sends no length for them
    private var raceTimed = false
    private val callbacks = HashMap<String, MutableList<(Packet) -> Unit>>()
    private var prevPaused = false
    var raceActive = false; private set
    private var speedHoldStart: Double? = null
    private var prevLoading = false
    private var loadingSince: Double? = null
    private var topLap = 0                       // highest lap seen in the active race
    private var leftSince: Double? = null        // when the lap counter first said this race is gone
    private var gridArmedUntil = 0.0

    fun register(name: String, fn: (Packet) -> Unit) { val l = callbacks.getOrPut(name) { ArrayList() }; if (fn !in l) l.add(fn) }
    private fun fire(name: String, p: Packet) { callbacks[name]?.forEach { try { it(p) } catch (_: Exception) {} } }

    fun check(parsed: Packet) {
        val paused = parsed["paused"] as? Boolean ?: false
        val onTrack = parsed["car_on_track"] as? Boolean ?: false
        val loading = parsed["loading"] as? Boolean ?: false
        val speed = (parsed["speed_kmh"] as? Number)?.toDouble() ?: 0.0
        val lap = (parsed["lap_number"] as? Number)?.toInt() ?: 0
        val total = (parsed["total_laps"] as? Number)?.toInt() ?: 0
        val now = clock()

        if (paused && !prevPaused) fire("pause", parsed) else if (prevPaused && !paused) fire("resume", parsed)
        prevPaused = paused
        if (prevLoading && !loading) gridArmedUntil = now + GRID_START_ARM_WINDOW
        prevLoading = loading

        timed.feed(parsed, now)
        val onTime = timed.racing(parsed)
        val isRace = total > 0 || onTime

        val raceOver = total > 0 && lap > total
        if (raceOver) speedHoldStart = null
        else if (!raceActive) {
            if (speed >= ROLLING_START_KPH && isRace) {
                val s = speedHoldStart
                if (s == null) speedHoldStart = now
                else if (now - s >= ROLLING_START_HOLD) { raceActive = true; raceTimed = onTime; speedHoldStart = null; fire("race_start", parsed) }
            } else speedHoldStart = null
            if (!raceActive && onTrack && speed <= GRID_START_KPH_EPS && now <= gridArmedUntil && isRace) {
                raceActive = true; raceTimed = onTime; speedHoldStart = null; fire("race_start", parsed)
            }
        }
        if (!raceActive) { topLap = 0; leftSince = null }
        else {
            topLap = maxOf(topLap, lap)
            // Quit to the menu or a restart: the loading screen between lasts only 0.2-0.8 s, too short for the check below.
            if (lap < 0 || (total > 0) == raceTimed || lap < topLap) {
                val ls = leftSince
                if (ls == null) leftSince = now
                else if (now - ls >= RACE_LEFT_HOLD_S) {
                    raceActive = false; leftSince = null; loadingSince = null; topLap = 0
                    fire("race_end", LinkedHashMap(parsed).apply { put("race_abandoned", true) })
                    return
                }
            } else leftSince = null
            if (timed.finished || (total > 0 && lap > total)) { raceActive = false; loadingSince = null; fire("race_end", parsed) }
            else if (loading) {
                val ls = loadingSince
                if (ls == null) loadingSince = now
                else if (now - ls >= RACE_ABANDON_LOADING_S) {
                    raceActive = false; loadingSince = null
                    fire("race_end", LinkedHashMap(parsed).apply { put("race_abandoned", true) })
                }
            } else loadingSince = null
        }
    }

    companion object {
        const val ROLLING_START_KPH = 80.0
        const val ROLLING_START_HOLD = 2.0
        const val GRID_START_KPH_EPS = 0.5
        const val GRID_START_ARM_WINDOW = 8.0
        const val RACE_ABANDON_LOADING_S = 1.0
        const val RACE_LEFT_HOLD_S = 0.15
    }
}
