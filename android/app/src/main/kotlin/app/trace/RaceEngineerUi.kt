package app.trace

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Dialog
import app.trace.telemetry.raceeng.*
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File
import java.util.Locale

@Composable
private fun EBtn(label: String, m: Modifier = Modifier, on: Boolean = false, onClick: () -> Unit) =
    Box(m.height(44.dp).background(if (on) D.acc else D.tile).clickable(onClick = onClick).padding(horizontal = 4.dp), contentAlignment = Alignment.Center) {
        Text(label, color = if (on) Color.White else D.fg, fontFamily = Mono, fontWeight = FontWeight.Bold, fontSize = 12.sp, maxLines = 1)
    }

/** engineer_panel.GROUPS: everything you can ask or tell it. */
val ENGINEER_GROUPS = listOf(
    "RACE" to listOf("FUEL?" to "fuel", "LAPS?" to "laps", "BOX?" to "box", "BOX NOW?" to "box_now", "+1 LAP?" to "stretch1", "+2?" to "stretch2", "+3?" to "stretch3", "STAY OUT?" to "stay_out"),
    "DRIVING" to listOf("LAST LAP?" to "last", "BEST?" to "best", "PACE?" to "pace", "TYRES?" to "tyres", "TYRE LIFE?" to "tyre_life", "MISTAKES?" to "mistakes",
        "HOW AM I DOING?" to "mood", "PRACTISE?" to "practice"),
    "PLACES" to listOf("POSITION?" to "position", "PLACE +1" to "place_up", "PLACE -1" to "place_down", "PLACES?" to "overtakes"),
    "TELL IT" to listOf("I'M BOXING" to "boxing", "I PITTED" to "pitted", "NEW TYRES" to "new_tyres", "WEAR: YES" to "yes", "WEAR: NO" to "no"),
    "RADIO" to listOf("TALK" to "talk", "REPEAT" to "repeat", "MUTE" to "mute"))

enum class EngineerPage { ASK, SETUP, LAB, RACE, REVIEW }

/** One slim strip: the last call, what the next stop is, and the way to everything else. */
@Composable
fun EngineerStrip(r: RaceRadio, onOpen: (EngineerPage) -> Unit) {
    Column(Modifier.fillMaxWidth().background(D.pnl).border(1.dp, D.frame).padding(10.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
        val live = r.text.isNotEmpty()
        val said = if (live) r.text else if (r.racing && r.lastCall.isNotEmpty()) r.lastCall else if (r.settings.enabled) "Radio idle" else "Race engineer is off"
        Text(said, color = if (!live) D.dim else if (r.urgent) D.red else D.fg, fontFamily = Mono, fontWeight = FontWeight.Bold,
            fontSize = if (live) 24.sp else 14.sp, lineHeight = if (live) 30.sp else 18.sp)
        val info = r.banner() + if (r.muted) "  MUTED" else ""
        if (info.isNotBlank()) Text(info, color = D.amb, fontFamily = Mono, fontWeight = FontWeight.Bold, fontSize = 17.sp)
        if (r.note.isNotEmpty()) Text(r.note, color = D.dim, fontFamily = Mono, fontSize = 11.sp)
        if (r.askWear) Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
            EBtn("TYRE WEAR: YES", Modifier.weight(1f)) { r.command("yes") }
            EBtn("TYRE WEAR: NO", Modifier.weight(1f)) { r.command("no") }
        }
        Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
            EBtn("TALK", Modifier.weight(1f)) { r.command("talk") }
            EBtn(if (r.muted) "UNMUTE" else "MUTE", Modifier.weight(1f), r.muted) { r.command("mute") }
            EBtn("ASK / MORE", Modifier.weight(1.4f)) { onOpen(EngineerPage.ASK) }
        }
        EBtn("REVIEW LAST LAP", Modifier.fillMaxWidth()) { onOpen(EngineerPage.REVIEW) }
        if (r.settings.flag("ENGINEER_FULL", false)) AskButtons(r)
    }
}

@Composable
private fun AskButtons(r: RaceRadio) {
    for ((name, items) in ENGINEER_GROUPS) {
        Head(AP.Dark, name)
        for (row in items.chunked(if (name == "RACE" || name == "PLACES") 4 else 3)) Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
            for ((label, cmd) in row) EBtn(if (cmd == "mute" && r.muted) "UNMUTE" else label, Modifier.weight(1f), cmd == "mute" && r.muted) { r.command(cmd) }
        }
    }
}

