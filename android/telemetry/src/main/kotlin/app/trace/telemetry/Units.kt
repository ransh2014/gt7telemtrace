package app.trace.telemetry

import java.util.Locale

/** units.py: km/h and Celsius, or mph and Fahrenheit. Recordings always stay in km/h and Celsius; only what is shown changes. */
object Units {
    const val MPH = 0.621371192
    @Volatile var imperial = false

    fun speed(kmh: Double) = if (imperial) kmh * MPH else kmh
    fun temp(c: Double) = if (imperial) c * 1.8 + 32 else c
    val speedUnit get() = if (imperial) "mph" else "km/h"
    val tempLetter get() = if (imperial) "F" else "C"

    private val KMH = Regex("""( *)([+-]?\d+(?:\.\d+)?)(\s*)km/h""")
    private val CEL = Regex("""([+-]?\d+(?:\.\d+)?)(\s*)°C""")

    /** Every "123 km/h" and "85 °C" inside a sentence. Padding is kept, so tables stay in line. A table with its own km/h column is left whole. */
    fun text(s: String): String {
        if (!imperial || "km/h/" in s) return s
        fun places(n: String) = n.substringAfter('.', "").length
        val a = KMH.replace(s) { m ->
            val (pad, num, gap) = m.destructured
            val v = String.format(Locale.ROOT, "%${if (num[0] == '+') "+" else ""}.${places(num)}f", num.toDouble() * MPH)
            if (pad.isEmpty()) "$v${gap}mph" else " ".repeat(maxOf(0, pad.length + num.length - v.length)) + "$v${gap}mph"
        }.replace("km/h", "mph")
        return CEL.replace(a) { m -> fixed(m.groupValues[1].toDouble() * 1.8 + 32, places(m.groupValues[1])) + m.groupValues[2] + "°F" }
    }

    /** One row of an analyst's stats table. */
    fun stat(name: String, value: String): Pair<String, String> {
        val v = value.toDoubleOrNull()
        return if (imperial && name.endsWith("°C") && v != null) name.dropLast(1) + "F" to fixed(temp(v), 1) else name to text(value)
    }

    /** How to write the numbers on an axis whose data stays as recorded: shown = value * k + add. */
    class Scale(val k: Double, val add: Double) { val same get() = k == 1.0 && add == 0.0 }
    private val SAME = Scale(1.0, 0.0)

    fun scale(label: String?): Scale = when {
        !imperial || label == null -> SAME
        "km/h" in label -> Scale(MPH, 0.0)
        "°C" in label || label.startsWith("Tyre Temp") -> Scale(1.8, if ("Balance" in label) 0.0 else 32.0)     // a difference has no 32 to add
        else -> SAME
    }

    fun label(label: String): String = if (!imperial) label else if (label.startsWith("Tyre Temp")) "$label (°F)" else label.replace("km/h", "mph").replace("°C", "°F")
}
