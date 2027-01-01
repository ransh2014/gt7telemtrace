package app.trace.telemetry

import java.io.File
import java.io.OutputStream
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.zip.ZipEntry
import java.util.zip.ZipFile
import java.util.zip.ZipOutputStream

/** backup.py: names, when the automatic backup runs, how many are kept, and putting one back. The same zips as the PC's. */
object Backups {
    const val KEEP = 5            // automatic backups kept; the ones you make yourself are never deleted
    private const val DAY_MS = 24 * 3600 * 1000L
    private val NAME = Regex("laps_(backup|auto)_(\\d{8}-\\d{6})\\.zip$")
    private fun fmt() = SimpleDateFormat("yyyyMMdd-HHmmss", Locale.ROOT).apply { isLenient = false }

    class Made(val at: Long, val auto: Boolean, val name: String)

    fun name(auto: Boolean, at: Long = System.currentTimeMillis()) = "laps_${if (auto) "auto" else "backup"}_${fmt().format(Date(at))}.zip"

    /** The backups among these file names, newest first. */
    fun list(names: List<String>): List<Made> = names.mapNotNull { n ->
        val m = NAME.find(n) ?: return@mapNotNull null
        try { Made(fmt().parse(m.groupValues[2])!!.time, m.groupValues[1] == "auto", n) } catch (_: Exception) { null }
    }.sortedByDescending { it.at }

    private fun files(laps: File) = if (laps.isDirectory) laps.walkTopDown().filter { it.isFile && !it.relativeTo(laps).path.startsWith("backups") }.toList() else emptyList()

    /** Is it time for the automatic one? Never when it is off or no lap was added since the last one. */
    fun due(days: Int, laps: File, have: List<Made>, now: Long = System.currentTimeMillis()): Boolean {
        if (days <= 0) return false
        if (have.isNotEmpty() && now - have[0].at < days * DAY_MS) return false
        val newest = files(laps).maxOfOrNull { it.lastModified() } ?: return false
        return have.isEmpty() || newest > have[0].at + 1000      // names hold whole seconds
    }

    /** Automatic ones past the last [KEEP]. */
    fun old(have: List<Made>) = have.filter { it.auto }.drop(KEEP)

    /** Zips the laps folder. Returns the file count; 0 = nothing to back up. */
    fun write(laps: File, out: OutputStream): Int {
        val all = files(laps)
        if (all.isEmpty()) return 0
        ZipOutputStream(out).use { z ->
            for (f in all) {
                z.putNextEntry(ZipEntry(f.relativeTo(laps).path.replace(File.separatorChar, '/')))
                f.inputStream().use { it.copyTo(z) }
                z.closeEntry()
            }
        }
        return all.size
    }

    class Count(var added: Int = 0, var kept: Int = 0, var failed: Int = 0)

    /** Copies laps out of a backup. Files already there are never touched. Throws IllegalArgumentException if it isn't a backup. */
    fun restore(zip: File, laps: File): Count {
        val zf = try { ZipFile(zip) } catch (e: Exception) { throw IllegalArgumentException("Couldn't open that backup: ${e.message}") }
        zf.use {
            val all = zf.entries().asSequence().filter { !it.isDirectory }.toList()
            require(all.any { it.name.lowercase().endsWith(".json") }) { "That zip has no TRACE laps in it." }
            val root = laps.canonicalFile
            val n = Count()
            for (e in all) {
                val rel = e.name.replace('\\', '/')
                val dest = File(laps, rel)
                if (rel.startsWith("/") || ':' in rel || ".." in rel.split('/') || !dest.canonicalPath.startsWith(root.path + File.separator)) { n.failed++; continue }   // never write outside the laps folder
                if (dest.exists()) { n.kept++; continue }
                val part = File(dest.path + ".part")
                try {
                    dest.parentFile?.mkdirs()
                    zf.getInputStream(e).use { i -> part.outputStream().use { o -> i.copyTo(o) } }
                    if (!part.renameTo(dest)) throw java.io.IOException("rename")
                    n.added++
                } catch (_: Exception) { n.failed++; part.delete() }
            }
            return n
        }
    }

    fun describe(n: Count): String {
        fun files(k: Int) = "$k file${if (k == 1) "" else "s"}"
        var text = if (n.added > 0) "Put back ${files(n.added)}." else "Nothing was missing, so nothing was put back."
        if (n.kept > 0) text += " ${files(n.kept)} you already had stayed as they were."
        if (n.failed > 0) text += " ${files(n.failed)} couldn't be put back."
        return text
    }
}
