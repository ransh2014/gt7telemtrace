package app.trace

import android.graphics.Typeface
import android.net.Uri
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import androidx.core.content.res.ResourcesCompat
import app.trace.telemetry.*
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File

/** review_ui.py: a lap or a race in ten seconds, one corner in slow motion, and progress at every track. */
private fun ranks(a: AP) = listOf(a.bad, a.yel, a.cyn)

internal fun cardFonts(ctx: android.content.Context) = CardFonts(ResourcesCompat.getFont(ctx, R.font.jetbrainsmono_regular) ?: Typeface.MONOSPACE,
    ResourcesCompat.getFont(ctx, R.font.jetbrainsmono_bold) ?: Typeface.MONOSPACE)

/** Asks where to put a PNG, then writes it there. */
@Composable
internal fun rememberPngSaver(onDone: (String) -> Unit): (String, () -> ByteArray) -> Unit {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    var make by remember { mutableStateOf<(() -> ByteArray)?>(null) }
    val pick = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("image/png")) { u: Uri? ->
        val m = make
        if (u != null && m != null) scope.launch {
            onDone(withContext(Dispatchers.IO) {
                try { val png = m(); ctx.contentResolver.openOutputStream(u)!!.use { it.write(png) }; "Saved." } catch (e: Exception) { "Couldn't save the picture: ${e.message}" }
            })
        }
    }
    return { name, m -> make = m; pick.launch(name) }
}

/** One review on screen, the answer first. */
@Composable
fun ReviewView(a: AP, r: Reviews.Review, onFull: (() -> Unit)?, onSpeak: (String) -> Unit, onCorner: (Reviews.Item) -> Unit) {
    val ctx = LocalContext.current
    var status by remember(r) { mutableStateOf("") }
    val save = rememberPngSaver { status = it }
    Say(a, listOf(r.track, r.car, r.whenText).filter { it.isNotEmpty() }.joinToString("  ·  "), a.prp, 13)
    Text(r.big, color = a.fg, fontFamily = Impact, fontSize = 54.sp)
    Title(a, r.headline, if ("quicker" in r.headline || r.kind == "RACE") a.grn else a.yel, 19)
    if (r.line.isNotEmpty()) Say(a, r.line, a.prp)
    val colours = ranks(a)
    for ((i, item) in r.items.withIndex()) {
        val c = colours[i % 3]
        var row = Modifier.fillMaxWidth().height(IntrinsicSize.Min).background(a.pnl)
        if (item.span != null) row = row.clickable { onCorner(item) }
        Row(row) {
            Box(Modifier.width(4.dp).fillMaxHeight().background(c))
            Column(Modifier.weight(1f).padding(12.dp, 10.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Title(a, item.title, size = 16, modifier = Modifier.weight(1f))
                    if (item.span != null) Lbl(a, "WATCH IT", a.prp, 10, true, Modifier.padding(end = 12.dp))
                    Lbl(a, item.cost, c, 15, true)
                }
                Say(a, Units.text(item.text), a.prp, 13)
            }
        }
    }
    if (r.good.isNotEmpty()) { Head(a, "WHAT WENT WELL"); Say(a, r.good, a.grn, 15) }
    if (r.fix.isNotEmpty()) { Head(a, if (r.kind == "RACE") "NEXT RACE, JUST DO THIS" else "NEXT LAP, JUST DO THIS"); Title(a, Units.text(r.fix), size = 16) }
    if (r.perfect.isNotEmpty()) { Head(a, "YOUR PERFECT LAP"); Say(a, r.perfect, size = 15) }
    r.map?.let { ReviewMap(a, r, it) }
    Row(Modifier.padding(top = 8.dp), horizontalArrangement = Arrangement.spacedBy(4.dp)) {
        if (r.spoken.isNotEmpty()) TBtn(a, "READ IT OUT", Modifier.weight(1f)) { onSpeak(r.spoken.joinToString(" ")) }
        TBtn(a, "SAVE PICTURE", Modifier.weight(1f)) { save("trace_review.png") { ShareCard.reviewPng(r, cardFonts(ctx)) } }
        if (onFull != null) TBtn(a, "FULL DATA", Modifier.weight(1f)) { onFull() }
    }
    if (status.isNotEmpty()) Say(a, status, a.prp, 13)
}

