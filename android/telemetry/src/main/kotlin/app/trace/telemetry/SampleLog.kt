package app.trace.telemetry

import org.json.JSONArray
import org.json.JSONObject
import java.io.Writer

/**
 * core/samplelog.py: recorded samples held as packed 32-bit numbers instead of one map per sample.
 *
 * A sample map costs about 5 KB here, so an hour at 60 Hz would not fit in a phone's heap. Packed it is about 0.3 KB.
 * It still reads as a List of maps and every value comes back equal; a sample that can't be packed exactly is kept as it was.
 */
class SampleLog : AbstractList<Map<String, Any?>>(), RandomAccess {
    private enum class Kind { NUM, INT, BOOL, TEXT, LIST }

    private class Schema(first: Map<String, Any?>) {
        val keys = first.keys.toTypedArray()
        val kinds = Array(keys.size) { kindOf(first[keys[it]]) }
        val sizes = IntArray(keys.size) { if (kinds[it] == Kind.LIST) (first[keys[it]] as List<*>).size else 1 }
        val at = IntArray(keys.size)
        val index = HashMap<String, Int>(keys.size * 2)
        val width: Int
        init { var w = 0; for (i in keys.indices) { at[i] = w; w += sizes[i]; index[keys[i]] = i }; width = w }
    }
    private class Block(val start: Int, val schema: Schema?) {
        var cells = IntArray(0); var rows = 0
        val raw = ArrayList<Map<String, Any?>>()
    }

    private val blocks = ArrayList<Block>()
    private val schemas = ArrayList<Schema>()
    private val texts = ArrayList<String>()
    private val codes = HashMap<String, Int>()
    private var row = IntArray(0)
    override var size = 0; private set

    // ── writing ───────────────────────────────────────────────────────────────
    private fun pack(s: Schema, m: Map<String, Any?>): Boolean {
        if (m.size != s.keys.size) return false
        if (row.size < s.width) row = IntArray(s.width)
        var i = 0
        for ((k, v) in m) {
            if (k != s.keys[i]) return false
            val at = s.at[i]
            when (s.kinds[i]) {
                Kind.NUM -> {
                    if (v !is Double) return false
                    val n = Math.rint(v * SCALE)
                    if (!(n >= -MAX && n <= MAX) || n / SCALE != v) return false          // also catches NaN and infinity
                    row[at] = n.toInt()
                }
                Kind.INT -> row[at] = v as? Int ?: return false
                Kind.BOOL -> row[at] = if (v as? Boolean ?: return false) 1 else 0
                Kind.TEXT -> { val t = v as? String ?: return false; row[at] = codes.getOrPut(t) { texts.add(t); texts.size - 1 } }
                Kind.LIST -> {
                    val l = v as? List<*> ?: return false
                    if (l.size != s.sizes[i]) return false
                    for (j in l.indices) { val x = l[j] as? Double ?: return false; val f = x.toFloat(); if (f.toDouble() != x) return false; row[at + j] = f.toRawBits() }
                }
            }
            i++
        }
        return true
    }

    fun add(m: Map<String, Any?>) {
        var b = blocks.lastOrNull()
        if (b != null && b.schema == null && b.raw.size < RAW_BLOCK) { b.raw.add(LinkedHashMap(m)); size++; return }
        var s = b?.schema
        if (s == null || !pack(s, m)) {
            s = schemas.firstOrNull { pack(it, m) } ?: try { Schema(m).takeIf { it.width > 0 && pack(it, m) }?.also { if (schemas.size < 8) schemas.add(it) } } catch (_: IllegalArgumentException) { null }
            if (s == null) { blocks.add(Block(size, null).also { it.raw.add(LinkedHashMap(m)) }); size++; return }
            b = null
        }
        if (b == null || b.rows >= BLOCK) { b = Block(size, s); blocks.add(b) }
        val at = b.rows * s.width
        if (at + s.width > b.cells.size) b.cells = b.cells.copyOf(minOf(BLOCK, maxOf(2, b.rows * 2)) * s.width)
        System.arraycopy(row, 0, b.cells, at, s.width)
        b.rows++; size++
    }

