package app.trace.telemetry.raceeng

/** raceeng/planner.py: exact search over (laps done, tyres fitted, required compounds used, stops made). */
class Rules(
    val laps: Int = 0, val minutes: Double = 0.0, val pitLossS: Double = 20.0, val refuelRate: Double = 10.0,
    val tyreChangeS: Double = 4.0, val mandatoryStops: Int = 0, val required: List<String> = emptyList(),
    val capacity: Double = 100.0, val startFuel: Double? = null, val reserveLaps: Double = 0.5,
)

class State(
    val compound: String? = null, val age: Int = 0, val used: List<String> = emptyList(), val stops: Int = 0,
    val elapsedS: Double = 0.0, val firstLen: Int = 0,
)

class Stint(
    val compound: String, val laps: Int, val startAge: Int, val fuelLoad: Double, val fuelAdd: Double,
    val changeTyres: Boolean, val lapTimes: DoubleArray,
)

class Strategy(
    val stints: List<Stint>, val laps: Int, val totalS: Double, val stops: Int,
    val breakdown: LinkedHashMap<String, Double>,
) {
    var winProb = 0.0
    fun pitLaps(fromLap: Int = 0): List<Int> {
        var n = fromLap
        return stints.dropLast(1).map { n += it.laps; n }
    }
    fun label() = stints.joinToString(" > ") { "${it.compound} ${it.laps}" }
}

class Plan(
    val ok: Boolean, val msg: String, val strategies: List<Strategy> = emptyList(), val why: String = "",
    val confidence: String = "none", val notes: List<String> = emptyList(),
)

object Planner {
    const val SEED = 1700L
    const val SIMS = 2000
    private const val FIRST = -2
    private const val TIE = 1e-7
    private const val EXTRA_STOPS = 2

    private class Leg(val c: String, val n0: Int, val len: Int)

    private class Search(val m: Model, val r: Rules, val st: State, val n: Int) {
        val comps = m.compounds
        val nc = comps.size
        val req = r.required
        val burn = m.fuelPerLap
        val reserve = r.reserveLaps * burn
        val start = r.startFuel ?: r.capacity
        val needStops = maxOf(0, r.mandatoryStops - st.stops)
        val fullMask = (1 shl req.size) - 1
        val masks = fullMask + 1
        val changeS = r.tyreChangeS + m.outLapS          // new tyres: fitting them, then a cold lap
        val cap = IntArray(nc) { i ->
            val d = m.deg.getValue(comps[i])
            val stop = r.pitLossS + changeS
            if (d > 0 && n > 200) maxOf(40, (2.2 * Math.sqrt(stop / d)).toInt() + 1) else n
        }
        var used0 = 0
        var depth = 1                       // stop counts held: smax + 1
        var best = DoubleArray(0)
        var back = IntArray(0)

        init {
            for (c in st.used) if (c in req) used0 = used0 or (1 shl req.indexOf(c))
        }

        fun bit(c: String) = if (c in req) 1 shl req.indexOf(c) else 0
        fun carry(k: Int) = maxOf(start - burn * k, reserve)
        fun at(k: Int, ci: Int, mask: Int, s: Int) = ((k * nc + ci) * masks + mask) * depth + s

        fun maxLen(k: Int): Int {
            val left = n - k
            if (burn <= 0) return left
            var fits: Int
            if (k == 0) {
                fits = ((start - reserve) / burn + 1e-9).toInt()
                if (fits < 1 && start >= burn * 0.999) fits = 1
            } else fits = ((r.capacity - reserve) / burn + 1e-9).toInt()
            return maxOf(0, minOf(left, fits))
        }

