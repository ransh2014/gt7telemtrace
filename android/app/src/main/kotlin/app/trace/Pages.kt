package app.trace

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Checkbox
import androidx.compose.material3.CheckboxDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Dialog

/** What the newer screens share: one page with a title and a way back, plain text, big buttons and labelled choices. */
@Composable
fun Page(a: AP, title: String, onBack: () -> Unit, scroll: Boolean = true, content: @Composable ColumnScope.() -> Unit) {
    BackHandler(onBack = onBack)
    Column(Modifier.fillMaxSize().background(a.bg).statusBarsPadding().navigationBarsPadding()) {
        ToolHeader(title, a.pnl2, a.acc, a.cyn, a.pnl, a.fg, onBack)
        val body = Modifier.fillMaxWidth().weight(1f)
        Column((if (scroll) body.verticalScroll(rememberScrollState()) else body).padding(horizontal = 16.dp, vertical = 12.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp), content = content)
    }
}

@Composable
fun Say(a: AP, text: String, color: Color = a.fg, size: Int = 14, modifier: Modifier = Modifier) =
    Text(text, modifier, color = color, fontFamily = Body, fontSize = size.sp, lineHeight = (size + 6).sp)

@Composable
fun Title(a: AP, text: String, color: Color = a.fg, size: Int = 20, modifier: Modifier = Modifier) =
    Text(text, modifier, color = color, fontFamily = Display, fontWeight = FontWeight.Bold, fontSize = size.sp, lineHeight = (size + 6).sp)

@Composable
fun Head(a: AP, text: String) = Text(text, Modifier.padding(top = 10.dp), color = a.prp, fontFamily = Mono, fontWeight = FontWeight.Bold, fontSize = 11.sp)

@Composable
fun Tick(a: AP, text: String, on: Boolean, onChange: (Boolean) -> Unit) =
    Row(Modifier.fillMaxWidth().heightIn(min = 44.dp).clickable { onChange(!on) }, verticalAlignment = Alignment.CenterVertically) {
        Checkbox(on, onChange, colors = CheckboxDefaults.colors(checkedColor = a.acc, uncheckedColor = a.prp, checkmarkColor = Color.White))
        Say(a, text, modifier = Modifier.weight(1f))
    }

/** Buttons side by side, the chosen one lit. */
@Composable
fun <T> Choices(a: AP, options: List<Pair<String, T>>, now: T?, onPick: (T) -> Unit) =
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(4.dp)) {
        for ((text, v) in options) TBtn(a, text, Modifier.weight(1f), on = v == now) { onPick(v) }
    }

/** A long list to pick one from. */
@Composable
fun <T> PickFrom(a: AP, title: String, options: List<Pair<String, T>>, onPick: (T) -> Unit, onDismiss: () -> Unit) =
    Dialog(onDismissRequest = onDismiss) {
        Column(Modifier.fillMaxWidth().heightIn(max = 560.dp).background(a.bg).border(1.dp, a.dim2).verticalScroll(rememberScrollState()).padding(10.dp)) {
            Lbl(a, title, a.cyn, 13, true)
            for ((text, v) in options) {
                Say(a, text, modifier = Modifier.fillMaxWidth().clickable { onPick(v) }.padding(vertical = 11.dp))
                Box(Modifier.fillMaxWidth().height(1.dp).background(a.dim2))
            }
            Spacer(Modifier.height(8.dp))
            TBtn(a, "Close", Modifier.fillMaxWidth(), onClick = onDismiss)
        }
    }

/** A button that shows the current choice and opens the list. */
@Composable
fun <T> Chooser(a: AP, title: String, options: List<Pair<String, T>>, now: T, onPick: (T) -> Unit) {
    var open by remember { mutableStateOf(false) }
    TBtn(a, (options.firstOrNull { it.second == now }?.first ?: options.firstOrNull()?.first ?: "") + "  ▾", Modifier.fillMaxWidth()) { open = true }
    if (open) PickFrom(a, title, options, { open = false; onPick(it) }) { open = false }
}
