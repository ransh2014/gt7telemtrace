package app.trace.telemetry.raceeng

/** raceeng/model.py: lap time = compound pace + tyre slope x tyre age + fuel weight x fuel on board. */
class Model(
    var compounds: List<String>,
    val base: LinkedHashMap<String, Double>,
    val deg: LinkedHashMap<String, Double>,
    var fuelCoef: Double,
    var fuelPerLap: Double,
    var sigma: Double,
    var names: List<String>,
    var cov: Array<DoubleArray>,
    val nLaps: LinkedHashMap<String, Int>,
    val maxAge: LinkedHashMap<String, Int>,
    val fuelSeparable: Boolean = false,
    val fuelSd: Double = 0.0,
    val outLapS: Double = 0.0,
    val rejected: Int = 0,
    val notes: MutableList<String> = mutableListOf(),
) {
    fun predict(compound: String, age: Int, fuelLevel: Double) =
        base.getValue(compound) + deg.getValue(compound) * age + fuelCoef * fuelLevel

    fun confidence(): String {
        if (compounds.isEmpty()) return "none"
        val least = nLaps.values.min()
        if (least < 5 || sigma > 1.5) return "low"
        return if (least < 12) "medium" else "high"
    }
}

class ErrStats(val n: Int, val mae: Double?, val rmse: Double?, val bias: Double?)
class Backtest(val lapTime: ErrStats, val fuelPerLap: ErrStats)

object Fit {
    const val FUEL_OFF_BELOW = 0.05
    private const val MIN_LAPS_FOR_SLOPE = 4
    private const val OUTLIER_SIGMA = 3.5
    private const val SLOPE_MIN_T = 2.0
    private const val SLOPE_MIN_S = 0.01
    private const val SIGMA_FLOOR = 0.08
    private const val MAX_COLLINEAR_R2 = 0.95
    private const val OUT_LAP_MAX_S = 15.0

    private fun invert(m: Array<DoubleArray>): Array<DoubleArray>? {
        val n = m.size
        val a = Array(n) { i -> DoubleArray(2 * n) { j -> if (j < n) m[i][j] else if (j - n == i) 1.0 else 0.0 } }
        for (c in 0 until n) {
            var p = c
            for (r in c + 1 until n) if (Math.abs(a[r][c]) > Math.abs(a[p][c])) p = r
            if (Math.abs(a[p][c]) < 1e-10) return null
            val t = a[c]; a[c] = a[p]; a[p] = t
            val piv = a[c][c]
            a[c] = DoubleArray(2 * n) { a[c][it] / piv }
            for (r in 0 until n) {
                if (r != c && a[r][c] != 0.0) {
                    val k = a[r][c]
                    a[r] = DoubleArray(2 * n) { a[r][it] - k * a[c][it] }
                }
            }
        }
        return Array(n) { a[it].copyOfRange(n, 2 * n) }
    }

    private fun wls(rows: List<DoubleArray>, ys: DoubleArray, ws: DoubleArray): Pair<DoubleArray, Array<DoubleArray>>? {
        val n = rows[0].size
        val xtx = Array(n) { DoubleArray(n) }
        val xty = DoubleArray(n)
        for (k in rows.indices) {
            val x = rows[k]; val y = ys[k]; val w = ws[k]
            for (i in 0 until n) {
                xty[i] += w * x[i] * y
                for (j in 0 until n) xtx[i][j] += w * x[i] * x[j]
            }
        }
        val inv = invert(xtx) ?: return null
        return DoubleArray(n) { i -> Py.sum(n) { j -> inv[i][j] * xty[j] } } to inv
    }

    private fun dot(b: DoubleArray, x: DoubleArray) = Py.sum(x.size) { b[it] * x[it] }

    private class Huber(val beta: DoubleArray, val inv: Array<DoubleArray>, val sigma: Double)

    private fun huber(rows: List<DoubleArray>, ys: DoubleArray, iterations: Int = 8): Huber? {
        var ws = DoubleArray(ys.size) { 1.0 }
        var fit: Pair<DoubleArray, Array<DoubleArray>>? = null
        var sigma = SIGMA_FLOOR
        repeat(iterations) {
            val f = wls(rows, ys, ws) ?: return null
            fit = f
            val res = DoubleArray(ys.size) { ys[it] - dot(f.first, rows[it]) }
            sigma = maxOf(SIGMA_FLOOR, 1.4826 * Py.median(res.map { Math.abs(it) }))
            val s = sigma
            ws = DoubleArray(ys.size) { val e = res[it]; if (e != 0.0) minOf(1.0, 1.345 * s / Math.abs(e)) else 1.0 }
        }
        val f = fit ?: return null
        return Huber(f.first, f.second, sigma)
    }