        /** Time of stints of length 1..len on compound c after k laps, and the fuel added for each. */
        fun stintCost(c: String, k: Int, age: Int, len: Int): Pair<DoubleArray, DoubleArray> {
            val base = m.base.getValue(c)
            val deg = m.deg.getValue(c)
            val cost = DoubleArray(len)
            val add = DoubleArray(len)
            for (i in 0 until len) {
                val lf = (i + 1).toDouble()
                var t = base * lf + deg * (lf * age + lf * (lf - 1) / 2.0)
                val have: Double
                val load: Double
                if (burn > 0 && k > 0) {
                    have = carry(k)
                    load = maxOf(have, burn * lf + reserve)
                } else {
                    have = start
                    load = if (burn > 0) start else 0.0
                }
                if (burn > 0) t += m.fuelCoef * (lf * load - burn * lf * lf / 2.0)
                add[i] = if (burn > 0 && k > 0) load - have else 0.0
                cost[i] = t + TIE * lf * lf
            }
            return cost to add
        }

        fun keepsTyres(prev: String, c: String) = prev == c && m.deg.getValue(c) == 0.0

        fun run(smax: Int, exact: Boolean) {
            depth = smax + 1
            val size = (n + 1) * nc * masks * depth
            best = DoubleArray(size) { Double.POSITIVE_INFINITY }
            back = IntArray(size) { -1 }
            for ((ci, c) in comps.withIndex()) {
                if (st.compound != null && c != st.compound) continue
                val len = minOf(maxLen(0), cap[ci])
                if (len < 1) continue
                val cost = stintCost(c, 0, st.age, len).first
                val mask1 = used0 or bit(c)
                for (i in 0 until len) {
                    val v = if (st.firstLen != 0 && i + 1 != st.firstLen) Double.POSITIVE_INFINITY else cost[i]
                    val j = at(i + 1, ci, mask1, 0)
                    best[j] = v
                    if (v < Double.POSITIVE_INFINITY) back[j] = FIRST
                }
            }
            var step = 1
            if (n > 300 && burn <= 0 && m.deg.values.all { it == 0.0 }) step = n / 150
            val value = Array(masks) { DoubleArray(depth) }
            val fromC = Array(masks) { IntArray(depth) }
            var n0 = step
            while (n0 < n) {
                val len = maxLen(n0)
                var any = false
                for (j in at(n0, 0, 0, 0) until at(n0 + 1, 0, 0, 0)) if (best[j] < Double.POSITIVE_INFINITY) { any = true; break }
                if (len < 1 || !any) { n0 += step; continue }
                val perC = comps.map { c ->
                    val (cost, add) = stintCost(c, n0, 0, len)
                    DoubleArray(len) { cost[it] + (if (burn > 0) add[it] / r.refuelRate else 0.0) }
                }
                for ((ci, c) in comps.withIndex()) {
                    val stop = DoubleArray(nc) { p -> r.pitLossS + (if (keepsTyres(comps[p], c)) 0.0 else changeS) }
                    for (mask in 0 until masks) for (s in 0 until depth) {
                        var bestV = best[at(n0, 0, mask, s)] + stop[0]
                        var arg = 0
                        for (p in 1 until nc) {
                            val v = best[at(n0, p, mask, s)] + stop[p]
                            if (v < bestV) { bestV = v; arg = p }
                        }
                        value[mask][s] = bestV
                        fromC[mask][s] = arg
                    }
                    val lc = minOf(len, cap[ci])
                    val costs = perC[ci]
                    for (mask0 in 0 until masks) {
                        val row = value[mask0]
                        if (row.none { it < Double.POSITIVE_INFINITY }) continue
                        val mask1 = mask0 or bit(c)
                        // block 0: s0 -> s0 + 1. block 1 (inexact only): the saturated count stays at the cap.
                        for (block in 0 until (if (exact) 1 else 2)) {
                            val lo = if (block == 0) 0 else smax
                            val hi = if (block == 0) smax else smax + 1
                            val up = if (block == 0) 1 else 0
                            for (s0 in lo until hi) {
                                val code = (n0 shl 12) or ((1 - up) shl 11) or (fromC[mask0][s0] shl 8) or mask0
                                for (i in 0 until lc) {
                                    val cand = costs[i] + row[s0]
                                    val j = at(n0 + 1 + i, ci, mask1, s0 + up)
                                    if (cand < best[j]) { best[j] = cand; back[j] = code }
                                }
                            }
                        }
                    }
                }
                n0 += step
            }
        }

