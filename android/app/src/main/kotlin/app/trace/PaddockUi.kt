package app.trace

import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.net.Uri
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.material3.Text
import app.trace.telemetry.*
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File
import java.time.LocalDate
import java.time.format.DateTimeFormatter
import java.util.Locale

private enum class Tab(val text: String) { SHEETS("CHEAT SHEETS"), CHASE("CHALLENGES"), WEEK("LAST WEEK"), SHAME("SHAME"), MONEY("MONEY"), COLOURS("COLOURS") }

/** Runs [work] off the screen's thread. null while it runs. */
@Composable
private fun <T> loaded(key: Any? = null, work: () -> T): Result<T>? {
    val got by produceState<Result<T>?>(null, key) { value = null; value = withContext(Dispatchers.IO) { runCatching(work) } }
    return got
}

/** Shows the wait, the error or the result. */
@Composable
private fun <T> ColumnScope.Show(a: AP, r: Result<T>?, wait: String = "Reading your laps...", show: @Composable ColumnScope.(T) -> Unit) {
    if (r == null) Say(a, wait, a.prp) else r.fold({ show(it) }, { Say(a, "That didn't work: ${it.message}", a.bad) })
}

/** Asks where to put a file, writes it there and says where it went. */
@Composable
private fun rememberSaver(mime: String, done: (Uri?, String) -> Unit): (String, ByteArray) -> Unit {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    var bytes by remember { mutableStateOf<ByteArray?>(null) }
    val pick = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument(mime)) { u: Uri? ->
        val b = bytes
        if (u != null && b != null) scope.launch {
            val err = withContext(Dispatchers.IO) { try { ctx.contentResolver.openOutputStream(u)!!.use { it.write(b) }; null } catch (e: Exception) { "Couldn't save it: ${e.message}" } }
            done(if (err == null) u else null, err ?: "Saved.")
        }
    }
    return { name, b -> bytes = b; pick.launch(name) }
}

private fun send(ctx: Context, u: Uri, mime: String) = try {
    ctx.startActivity(Intent.createChooser(Intent(Intent.ACTION_SEND).setType(mime).putExtra(Intent.EXTRA_STREAM, u).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION), null)); true
} catch (_: Exception) { false }

@Composable
private fun ColumnScope.Line(a: AP) = Box(Modifier.fillMaxWidth().height(1.dp).background(a.dim2))

/** paddock_ui.py: cheat sheets, challenges, last week, the hall of shame, credits per hour and your own colour. */
@Composable
fun PaddockPage(a: AP, live: LiveController, onBack: () -> Unit) {
    var tab by remember { mutableStateOf(Tab.SHEETS) }
    Page(a, "Paddock", onBack) {
        for (row in Tab.values().toList().chunked(3)) Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(4.dp)) {
            for (t in row) TBtn(a, t.text, Modifier.weight(1f), on = t == tab) { tab = t }
        }
        when (tab) {
            Tab.SHEETS -> Sheets(a, live.lapsDir)
            Tab.CHASE -> Challenges(a, live)
            Tab.WEEK -> Week(a, live.lapsDir)
            Tab.SHAME -> ShameTab(a, live.lapsDir)
            Tab.MONEY -> MoneyTab(a, live.lapsDir)
            Tab.COLOURS -> Colours(a, live)
        }
    }
}

