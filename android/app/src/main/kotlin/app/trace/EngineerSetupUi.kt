package app.trace

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.material3.Slider
import androidx.compose.material3.SliderDefaults
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.trace.telemetry.raceeng.Extras
import app.trace.telemetry.raceeng.LINE_TITLES
import app.trace.telemetry.raceeng.Personality
import kotlinx.coroutines.delay
import java.util.Locale

/** engineer_setup.py: high beam flashes with a live tester, coaching, the voice, your own lines, and what it talks about. */
private val ACTIONS = listOf("What if I box now?" to "box_now", "When do I box?" to "box", "How much fuel?" to "fuel", "How many laps left?" to "laps",
    "What position am I?" to "position", "Last lap time?" to "last", "How are the tyres?" to "tyres", "Tyre life left?" to "tyre_life", "How is my pace?" to "pace",
    "Can I stay out?" to "stay_out", "My mistakes so far?" to "mistakes", "Places gained and lost?" to "overtakes", "How am I doing?" to "mood",
    "How far off my target?" to "target", "How is my training corner?" to "corner", "I gained a place" to "place_up", "I lost a place" to "place_down",
    "I'm boxing this lap" to "boxing", "New tyres are on" to "new_tyres", "Say that again" to "repeat", "Mute / unmute" to "mute", "Nothing" to "none")

private val SWITCHES = listOf("ENGINEER_FLASH" to "Ask by flashing the high beams",
    "ENGINEER_PIT_HELPER" to "Pit box helper: says go when the fuel is in",
    "ENGINEER_PUSH" to "Push mode: says when you have fuel to spare",
    "ENGINEER_DELTA" to "Lap delta: \"two tenths up\" while you drive",
    "ENGINEER_HEADS_UP" to "Corner heads-up: a tip before the corner that keeps costing you",
    "ENGINEER_TYRE_LIFE" to "Tyre life: about how many good laps are left",
    "ENGINEER_MISTAKES" to "Mistakes: what a spin, a lock-up or going off cost you",
    "ENGINEER_OVERTAKES" to "Overtakes: places gained and lost, after the race",
    "ENGINEER_MOOD" to "Mood: a calm word when it gets messy, then fewer tips for two laps",
    "ENGINEER_ENDURANCE" to "Long races: hourly updates and break reminders",
    "REVIEW_SPEAK" to "Lap review out loud: two lines after each practice lap")

private val STYLE_NAMES = listOf("STANDARD" to "standard", "CHILL" to "chill", "HYPE" to "hype", "STRICT" to "strict")
private val DEMO = mapOf("service" to "Fuel to 62, mediums.", "turn" to "5", "tenths" to "3 tenths", "how" to "Short shift.", "target" to "7.4", "used" to "7.9",
    "loss" to "4 tenths", "n" to "8", "p" to "4", "d" to "2 tenths", "end" to "Front", "end_l" to "front")

private fun fill(line: String, key: String): String {
    var out = line
    for (n in Personality.allowed(key)) out = out.replace("{$n}", DEMO[n] ?: "5")
    return out.replace("{{", "{").replace("}}", "}")
}

/** "1:31.5", "91.5" or "" (no target); null when it isn't a lap time. */
internal fun parseLapTime(text: String): Double? {
    val t = text.trim().replace(',', '.')
    if (t.isEmpty()) return 0.0
    val m = Regex("(?:(\\d{1,2}):)?(\\d{1,3}(?:\\.\\d{1,3})?)").matchEntire(t) ?: return null
    val min = m.groupValues[1]
    val sec = m.groupValues[2].toDouble()
    if (min.isNotEmpty() && sec >= 60) return null
    val s = 60 * (min.toIntOrNull() ?: 0) + sec
    return if (s in 10.0..3600.0) s else null
}

internal fun showLapTime(s: Double): String =
    if (s <= 0) "" else "${(s / 60).toInt()}:${"%06.3f".format(Locale.ROOT, s % 60)}".trimEnd('0').trimEnd('.')

@Composable
fun EngineerSetupPage(r: RaceRadio, onBack: () -> Unit) {
    val a = AP.Dark
    var tab by remember { mutableStateOf("FLASHES") }
    var status by remember { mutableStateOf("") }
    Page(a, "ENGINEER SETUP", { r.reload(); onBack() }) {
        Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(4.dp)) {
            for (t in listOf("FLASHES", "COACHING", "VOICE", "LINES", "SWITCHES")) TBtn(a, t, on = t == tab) { tab = t; status = "" }
        }
        when (tab) {
            "FLASHES" -> Flashes(a, r)
            "COACHING" -> Coaching(a, r) { status = it }
            "VOICE" -> VoiceTab(a, r)
            "LINES" -> Lines(a, r) { status = it }
            else -> {
                Head(a, "WHAT IT TALKS ABOUT")
                for ((key, text) in SWITCHES) Switch(a, r, key, text)
            }
        }
        if (status.isNotEmpty()) Say(a, status, a.yel, 13)
    }
}