        fun trace(n1: Int, ci1: Int, mask1: Int, s1: Int): List<Leg> {
            var k = n1
            var ci = ci1
            var mask = mask1
            var s = s1
            val out = ArrayList<Leg>()
            while (true) {
                val code = back[at(k, ci, mask, s)]
                if (code == FIRST) {
                    out.add(Leg(comps[ci], 0, k))
                    return out.asReversed()
                }
                val n0 = code shr 12
                val saturated = (code shr 11) and 1
                val pi = (code shr 8) and 7
                out.add(Leg(comps[ci], n0, k - n0))
                k = n0
                ci = pi
                mask = code and 255
                s -= if (saturated == 1) 0 else 1
            }
        }

        fun build(path: List<Leg>): Strategy {
            val stints = ArrayList<Stint>()
            val bd = LinkedHashMap<String, Double>()
            for (k in listOf("base", "tyres", "fuel weight", "pit lane", "refuelling", "tyre changes", "cold tyres")) bd[k] = 0.0
            fun plus(k: String, v: Double) { bd[k] = bd.getValue(k) + v }
            for ((i, leg) in path.withIndex()) {
                val c = leg.c
                val len = leg.len
                val have = if (leg.n0 == 0) start else carry(leg.n0)
                var load = 0.0
                if (burn > 0) load = if (leg.n0 == 0) have else maxOf(have, burn * len + reserve)
                val add = if (leg.n0 > 0 && burn > 0) load - have else 0.0
                val change = i > 0 && !keepsTyres(path[i - 1].c, c)
                val age = if (i == 0) st.age else if (change) 0 else stints.last().startAge + stints.last().laps
                val times = DoubleArray(len) { k ->
                    m.predict(c, age + k, if (burn > 0) maxOf(0.0, load - burn * (k + 0.5)) else 0.0)
                }
                stints.add(Stint(c, len, age, load, add, change, times))
                val b = m.base.getValue(c)
                val d = m.deg.getValue(c)
                plus("base", b * len)
                plus("tyres", d * (len * age + len * (len - 1) / 2.0))
                plus("fuel weight", Py.sum(times) - b * len - d * (len * age + len * (len - 1) / 2.0))
                if (i > 0) {
                    plus("pit lane", r.pitLossS)
                    plus("refuelling", if (burn > 0) add / r.refuelRate else 0.0)
                    plus("tyre changes", if (change) r.tyreChangeS else 0.0)
                    plus("cold tyres", if (change) m.outLapS else 0.0)
                }
            }
            return Strategy(stints, stints.sumOf { it.laps }, Py.sum(bd.values.toDoubleArray()), stints.size - 1, bd)
        }
    }

    private fun validate(model: Model, rules: Rules, state: State): String {
        if (model.compounds.isEmpty()) return "No clean race laps to plan from. Record a race first."
        if (rules.laps <= 0 && rules.minutes <= 0) return "Set the race length in laps or minutes."
        val missing = rules.required.filter { it !in model.compounds && it !in state.used }
        if (missing.isNotEmpty()) return "No recorded laps on ${missing.joinToString(", ")}: drive some first, I won't guess the pace."
        if (state.compound != null && state.compound !in model.compounds) return "No recorded laps on ${state.compound}."
        if (rules.refuelRate <= 0) return "Refuel rate must be above zero."
        if (model.compounds.size > 8 || rules.required.size > 8) return "At most eight compounds."
        if (model.fuelPerLap > 0 && model.fuelPerLap * (1 + rules.reserveLaps) > rules.capacity)
            return "One lap needs more fuel than the tank holds."
        return ""
    }

    private class Finish(val laps: Int, val time: Double, val s: Int, val n: Int, val ci: Int, val mask: Int)