/** Fits world positions into a canvas. +Z points down the screen, like every other TRACE map. */
private class Fit(xs: List<DoubleArray>, zs: List<DoubleArray>, w: Float, h: Float, pad: Float) {
    private val x0 = xs.minOf { it.min() }
    private val z0 = zs.minOf { it.min() }
    private val dx = maxOf(1.0, xs.maxOf { it.max() } - x0)
    private val dz = maxOf(1.0, zs.maxOf { it.max() } - z0)
    private val k = minOf((w - 2 * pad) / dx, (h - 2 * pad) / dz)
    private val ox = (w - k * dx) / 2
    private val oz = (h - k * dz) / 2
    fun at(x: Double, z: Double) = Offset((ox + (x - x0) * k).toFloat(), (oz + (z - z0) * k).toFloat())
}

private fun DrawScope.polyline(pts: List<Offset>, colour: Color, width: Float) {
    if (pts.size < 2) return
    val p = Path().apply { moveTo(pts[0].x, pts[0].y); for (i in 1 until pts.size) lineTo(pts[i].x, pts[i].y) }
    drawPath(p, colour, style = Stroke(width, cap = StrokeCap.Round, join = StrokeJoin.Round))
}

@Composable
private fun ReviewMap(a: AP, r: Reviews.Review, m: Reviews.Track) {
    val colours = ranks(a)
    val lit = r.items.withIndex().filter { it.value.span != null }.map { it.index }
    Canvas(Modifier.fillMaxWidth().height(260.dp)) {
        val fit = Fit(listOf(m.x), listOf(m.z), size.width, size.height, 12.dp.toPx())
        polyline(m.x.indices.map { fit.at(m.x[it], m.z[it]) }, if (a === AP.Dark) Color(0xFF3a3a40) else a.dim, 4.dp.toPx())
        for ((i, part) in lit.zip(m.parts)) polyline(part.first.indices.map { fit.at(part.first[it], part.second[it]) }, colours[i % 3], 7.dp.toPx())
    }
}

/** You against the reference through one corner, slowed down. */
class CornerShow(val item: Reviews.Item, val view: Reviews.CornerView, val versus: String)

@Composable
fun CornerPage(a: AP, s: CornerShow, onBack: () -> Unit) {
    var rate by remember { mutableStateOf(0.5) }
    var playing by remember { mutableStateOf(true) }
    var t by remember { mutableStateOf(0.0) }
    val length = maxOf(s.view.you.t.last(), s.view.best.t.last())
    LaunchedEffect(playing, rate) {
        var last = 0L
        while (playing) withFrameNanos { now ->
            if (last != 0L) t += rate * minOf(0.2, (now - last) / 1e9)
            last = now
            if (t >= length + 0.3) t = 0.0
        }
    }
    fun value(side: Reviews.Side, col: DoubleArray) = Np.interp(t, side.t, col)
    val sides = listOf(Triple(s.view.best, a.cyn, s.versus.uppercase()), Triple(s.view.you, a.acc, "YOU"))
    Dialog(onDismissRequest = onBack, properties = DialogProperties(usePlatformDefaultWidth = false)) { Page(a, s.item.title.uppercase(), onBack) {
        Title(a, "${s.item.cost} lost", a.yel, 18)
        Say(a, Units.text(s.item.text), a.prp)
        Canvas(Modifier.fillMaxWidth().height(320.dp).background(a.pnl)) {
            val pad = 28.dp.toPx()
            val fit = if (s.view.hasMap) Fit(sides.map { it.first.x }, sides.map { it.first.z }, size.width, size.height, pad) else null
            if (fit != null) for (l in s.view.road) polyline(l.x.indices.map { fit.at(l.x[it], l.z[it]) }, if (a === AP.Dark) Color(0xFF3a3a40) else a.dim, 2.dp.toPx())
            for ((k, one) in sides.withIndex()) {
                val (side, colour, _) = one
                val y = size.height * (if (k == 1) 0.4f else 0.6f)              // two lanes when the lap has no positions
                fun lane(p: Double) = Offset((pad + (p - s.view.from) / (s.view.to - s.view.from) * (size.width - 2 * pad)).toFloat(), y)
                polyline(side.t.indices.map { fit?.at(side.x[it], side.z[it]) ?: lane(side.pos[it]) }, colour, 2.dp.toPx())
                val dot = fit?.at(value(side, side.x), value(side, side.z)) ?: lane(value(side, side.pos))
                drawCircle(Color.White, 9.dp.toPx(), dot)
                drawCircle(colour, 7.dp.toPx(), dot)
            }
        }
        for ((side, colour, name) in sides.reversed()) {
            val doing = if (value(side, side.brake) > 0.05) "BRAKE" else if (value(side, side.throttle) > 0.2) "THROTTLE" else "COAST"
            Lbl(a, "$name  ${fixed(Units.speed(value(side, side.speed)), 0)} ${Units.speedUnit}  $doing", colour, 14, true)
        }
        Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
            TBtn(a, if (playing) "PAUSE" else "PLAY", Modifier.weight(1f), on = true) { playing = !playing }
            TBtn(a, "AGAIN", Modifier.weight(1f)) { t = 0.0; playing = true }
        }
        Choices(a, listOf("1/4 SPEED" to 0.25, "1/2 SPEED" to 0.5, "FULL SPEED" to 1.0), rate) { rate = it }
    } }
}

