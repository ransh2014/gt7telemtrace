package app.trace.telemetry

import org.json.JSONArray
import org.json.JSONObject
import java.io.File

/** Small JSON files TRACE keeps for itself: written whole or not at all, and a broken one just starts again. */
internal fun writeWhole(f: File, text: String) {
    f.parentFile?.mkdirs()
    val tmp = File(f.path + ".part")
    tmp.writeText(text)
    if (!tmp.renameTo(f)) { f.delete(); if (!tmp.renameTo(f)) throw java.io.IOException("couldn't replace ${f.name}") }
}

internal fun raceFiles(folder: File): List<File> =
    folder.listFiles().orEmpty().filter { it.isDirectory }.flatMap { d -> File(d, "races").listFiles().orEmpty().filter { it.name.startsWith("race_") && it.extension == "json" } }.sortedBy { it.path }

internal fun raceName(f: File) = "${f.parentFile?.parentFile?.name}/${f.name}"

/** Reads every race file it hasn't seen before and keeps the answers in [store]. */
internal fun readOnce(folder: File, store: File, read: (File) -> JSONObject): JSONObject {
    val seen = try { JSONObject(store.readText()) } catch (_: Exception) { JSONObject() }
    var new = false
    for (f in raceFiles(folder)) if (!seen.has(raceName(f))) { seen.put(raceName(f), read(f)); new = true }
    if (new) try { writeWhole(store, seen.toString()) } catch (_: Exception) {}      // read again next time
    return seen
}

/** JSON objects and arrays as plain maps and lists. */
fun plain(v: Any?): Any? = when (v) {
    null, JSONObject.NULL -> null
    is JSONObject -> v.keys().asSequence().associateWith { plain(v.get(it)) }
    is JSONArray -> List(v.length()) { plain(v.get(it)) }
    else -> v
}
