package app.trace.telemetry.raceeng

/** raceeng/report.py: a plan as text. */
object Report {
    fun clock(s: Double): String {
        val total = Math.rint(s * 1000).toLong()
        val h = total / 3_600_000
        val rest = total % 3_600_000
        val m = rest / 60_000
        val sec = Py.fx((rest % 60_000) / 1000.0, 3).padStart(6, '0')
        return if (h > 0) "$h:${m.toString().padStart(2, '0')}:$sec" else "$m:$sec"
    }

    fun stintLines(s: Strategy, fuelOn: Boolean): List<String> {
        var lap = 0
        return s.stints.mapIndexed { i, st ->
            val parts = mutableListOf("Stint ${i + 1}: laps ${lap + 1}-${lap + st.laps}", st.compound)
            if (i > 0) {
                parts.add(if (st.changeTyres) "new tyres" else "tyres stay on")
                if (fuelOn) parts.add("add ${Py.fx(st.fuelAdd, 1)} fuel")
            }
            lap += st.laps
            parts.joinToString(", ")
        }
    }

    fun format(plan: Plan, fuelOn: Boolean): String {
        if (!plan.ok) return plan.msg
        val out = mutableListOf("Confidence: ${plan.confidence}")
        if (plan.why.isNotEmpty()) out.add("Why #1: ${plan.why}")
        out.addAll(plan.notes.map { "Note: $it" })
        for ((i, s) in plan.strategies.withIndex()) {
            out.add("\n#${i + 1}  ${s.stops} stop(s)  ${s.laps} laps in ${clock(s.totalS)}  win ${Py.fx(s.winProb * 100, 0)}%")
            var lines = stintLines(s, fuelOn)
            if (lines.size > 12) lines = lines.take(6) + "... ${lines.size - 9} more stints ..." + lines.takeLast(3)
            out.addAll(lines.map { "  $it" })
        }
        return out.joinToString("\n")
    }
}
