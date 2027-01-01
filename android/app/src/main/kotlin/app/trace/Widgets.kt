package app.trace

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Dialog
import app.trace.telemetry.LapBook
import app.trace.telemetry.LapIndex
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

@Composable
fun TBtn(a: AP, text: String, modifier: Modifier = Modifier, on: Boolean = false, color: Color = a.fg, onClick: () -> Unit) {
    Box(modifier.height(40.dp).background(if (on) a.acc else a.pnl2).clickable(onClick = onClick).padding(horizontal = 10.dp), contentAlignment = Alignment.Center) {
        Text(text, color = if (on) Color.White else color, fontFamily = Mono, fontWeight = FontWeight.Bold, fontSize = 12.sp, maxLines = 1)
    }
}

@Composable
fun Card(a: AP, title: String, modifier: Modifier = Modifier, accent: Color = a.cyn, content: @Composable ColumnScope.() -> Unit) {
    Column(modifier.fillMaxWidth().background(a.pnl).padding(10.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Text(title, color = accent, fontFamily = Mono, fontWeight = FontWeight.Bold, fontSize = 12.sp)
        content()
    }
}

@Composable
fun Lbl(a: AP, text: String, color: Color = a.fg, size: Int = 12, bold: Boolean = false, modifier: Modifier = Modifier) =
    Text(text, modifier, color = color, fontFamily = Mono, fontWeight = if (bold) FontWeight.Bold else FontWeight.Normal, fontSize = size.sp)

@Composable
fun Field(a: AP, value: String, hint: String, modifier: Modifier = Modifier, onChange: (String) -> Unit) {
    Box(modifier.height(40.dp).background(a.pnl2).border(1.dp, a.dim2).padding(horizontal = 8.dp), contentAlignment = Alignment.CenterStart) {
        if (value.isEmpty()) Text(hint, color = a.dim, fontFamily = Mono, fontSize = 12.sp)
        BasicTextField(value, onChange, singleLine = true, textStyle = TextStyle(color = a.fg, fontFamily = Mono, fontSize = 13.sp), cursorBrush = SolidColor(a.cyn), modifier = Modifier.fillMaxWidth())
    }
}

/** Saved-lap search dialog: car / track / date filters over the lap index (newest first). */
@Composable
fun LapPicker(a: AP, ctl: LapController, title: String, onPick: (LapIndex.Row) -> Unit, onDismiss: () -> Unit) {
    var car by remember { mutableStateOf("") }
    var track by remember { mutableStateOf("") }
    var date by remember { mutableStateOf("") }
    var only by remember { mutableStateOf(false) }
    var gone by remember { mutableStateOf<java.io.File?>(null) }
    var note by remember { mutableStateOf("") }
    val scope = rememberCoroutineScope()
    val rows = ctl.rows
    val shown = remember(rows, car, track, date, only, ctl.stars) { LapIndex.filter(rows, car, track, date).filter { !only || LapBook.id(it) in ctl.stars } }
    Dialog(onDismissRequest = onDismiss) {
        Column(Modifier.fillMaxWidth().heightIn(max = 560.dp).background(a.bg).border(1.dp, a.dim2).padding(10.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Lbl(a, title, a.cyn, 13, true)
            Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                Field(a, car, "car", Modifier.weight(1f)) { car = it }
                Field(a, track, "track", Modifier.weight(1f)) { track = it }
                Field(a, date, "date", Modifier.weight(0.7f)) { date = it }
            }
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Lbl(a, "${shown.size} laps", a.dim, 11, modifier = Modifier.weight(1f))
                TBtn(a, "\u2605 only", on = only, color = a.yel) { only = !only }
            }
            if (note.isNotEmpty()) Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Lbl(a, note, a.prp, 12, modifier = Modifier.weight(1f))
                gone?.let { slot -> TBtn(a, "UNDO", color = a.cyn) { scope.launch { note = withContext(Dispatchers.IO) { try { ctl.book.restore(slot); "It's back." } catch (e: Exception) { e.message ?: "Couldn't put it back." } }; gone = null; ctl.refresh() } } }
            }
            LazyColumn(Modifier.weight(1f, fill = false)) {
                items(shown) { r ->
                    val id = LapBook.id(r)
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Column(Modifier.weight(1f).clickable { onPick(r) }.padding(vertical = 7.dp)) {
                            Lbl(a, "${r.date} | ${r.lapTime}", a.yel, 12, true)
                            Lbl(a, "${r.car} | ${r.track}", a.fg, 11)
                        }
                        Text(if (id in ctl.stars) "\u2605" else "\u2606", Modifier.clickable { scope.launch { ctl.star(id) } }.padding(12.dp, 8.dp), color = a.yel, fontSize = 20.sp)
                        Text("\u2715", Modifier.clickable {
                            scope.launch {
                                withContext(Dispatchers.IO) { try { ctl.book.delete(r.path) to "Deleted. It waits ${LapBook.KEEP_DAYS} days in Deleted laps." } catch (e: Exception) { null to (e.message ?: "Couldn't delete it.") } }
                                    .let { gone = it.first; note = it.second }
                                ctl.refresh()
                            }
                        }.padding(12.dp, 8.dp), color = a.acc, fontSize = 18.sp)
                    }
                    Box(Modifier.fillMaxWidth().height(1.dp).background(a.dim2))
                }
            }
            TBtn(a, "Close", Modifier.fillMaxWidth(), onClick = onDismiss)
        }
    }
}

/** The desktop header: small red "GT7 TRACE" over the big teal tool title, status + "← Menu" on the right. */
@Composable
fun ToolHeader(title: String, bg: Color, brand: Color, titleColor: Color, btnBg: Color, btnFg: Color, onMenu: () -> Unit, trailing: @Composable RowScope.() -> Unit = {}) {
    Row(Modifier.fillMaxWidth().background(bg).padding(12.dp, 8.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        Column(Modifier.weight(1f)) {
            Text(stringResource(R.string.header_brand), color = brand, fontFamily = Mono, fontWeight = FontWeight.Bold, fontSize = 10.sp, maxLines = 1)
            Text(title, color = titleColor, fontFamily = Display, fontWeight = FontWeight.Bold, fontSize = 18.sp, maxLines = 1)
        }
        trailing()
        Box(Modifier.height(36.dp).background(btnBg).clickable(onClick = onMenu).padding(horizontal = 10.dp), contentAlignment = Alignment.Center) {
            Text(stringResource(R.string.menu_button), color = btnFg, fontFamily = Mono, fontSize = 12.sp, maxLines = 1)
        }
    }
}
