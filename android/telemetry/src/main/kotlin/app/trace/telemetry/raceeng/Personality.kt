package app.trace.telemetry.raceeng

/** raceeng/personality.py: chill, hype or strict, plus your own lines on top. The facts stay the same. */
object Personality {
    val NAMES = listOf("standard", "chill", "hype", "strict")
    private const val MAX_CHARS = 200

    /** The {names} in a line, or null if it can't be used. */
    fun fields(line: String): Set<String>? {
        val out = LinkedHashSet<String>()
        var i = 0
        while (i < line.length) {
            when (line[i]) {
                '{' -> if (i + 1 < line.length && line[i + 1] == '{') i++ else {
                    val end = line.indexOf('}', i)
                    if (end < 0) return null
                    val name = line.substring(i + 1, end)
                    if (name.any { it == '{' || it == ':' || it == '!' }) return null
                    out.add(name)
                    i = end
                }
                '}' -> if (i + 1 < line.length && line[i + 1] == '}') i++ else return null
            }
            i++
        }
        return out
    }

    fun original(key: String): List<String> = EXTRA_PHRASES[key] ?: PHRASES.getValue(key)
    fun allowed(key: String): Set<String> = original(key).flatMap { fields(it).orEmpty() }.toSortedSet()

    /** Why a line can't be used, or "". */
    fun problem(key: String, line: String): String {
        val got = fields(line) ?: return "Check the { } brackets."
        val can = allowed(key)
        val extra = (got - can).minOrNull()
        if (extra != null) return "{$extra} isn't available here." +
            if (can.isNotEmpty()) " You can use ${can.joinToString(", ") { "{$it}" }}." else " This one has no numbers."
        return if (line.length <= MAX_CHARS) "" else "That's too long to say during a race."
    }

    /** Only the lines that will work; a situation with none left keeps the original. */
    fun usable(mine: Map<String, List<String>>): Map<String, List<String>> = mine.filterKeys { it in LINE_TITLES }
        .mapValues { (k, v) -> v.map { it.trim() }.filter { it.isNotEmpty() && problem(k, it).isEmpty() } }.filterValues { it.isNotEmpty() }

    /** (engineer's lines, extras' lines) for a personality with your own lines on top. */
    fun tables(name: String, mine: Map<String, List<String>> = emptyMap()): Pair<Map<String, List<String>>, Map<String, List<String>>> {
        val style = STYLES[name].orEmpty()
        val own = usable(mine)
        fun make(base: Map<String, List<String>>) = base.mapValues { (k, v) -> own[k] ?: style[k] ?: v }
        return make(PHRASES) to make(EXTRA_PHRASES)
    }
}
