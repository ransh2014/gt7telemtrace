package app.trace.telemetry.raceeng

import java.math.BigDecimal
import java.math.RoundingMode

/** The few places where Python and Java differ, so both give the same numbers and the same words. */
object Py {
    /** f"{v:.nf}": round half even on the exact binary value. */
    fun fx(v: Double, n: Int): String {
        val s = BigDecimal(v).setScale(n, RoundingMode.HALF_EVEN).toPlainString()
        return if (1.0 / v < 0 && !s.startsWith("-")) "-$s" else s
    }

    /** round(v, n) */
    fun round(v: Double, n: Int): Double = BigDecimal(v).setScale(n, RoundingMode.HALF_EVEN).toDouble()

    /** sum() of floats, which CPython 3.12+ compensates (Neumaier). */
    fun sum(xs: DoubleArray): Double {
        var hi = 0.0
        var c = 0.0
        for (x in xs) {
            val t = hi + x
            c += if (Math.abs(hi) >= Math.abs(x)) (hi - t) + x else (x - t) + hi
            hi = t
        }
        return if (c != 0.0 && !c.isNaN() && !c.isInfinite()) hi + c else hi
    }

    fun sum(n: Int, f: (Int) -> Double): Double = sum(DoubleArray(n, f))

    fun median(values: List<Double>): Double {
        val v = values.sorted()
        val n = v.size
        if (n == 0) return 0.0
        return if (n % 2 == 1) v[n / 2] else (v[n / 2 - 1] + v[n / 2]) / 2.0
    }
}
