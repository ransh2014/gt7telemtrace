package app.trace

import android.content.Context
import android.graphics.Bitmap
import android.graphics.ImageDecoder
import android.graphics.BitmapFactory
import android.graphics.Matrix
import android.media.ExifInterface
import android.net.Uri
import android.os.Build
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.trace.telemetry.DriverLevel
import app.trace.telemetry.Garage
import app.trace.telemetry.Habits
import app.trace.telemetry.LapMath
import app.trace.telemetry.fixed
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File
import java.text.NumberFormat
import java.util.Locale

/** Photos you picked for your cars, kept inside the app as a cropped copy. They never leave the phone. */
object CarPhotos {
    private const val W = 1280
    private const val H = 720
    private fun file(ctx: Context, car: String) = File(File(ctx.filesDir, "garage"), Garage.photoName(car) + ".png")
    fun has(ctx: Context, car: String) = file(ctx, car).exists()

    fun load(ctx: Context, car: String, small: Boolean): Bitmap? = try {
        BitmapFactory.decodeFile(file(ctx, car).path, BitmapFactory.Options().apply { inSampleSize = if (small) 2 else 1 })
    } catch (_: Exception) { null }

    /** Throws when it isn't a picture. */
    fun set(ctx: Context, car: String, uri: Uri) {
        val src = decode(ctx, uri)
        val k = maxOf(W.toFloat() / src.width, H.toFloat() / src.height)
        val m = Matrix().apply { setScale(k, k); postTranslate((W - src.width * k) / 2, (H - src.height * k) / 2) }
        val out = Bitmap.createBitmap(W, H, Bitmap.Config.ARGB_8888)
        android.graphics.Canvas(out).drawBitmap(src, m, android.graphics.Paint(android.graphics.Paint.FILTER_BITMAP_FLAG))
        val f = file(ctx, car)
        f.parentFile?.mkdirs()
        f.outputStream().use { out.compress(Bitmap.CompressFormat.PNG, 100, it) }
    }

    /** At a sensible size and the right way up. */
    private fun decode(ctx: Context, uri: Uri): Bitmap {
        val cr = ctx.contentResolver
        if (Build.VERSION.SDK_INT >= 28) return ImageDecoder.decodeBitmap(ImageDecoder.createSource(cr, uri)) { d, info, _ ->
            d.allocator = ImageDecoder.ALLOCATOR_SOFTWARE
            d.setTargetSampleSize(maxOf(1, minOf(info.size.width / W, info.size.height / H)))
        }
        val o = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        cr.openInputStream(uri)!!.use { BitmapFactory.decodeStream(it, null, o) }
        val opts = BitmapFactory.Options().apply { inSampleSize = maxOf(1, minOf(o.outWidth / W, o.outHeight / H)) }
        val b = cr.openInputStream(uri)!!.use { BitmapFactory.decodeStream(it, null, opts) } ?: throw IllegalArgumentException("not a picture")
        val turn = when (cr.openInputStream(uri)!!.use { ExifInterface(it).getAttributeInt(ExifInterface.TAG_ORIENTATION, 0) }) {
            ExifInterface.ORIENTATION_ROTATE_90 -> 90f; ExifInterface.ORIENTATION_ROTATE_180 -> 180f; ExifInterface.ORIENTATION_ROTATE_270 -> 270f; else -> 0f
        }
        return if (turn == 0f) b else Bitmap.createBitmap(b, 0, 0, b.width, b.height, Matrix().apply { postRotate(turn) }, true)
    }
}

private fun n(v: Number) = NumberFormat.getIntegerInstance(Locale.ENGLISH).format(v)
private fun tierColour(a: AP, tier: String) = when (tier) { "Legend" -> a.acc; "Old friend" -> a.yel; "Trusted" -> a.cyn; "Broken in" -> a.fg; else -> a.prp }

@Composable
private fun Photo(a: AP, car: String, version: Int, small: Boolean, modifier: Modifier) {
    val ctx = LocalContext.current
    val img by produceState<Bitmap?>(null, car, version) { value = withContext(Dispatchers.IO) { CarPhotos.load(ctx, car, small) } }
    Box(modifier.background(a.pnl2), contentAlignment = Alignment.Center) {
        val b = img
        if (b != null) Image(b.asImageBitmap(), car, Modifier.fillMaxSize(), contentScale = ContentScale.Crop) else Lbl(a, "NO PHOTO YET", a.prp, 10)
    }
}