/** ASK / MORE: every question, and the way to its other pages. */
@Composable
fun EngineerAskPage(r: RaceRadio, lapsDir: File, track: String, car: String, onOpen: (EngineerPage) -> Unit, onBack: () -> Unit) {
    val a = AP.Dark
    var planner by remember { mutableStateOf(false) }
    var on by remember { mutableStateOf(r.settings.enabled) }
    Page(a, "RACE ENGINEER", onBack) {
        Title(a, r.text.ifEmpty { r.lastCall.ifEmpty { "Radio idle" } }, if (r.text.isEmpty()) a.prp else if (r.urgent) a.bad else a.fg, 22)
        if (r.note.isNotEmpty()) Say(a, r.note, a.prp, 12)
        AskButtons(r)
        Head(a, "MORE")
        for (row in listOf(listOf("ENGINEER SETUP" to { onOpen(EngineerPage.SETUP) }, "STRATEGY PLANNER" to { planner = true }),
            listOf("SETUP LAB" to { onOpen(EngineerPage.LAB) }, "RACE SCREEN" to { onOpen(EngineerPage.RACE) }))) Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
            for ((label, go) in row) EBtn(label, Modifier.weight(1f)) { go() }
        }
        if (r.debrief.isNotEmpty()) { Head(a, "LAST RACE"); Say(a, r.debrief, size = 13) }
        var full by remember { mutableStateOf(r.settings.flag("ENGINEER_FULL", false)) }
        Tick(a, "All buttons on the Dashboard", full) { full = it; r.settings.setFlag("ENGINEER_FULL", it) }
        Tick(a, "Race engineer on", on) { on = it; r.settings.enabled = it }
        Say(a, "Controller paired to this phone: A talk, B repeat, X mute. Or flash your high beams in the game.", a.prp, 12)
    }
    if (planner) PlannerDialog(r, lapsDir, track, car) { planner = false; r.reload() }
}

/** RACE SCREEN: five things you can read from the driving seat. Works best with the phone on its side. */
@Composable
fun RaceScreenPage(r: RaceRadio, onBack: () -> Unit) {
    BackHandler(onBack = onBack)
    val box = r.box
    val n = if (box != null) box - r.lap else 0
    val fuel = r.fuelLaps
    val left = r.lapsLeft
    val d = r.delta
    val short = fuel != null && (fuel < 1.5 || (box == null && left != null && fuel < left - 1))
    val cells = listOf(
        Triple("NEXT STOP", if (box == null) (if (r.racing) "NONE" else "--") else if (n <= 0) "THIS LAP" else if (n == 1) "NEXT LAP" else "$n LAPS",
            if (box == null || n > 1) D.fg else if (n <= 0) D.red else D.amb),
        Triple("FUEL", if (fuel == null) "--" else "${"%.1f".format(Locale.ROOT, fuel)} LAPS", if (short) D.red else D.fg),
        Triple("DELTA", if (d == null) "--" else "%+.1f".format(Locale.ROOT, d), if (d == null || kotlin.math.abs(d) < 0.05) D.fg else if (d > 0) D.red else D.good),
        Triple("LAPS LEFT", left?.toString() ?: "--", D.fg))
    BoxWithConstraints(Modifier.fillMaxSize().background(Color.Black).systemBarsPadding().padding(6.dp)) {
        val wide = maxWidth > maxHeight
        val cols = if (wide) 2 else 1
        // sized from the space there is, so the longest text ("NEXT LAP") still fits
        val big = (minOf(maxWidth.value / cols / 5.2f, maxHeight.value / (if (wide) 5f else 9f))).coerceIn(28f, 110f)
        Column(Modifier.fillMaxSize(), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            for (row in cells.chunked(cols)) Row(Modifier.fillMaxWidth().weight(3f), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                for ((name, v, colour) in row) Box(Modifier.weight(1f).fillMaxHeight().background(D.map)) {
                    Text(name, Modifier.align(Alignment.TopStart).padding(12.dp, 6.dp), color = D.dim, fontFamily = Mono, fontWeight = FontWeight.Bold, fontSize = 13.sp)
                    Text(v, Modifier.align(Alignment.Center), color = colour, fontFamily = Impact, fontSize = big.sp, maxLines = 1)
                }
            }
            Box(Modifier.fillMaxWidth().weight(2.4f)) {
                Text(r.text.ifEmpty { r.lastCall }, Modifier.align(Alignment.Center), color = if (r.text.isEmpty()) D.dim else if (r.urgent) D.red else D.fg,
                    fontFamily = Display, fontWeight = FontWeight.Bold, fontSize = (big * 0.42f).coerceIn(18f, 40f).sp, textAlign = TextAlign.Center, maxLines = 4)
                Text("CLOSE", Modifier.align(Alignment.BottomEnd).clickable(onClick = onBack).padding(10.dp), color = D.dim, fontFamily = Mono, fontSize = 12.sp)
            }
        }
    }
}

