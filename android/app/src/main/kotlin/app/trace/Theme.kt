package app.trace

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight

/** The TRACE website's fonts (all SIL OFL), bundled in res/font -- same families as the PC apps. */
val Mono = FontFamily(                                   // JetBrains Mono: data, labels
    Font(R.font.jetbrainsmono_regular, FontWeight.Normal),
    Font(R.font.jetbrainsmono_bold, FontWeight.Bold),
)
val Display = FontFamily(                                // Sora: titles
    Font(R.font.sora_regular, FontWeight.Normal),
    Font(R.font.sora_bold, FontWeight.Bold),
)
val Body = FontFamily(                                   // Manrope: prose
    Font(R.font.manrope_regular, FontWeight.Normal),
    Font(R.font.manrope_bold, FontWeight.Bold),
)
val Impact = FontFamily(Font(R.font.anton_regular, FontWeight.Normal))   // Anton: big numerals

private fun c(v: Long) = Color(0xFF000000 or v)

/** theme.ACCENTS: TRACE's own colour, picked in the Paddock: (main, dark, light enough to read as text). Warnings don't use it. */
object Accent {
    val ALL = linkedMapOf(
        "red" to Triple(0xFFc8102e, 0xFF8c0c22, 0xFFe2455a),
        "orange" to Triple(0xFFc2540a, 0xFF8a3b07, 0xFFf08a3c),
        "gold" to Triple(0xFF96700f, 0xFF6b500b, 0xFFdcb44e),
        "green" to Triple(0xFF23804a, 0xFF185a34, 0xFF4fbf7c),
        "teal" to Triple(0xFF1d7a73, 0xFF145651, 0xFF52c4b8),
        "blue" to Triple(0xFF1f64c4, 0xFF16478c, 0xFF6aa5f0),
        "purple" to Triple(0xFF7440c4, 0xFF522d8b, 0xFFa986ec),
        "pink" to Triple(0xFFbf2f7c, 0xFF882158, 0xFFee74b0),
    )
    var name by mutableStateOf("red")
    private val now get() = ALL[name] ?: ALL.getValue("red")
    val main get() = now.first
    val light get() = now.third
}

/** Live Dashboard palette -- the website's tokens (see theme.py on the PC side). */
object D {
    val bg = c(0x08080a); val pnl = c(0x0e0e11); val tile = c(0x202024); val hdr = c(0x17171b)
    val acc get() = Color(Accent.light); val hi = c(0x5fb3a8); val fg = c(0xf2f0ec); val dim = c(0x605e68)
    val good = c(0x3c9a5f); val amb = c(0xc9a24b); val red = c(0xe2455a); val cold = c(0x1c5c58)
    val blue = c(0x4da3ff); val map = c(0x050506); val trough = c(0x202024); val log = c(0x5fb3a8); val frame = c(0x2f2f31)
}

/** Lap / Race Analyst + launcher palette. */
data class AP(
    val bg: Color, val pnl: Color, val pnl2: Color, val dim2: Color, val acc: Color, val cyn: Color,
    val grn: Color, val yel: Color, val org: Color, val prp: Color, val fg: Color, val dim: Color,
    val bad: Color,    // warnings and mistakes: red whatever the accent is
    val blue: Color,   // links / "update available": a clear blue, not the petrol teal (theme.py BLUE_LINK)
) {
    companion object {
        val Dark get() = AP(c(0x08080a), c(0x0e0e11), c(0x17171b), c(0x202024), Color(Accent.light), c(0x5fb3a8),
            c(0x3c9a5f), c(0xc9a24b), c(0xc8102e), c(0x96949c), c(0xf2f0ec), c(0x605e68), c(0xe2455a), c(0x4da3ff))
        val Light get() = AP(c(0xf4f2ee), c(0xffffff), c(0xebe8e2), c(0xe2dfd8), Color(Accent.main), c(0x1c5c58),
            c(0x23743f), c(0x8a6a1c), c(0x8c0c22), c(0x55535c), c(0x16161a), c(0x7a7880), c(0xc8102e), c(0x1f6fd1))
    }
}
