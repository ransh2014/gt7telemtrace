package app.trace.telemetry.raceeng

import app.trace.telemetry.numOf

/** raceeng/radio.py: what gets said, in what order, and when to keep quiet. */
object Priority {
    const val URGENT = 0
    const val PIT = 1
    const val STRATEGY = 2
    const val INFO = 3
    const val COACH = 4
    const val CHAT = 5
}

data class Call(
    val text: String, val priority: Int = Priority.INFO, val key: String = "", val expires: Double = 1e18,
    val created: Double = 0.0,
)

class Radio(var chattiness: String = "normal") {
    var muted = false
    private var queue = ArrayList<Call>()
    var busyUntil = 0.0
    var last: Call? = null
        private set
    var dropped = 0
        private set

    fun clear() { queue.clear(); busyUntil = 0.0 }

    fun push(call: Call) {
        val level = when (chattiness) { "quiet" -> Priority.STRATEGY; "chatty" -> Priority.CHAT; else -> Priority.COACH }
        if (call.priority > Priority.PIT && call.priority > level) return
        if (call.key.isNotEmpty()) queue.removeAll { it.key == call.key }
        queue.add(call)
        queue.sortWith(compareBy<Call> { it.priority }.thenBy { it.created })
    }

    fun cancel(key: String) { queue.removeAll { it.key == key } }

    fun repeat(now: Double) {
        val l = last ?: return
        busyUntil = minOf(busyUntil, now)
        push(Call(l.text, Priority.URGENT, "repeat", now + 10.0, now))
    }

    /** The call to start now, or null. `speaking` lets a real voice say it hasn't finished yet. */
    fun next(now: Double, d: Map<String, Any?>? = null, speaking: Boolean = false): Call? {
        val before = queue.size
        queue.removeAll { it.expires < now }
        dropped += before - queue.size
        if (queue.isEmpty() || speaking || now < busyUntil) return null
        val head = queue[0]
        if (head.priority != Priority.URGENT && d != null && quietZone(d)) return null
        queue.removeAt(0)
        busyUntil = now + speechSeconds(head.text) + GAP_S
        last = head
        return head
    }

    companion object {
        private const val CHARS_PER_S = 14.0
        private const val GAP_S = 0.6
        fun speechSeconds(text: String) = 0.5 + text.length / CHARS_PER_S
        fun quietZone(d: Map<String, Any?>): Boolean {
            fun f(k: String) = numOf(d[k])
            val latG = Math.abs(f("ang_y")) * f("speed_kmh") / 3.6 / 9.81
            return f("brake") > 0.1 || Math.abs(f("steering")) > 0.18 || latG > 0.7
        }
    }
}
