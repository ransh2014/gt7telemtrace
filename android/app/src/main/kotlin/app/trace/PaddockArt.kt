package app.trace

import android.content.Context
import android.graphics.*
import android.graphics.pdf.PdfDocument
import androidx.core.content.res.ResourcesCompat
import app.trace.telemetry.CheatSheet
import app.trace.telemetry.LapMath
import app.trace.telemetry.Units
import app.trace.telemetry.fixed
import java.io.ByteArrayOutputStream
import java.util.Locale
import kotlin.math.max
import kotlin.math.min

/** The two pictures the Paddock and the Race Analyst make: the cheat sheet to print (cheatsheet.render) and the race poster (poster.render). */
class PaddockArt(ctx: Context) {
    private fun face(id: Int) = ResourcesCompat.getFont(ctx0, id) ?: Typeface.MONOSPACE
    private val ctx0 = ctx.applicationContext
    private val mono = face(R.font.jetbrainsmono_regular); private val monoBold = face(R.font.jetbrainsmono_bold)
    private val display = face(R.font.sora_bold); private val body = face(R.font.manrope_regular); private val bodyBold = face(R.font.manrope_bold); private val anton = face(R.font.anton_regular)

    private fun ink(hex: Long) = (0xFF000000 or hex).toInt()
    private fun brush(f: Typeface, size: Float, colour: Int, align: Paint.Align) = Paint(Paint.ANTI_ALIAS_FLAG).apply { typeface = f; textSize = size; color = colour; textAlign = align }

    /** Text with its middle at [cy], made smaller until it fits [room]. */
    private fun Canvas.put(s: String, x: Float, cy: Float, f: Typeface, size: Float, colour: Int, align: Paint.Align = Paint.Align.LEFT, room: Float = Float.MAX_VALUE, least: Float = 12f) {
        val p = brush(f, size, colour, align)
        while (p.textSize > least && p.measureText(s) > room) p.textSize -= 2f
        drawText(s, x, cy - (p.fontMetrics.ascent + p.fontMetrics.descent) / 2f, p)
    }

    /** The driven line inside [box], keeping its shape. Returns where a spot on the track is in the picture. */
    private fun Canvas.map(x: DoubleArray, z: DoubleArray, box: RectF, colour: Int, width: Float): (Double, Double) -> PointF {
        val x0 = x.min(); val z0 = z.min()
        val dx = (x.max() - x0).takeIf { it > 0 } ?: 1.0; val dz = (z.max() - z0).takeIf { it > 0 } ?: 1.0
        val k = min(box.width() / dx, box.height() / dz)
        val ox = box.left + (box.width() - dx * k) / 2; val oz = box.top + (box.height() - dz * k) / 2
        fun at(a: Double, b: Double) = PointF((ox + (a - x0) * k).toFloat(), (oz + (b - z0) * k).toFloat())
        val path = Path()
        for (i in x.indices) at(x[i], z[i]).let { if (i == 0) path.moveTo(it.x, it.y) else path.lineTo(it.x, it.y) }
        drawPath(path, Paint(Paint.ANTI_ALIAS_FLAG).apply { color = colour; style = Paint.Style.STROKE; strokeWidth = width; strokeCap = Paint.Cap.ROUND; strokeJoin = Paint.Join.ROUND })
        return ::at
    }