@Composable
private fun Switch(a: AP, r: RaceRadio, key: String, text: String, default: Boolean = true) {
    var on by remember { mutableStateOf(r.settings.flag(key, default)) }
    Tick(a, text, on) { on = it; r.settings.setFlag(key, it); r.reload() }
}

@Composable
private fun Flashes(a: AP, r: RaceRadio) {
    Head(a, "WHAT YOUR FLASHES DO")
    for (n in Extras.FLASH_DEFAULTS.keys) {
        var does by remember { mutableStateOf(r.settings.flashDoes(n)) }
        Row(verticalAlignment = Alignment.CenterVertically) {
            Lbl(a, "$n flashes", modifier = Modifier.width(80.dp))
            Box(Modifier.weight(1f)) { Chooser(a, "$n flashes", ACTIONS, does) { does = it; r.settings.set("ENGINEER_FLASH_$n", it); r.reload() } }
        }
    }
    Head(a, "TEST IT")
    val seen = when {
        !r.settings.enabled -> "The race engineer is off"
        r.flashesNow > 0 -> "Counting: ${r.flashesNow}"
        r.flashesLast > 0 -> "Saw ${r.flashesLast} flash${if (r.flashesLast != 1) "es" else ""}"
        else -> if (r.beamOn) "High beams on" else "No flashes yet"
    }
    Lbl(a, seen, a.yel, 16, true)
    Say(a, "Be on track in GT7 with TRACE connected, then flash quickly. One flash on its own does nothing.", a.prp, 13)
}

@Composable
private fun Coaching(a: AP, r: RaceRadio, onStatus: (String) -> Unit) {
    val s = r.settings
    var turn by remember { mutableStateOf(s.number("ENGINEER_TRAIN_TURN", 0.0).toInt().let { if (it > 0) "$it" else "" }) }
    var target by remember { mutableStateOf(showLapTime(s.number("ENGINEER_TARGET_S", 0.0))) }
    fun saveTurn() {
        val n = if (turn.isBlank()) 0 else turn.trim().toIntOrNull()
        if (n == null || (turn.isNotBlank() && n !in 1..99)) { onStatus("Type a turn number, like 5."); return }
        s.set("ENGINEER_TRAIN_TURN", "$n"); r.reload()
        onStatus(if (n == 0) "Corner trainer off." else "Training turn $n.")
    }
    fun saveTarget() {
        val t = parseLapTime(target)
        if (t == null) { onStatus("Type a lap time like 1:31.5."); return }
        s.set("ENGINEER_TARGET_S", "$t"); r.reload()
        onStatus(if (t == 0.0) "No target." else "Target set.")
    }
    Head(a, "CORNER TRAINER")
    Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
        Field(a, turn, "turn, like 5", Modifier.weight(1f)) { turn = it }
        TBtn(a, "SET") { saveTurn() }
        TBtn(a, "OFF") { turn = ""; saveTurn() }
    }
    Say(a, "Every lap it says if you took that turn better or worse than your best, and what to try next.", a.prp, 13)
    Head(a, "TARGET TIME")
    Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
        Field(a, target, "like 1:31.5", Modifier.weight(1f)) { target = it }
        TBtn(a, "SET") { saveTarget() }
        TBtn(a, "OFF") { target = ""; saveTarget() }
    }
    Say(a, "It tells you how far off you are and which corner has the time.", a.prp, 13)
    Head(a, "QUALIFYING")
    Switch(a, r, "ENGINEER_QUALI", "Qualifying mode: your time at the line, and whether to go again", false)
    Say(a, "Switch it on yourself: GT7 doesn't say when you're qualifying. It replaces the spoken lap review.", a.prp, 13)
}

