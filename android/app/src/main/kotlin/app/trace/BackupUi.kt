package app.trace

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.provider.DocumentsContract
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import app.trace.telemetry.Backups
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/**
 * backup.py on the phone: where backups go, when the automatic one runs, and putting one back. The folder is picked in Android's
 * own file picker, which also shows cloud apps that offer folders. TRACE itself uploads nothing.
 */
class BackupPlace(private val ctx: Context, private val laps: File) {
    private val prefs = ctx.getSharedPreferences("trace", Context.MODE_PRIVATE)
    private val own = File(laps.parentFile ?: laps, "backups")
    private val cr get() = ctx.contentResolver

    var tree: Uri?
        get() = prefs.getString("backup_tree", null)?.let { Uri.parse(it) }
        set(u) {
            if (u != null) cr.takePersistableUriPermission(u, Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_GRANT_WRITE_URI_PERMISSION)
            prefs.edit().putString("backup_tree", u?.toString()).apply()
        }
    var everyDays: Int
        get() = prefs.getInt("backup_every", 0)
        set(v) = prefs.edit().putInt("backup_every", v).apply()

    private fun top(u: Uri) = DocumentsContract.buildDocumentUriUsingTree(u, DocumentsContract.getTreeDocumentId(u))

    /** File name to document, for what is in the picked folder. */
    private fun docs(u: Uri): Map<String, Uri> {
        val out = LinkedHashMap<String, Uri>()
        val kids = DocumentsContract.buildChildDocumentsUriUsingTree(u, DocumentsContract.getTreeDocumentId(u))
        cr.query(kids, arrayOf(DocumentsContract.Document.COLUMN_DOCUMENT_ID, DocumentsContract.Document.COLUMN_DISPLAY_NAME), null, null, null)?.use { c ->
            while (c.moveToNext()) out[c.getString(1) ?: continue] = DocumentsContract.buildDocumentUriUsingTree(u, c.getString(0))
        }
        return out
    }

    fun words(): String {
        val u = tree ?: return "This phone, inside TRACE. Removing the app removes them too."
        return try {
            cr.query(top(u), arrayOf(DocumentsContract.Document.COLUMN_DISPLAY_NAME), null, null, null)?.use { if (it.moveToFirst()) it.getString(0) else null } ?: "The folder you picked"
        } catch (_: Exception) { "Can't reach that folder any more. Pick it again." }
    }

    fun made(): List<Backups.Made> = try { Backups.list(tree?.let { docs(it).keys.toList() } ?: own.list().orEmpty().toList()) } catch (_: Exception) { emptyList() }

    /** Writes one backup and returns its name, or null when there are no laps. Throws when the folder can't be written. */
    fun make(auto: Boolean): String? {
        if (!Exports.hasLaps(laps)) return null
        val name = Backups.name(auto)
        val u = tree
        if (u == null) {
            own.mkdirs()
            val part = File(own, "$name.part")
            part.outputStream().use { Backups.write(laps, it) }
            if (!part.renameTo(File(own, name))) throw java.io.IOException("couldn't write there")
        } else {
            val doc = DocumentsContract.createDocument(cr, top(u), "application/zip", name) ?: throw java.io.IOException("couldn't write there")
            try { cr.openOutputStream(doc)!!.use { Backups.write(laps, it) } }
            catch (e: Exception) { try { DocumentsContract.deleteDocument(cr, doc) } catch (_: Exception) {}; throw e }      // never leave half a backup
        }
        return name
    }

    /** The backup TRACE makes by itself when it opens, if it is switched on and due. Quiet: it must never get in the way. */
    fun auto() {
        try {
            if (everyDays <= 0) return
            if (tree.let { u -> u != null && cr.persistedUriPermissions.none { it.uri == u && it.isWritePermission } }) return
            if (!Backups.due(everyDays, laps, made()) || make(true) == null) return
            val docs = tree?.let { docs(it) }
            for (o in Backups.old(made())) if (docs == null) File(own, o.name).delete() else docs[o.name]?.let { DocumentsContract.deleteDocument(cr, it) }
        } catch (_: Exception) {}
    }

    fun putBack(zip: Uri): String {
        val copy = File(ctx.cacheDir, "restore.zip")
        try {
            cr.openInputStream(zip)!!.use { i -> copy.outputStream().use { i.copyTo(it) } }
            return Backups.describe(Backups.restore(copy, laps))
        } finally { copy.delete() }
    }
}

@Composable
fun BackupPage(a: AP, lapsDir: File, onBack: () -> Unit) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    val place = remember { BackupPlace(ctx, lapsDir) }
    var where by remember { mutableStateOf("") }
    var every by remember { mutableStateOf(place.everyDays) }
    var status by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    suspend fun refresh(say: String? = null) {
        val (w, last) = withContext(Dispatchers.IO) { place.words() to place.made().firstOrNull() }
        where = w
        status = say ?: last?.let { "Last backup: ${SimpleDateFormat("dd MMM yyyy, HH:mm", Locale.ENGLISH).format(Date(it.at))}" } ?: "No backup here yet."
    }
    fun start(doing: String, work: () -> String) {
        if (busy) return
        busy = true; status = doing
        scope.launch { refresh(withContext(Dispatchers.IO) { try { work() } catch (e: Exception) { e.message ?: "That didn't work." } }); busy = false }
    }
    LaunchedEffect(Unit) { refresh() }
    val folder = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocumentTree()) { u: Uri? ->
        if (u != null) { try { place.tree = u } catch (_: Exception) {}; scope.launch { refresh() } }
    }
    val zip = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { u: Uri? -> if (u != null) start("Putting laps back...") { place.putBack(u) } }
    Page(a, "BACKUP LAPS", onBack) {
        Say(a, "Your laps go into one zip file. Put it in a folder that syncs to your cloud and you can get them back on a new phone or PC.", a.prp)
        Head(a, "SAVE TO")
        Say(a, where)
        Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
            TBtn(a, "CHOOSE FOLDER", Modifier.weight(1f)) { folder.launch(null) }
            TBtn(a, "THIS PHONE", Modifier.weight(1f)) { place.tree = null; scope.launch { refresh() } }
        }
        Head(a, "BACK UP BY ITSELF")
        Choices(a, listOf("OFF" to 0, "DAILY" to 1, "WEEKLY" to 7, "MONTHLY" to 30), every) { every = it; place.everyDays = it }
        Say(a, "Runs when TRACE opens, if you have new laps. Keeps the last ${Backups.KEEP}.", a.prp, 13)
        Head(a, "NOW")
        TBtn(a, "BACK UP NOW", Modifier.fillMaxWidth(), on = true) { start("Backing up...") { place.make(false)?.let { "Done. Saved $it." } ?: "No laps to back up yet." } }
        TBtn(a, "PUT A BACKUP BACK", Modifier.fillMaxWidth()) { zip.launch(arrayOf("application/zip", "application/octet-stream")) }
        Say(a, status, a.yel)
    }
}