// ── cheat sheets ──
@Composable
private fun ColumnScope.Sheets(a: AP, folder: File) {
    val ctx = LocalContext.current
    val rows = loaded { CheatSheet.sheets(LapIndex.scanAll(folder)) }
    var pick by remember { mutableStateOf<LapIndex.Record?>(null) }
    var note by remember { mutableStateOf("") }
    val pdf = rememberSaver("application/pdf") { _, s -> note = s }
    val png = rememberSaver("image/png") { _, s -> note = s }
    val now = pick
    if (now != null) {
        val page = loaded(now.path) { PaddockArt(ctx).let { it to it.sheet(CheatSheet.make(now.path)) } }
        TBtn(a, "‹ ALL SHEETS", Modifier.fillMaxWidth()) { pick = null; note = "" }
        Show(a, page, "Drawing the page...") { (art, bmp) ->
            val name = "${TraceUtil.sanitize(now.track)}_${TraceUtil.sanitize(now.car)}"
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                TBtn(a, "SAVE AS PDF", Modifier.weight(1f), on = true) { pdf("$name.pdf", art.pdf(bmp)) }
                TBtn(a, "SAVE AS PICTURE", Modifier.weight(1f)) { png("$name.png", PaddockArt.png(bmp)) }
            }
            if (note.isNotEmpty()) Say(a, note, a.grn, 13)
            Image(bmp.asImageBitmap(), "Cheat sheet for ${now.track}", Modifier.fillMaxWidth().aspectRatio(bmp.width.toFloat() / bmp.height), contentScale = ContentScale.Fit)
        }
        return
    }
    Say(a, "One page for each track and car, from your best lap there. Tap one.", a.prp)
    Show(a, rows) { list ->
        if (list.isEmpty()) Say(a, "No laps yet. Save one, and its track gets a page here.")
        for (r in list) {
            Row(Modifier.fillMaxWidth().clickable { pick = r }.padding(vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) { Say(a, r.track); Say(a, r.car, a.prp, 12) }
                Lbl(a, "${r.laps} lap${if (r.laps == 1) "" else "s"}", a.prp, 11)
            }
            Line(a)
        }
    }
}

// ── challenges ──
@Composable
private fun ColumnScope.Challenges(a: AP, live: LiveController) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    var tick by remember { mutableStateOf(0) }
    var sending by remember { mutableStateOf(false) }
    var note by remember { mutableStateOf("") }
    var bad by remember { mutableStateOf(false) }
    val open = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { u: Uri? ->
        if (u != null) scope.launch {
            val err = withContext(Dispatchers.IO) {
                try {
                    val raw = ctx.contentResolver.openInputStream(u)!!.use { s ->
                        val out = java.io.ByteArrayOutputStream(); val buf = ByteArray(65536)
                        while (out.size() <= Challenge.MAX_FILE) { val n = s.read(buf); if (n < 0) break; out.write(buf, 0, n) }
                        out.toByteArray()
                    }
                    Challenge.receive(raw, live.lapsDir); null
                } catch (e: Exception) { e.message ?: "Couldn't open that file." }
            }
            bad = err != null; note = err ?: "Got it. It's in the list."; tick++
        }
    }
    if (sending) return Send(a, live) { sending = false }
    val c = live.chase
    Say(a, if (c != null) "Chasing ${c.who}: ${LapMath.fmtTime(c.timeS)} at ${c.track}." else "Tap a lap to chase it. DELTA on the Dashboard then shows how far off it you are, every lap.")
    if (c != null) TBtn(a, "STOP CHASING", Modifier.fillMaxWidth()) { live.onChase(null) }
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(4.dp)) {
        TBtn(a, "SEND A CHALLENGE", Modifier.weight(1f), on = true) { sending = true; note = "" }
        TBtn(a, "OPEN A FRIEND'S", Modifier.weight(1f)) { open.launch(arrayOf("*/*")) }
    }
    if (note.isNotEmpty()) Say(a, note, if (bad) a.bad else a.grn, 13)
    Show(a, loaded(tick) { Challenge.targets(live.lapsDir) }, "Looking for laps to chase...") { rows ->
        if (rows.isEmpty()) Say(a, "Nothing to chase yet. Open a friend's file, or record a replay (Dashboard, MORE, \"I'm watching a replay\").", a.prp)
        for (t in rows) {
            Row(Modifier.fillMaxWidth().background(if (t.path == c?.path) a.pnl2 else a.bg).clickable { live.onChase(t) }.padding(vertical = 8.dp, horizontal = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) { Say(a, "${t.who}  ·  ${t.track}"); Say(a, t.car, a.prp, 12) }
                Lbl(a, LapMath.fmtTime(t.timeS), a.yel, 14, true)
            }
            Line(a)
        }
    }
}