private val fields = listOf(
    Triple("RACE LAPS (0 = TIMED)", "laps", "20"), Triple("RACE MINUTES", "minutes", "0"), Triple("PIT LANE LOSS (S)", "pit", "20"),
    Triple("REFUEL RATE (FUEL/S)", "rate", "10"), Triple("TYRE CHANGE (S)", "tyre", "4"), Triple("MANDATORY STOPS", "stops", "0"),
    Triple("REQUIRED COMPOUNDS", "required", ""), Triple("COMPOUND ON THE CAR", "compound", "Medium"),
    Triple("TYRE WEAR (ask / on / off)", "wear", "ask"), Triple("CHATTINESS (quiet / normal / chatty)", "chattiness", "normal"))

@Composable
private fun Input(value: String, m: Modifier = Modifier, onChange: (String) -> Unit) =
    BasicTextField(value, onChange, m.height(36.dp).background(D.tile).padding(horizontal = 8.dp), singleLine = true,
        textStyle = TextStyle(color = D.fg, fontFamily = Mono, fontSize = 13.sp), cursorBrush = SolidColor(D.hi),
        decorationBox = { inner -> Box(Modifier.fillMaxHeight(), contentAlignment = Alignment.CenterStart) { inner() } })

@Composable
private fun PlannerDialog(r: RaceRadio, lapsDir: File, track: String, car: String, onClose: () -> Unit) {
    val values = remember { mutableStateMapOf<String, String>().apply { for ((_, k, d) in fields) put(k, r.settings.text(k, d)) } }
    val files = remember { RaceFiles.list(lapsDir, track, car) }
    val compounds = remember { mutableStateMapOf<String, String>().apply { for (f in files) put(f.name, RaceFiles.compounds(f).joinToString(", ")) } }
    var result by remember { mutableStateOf("") }
    var plan by remember { mutableStateOf<Plan?>(null) }
    var shown by remember { mutableStateOf(0) }
    var working by remember { mutableStateOf(false) }
    var learn by remember { mutableStateOf(r.settings.learnPits) }
    val scope = rememberCoroutineScope()

    fun run() {
        if ((values["laps"]?.trim()?.toIntOrNull() ?: 0) > 0) values["minutes"] = "0"          // counted in laps, so not a timed race
        for ((k, v) in values) r.settings.set(k, v.trim())
        r.reload()                       // the live engineer uses the same rules straight away, mid-race too
        if (files.isEmpty()) { result = "Race rules saved for the live engineer. Add a recorded race to get a plan."; return }
        for (f in files) {
            val names = compounds[f.name].orEmpty().split(",").map { it.trim() }.filter { it.isNotEmpty() }
                .map { it.lowercase(Locale.ROOT).replaceFirstChar { c -> c.uppercase() } }
            if (names.isNotEmpty()) RaceFiles.setCompounds(f, names)
        }
        val s = r.settings.setup()
        val laps = values["laps"]?.trim()?.toIntOrNull() ?: 0
        working = true
        scope.launch {
            val out = withContext(Dispatchers.Default) {
                try {
                    val model = Fit.fit(RaceFiles.laps(files, s.compound), tyreWear = s.tyreWear != false)
                    val p = Planner.plan(model, Rules(laps = laps, minutes = s.minutes, pitLossS = s.pitLossS, refuelRate = s.refuelRate,
                        tyreChangeS = s.tyreChangeS, mandatoryStops = s.mandatoryStops, required = s.required))
                    p to Report.format(p, model.fuelPerLap > 0)
                } catch (e: Exception) { null to (e.message ?: "Planning failed") }
            }
            plan = out.first
            result = out.second
            shown = 0
            working = false
        }
    }

    fun useTimed() {
        val got = r.settings.learned(track)
        for ((k, name) in listOf("pit" to Pits.LOSS, "rate" to Pits.RATE, "tyre" to Pits.TYRE))
            got[name]?.let { values[k] = "%.1f".format(Locale.ROOT, it) }
        plan = null
        result = if (got.isEmpty()) "No timed stops at this track yet." else "Filled in from your own stops here."
    }

    fun practice() {
        val s = r.settings.setup()
        val need = values["required"].orEmpty().split(",").map { it.trim().lowercase(Locale.ROOT).replaceFirstChar { c -> c.uppercase() } }.filter { it.isNotEmpty() }
        val longest = HashMap<String, Int>()
        for (st in plan?.strategies?.firstOrNull()?.stints.orEmpty()) longest[st.compound] = maxOf(longest[st.compound] ?: 0, st.laps)
        val known = r.settings.learned(track).isNotEmpty()
        working = true
        scope.launch {
            val text = withContext(Dispatchers.Default) {
                try {
                    val laps = RaceFiles.laps(files, s.compound)
                    val comps = (need + laps.map { it.compound }).distinct().sorted().ifEmpty { listOf(s.compound) }
                    Practice.plan(laps, comps, s.tyreWear != false, longest, known).withIndex().joinToString("\n") { "${it.index + 1}. ${it.value}" }
                } catch (e: Exception) { e.message ?: "Couldn't read the recorded races" }
            }
            result = "PRACTICE PLAN\n$text"
            working = false
        }
    }

    Dialog(onDismissRequest = onClose) {
        Column(Modifier.fillMaxWidth().background(D.bg).border(1.dp, D.frame).padding(10.dp).verticalScroll(rememberScrollState()),
            verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Text("STRATEGY PLANNER", color = D.acc, fontFamily = Mono, fontWeight = FontWeight.Bold, fontSize = 13.sp)
            for ((label, k, _) in fields) {
                Text(label, color = D.dim, fontFamily = Mono, fontSize = 10.sp)
                Input(values[k].orEmpty(), Modifier.fillMaxWidth()) { values[k] = it }
            }
            Text(if (files.isEmpty()) "No recorded races for this car and track yet. Pick the track on the Dashboard and record one."
                else "COMPOUNDS PER STINT OF EACH RECORDED RACE (e.g. Medium, Hard)", color = D.dim, fontFamily = Mono, fontSize = 10.sp)
            for (f in files) {
                Text(f.name, color = D.fg, fontFamily = Mono, fontSize = 10.sp)
                Input(compounds[f.name].orEmpty(), Modifier.fillMaxWidth()) { compounds[f.name] = it }
            }
            EBtn(if (working) "PLANNING..." else "PLAN THE RACE", Modifier.fillMaxWidth()) { if (!working) run() }
            Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                EBtn("PRACTICE PLAN", Modifier.weight(1f)) { if (!working) practice() }
                EBtn("USE TIMED STOPS", Modifier.weight(1f)) { useTimed() }
            }
            EBtn(if (learn) "LEARN MY PIT STOPS: ON" else "LEARN MY PIT STOPS: OFF", Modifier.fillMaxWidth(), learn) { learn = !learn; r.settings.learnPits = learn }
            val p = plan
            if (p != null && p.ok) {
                Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                    for (i in p.strategies.indices) EBtn("#${i + 1}", Modifier.weight(1f), i == shown) { shown = i }
                }
                LapChart(p.strategies[shown.coerceIn(0, p.strategies.size - 1)])
            }
            if (result.isNotEmpty()) Text(result, color = D.fg, fontFamily = Mono, fontSize = 11.sp)
            EBtn("CLOSE", Modifier.fillMaxWidth(), onClick = onClose)
        }
    }
}

/** Predicted lap time, one colour per stint. */
@Composable
private fun LapChart(s: Strategy) {
    val all = s.stints.flatMap { it.lapTimes.toList() }
    if (all.isEmpty()) return
    val lo = all.min()
    val span = maxOf(all.max() - lo, 0.5)
    val colours = listOf(D.acc, D.hi, D.amb, D.good, D.fg, D.blue)
    Text("${"%.2f".format(Locale.ROOT, lo + span)}s top / ${"%.2f".format(Locale.ROOT, lo)}s bottom", color = D.dim, fontFamily = Mono, fontSize = 10.sp)
    Canvas(Modifier.fillMaxWidth().height(150.dp).background(D.map).padding(6.dp)) {
        var i = 0
        for ((k, st) in s.stints.withIndex()) {
            val pts = st.lapTimes.mapIndexed { j, t ->
                Offset(size.width * (i + j) / maxOf(1, all.size - 1), (size.height * (1 - (t - lo) / span)).toFloat())
            }
            val colour = colours[k % colours.size]
            if (pts.size > 1) for (j in 1 until pts.size) drawLine(colour, pts[j - 1], pts[j], strokeWidth = 4f)
            else drawCircle(colour, 4f, pts[0])
            i += st.laps
        }
    }
}