@Composable
private fun VoiceTab(a: AP, r: RaceRadio) {
    val s = r.settings
    var style by remember { mutableStateOf(s.text("ENGINEER_PERSONALITY", "standard")) }
    var voices by remember { mutableStateOf<List<String>>(emptyList()) }
    var voice by remember { mutableStateOf(s.text("ENGINEER_VOICE", "")) }
    LaunchedEffect(Unit) { for (i in 0 until 20) { voices = r.voices(); if (voices.isNotEmpty()) break; delay(250) } }
    val sample = fill(Personality.tables(style).first.getValue("box_now")[0], "box_now")
    Head(a, "PERSONALITY")
    Choices(a, STYLE_NAMES, style) { style = it; s.set("ENGINEER_PERSONALITY", it); r.reload() }
    Say(a, "\u201c$sample\u201d", a.prp, 13)
    Head(a, "VOICE")
    Chooser(a, "Voice", listOf("Best one on this phone" to "") + voices.map { it to it }, voice) { voice = it; s.set("ENGINEER_VOICE", it); r.applyVoice() }
    Say(a, if (voices.isEmpty()) "Looking for voices..." else "${voices.size} English voices found. Add more in Android's text-to-speech settings.", a.prp, 13)
    Percent(a, "Speed", 50f, 200f, s.number("ENGINEER_VOICE_SPEED", 1.0)) { s.set("ENGINEER_VOICE_SPEED", "$it"); r.applyVoice() }
    Percent(a, "Volume", 0f, 100f, s.number("ENGINEER_VOICE_VOLUME", 1.0)) { s.set("ENGINEER_VOICE_VOLUME", "$it"); r.applyVoice() }
    TBtn(a, "TEST THE VOICE", Modifier.fillMaxWidth()) { r.readOut(sample) }
}

@Composable
private fun Percent(a: AP, name: String, lo: Float, hi: Float, start: Double, onSet: (Double) -> Unit) {
    var v by remember { mutableStateOf((start * 100).toFloat().coerceIn(lo, hi)) }
    Row(verticalAlignment = Alignment.CenterVertically) {
        Lbl(a, name, modifier = Modifier.width(64.dp))
        Slider(value = v, onValueChange = { v = it }, modifier = Modifier.weight(1f), valueRange = lo..hi,
            onValueChangeFinished = { onSet(Math.round(v) / 100.0) },
            colors = SliderDefaults.colors(thumbColor = a.acc, activeTrackColor = a.acc, inactiveTrackColor = a.dim2))
        Lbl(a, "${Math.round(v)}%", modifier = Modifier.width(48.dp).padding(start = 6.dp))
    }
}

@Composable
private fun Lines(a: AP, r: RaceRadio, onStatus: (String) -> Unit) {
    var key by remember { mutableStateOf(LINE_TITLES.keys.first()) }
    var mine by remember { mutableStateOf(r.settings.loadLines()) }
    val style = remember { r.settings.text("ENGINEER_PERSONALITY", "standard") }
    fun normal(k: String) = Personality.tables(style).let { (x, y) -> x[k] ?: y.getValue(k) }
    var text by remember(key, mine) { mutableStateOf((mine[key] ?: normal(key)).joinToString("\n")) }
    fun typed() = text.lines().map { it.trim() }.filter { it.isNotEmpty() }
    fun store(new: Map<String, List<String>>, said: String) {
        if (!r.settings.saveLines(new)) { onStatus("Couldn't save your lines."); return }
        mine = new; r.reload(); onStatus(said)
    }
    Head(a, "WRITE YOUR OWN LINES")
    Chooser(a, "When it says...", LINE_TITLES.map { (k, title) -> title to k }, key) { key = it; onStatus("") }
    val names = Personality.allowed(key)
    Say(a, "One per line, used in turn." + if (names.isEmpty()) "" else " You can use ${names.joinToString(", ") { "{$it}" }}, and TRACE fills it in.", a.prp, 13)
    BasicTextField(text, { text = it }, Modifier.fillMaxWidth().heightIn(min = 150.dp).background(a.pnl2).border(1.dp, a.dim2).padding(10.dp),
        textStyle = TextStyle(color = a.fg, fontFamily = Body, fontSize = 15.sp, lineHeight = 22.sp), cursorBrush = SolidColor(a.cyn))
    Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
        TBtn(a, "SAVE", Modifier.weight(1f), on = true) {
            val lines = typed()
            val bad = lines.firstOrNull { Personality.problem(key, it).isNotEmpty() }
            if (bad != null) onStatus("\u201c${bad.take(40)}\u201d: ${Personality.problem(key, bad)}")
            else store(if (lines.isEmpty()) mine - key else mine + (key to lines), "Saved.")
        }
        TBtn(a, "HEAR IT", Modifier.weight(1f)) {
            val first = typed().firstOrNull()
            val why = if (first == null) "it's empty." else Personality.problem(key, first)
            if (why.isNotEmpty()) onStatus("Fix the line first: $why") else r.readOut(fill(first!!, key))
        }
        TBtn(a, "NORMAL", Modifier.weight(1f)) { store(mine - key, "Back to the original.") }
    }
}
