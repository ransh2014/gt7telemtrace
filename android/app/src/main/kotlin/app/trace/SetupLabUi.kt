package app.trace

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import app.trace.telemetry.LapIndex
import app.trace.telemetry.LapLoader
import app.trace.telemetry.SetupLab
import app.trace.telemetry.SetupLabTable
import app.trace.telemetry.fixed
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.withContext
import java.io.File

/** setup_lab_ui.py: what to change now, how many laps to drive, and what the stopwatch said. */
@Composable
fun SetupLabPage(lapsDir: File, say: (String) -> Unit, onBack: () -> Unit) {
    val a = AP.Dark
    val store = remember { File(lapsDir.parentFile ?: lapsDir, "setup_lab.json") }
    var rows by remember { mutableStateOf<List<LapIndex.Row>?>(null) }
    var lab by remember { mutableStateOf<SetupLab.Lab?>(null) }
    var tick by remember { mutableStateOf(0) }                    // the lab changes inside: this says draw it again
    LaunchedEffect(Unit) { rows = withContext(Dispatchers.IO) { LapIndex.scanAll(lapsDir) } }
    fun changed(l: SetupLab.Lab) { SetupLab.save(l, store); tick++ }

    val now = lab
    LaunchedEffect(now) {
        while (now != null && now.stage != "done") {
            delay(3000)
            if (now.stage != "base" && now.stage != "test") continue
            val fresh = withContext(Dispatchers.IO) { try { SetupLab.newLaps(now, lapsDir) } catch (_: Exception) { emptyList() } }
            var any = false
            for (f in fresh) {
                if (f.name in now.used || (now.stage != "base" && now.stage != "test")) continue
                val text = now.addLap(f.name, f.seconds, f.shares)
                any = true
                if (text.isNotEmpty()) say(text)
            }
            if (any) changed(now)
        }
    }
    Page(a, "SETUP LAB", onBack) {
        val r = rows
        if (now != null) key(tick) { LabPage(a, now, { changed(now) }) { lab = null } }
        else if (r == null) Say(a, "Reading your laps...", a.prp)
        else LabStart(a, r, store) { lab = it; SetupLab.save(it, store) }
    }
}

@Composable
private fun LabStart(a: AP, rows: List<LapIndex.Row>, store: File, onLab: (SetupLab.Lab) -> Unit) {
    val pairs = remember(rows) { SetupLab.recentPairs(rows) }
    Say(a, "One change at a time. The stopwatch decides.", a.prp)
    if (pairs.isEmpty()) {
        Title(a, "No saved laps yet")
        Say(a, "Record a lap with the car and track filled in on the Dashboard, then open this again.", a.prp)
        return
    }
    var pair by remember { mutableStateOf(pairs[0]) }
    var driven by remember { mutableStateOf("rear") }
    val parts = remember { mutableStateMapOf<String, Boolean>().apply { for ((k, _) in SetupLabTable.PARTS) put(k, true) } }
    val saved = remember(pair) { SetupLab.load(pair.first, pair.second, store)?.takeIf { it.stage != "done" } }
    LaunchedEffect(pair) {                                        // guess the driven wheels from the newest lap
        val newest = rows.filter { !it.incomplete && it.car.equals(pair.first, true) && it.track.equals(pair.second, true) }.maxByOrNull { it.recordedAt }
        if (newest != null) try { driven = withContext(Dispatchers.IO) { SetupLab.guessDriven(LapLoader.load(newest.path).frame) } } catch (_: Exception) {}
    }
    Head(a, "CAR AND TRACK")
    Chooser(a, "Car and track", pairs.map { "${it.first}  ·  ${it.second}" to it }, pair) { pair = it }
    Head(a, "DRIVEN WHEELS")
    Choices(a, SetupLabTable.DRIVEN.map { (k, name) -> name to k }, driven) { driven = it }
    Head(a, "WHAT YOU CAN CHANGE ON THIS CAR")
    for ((k, name) in SetupLabTable.PARTS) Tick(a, name, parts[k] == true) { parts[k] = it }
    Say(a, "Use a time trial or a race with tyre wear and fuel off, so only the setup changes. Do a few warm-up laps first. Turn on AUTO LAP so every lap is saved.", a.prp, 13)
    TBtn(a, "START", Modifier.fillMaxWidth(), on = true) {
        onLab(SetupLab.Lab(pair.first, pair.second, driven, SetupLabTable.PARTS.map { it.first }.filter { parts[it] == true }, SetupLab.stamp()))
    }
    if (saved != null) TBtn(a, "CARRY ON WHERE I LEFT OFF", Modifier.fillMaxWidth()) { onLab(saved) }
}