/** Your best laps, a name, and one file to send. */
@Composable
private fun ColumnScope.Send(a: AP, live: LiveController, onBack: () -> Unit) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    var name by remember { mutableStateOf(Account.psn(ctx)) }
    var note by remember { mutableStateOf("") }
    var saved by remember { mutableStateOf<Uri?>(null) }
    val mime = "application/octet-stream"
    val save = rememberSaver(mime) { u, s -> saved = u; note = if (u != null) "Saved. Send it to your friend; they open it here in their TRACE." else s }
    TBtn(a, "‹ BACK", Modifier.fillMaxWidth(), onClick = onBack)
    Say(a, "Your name")
    Field(a, name, "shown to your friend", Modifier.fillMaxWidth()) { name = it.take(24) }
    Say(a, "The file holds the lap, the car, the track and this name. Nothing is uploaded.", a.prp, 13)
    if (note.isNotEmpty()) Say(a, note, if (saved != null) a.grn else a.bad, 13)
    saved?.let { u -> TBtn(a, "SEND IT NOW", Modifier.fillMaxWidth(), on = true) { if (!send(ctx, u, mime)) note = "No app here can send files." } }
    Say(a, "Which lap should they beat?")
    Show(a, loaded { CheatSheet.sheets(LapIndex.scanAll(live.lapsDir)) }) { rows ->
        if (rows.isEmpty()) Say(a, "No laps yet. Save one first.", a.prp)
        for (r in rows) {
            Row(Modifier.fillMaxWidth().clickable {
                scope.launch {
                    val got = withContext(Dispatchers.IO) { runCatching { Challenge.pack(r.path, name) } }
                    got.onSuccess { save("${TraceUtil.sanitize(r.track)}_${r.time.replace(':', '-')}${Challenge.EXT}", it) }.onFailure { saved = null; note = it.message ?: "Couldn't read that lap." }
                }
            }.padding(vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) { Say(a, r.track); Say(a, r.car, a.prp, 12) }
                Lbl(a, r.time, a.yel, 14, true)
            }
            Line(a)
        }
    }
}

// ── last week ──
@Composable
private fun ColumnScope.Week(a: AP, folder: File) {
    var back by remember { mutableStateOf(1L) }
    val start = Weekly.monday(LocalDate.now()).minusDays(7 * back)
    val day = DateTimeFormatter.ofPattern("d MMMM", Locale.ENGLISH)
    Title(a, "${start.format(day)} to ${start.plusDays(6).format(day)}" + if (back == 0L) "  (so far)" else "", size = 17)
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(4.dp)) {
        TBtn(a, "EARLIER", Modifier.weight(1f)) { back++ }
        TBtn(a, "LATER", Modifier.weight(1f), color = if (back > 0) a.fg else a.dim) { if (back > 0) back-- }
    }
    Show(a, loaded(back) { Weekly.recap(LapIndex.scanAll(folder), start) }) { r ->
        for ((i, text) in Weekly.lines(r).withIndex()) Say(a, text, if (i == 0) a.fg else a.prp, if (i == 0) 16 else 14)
        if (r.faster.isNotEmpty()) Head(a, "BESTS YOU BEAT")
        for (f in r.faster) {
            Row(Modifier.fillMaxWidth().padding(vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) { Say(a, f.track); Say(a, f.car, a.prp, 12) }
                Column(horizontalAlignment = Alignment.End) { Lbl(a, LapMath.fmtTime(f.timeS), a.fg, 13, true); Lbl(a, "${fixed(f.oldS!! - f.timeS, 3)} s quicker", a.grn, 11) }
            }
            Line(a)
        }
    }
}