    /** A4 at 150 dpi. White, so it prints without emptying the printer. */
    fun sheet(s: CheatSheet.Sheet): Bitmap {
        val w = 1240; val h = 1754; val m = 80f
        val bmp = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888)
        val c = Canvas(bmp)
        val dark = ink(0x111111); val soft = ink(0x666666); val red = ink(0xc8102e)
        c.drawColor(Color.WHITE)
        c.drawRect(0f, 0f, w.toFloat(), 14f, Paint().apply { color = red })
        c.put(s.track, m, 95f, display, 54f, dark, room = w - 2 * m)
        c.put(s.car, m, 162f, body, 30f, soft, room = w - 2 * m - 330f)
        c.put("from your ${LapMath.fmtTime(s.timeS)}", w - m, 162f, monoBold, 28f, red, Paint.Align.RIGHT)
        var top = 230f
        if (s.x != null && s.z != null && s.x!!.size > 2) {
            val at = c.map(s.x!!, s.z!!, RectF(m + 40, top + 20, w - m - 40, top + 500), red, 7f)
            for (r in s.rows) if (r.x != null && r.z != null) {
                val p = at(r.x!!, r.z!!)
                c.drawCircle(p.x, p.y, 19f, Paint(Paint.ANTI_ALIAS_FLAG).apply { color = Color.WHITE })
                c.drawCircle(p.x, p.y, 19f, Paint(Paint.ANTI_ALIAS_FLAG).apply { color = red; style = Paint.Style.STROKE; strokeWidth = 3f })
                c.put("${r.number}", p.x, p.y, monoBold, 19f, dark, Paint.Align.CENTER)
            }
            top += 560f
        }
        for ((x, text, side) in listOf(Triple(m, "TURN", Paint.Align.LEFT), Triple(m + 560, "GEAR", Paint.Align.CENTER), Triple(m + 760, "BRAKE", Paint.Align.CENTER), Triple(w - m, "SLOWEST ${Units.speedUnit}", Paint.Align.RIGHT)))
            c.put(text, x, top + 10, mono, 20f, soft, side)
        top += 36f
        val step = min(62f, (h - top - 110f) / max(1, s.rows.size)); val size = max(13f, step * 0.5f)
        for (r in s.rows) {
            c.drawLine(m, top, w - m, top, Paint().apply { color = ink(0xdddddd); strokeWidth = 1f })
            val y = top + step / 2
            c.put("${r.number}  ${r.name}".trimEnd(), m, y, bodyBold, size, dark, room = 490f)
            c.put(r.gear?.toString() ?: "-", m + 560, y, monoBold, size, dark, Paint.Align.CENTER)
            c.put(CheatSheet.brakeWords(r), m + 760, y, mono, size, if (r.brakeM == null) soft else dark, Paint.Align.CENTER)
            c.put(fixed(Units.speed(r.slowKmh), 0), w - m, y, monoBold, size, red, Paint.Align.RIGHT)
            top += step
        }
        if (s.rows.isEmpty()) c.put("TRACE found no corners in this lap.", m, top + 40, body, 28f, soft)
        c.put("Made with TRACE. Brake distances are counted to the slowest point of the corner.", m, h - 60f, body, 20f, soft)
        return bmp
    }

    fun pdf(page: Bitmap): ByteArray {
        val doc = PdfDocument()                     // points: A4 is 595 x 842
        val p = doc.startPage(PdfDocument.PageInfo.Builder(595, 842, 1).create())
        p.canvas.drawBitmap(page, null, RectF(0f, 0f, 595f, 842f), Paint(Paint.FILTER_BITMAP_FLAG))
        doc.finishPage(p)
        return ByteArrayOutputStream().also { doc.writeTo(it); doc.close() }.toByteArray()
    }

    /** 1080 x 1350: the track, the car, every lap and the best one. Only numbers read from the recording. */
    fun poster(spec: CardSpec): ByteArray {
        val w = 1080; val h = 1350; val m = 70f
        val bmp = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888)
        val c = Canvas(bmp)
        val txt = ink(0xf2f0ec); val mid = ink(0x96949c); val dim = ink(0x605e68); val accent = Accent.light.toInt()
        c.drawColor(ink(0x08080a))
        c.drawRect(0f, 0f, w.toFloat(), 10f, Paint().apply { color = Accent.main.toInt() })
        c.put("RACE", m, 64f, monoBold, 24f, accent)
        c.put(spec.date, w - m, 64f, mono, 24f, mid, Paint.Align.RIGHT)
        c.put(spec.track.uppercase(Locale.ROOT), m, 150f, anton, 96f, txt, room = w - 2 * m, least = 30f)
        c.put(spec.car, m, 235f, body, 34f, mid, room = w - 2 * m)
        spec.map?.takeIf { it.x.size > 2 }?.let { p ->
            val box = RectF(m + 40, 300f, w - m - 40, 800f)
            c.map(p.x, p.z, box, ink(0x3a3a40), 26f); c.map(p.x, p.z, box, accent, 8f)
        }
        c.put(spec.bigLabel, m, 872f, mono, 24f, mid)
        c.put(spec.bigValue, m, 955f, anton, 110f, txt, room = 520f)
        var x = w - m
        for ((label, value) in spec.tiles.reversed()) {
            c.put(label, x, 872f, mono, 24f, mid, Paint.Align.RIGHT)
            c.put(value, x, 920f, display, 40f, txt, Paint.Align.RIGHT)
            x -= max(brush(display, 40f, txt, Paint.Align.LEFT).measureText(value), 120f) + 50f
        }
        // one bar a lap: the quicker the lap, the taller the bar
        val laps = spec.chart.y.toList()
        if (laps.isNotEmpty()) {
            val lo = laps.min(); val hi = laps.max(); val gap = if (laps.size < 30) 8f else 2f
            val bw = min(90f, (w - 2 * m + gap) / laps.size - gap)
            for ((i, t) in laps.withIndex()) {
                val tall = (0.25 + 0.75 * if (hi > lo) (hi - t) / (hi - lo) else 1.0).toFloat()
                val x0 = m + i * (bw + gap); val best = i == spec.chart.best
                c.drawRect(x0, 1250f - 190f * tall, x0 + bw, 1250f, Paint().apply { color = if (best) accent else ink(0x202024) })
                if (bw >= 78) c.put(LapMath.fmtTime(t, 1), x0 + bw / 2, 1272f, mono, 18f, if (best) txt else mid, Paint.Align.CENTER)
            }
        }
        c.put("TRACE", m, h - 40f, display, 24f, txt)
        c.put("gt7trace.netlify.app", w - m, h - 40f, mono, 20f, dim, Paint.Align.RIGHT)
        return png(bmp)
    }

    companion object {
        fun png(b: Bitmap): ByteArray = ByteArrayOutputStream().also { b.compress(Bitmap.CompressFormat.PNG, 100, it) }.toByteArray()
    }
}