private const val NO_CORNER = "There isn't enough data to replay that corner."

/** The Review tab of the Lap Analyst, and REVIEW LAST LAP. */
@Composable
fun LapReviewPane(a: AP, lap: LapFile, file: File?, lapsDir: File, b: LapFile?, onFull: (() -> Unit)?, onSpeak: (String) -> Unit) {
    var built by remember(lap, b) { mutableStateOf<Reviews.Built?>(null) }
    var failed by remember(lap, b) { mutableStateOf(false) }
    var show by remember(lap, b) { mutableStateOf<CornerShow?>(null) }
    var note by remember(lap, b) { mutableStateOf("") }
    LaunchedEffect(lap, b) { try { built = withContext(Dispatchers.Default) { Reviews.build(lap, file, lapsDir, b) } } catch (_: Exception) { failed = true } }
    show?.let { CornerPage(a, it) { show = null } }
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        val x = built
        if (failed) Say(a, "This lap can't be reviewed. The graphs may still work.", a.prp)
        else if (x == null) Say(a, "Reading your lap...", a.prp)
        else ReviewView(a, x.review, onFull, onSpeak) { item ->
            val view = x.ref?.let { Reviews.cornerView(lap.frame, it, item.span!!) }
            if (view == null) note = NO_CORNER else show = CornerShow(item, view, x.versus)
        }
        if (note.isNotEmpty()) Say(a, note, a.yel, 13)
    }
}

/** The Review tab of the Race Analyst. */
@Composable
fun RaceReviewPane(a: AP, race: RaceFile, onFull: (() -> Unit)?, onSpeak: (String) -> Unit) {
    val scope = rememberCoroutineScope()
    var review by remember(race) { mutableStateOf<Reviews.Review?>(null) }
    var failed by remember(race) { mutableStateOf(false) }
    var show by remember(race) { mutableStateOf<CornerShow?>(null) }
    var note by remember(race) { mutableStateOf("") }
    LaunchedEffect(race) { try { review = withContext(Dispatchers.Default) { Reviews.race(race.frame, race.meta) } } catch (_: Exception) { failed = true } }
    show?.let { CornerPage(a, it) { show = null } }
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        val r = review
        if (failed) Say(a, "This race can't be reviewed. The graphs may still work.", a.prp)
        else if (r == null) Say(a, "Reading your race...", a.prp)
        else ReviewView(a, r, onFull, onSpeak) { item ->
            scope.launch {
                val got = withContext(Dispatchers.Default) {
                    try { Reviews.raceCorner(race.frame, item)?.let { c -> Reviews.cornerView(c.you, c.best, item.span!!)?.let { CornerShow(c.item, it, c.versus) } } } catch (_: Exception) { null }
                }
                if (got == null) note = NO_CORNER else show = got
            }
        }
        if (note.isNotEmpty()) Say(a, note, a.yel, 13)
    }
}