    private fun finishers(search: Search, smax: Int): List<Finish> {
        val rules = search.r
        val limit = rules.minutes * 60.0 - search.st.elapsedS
        val mask = search.fullMask
        val out = ArrayList<Finish>()
        for (s in search.needStops..smax) {
            val mins = DoubleArray(search.n + 1) { k ->
                var v = Double.POSITIVE_INFINITY
                for (ci in 0 until search.nc) v = minOf(v, search.best[search.at(k, ci, mask, s)])
                v
            }
            var k = search.n
            if (rules.laps <= 0) {
                k = 0
                for (j in 1..search.n) if (mins[j] < Double.POSITIVE_INFINITY && mins[j] - mins[j] / j < limit) k = j
            }
            if (k < 1 || mins[k] == Double.POSITIVE_INFINITY) continue
            val ci = (0 until search.nc).first { search.best[search.at(k, it, mask, s)] == mins[k] }
            out.add(Finish(k, mins[k], s, k, ci, mask))
        }
        return out
    }

    private fun times(s: Strategy, model: Model): (Map<String, Double>) -> Double {
        val laps = LinkedHashMap<String, Double>()
        val ages = LinkedHashMap<String, Double>()
        for (c in model.compounds) { laps[c] = 0.0; ages[c] = 0.0 }
        var fuel = 0.0
        for (st in s.stints) {
            val len = st.laps
            laps[st.compound] = laps.getValue(st.compound) + len
            ages[st.compound] = ages.getValue(st.compound) + (len * st.startAge + len * (len - 1) / 2.0)
            if (model.fuelPerLap > 0) fuel += len * st.fuelLoad - model.fuelPerLap * len * len / 2.0
        }
        val b = s.breakdown
        val pits = b.getValue("pit lane") + b.getValue("refuelling") + b.getValue("tyre changes") + b.getValue("cold tyres")
        return { params ->
            var t = 0.0
            for (c in model.compounds) {
                t += (params["base:$c"] ?: model.base.getValue(c)) * laps.getValue(c)
                t += maxOf(0.0, params["deg:$c"] ?: model.deg.getValue(c)) * ages.getValue(c)
            }
            t + maxOf(0.0, params["fuel"] ?: model.fuelCoef) * fuel + pits
        }
    }

    private fun cholesky(a: Array<DoubleArray>): Array<DoubleArray> {
        val n = a.size
        val low = Array(n) { DoubleArray(n) }
        for (i in 0 until n) for (j in 0..i) {
            val v = a[i][j] - Py.sum(j) { low[i][it] * low[j][it] }
            low[i][j] = if (i == j) Math.sqrt(maxOf(v, 0.0)) else if (low[j][j] > 1e-12) v / low[j][j] else 0.0
        }
        return low
    }

    fun winProbabilities(strategies: List<Strategy>, model: Model, seed: Long = SEED, sims: Int = SIMS): DoubleArray {
        if (strategies.size < 2) return DoubleArray(strategies.size) { 1.0 }
        val rng = Rng(seed)
        val low = cholesky(model.cov)
        val mean = model.names.map { name ->
            when {
                name.startsWith("base:") -> model.base.getValue(name.substring(5))
                name.startsWith("deg:") -> model.deg.getValue(name.substring(4))
                else -> model.fuelCoef
            }
        }
        val most = strategies.maxOf { it.laps }
        val wins = IntArray(strategies.size)
        val k = model.names.size
        val terms = strategies.map { times(it, model) }
        val params = HashMap<String, Double>()
        repeat(sims) {
            val z = DoubleArray(k) { rng.normal() }
            for ((i, name) in model.names.withIndex()) params[name] = mean[i] + Py.sum(i + 1) { low[i][it] * z[it] }
            var bestScore = Double.POSITIVE_INFINITY
            var winner = 0
            for ((i, s) in strategies.withIndex()) {
                val t = terms[i](params)
                val lap = t / s.laps
                val score = t + model.sigma * Math.sqrt(s.laps.toDouble()) * rng.normal() + (most - s.laps) * lap * 10.0
                if (score < bestScore) { bestScore = score; winner = i }
            }
            wins[winner]++
        }
        return DoubleArray(strategies.size) { wins[it].toDouble() / sims }
    }