// ── hall of shame ──
@Composable
private fun ColumnScope.ShameTab(a: AP, folder: File) {
    val s = loaded { Shame.summary(Shame.load(folder, File(folder.parentFile ?: folder, "shame.json"))) }
    Show(a, s, "Counting your mistakes. The first time takes a moment...") { r ->
        Title(a, Shame.verdict(r))
        if (r.total == 0) return@Show
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            for ((label, n) in listOf("SPINS" to r.spin, "CRASHES" to r.crash, "GRASS TRIPS" to r.grass)) Column(Modifier.weight(1f).background(a.pnl).padding(12.dp, 8.dp)) {
                Text("$n", color = a.bad, fontFamily = Impact, fontSize = 40.sp); Lbl(a, label, a.prp, 10)
            }
        }
        Say(a, "That's one every ${fixed(r.everyKm!!, 1)} km, over ${fixed(r.km, 0)} km.")
        r.cursed?.let { (track, corner, n) -> Say(a, "Most cursed corner: ${corner.replaceFirstChar { it.uppercase() }} at $track, $n time${if (n == 1) "" else "s"}.", a.yel, 16) }
        for ((track, corner, n) in r.corners) {
            Row(Modifier.fillMaxWidth().padding(vertical = 6.dp), verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) { Say(a, corner.replaceFirstChar { it.uppercase() }); Say(a, track, a.prp, 12) }
                Lbl(a, "$n", a.fg, 14, true)
            }
            Line(a)
        }
    }
}

// ── money ──
@Composable
private fun ColumnScope.MoneyTab(a: AP, folder: File) {
    val home = folder.parentFile ?: folder
    val book = File(home, "payouts.json")
    var tick by remember { mutableStateOf(0) }
    var edit by remember { mutableStateOf<String?>(null) }
    var pay by remember { mutableStateOf("") }
    var err by remember { mutableStateOf("") }
    val races = loaded { Garage.loadRaces(folder, File(home, "garage.json")) }
    Say(a, "Type what a race pays once. GT7 doesn't send credits, so TRACE only knows what you tell it. The time is your own average, menus not counted.", a.prp, 13)
    Show(a, races, "Reading your races...") { all ->
        val rows = remember(all, tick) { Money.grinds(all, Money.pays(book)) }
        if (rows.isEmpty()) Say(a, "No races yet. Record one with Record Race and it shows up here.")
        rows.firstOrNull()?.takeIf { it.pay > 0 }?.let { Say(a, "Best grind: ${it.track}, ${it.laps} laps, ${Money.credits(it.perHour)} an hour.", size = 16) }
        if (err.isNotEmpty()) Say(a, err, a.bad, 13)
        for (r in rows) {
            val key = Money.key(r.track, r.laps)
            Row(Modifier.fillMaxWidth().clickable { edit = if (edit == key) null else key; pay = if (r.pay > 0) "${r.pay}" else "" }.padding(vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) { Say(a, r.track); Say(a, "${r.laps} laps  ·  ${LapMath.fmtTime(r.avgS, 0)}  ·  done ${r.races}x", a.prp, 12) }
                Column(horizontalAlignment = Alignment.End) {
                    Lbl(a, if (r.pay > 0) Money.credits(r.perHour) + " / h" else "tap to add pay", if (r.pay > 0) a.grn else a.dim, 13, r.pay > 0)
                    if (r.pay > 0) Lbl(a, "pays ${Money.credits(r.pay.toDouble())}", a.prp, 11)
                }
            }
            if (edit == key) Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                Field(a, pay, "what it pays, like 825k", Modifier.weight(1f)) { pay = it.take(14) }
                TBtn(a, "SAVE", Modifier.width(90.dp), on = true) { err = try { Money.setPay(book, r.track, r.laps, Money.number(pay)); "" } catch (e: Exception) { "Couldn't save that: ${e.message}" }; edit = null; tick++ }
            }
            Line(a)
        }
    }
}

// ── colours ──
@Composable
private fun ColumnScope.Colours(a: AP, live: LiveController) {
    Say(a, "TRACE's own colour: buttons, headings and the lines on the map. Warnings stay red.", a.prp)
    for (row in Accent.ALL.entries.chunked(2)) Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        for ((name, c) in row) Box(Modifier.weight(1f).height(72.dp).background(Color(c.first)).border(3.dp, if (name == Accent.name) a.fg else a.bg).clickable { live.onAccent(name) }.padding(12.dp), contentAlignment = Alignment.BottomStart) {
            Text(name.replaceFirstChar { it.uppercase() }, color = Color.White, fontFamily = Display, fontWeight = FontWeight.Bold, fontSize = 14.sp)
        }
    }
}