@Composable
private fun LabPage(a: AP, lab: SetupLab.Lab, onChange: () -> Unit, onNew: () -> Unit) {
    val idea = lab.idea
    val s = idea?.let { SetupLabTable.SETTINGS[it.setting] }
    Say(a, "${lab.car}  ·  ${lab.track}", a.prp, 13)
    if (lab.last.isNotEmpty() && lab.stage != "test") Title(a, lab.last, if (lab.last.startsWith("Keep")) a.grn else a.yel, 16)
    Head(a, mapOf("base" to "STEP 1", "change" to "CHANGE THIS IN GT7", "test" to "NOW DRIVE", "back" to "PUT IT BACK", "done" to "FINISHED").getValue(lab.stage))
    if (idea != null && s != null && lab.stage in listOf("change", "test", "back")) {
        Title(a, s.name, size = 24)
        Title(a, if (lab.stage == "back") "back to where it was" else SetupLab.words(idea.setting, idea.way), a.cyn, 22)
        Say(a, "In the menu: ${s.menu}.", a.prp, 13)
        if (lab.stage != "back") Say(a, "${SetupLab.problemText(idea.problem)}. ${idea.why}")
    } else if (lab.stage == "base") {
        Title(a, "Drive it as it is", size = 24)
        Say(a, "I need a few normal laps first, so I know what the car does and how quick you are.")
    } else {
        Title(a, lab.totalText(), size = 22)
        Say(a, "Save this setup in GT7 so you don't lose it.")
    }
    if (lab.stage == "base" || lab.stage == "test") {
        val (n, want) = lab.lapsNow()
        Row(Modifier.padding(vertical = 8.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            for (i in 0 until want) Box(Modifier.size(26.dp).background(if (i < n) a.grn else a.pnl2, CircleShape))
        }
        Say(a, lab.last.ifEmpty { "$n of $want good laps. Laps with a big mistake don't count." }, a.prp)
    }
    when (lab.stage) {
        "change" -> {
            TBtn(a, "I'VE CHANGED IT", Modifier.fillMaxWidth(), on = true) { lab.changed(SetupLab.stamp()); onChange() }
            TBtn(a, "CAN'T DO THAT, SKIP", Modifier.fillMaxWidth()) { lab.skip(); lab.last = ""; onChange() }
        }
        "back" -> TBtn(a, "IT'S BACK", Modifier.fillMaxWidth(), on = true) { lab.changed(SetupLab.stamp()); onChange() }
    }
    if (lab.stage == "done") TBtn(a, "NEW TEST", Modifier.fillMaxWidth(), on = true, onClick = onNew)
    else TBtn(a, "FINISH HERE", Modifier.fillMaxWidth()) { lab.finish(); lab.last = ""; onChange() }
    Head(a, "SO FAR")
    val total = lab.total()
    if (total != null && lab.kept().isNotEmpty()) Title(a, "${signed(-total)} s a lap since you started", if (total > 0) a.grn else a.fg, 17)
    if (lab.tried.isEmpty()) Say(a, "Nothing tried yet", a.prp)
    for (t in lab.tried.takeLast(8).reversed()) Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        Say(a, "${SetupLabTable.SETTINGS.getValue(t.idea.setting).name}: ${SetupLab.words(t.idea.setting, t.idea.way)}", size = 13, modifier = Modifier.weight(1f))
        val (word, c) = when (t.result) { "keep" -> "KEPT" to a.grn; "drop" -> "PUT BACK" to a.acc; else -> "SKIPPED" to a.prp }
        Lbl(a, word + (t.delta?.let { " ${signed(it)} s" } ?: ""), c, 11, true)
    }
}

private fun signed(v: Double) = (if (v < 0) "-" else "+") + fixed(Math.abs(v), 2)
