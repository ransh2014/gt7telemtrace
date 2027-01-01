package app.trace.telemetry.raceeng

/** raceeng/rng.py: SplitMix64 + Box-Muller, the same stream in both languages. */
class Rng(seed: Long) {
    private var s = seed
    private var spare: Double? = null

    fun uniform(): Double {
        s += -0x61c8864680b583ebL
        var z = s
        z = (z xor (z ushr 30)) * -0x40a7b892e31b1a47L
        z = (z xor (z ushr 27)) * -0x6b2fb644ecceee15L
        z = z xor (z ushr 31)
        return (z ushr 11).toDouble() / 9007199254740992.0
    }

    fun normal(): Double {
        spare?.let { spare = null; return it }
        val u = 1.0 - uniform()
        val v = uniform()
        val r = Math.sqrt(-2.0 * Math.log(u))
        spare = r * Math.sin(2.0 * Math.PI * v)
        return r * Math.cos(2.0 * Math.PI * v)
    }
}