    // ── reading ───────────────────────────────────────────────────────────────
    override fun get(index: Int): Map<String, Any?> {
        if (index < 0 || index >= size) throw IndexOutOfBoundsException("sample $index of $size")
        var lo = 0; var hi = blocks.size - 1
        while (lo < hi) { val mid = (lo + hi + 1) ushr 1; if (blocks[mid].start <= index) lo = mid else hi = mid - 1 }
        val b = blocks[lo]
        return if (b.schema == null) b.raw[index - b.start] else Row(b.schema, b.cells, (index - b.start) * b.schema.width)
    }

    private inner class Row(val s: Schema, val cells: IntArray, val base: Int) : AbstractMap<String, Any?>() {
        fun value(i: Int): Any = when (s.kinds[i]) {
            Kind.NUM -> cells[base + s.at[i]] / SCALE
            Kind.INT -> cells[base + s.at[i]]
            Kind.BOOL -> cells[base + s.at[i]] != 0
            Kind.TEXT -> texts[cells[base + s.at[i]]]
            Kind.LIST -> List(s.sizes[i]) { Float.fromBits(cells[base + s.at[i] + it]).toDouble() }
        }
        override fun get(key: String): Any? = s.index[key]?.let { value(it) }
        override fun containsKey(key: String) = s.index.containsKey(key)
        override val size get() = s.keys.size
        override val entries: Set<Map.Entry<String, Any?>> get() = LinkedHashMap<String, Any?>(s.keys.size * 2).also { m -> for (i in s.keys.indices) m[s.keys[i]] = value(i) }.entries
        fun write(w: Appendable) {
            w.append('{')
            for (i in s.keys.indices) {
                if (i > 0) w.append(',')
                w.append('"').append(s.keys[i]).append("\":"); json(value(i), w)
            }
            w.append('}')
        }
    }

    companion object {
        private const val SCALE = 10000.0
        private const val MAX = 2147483647.0
        private const val BLOCK = 2048       // rows per block: growing never copies the whole recording
        private const val RAW_BLOCK = 64     // samples kept as maps before packing is tried again

        private fun kindOf(v: Any?) = when (v) { is Double -> Kind.NUM; is Int -> Kind.INT; is Boolean -> Kind.BOOL; is String -> Kind.TEXT; is List<*> -> Kind.LIST; else -> throw IllegalArgumentException() }

        private fun json(v: Any?, w: Appendable) {
            when (v) {
                null -> w.append("null")
                is Number -> w.append(JSONObject.numberToString(v))
                is Boolean -> w.append(v.toString())
                is String -> w.append(JSONObject.quote(v))
                is List<*> -> { w.append('['); v.forEachIndexed { i, x -> if (i > 0) w.append(','); json(x, w) }; w.append(']') }
                is Map<*, *> -> { w.append('{'); var i = 0; for ((k, x) in v) { if (i++ > 0) w.append(','); w.append(JSONObject.quote(k as String)).append(':'); json(x, w) }; w.append('}') }
                is JSONObject, is JSONArray -> w.append(v.toString())
                else -> w.append(JSONObject.quote(v.toString()))
            }
        }

        /** [meta] with [samples] added, written one sample at a time: a race is never built up in memory a second time. */
        fun write(w: Writer, meta: JSONObject, samples: List<Map<String, Any?>>) {
            val head = meta.toString()
            w.write(head, 0, head.length - 1)
            w.write(if (head.length > 2) ",\"samples\":[" else "\"samples\":[")
            for (i in samples.indices) {
                if (i > 0) w.write(",")
                val s = samples[i]
                if (s is Row) s.write(w) else json(s, w)
            }
            w.write("]}")
        }
    }
}