/** REVIEW LAST LAP on the Dashboard. */
@Composable
fun LastLapPage(c: LiveController, onBack: () -> Unit) {
    val a = AP.Dark
    var lap by remember { mutableStateOf<Pair<File, LapFile>?>(null) }
    var text by remember { mutableStateOf("Reading your lap...") }
    LaunchedEffect(Unit) {
        val got = withContext(Dispatchers.IO) {
            val f = c.lastLap() ?: return@withContext null to "No saved lap to review yet. Record one first."
            try { (f to LapLoader.load(f)) to "" } catch (_: Exception) { null to "Couldn't open that lap." }
        }
        lap = got.first; text = got.second
    }
    Page(a, "LAP REVIEW", onBack, scroll = false) {
        val l = lap
        if (l == null) Say(a, text, a.prp) else LapReviewPane(a, l.second, l.first, c.lapsDir, null, null) { c.engineer.readOut(it) }
    }
}

/** Progress: every car and track, most improved first. */
@Composable
fun ProgressPage(a: AP, lapsDir: File, onBack: () -> Unit) {
    var all by remember { mutableStateOf<List<Reviews.Progress>?>(null) }
    var now by remember { mutableStateOf<Reviews.Progress?>(null) }
    LaunchedEffect(Unit) { val got = withContext(Dispatchers.IO) { Reviews.progress(LapIndex.scanAll(lapsDir)) }; all = got; now = got.firstOrNull() }
    Page(a, "PROGRESS", onBack) {
        val list = all
        val p = now
        if (list == null) { Say(a, "Reading your laps...", a.prp); return@Page }
        if (p == null) { Title(a, "No saved laps yet"); Say(a, "Record some laps in the Live Dashboard and they show up here.", a.prp); return@Page }
        Chooser(a, "Track and car", list.map { "${it.track}  ·  ${it.car}" to it }, p) { now = it }
        val better = p.gain >= 0.005
        Text(if (p.gain >= 0.05) "-${fixed(p.gain, 1)} s" else if (better) "-${fixed(p.gain, 2)} s" else Reviews.shortTime(p.best.timeS),
            color = if (better) a.grn else a.fg, fontFamily = Impact, fontSize = 54.sp)
        Say(a, Reviews.progressWords(p), a.prp)
        if (p.days.size > 1) DaysChart(a, p.days.map { it.second })
        var words by remember(p) { mutableStateOf<List<String>>(emptyList()) }
        LaunchedEffect(p) {
            words = withContext(Dispatchers.Default) {
                try {
                    val best = LapLoader.load(p.best.path)
                    val fixed = if (p.first.path == p.best.path) emptyList() else Reviews.cornersFixed(LapLoader.load(p.first.path).frame, best.frame)
                    val perfect = Reviews.perfectLap(listOf("best" to best.frame) + Reviews.others(best.meta, p.best.path, lapsDir).mapIndexed { i, o -> "$i" to o.second })
                    val where = TrackShape.layoutOf(best.frame)
                    listOfNotNull(fixed.take(3).takeIf { it.isNotEmpty() }?.let { f -> "Fixed since day one: " + f.joinToString(", ") { "${TrackShape.withNames("turn ${it.first}", where)} (${Reviews.secs(it.second)})" } + "." }, perfect?.text)
                } catch (_: Exception) { emptyList() }
            }
        }
        for (w in words) Say(a, w, size = 15)
    }
}

/** Best lap of each day. Lower on the screen is quicker, so the line falls as you improve. */
@Composable
private fun DaysChart(a: AP, times: List<Double>) {
    val lo = times.min()
    val hi = times.max()
    Row(Modifier.fillMaxWidth()) {
        Lbl(a, "first day ${Reviews.shortTime(times.first())}", a.prp, 11, modifier = Modifier.weight(1f))
        Lbl(a, "best ${Reviews.shortTime(lo)}", a.grn, 11, true)
    }
    Canvas(Modifier.fillMaxWidth().height(170.dp).background(a.pnl)) {
        val pad = 18.dp.toPx()
        val pts = times.mapIndexed { i, t -> Offset(pad + i * (size.width - 2 * pad) / (times.size - 1), (pad + (hi - t) / maxOf(hi - lo, 0.05) * (size.height - 2 * pad)).toFloat()) }
        polyline(pts, a.cyn, 3.dp.toPx())
        for ((p, t) in pts.zip(times)) drawCircle(if (t == lo) a.grn else a.cyn, 5.dp.toPx(), p)
    }
}
