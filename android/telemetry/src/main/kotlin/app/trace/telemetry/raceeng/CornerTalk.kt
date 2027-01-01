package app.trace.telemetry.raceeng

import app.trace.telemetry.Corners

/** raceeng/corner_talk.py: which corner cost the time, using TRACE's corner analysis. */
object CornerTalk {
    fun note(samples: List<Map<String, Any?>>, bestSamples: List<Map<String, Any?>>): CornerNote? {
        return try {
            val lap = Corners.frameFromSamples(samples) ?: return null
            val ref = Corners.frameFromSamples(bestSamples) ?: return null
            val m = Corners.matchCorners(lap, ref)
            if (m.a.isEmpty()) return null
            val sorted = ref.sortedBy("track_position")
            val pos = sorted["track_position"]
            val speed = sorted["speed_kmh"]
            val entry = ArrayList<Pair<Int, Double>>()
            for (c in m.b) {
                val brake = c.brakePos ?: continue
                val i = pos.indices.firstOrNull { pos[it] >= brake } ?: continue
                entry.add(c.number to speed[i] - c.minSpeed)
            }
            val turns = entry.sortedWith(compareBy<Pair<Int, Double>> { -it.second }.thenBy { it.first }).map { it.first }
            val worst = m.deltas.filter { it.timeS != null }.maxByOrNull { it.timeS ?: 0.0 }
            if (worst == null) CornerNote(null, 0.0, turns) else CornerNote(worst.refNumber, worst.timeS ?: 0.0, turns)
        } catch (_: Exception) { null }
    }
}