    private fun explain(strategies: List<Strategy>): String {
        if (strategies.isEmpty()) return ""
        val a = strategies[0]
        if (strategies.size == 1) return "Only one way to run this race within the rules."
        val b = strategies[1]
        if (a.laps != b.laps) return "It completes ${a.laps - b.laps} more lap(s) than the next best."
        val diffs = a.breakdown.keys.map { (b.breakdown.getValue(it) - a.breakdown.getValue(it)) to it }
            .sortedByDescending { Math.abs(it.first) }
        val gains = diffs.filter { it.first > 0.05 }.map { "${Py.fx(it.first, 1)}s on ${it.second}" }.take(2)
        val costs = diffs.filter { it.first < -0.05 }.map { "${Py.fx(-it.first, 1)}s on ${it.second}" }.take(1)
        var text = "${Py.fx(b.totalS - a.totalS, 1)}s quicker than ${b.label()}"
        if (gains.isNotEmpty()) text += ": saves " + gains.joinToString(" and ")
        if (costs.isNotEmpty()) text += ", gives back ${costs[0]}"
        return "$text."
    }

    private const val NO_LEGAL = "No legal strategy: check the fuel, stops and required compounds."

    fun plan(model: Model, rules: Rules, state: State = State(), top: Int = 3, sims: Int = SIMS): Plan {
        val bad = validate(model, rules, state)
        if (bad.isNotEmpty()) return Plan(false, bad)
        val maxLaps: Int
        if (rules.laps > 0) maxLaps = rules.laps else {
            val left = rules.minutes * 60.0 - state.elapsedS
            if (left <= 0) return Plan(false, "The clock has run out: this is the last lap.")
            maxLaps = (left / maxOf(1.0, model.base.values.min())).toInt() + 2
        }
        if (maxLaps > 3000) return Plan(false, "Race is too long to plan (over 3000 laps).")
        val search = Search(model, rules, state, maxLaps)
        val need = search.needStops
        if (need > maxLaps - 1) return Plan(false, "More mandatory stops than laps.")

        search.run(need, exact = false)
        var ci = -1
        var low = Double.POSITIVE_INFINITY
        for (i in 0 until search.nc) {
            val v = search.best[search.at(maxLaps, i, search.fullMask, need)]
            if (v < low) { low = v; ci = i }
        }
        if (ci < 0) return Plan(false, NO_LEGAL)
        val optStops = search.trace(maxLaps, ci, search.fullMask, need).size - 1

        val smax = maxOf(optStops, need) + EXTRA_STOPS
        search.run(smax, exact = true)
        val found = finishers(search, smax)
        if (found.isEmpty()) return Plan(false, NO_LEGAL)
        val ranked = found.sortedWith(compareBy<Finish> { -it.laps }.thenBy { it.time }.thenBy { it.s })
        val strategies = ArrayList<Strategy>()
        val seen = HashSet<String>()
        val pointless = model.fuelPerLap <= 0 && model.deg.values.all { it == 0.0 }
        for (f in ranked) {
            val s = search.build(search.trace(f.n, f.ci, f.mask, f.s))
            val sig = s.label()
            if (sig in seen || (pointless && strategies.isNotEmpty() && s.stops > need)) continue
            seen.add(sig)
            strategies.add(s)
            if (strategies.size == top) break
        }
        val odds = if (sims > 0) winProbabilities(strategies, model, sims = sims) else DoubleArray(strategies.size)
        for ((i, s) in strategies.withIndex()) s.winProb = odds[i]
        var conf = model.confidence()
        val notes = ArrayList(model.notes)
        val beyond = strategies[0].stints.any {
            it.startAge + it.laps - 1 > model.maxAge.getValue(it.compound) && model.deg.getValue(it.compound) > 0
        }
        if (beyond) {
            conf = "low"
            notes.add("Some stints run longer than any tyre stint recorded so far.")
        }
        return Plan(true, "", strategies, explain(strategies), conf, notes)
    }
}