    fun cleanLaps(laps: List<Lap>): List<Lap> {
        val cand = laps.filter { it.usable() }
        val med = cand.groupBy { it.compound }.mapValues { e -> Py.median(e.value.map { it.timeS }) }
        return cand.filter { 0.93 * med.getValue(it.compound) <= it.timeS && it.timeS <= 1.07 * med.getValue(it.compound) }
    }

    private fun design(laps: List<Lap>, comps: List<String>, slopes: List<String>, withFuel: Boolean):
        Pair<List<String>, List<DoubleArray>> {
        val names = comps.map { "base:$it" } + slopes.map { "deg:$it" } + (if (withFuel) listOf("fuel") else emptyList())
        val rows = laps.map { lp ->
            val x = ArrayList<Double>()
            for (c in comps) x.add(if (lp.compound == c) 1.0 else 0.0)
            for (c in slopes) x.add(if (lp.compound == c) lp.age.toDouble() else 0.0)
            if (withFuel) x.add(lp.fuelStart - lp.fuelUsed / 2.0)
            x.toDoubleArray()
        }
        return names to rows
    }

    private fun fuelIsSeparable(laps: List<Lap>, comps: List<String>, slopes: List<String>): Boolean {
        val rows = design(laps, comps, slopes, false).second
        val level = DoubleArray(laps.size) { laps[it].fuelStart - laps[it].fuelUsed / 2.0 }
        val f = wls(rows, level, DoubleArray(level.size) { 1.0 }) ?: return false
        val mean = Py.sum(level) / level.size
        val tot = Py.sum(level.size) { (level[it] - mean) * (level[it] - mean) }
        val res = Py.sum(level.size) { val e = level[it] - dot(f.first, rows[it]); e * e }
        return tot > 1e-9 && 1.0 - res / tot < MAX_COLLINEAR_R2
    }

    /** Median extra time of out-laps over what the model says for new tyres. No out-laps: 0, never a guess. */
    private fun outLapLoss(laps: List<Lap>, base: Map<String, Double>, deg: Map<String, Double>, kf: Double): Double {
        val extra = laps.filter { it.outLap && !it.pit && it.timeS > 0 && it.compound in base }.map {
            it.timeS - (base.getValue(it.compound) + deg.getValue(it.compound) * it.age + kf * (it.fuelStart - it.fuelUsed / 2.0))
        }
        if (extra.isEmpty()) return 0.0
        val loss = Py.median(extra)
        return if (loss > 0.0 && loss <= OUT_LAP_MAX_S) loss else 0.0
    }

