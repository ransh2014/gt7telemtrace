package app.trace.telemetry.raceeng

/** Numbers the way the engineer says them (live.py). */
object Say {
    /** 91.24 -> "1 31.2", which a voice reads as one thirty-one point two. */
    fun lapWords(s: Double): String {
        val n = Math.floor(s * 10 + 0.5).toInt()
        val r = n % 600
        return if (n >= 600) "${n / 600} ${(r / 10).toString().padStart(2, '0')}.${r % 10}" else "${r / 10}.${r % 10}"
    }

    fun tenths(s: Double): String {
        val n = maxOf(1, Math.rint(s * 10).toInt())
        if (n >= 10) return "${Py.fx(s, 1)} seconds"
        return if (n == 1) "a tenth" else "$n tenths"
    }

    fun lapsWords(nums: List<Int>): String =
        if (nums.size == 1) "lap ${nums[0]}" else "laps " + nums.dropLast(1).joinToString(", ") + " and ${nums.last()}"
}