/** garage_ui.py: a wall of your cars, a page for each, and the car finder. */
@Composable
fun GaragePage(a: AP, lapsDir: File, onBack: () -> Unit) {
    var data by remember { mutableStateOf<Garage.Data?>(null) }
    var car by remember { mutableStateOf<Garage.Car?>(null) }
    var finder by remember { mutableStateOf(false) }
    LaunchedEffect(Unit) { data = withContext(Dispatchers.IO) { Garage.load(lapsDir, File(lapsDir.parentFile ?: lapsDir, "garage.json")) } }
    car?.let { return CarPage(a, it) { car = null } }
    Page(a, "GARAGE", onBack, scroll = false) {
        val d = data
        Choices(a, listOf("MY CARS" to false, "CAR FINDER" to true), finder) { finder = it }
        if (d == null) Say(a, "Counting your laps...", a.prp)
        else if (d.cars.isEmpty()) {
            Title(a, "No cars yet")
            Say(a, "Record a lap with the car filled in on the Dashboard and it gets a page here.", a.prp)
        } else if (finder) Finder(a, d.tracks)
        else LazyColumn(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            items(d.cars) { c ->
                Column(Modifier.fillMaxWidth().background(a.pnl).border(1.dp, a.dim2).clickable { car = c }) {
                    Photo(a, c.car, 0, true, Modifier.fillMaxWidth().aspectRatio(16f / 9f))
                    Column(Modifier.padding(12.dp)) {
                        Title(a, c.car, size = 16)
                        Row {
                            Lbl(a, "${n(c.km)} km  ·  ${n(c.laps)} laps", a.prp, 12, modifier = Modifier.weight(1f))
                            Lbl(a, c.tier.uppercase(), tierColour(a, c.tier), 12, true)
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun CarPage(a: AP, c: Garage.Car, onBack: () -> Unit) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    var version by remember { mutableStateOf(0) }
    var status by remember { mutableStateOf("") }
    val save = rememberPngSaver { status = it }
    val pick = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { u: Uri? ->
        if (u != null) scope.launch { status = withContext(Dispatchers.IO) { try { CarPhotos.set(ctx, c.car, u); "" } catch (_: Throwable) { "Couldn't open that picture." } }; version++ }
    }
    Page(a, "GARAGE", onBack) {
        Photo(a, c.car, version, false, Modifier.fillMaxWidth().aspectRatio(16f / 9f))
        Title(a, c.car, size = 22)
        Lbl(a, c.tier.uppercase(), tierColour(a, c.tier), 13, true)
        Row(Modifier.fillMaxWidth()) {
            for ((big, small) in listOf(n(c.km) to "KM", n(c.laps) to "LAPS", "${c.tracks.size}" to "TRACKS", "${c.races}" to "RACES")) Column(Modifier.weight(1f)) {
                Text(big, color = a.fg, fontFamily = Impact, fontSize = 26.sp, maxLines = 1)
                Lbl(a, small, a.prp, 10)
            }
        }
        Say(a, c.story, size = 15)
        Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
            TBtn(a, if (remember(version) { CarPhotos.has(ctx, c.car) }) "CHANGE PHOTO" else "ADD PHOTO", Modifier.weight(1f)) { pick.launch(arrayOf("image/*")) }
            TBtn(a, "SAVE CARD", Modifier.weight(1f), on = true) { save("${Garage.photoName(c.car)}_card.png") { ShareCard.garagePng(c, CarPhotos.load(ctx, c.car, false), cardFonts(ctx)) } }
        }
        if (status.isNotEmpty()) Say(a, status, a.prp, 13)
        for (t in c.tracks) {
            val quickest = t.track in c.quickest
            Row(Modifier.fillMaxWidth().padding(top = 4.dp)) {
                Column(Modifier.weight(1f)) {
                    Say(a, t.track)
                    Lbl(a, "${t.laps} laps" + if (quickest) "  ·  your quickest car here" else "", if (quickest) a.grn else a.prp, 11)
                }
                Lbl(a, t.best?.let { LapMath.fmtTime(it) } ?: "--", if (quickest) a.grn else a.fg, 14, true)
            }
        }
    }
}

@Composable
private fun ColumnScope.Finder(a: AP, tracks: List<Garage.TrackCars>) {
    if (tracks.isEmpty()) { Say(a, "Finish a few laps and your cars get ranked here.", a.prp); return }
    var t by remember { mutableStateOf(tracks.maxByOrNull { it.cars.size }!!) }
    Chooser(a, "Track", tracks.map { it.track to it }, t) { t = it }
    LazyColumn(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(6.dp)) {
        item {
            val top = t.cars[0]
            Column {
                Head(a, "YOUR QUICKEST CAR HERE")
                Title(a, top.car, size = 22)
                Lbl(a, LapMath.fmtTime(top.best), a.grn, 20, true)
                if (t.cars.size == 1) Say(a, "It's the only car you've driven here, so there's nothing to compare yet.", a.prp, 13)
            }
        }
        items(t.cars.drop(1).take(8)) { c ->
            Row(Modifier.fillMaxWidth()) {
                Column(Modifier.weight(1f)) {
                    Say(a, c.car)
                    if (!c.sure) Say(a, "only ${c.laps} lap${if (c.laps != 1) "s" else ""}, it could be quicker", a.yel, 12)
                }
                Lbl(a, "+${fixed(c.gap, 2)} s", a.prp, 13)
            }
        }
        if (t.ideas.isNotEmpty()) item {
            Column {
                Head(a, "WORTH TRYING HERE")
                for (c in t.ideas) Say(a, "${c.car}, around ${LapMath.fmtTime(c.timeS, 1)}", a.cyn, 15)
                Say(a, "A guess, from how these cars compare at other tracks you've driven them on.", a.prp, 12)
            }
        }
    }
}

/** driver_ui.py: your level, what the next one takes, and your badges. */
@Composable
fun DriverPage(a: AP, lapsDir: File, onBack: () -> Unit) {
    val d by produceState<DriverLevel.Summary?>(null) { value = withContext(Dispatchers.IO) { DriverLevel.update(lapsDir, File(lapsDir.parentFile ?: lapsDir, "driver.json")) } }
    val h by produceState<Habits.Summary?>(null, d) { if (d != null) value = withContext(Dispatchers.IO) { Habits.summary(lapsDir, File(lapsDir.parentFile ?: lapsDir, "driver.json")) } }
    Page(a, "DRIVER", onBack) {
        val s = d
        if (s == null) { Say(a, "Counting your laps...", a.prp); return@Page }
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("${s.level}", Modifier.padding(end = 18.dp), color = a.fg, fontFamily = Impact, fontSize = 60.sp)
            Column(Modifier.weight(1f)) {
                Title(a, s.rank, size = 20)
                Box(Modifier.fillMaxWidth().padding(vertical = 6.dp).height(10.dp).background(a.dim2)) {
                    Box(Modifier.fillMaxHeight().fillMaxWidth(((s.xp - s.from).toFloat() / (s.to - s.from)).coerceIn(0f, 1f)).background(a.acc))
                }
                Say(a, "${s.to - s.xp} XP to level ${s.level + 1}", a.prp, 13)
            }
        }
        Say(a, "${s.laps} laps, ${s.races} races, ${s.bests} times you beat your best", a.prp, 13)
        h?.let { if (it.longest > 0) Say(a, "${it.streak} day${if (it.streak != 1) "s" else ""} in a row, ${it.longest} at your longest." + (if (it.onThisDay.isNotEmpty()) "\n${it.onThisDay}" else ""), a.cyn, 14) }
        for (row in s.badges.chunked(2)) Row(Modifier.fillMaxWidth().height(IntrinsicSize.Min), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            for (b in row) Column(Modifier.weight(1f).fillMaxHeight().background(a.pnl).border(1.dp, if (b.got) a.yel else a.dim2).padding(12.dp)) {
                Title(a, b.name, if (b.got) a.yel else a.prp, 15)
                Say(a, b.what, if (b.got) a.fg else a.prp, 12)
                Lbl(a, if (b.got) "DONE" else "${b.have} / ${b.need}", if (b.got) a.grn else a.prp, 12, true)
            }
        }
    }
}
