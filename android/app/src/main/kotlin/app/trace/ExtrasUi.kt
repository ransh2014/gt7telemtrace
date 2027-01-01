package app.trace

import android.app.Activity
import android.content.ContentValues
import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.net.Uri
import android.os.Build
import android.os.Environment
import android.os.Handler
import android.os.Looper
import android.provider.MediaStore
import android.view.PixelCopy
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import app.trace.telemetry.LapBook
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/** extras_ui.py: units, the shift beep, the new best sound and today's goal. Every change counts straight away. */
@Composable
fun MorePage(c: LiveController, onBack: () -> Unit) {
    val a = AP.Dark
    var note by remember { mutableStateOf("") }
    val pick = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { u: Uri? -> if (u != null) note = if (c.onBestFile(u)) "" else "Couldn't open that sound." }
    Page(a, "MORE", onBack) {
        Head(a, "UNITS")
        Tick(a, "Show mph and °F", c.imperial) { c.onImperial(it) }
        Say(a, "Your recordings stay the same either way.", a.prp, 13)
        Head(a, "SHIFT BEEP")
        Tick(a, "Beep when it's time to change gear", c.shiftOn) { c.onShift(it) }
        if (c.car.isBlank()) Say(a, "Get in a car to set its rpm.", a.prp, 13)
        else {
            var rpm by remember(c.car) { mutableStateOf(c.shiftRpm(c.car).let { if (it > 0) "$it" else "" }) }
            Say(a, "Rpm to beep at in the ${c.car}")
            Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                Field(a, rpm, "GT7's own shift light", Modifier.weight(1f)) { t -> rpm = t.filter { it.isDigit() }.take(5); val n = rpm.toIntOrNull() ?: 0; if (n == 0 || n >= 1000) c.setShiftRpm(c.car, n) }
                TBtn(a, "TEST", Modifier.width(80.dp)) { c.alerts.shiftBeep() }
            }
        }
        Say(a, "Leave it empty to use GT7's own shift light. Each car keeps its own number.", a.prp, 13)
        Head(a, "NEW BEST LAP")
        Choices(a, listOf("OFF" to "off", "CHEER" to "cheer", "MY OWN" to "file"), c.bestSound) { if (it == "file") pick.launch(arrayOf("audio/*")) else { c.onBestSound(it); note = "" } }
        TBtn(a, "TEST", Modifier.fillMaxWidth()) { note = if (c.bestSound == "off") "It's off. Pick one of the other two to hear it." else ""; c.playBest { note = "This phone couldn't play that file." } }
        Say(a, note.ifEmpty { if (c.bestSound == "file") "Plays your sound. Tap MY OWN again to change it." else "Plays when a lap you save beats your best in that car on that track." }, a.prp, 13)
        Head(a, "TODAY'S GOAL")
        var goal by remember { mutableStateOf(if (c.goal > 0) "${c.goal}" else "") }
        Field(a, goal, "laps to drive today", Modifier.fillMaxWidth()) { t -> goal = t.filter { it.isDigit() }.take(3); c.onGoal(goal.toIntOrNull() ?: 0) }
        Tick(a, "Only count laps that stayed on the road", c.goalClean) { c.onGoalClean(it) }
        Say(a, "Laps you save with Record Lap or AUTO LAP count. Leave it empty for no goal.", a.prp, 13)
        Head(a, "RECORD A REPLAY")
        Tick(a, "I'm watching a replay", c.replayOn) { c.onReplay(it) }
        Say(a, "Tick this, then play a GT7 replay, such as the fastest one on a time trial board. Its laps go in the track's replays folder, to load as lap B. They never count as yours. It switches off when you close the app.", a.prp, 13)
        Tick(a, "Call it like a TV commentator", c.commentatorOn) { c.onCommentator(it) }
        Say(a, "Talks you through a replay while the box above is ticked. Needs VOICE ALERTS on.", a.prp, 13)
    }
}

/** What is waiting to be really deleted, with a way back. */
@Composable
fun DeletedLaps(a: AP, book: LapBook, onChange: () -> Unit, onDismiss: () -> Unit) {
    var tick by remember { mutableStateOf(0) }
    var note by remember { mutableStateOf("") }
    val rows = remember(tick) { book.purge(); book.deleted() }
    Dialog(onDismissRequest = onDismiss) {
        Column(Modifier.fillMaxWidth().heightIn(max = 520.dp).background(a.bg).padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Title(a, "Deleted laps", size = 18)
            Say(a, "They wait here for ${LapBook.KEEP_DAYS} days, then they're gone for good.", a.prp, 13)
            if (rows.isEmpty()) Say(a, "Nothing deleted.")
            LazyColumn(Modifier.weight(1f, fill = false)) {
                items(rows) { r ->
                    Row(Modifier.fillMaxWidth().padding(vertical = 6.dp), verticalAlignment = Alignment.CenterVertically) {
                        Column(Modifier.weight(1f)) { Say(a, r.label, size = 13); Lbl(a, "${r.days} day${if (r.days != 1) "s" else ""} left", a.prp, 11) }
                        TBtn(a, "PUT BACK") { note = try { book.restore(r.slot); "It's back in your laps." } catch (e: Exception) { e.message ?: "Couldn't put it back." }; tick++; onChange() }
                    }
                }
            }
            if (note.isNotEmpty()) Say(a, note, a.grn, 13)
            TBtn(a, "Close", Modifier.fillMaxWidth(), onClick = onDismiss)
        }
    }
}

/** screenshot.py: a picture of what is on the screen, saved with your photos. LiveScreen hides the address, the settings and the log first. */
object Screenshot {
    fun take(activity: Activity, done: (String) -> Unit) {
        val view = activity.window.decorView
        if (view.width == 0 || view.height == 0) { done("Couldn't take the picture."); return }
        val bmp = Bitmap.createBitmap(view.width, view.height, Bitmap.Config.ARGB_8888)
        PixelCopy.request(activity.window, bmp, { ok -> done(if (ok != PixelCopy.SUCCESS) "Couldn't take the picture." else save(activity, bmp)) }, Handler(Looper.getMainLooper()))
    }

    private fun save(ctx: Context, bmp: Bitmap): String = try {
        val name = "TRACE_${SimpleDateFormat("yyyyMMdd_HHmmss", Locale.ROOT).format(Date())}.png"
        if (Build.VERSION.SDK_INT >= 29) {
            val v = ContentValues()
            v.put(MediaStore.MediaColumns.DISPLAY_NAME, name); v.put(MediaStore.MediaColumns.MIME_TYPE, "image/png"); v.put(MediaStore.MediaColumns.RELATIVE_PATH, "Pictures/TRACE")
            val u = ctx.contentResolver.insert(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, v)!!
            ctx.contentResolver.openOutputStream(u)!!.use { bmp.compress(Bitmap.CompressFormat.PNG, 100, it) }
            "Picture saved: Pictures/TRACE/$name"
        } else {                                            // older Android would need a storage permission for the gallery
            val f = File(ctx.getExternalFilesDir(Environment.DIRECTORY_PICTURES), name)
            f.outputStream().use { bmp.compress(Bitmap.CompressFormat.PNG, 100, it) }
            "Picture saved: ${f.path}"
        }
    } catch (e: Exception) { "Couldn't save the picture: ${e.message}" }
}
