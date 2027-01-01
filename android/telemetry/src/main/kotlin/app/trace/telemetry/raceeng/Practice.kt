package app.trace.telemetry.raceeng

/** raceeng/practice.py: what to drive in practice so the plan rests on data instead of guesses. */
object Practice {
    private const val ENOUGH = 12

    private fun laps(n: Int) = if (n == 1) "$n lap" else "$n laps"

    fun plan(all: List<Lap>, compounds: List<String>, tyreWear: Boolean = true, longest: Map<String, Int> = emptyMap(),
             pitsKnown: Boolean = false): List<String> {
        val good = Fit.cleanLaps(all)
        val out = ArrayList<String>()
        for (c in compounds) {
            val ages = good.filter { it.compound == c }.map { it.age }
            val want = maxOf(6, minOf(25, longest[c] ?: 10))
            if (ages.isEmpty()) out.add("$c: ${laps(want)} in one go. I've got nothing on them yet.")
            else if (ages.size < ENOUGH) {
                val more = ENOUGH - ages.size
                out.add("$c: $more more lap${if (more > 1) "s" else ""}. I've only got ${ages.size} clean so far.")
            } else if (tyreWear && ages.max() + 1 < want)
                out.add("$c: one run of ${laps(want)}. The longest I've seen is ${ages.max() + 1}.")
        }
        if (good.isNotEmpty() && tyreWear) {
            val m = Fit.fit(all, tyreWear = true)
            if (m.fuelPerLap > 0 && !m.fuelSeparable)
                out.add("5 laps on fresh tyres with half a tank, so I can tell fuel weight from tyre wear.")
        }
        if (!pitsKnown) out.add("One full pit stop, so I can time it.")
        return out.ifEmpty { listOf("Nothing missing. You're ready to race.") }
    }
}