    /** fuelOn = null works it out from the burn. */
    fun fit(laps: List<Lap>, tyreWear: Boolean = true, fuelOn: Boolean? = null): Model {
        val good = cleanLaps(laps)
        val burns = laps.filter { !it.pit && !it.outLap && it.fuelUsed >= FUEL_OFF_BELOW }.map { it.fuelUsed }
        var fpl = if (burns.isEmpty()) 0.0 else Py.median(burns)
        if (fuelOn == false) fpl = 0.0
        val burning = fpl > 0.0
        val comps = good.map { it.compound }.distinct().sorted()
        val notes = mutableListOf<String>()
        if (comps.isEmpty()) return Model(emptyList(), LinkedHashMap(), LinkedHashMap(), 0.0, fpl, 0.0, emptyList(),
            emptyArray(), LinkedHashMap(), LinkedHashMap(), notes = mutableListOf("No clean race laps to learn from."))
        var slopes: List<String> = emptyList()
        if (tyreWear) {
            val found = ArrayList<String>()
            for (c in comps) {
                val ages = good.filter { it.compound == c }.map { it.age }
                if (ages.size >= MIN_LAPS_FOR_SLOPE && ages.toSet().size >= 3) found.add(c)
                else notes.add("Too few $c laps to measure tyre drop-off.")
            }
            slopes = found
        }
        var withFuel = burning && fuelIsSeparable(good, comps, slopes)
        var keep = good
        var names: List<String>
        var beta: DoubleArray
        var sigma: Double
        var cov: Array<DoubleArray>
        while (true) {
            val d = design(keep, comps, slopes, withFuel)
            names = d.first
            val rows = d.second
            val ys = DoubleArray(keep.size) { keep[it].timeS }
            val res = huber(rows, ys)
            if (res == null) {
                if (withFuel) { withFuel = false; continue }
                if (slopes.isNotEmpty()) { slopes = slopes.dropLast(1); continue }
                throw IllegalArgumentException("lap data cannot be fitted")
            }
            beta = res.beta
            sigma = res.sigma
            val b = res.beta
            val inliers = keep.filterIndexed { i, _ -> Math.abs(ys[i] - dot(b, rows[i])) <= OUTLIER_SIGMA * res.sigma }
            if (inliers.size < keep.size && inliers.size >= names.size + 1 &&
                inliers.map { it.compound }.toSet() == comps.toSet()) { keep = inliers; continue }
            val s2 = sigma * sigma
            cov = Array(res.inv.size) { i -> DoubleArray(res.inv.size) { j -> s2 * res.inv[i][j] } }
            var bad: String? = null
            if (withFuel && beta[names.indexOf("fuel")] < 0) bad = "fuel"
            else for (c in slopes) {
                val i = names.indexOf("deg:$c")
                if (beta[i] < SLOPE_MIN_S || beta[i] < SLOPE_MIN_T * Math.sqrt(maxOf(0.0, cov[i][i]))) { bad = c; break }
            }
            if (bad == "fuel") { withFuel = false; continue }
            if (bad != null) {
                slopes = slopes.filter { it != bad }
                notes.add("$bad: pace is not measurably dropping.")
                continue
            }
            break
        }
        val base = LinkedHashMap<String, Double>()
        val deg = LinkedHashMap<String, Double>()
        val nLaps = LinkedHashMap<String, Int>()
        val maxAge = LinkedHashMap<String, Int>()
        for (c in comps) {
            base[c] = beta[names.indexOf("base:$c")]
            deg[c] = if (c in slopes) beta[names.indexOf("deg:$c")] else 0.0
            nLaps[c] = keep.count { it.compound == c }
            maxAge[c] = keep.filter { it.compound == c }.maxOf { it.age }
        }
        val kf = if (withFuel) beta[names.indexOf("fuel")] else 0.0
        var sd = 0.0
        if (burns.isNotEmpty() && burning) sd = 1.4826 * Py.median(burns.map { Math.abs(it - fpl) })
        if (burning && tyreWear && !withFuel)
            notes.add("Fuel weight can't be separated from tyre wear in this data; tyre slope is the net of both.")
        return Model(comps, base, deg, kf, fpl, sigma, names, cov, nLaps, maxAge,
            fuelSeparable = withFuel, fuelSd = sd, outLapS = outLapLoss(laps, base, deg, kf), rejected = laps.size - keep.size, notes = notes)
    }

    fun backtest(laps: List<Lap>, tyreWear: Boolean = true, folds: Int = 4): Backtest {
        val good = cleanLaps(laps)
        val tErr = ArrayList<Double>()
        val fErr = ArrayList<Double>()
        for (k in 0 until folds) {
            val test = good.filterIndexed { i, _ -> i % folds == k }
            val train = laps.filter { lp -> test.none { it === lp } }
            val m = fit(train, tyreWear = tyreWear)
            for (lp in test) {
                if (lp.compound !in m.base) continue
                tErr.add(m.predict(lp.compound, lp.age, lp.fuelStart - lp.fuelUsed / 2.0) - lp.timeS)
                if (m.fuelPerLap > 0) fErr.add(m.fuelPerLap - lp.fuelUsed)
            }
        }
        fun stats(e: List<Double>): ErrStats {
            if (e.isEmpty()) return ErrStats(0, null, null, null)
            return ErrStats(e.size, Py.sum(e.size) { Math.abs(e[it]) } / e.size,
                Math.sqrt(Py.sum(e.size) { e[it] * e[it] } / e.size), Py.sum(e.toDoubleArray()) / e.size)
        }
        return Backtest(stats(tErr), stats(fErr))
    }
}
