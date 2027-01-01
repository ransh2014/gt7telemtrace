package app.trace

import android.os.Bundle
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.trace.telemetry.Packet
import app.trace.telemetry.TelemetryClient
import kotlinx.coroutines.delay

class MainActivity : ComponentActivity() {
    private lateinit var live: LiveController
    @android.annotation.SuppressLint("RestrictedApi")     // overriding it in our own activity is fine; lint mistakes it for the androidx internal
    override fun dispatchKeyEvent(event: android.view.KeyEvent): Boolean {
        if (::live.isInitialized && !Demo.on && event.action == android.view.KeyEvent.ACTION_DOWN && event.repeatCount == 0 && live.engineer.onKey(event.keyCode)) return true
        return super.dispatchKeyEvent(event)
    }
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        if (android.os.Build.VERSION.SDK_INT >= 33 && checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS) != android.content.pm.PackageManager.PERMISSION_GRANTED)
            requestPermissions(arrayOf(android.Manifest.permission.POST_NOTIFICATIONS, android.Manifest.permission.RECORD_AUDIO), 7)
        else if (checkSelfPermission(android.Manifest.permission.RECORD_AUDIO) != android.content.pm.PackageManager.PERMISSION_GRANTED)
            requestPermissions(arrayOf(android.Manifest.permission.RECORD_AUDIO), 8)
        live = LiveController(applicationContext)
        live.start()
        kotlin.concurrent.thread(isDaemon = true, name = "trace-backup") { BackupPlace(applicationContext, live.lapsDir).auto() }
        val lapCtl = LapController(live.lapsDir)
        val raceCtl = RaceController(live.lapsDir)
        setContent {
            var tool by remember { mutableStateOf<Tool?>(null) }
            var light by remember { mutableStateOf(false) }
            val a = if (light) AP.Light else AP.Dark
            var extra by remember { mutableStateOf<MyPage?>(null) }
            var demo by remember { mutableStateOf<Demo?>(null) }
            val now = demo?.live ?: live
            val leave = { tool = null; demo?.stop(); demo = null }
            val demoLaps = remember(demo) { demo?.let { LapController(it.live.lapsDir) } }
            LaunchedEffect(demo) { val d = demo; if (d != null && demoLaps != null) { demoLaps.setA(d.files[0]); demoLaps.setB(d.files[1]) } }
            val startDemo = { t: Tool ->
                if (live.raceRec || live.recLapState == 2) "Stop the recording first."
                else try { demo = Demo(applicationContext, live).also { this.demo = it }; tool = t; "" } catch (e: Exception) { live.hold = false; "The demo couldn't start: ${e.message}" }
            }
            LaunchedEffect(live.online, live.keepAwake, tool) {
                if (demo != null || live.online || live.keepAwake) window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON) else window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
            }
            // desktop window-title pattern "TRACE <version> - <Tool name>", shown in the recent-apps switcher
            val titleFmt = getString(R.string.window_title_fmt)
            val names = mapOf(null to getString(R.string.launcher_window_tool), Tool.LIVE to getString(R.string.tool_live), Tool.LAPS to getString(R.string.tool_lap), Tool.RACE to getString(R.string.tool_race))
            LaunchedEffect(tool) { setTaskDescription(android.app.ActivityManager.TaskDescription(titleFmt.format(live.versionName(), names[tool]))) }
            LaunchedEffect(tool) {
                val t = tool
                if (t != null && demo == null && live.analyticsOn) Analytics.track(when (t) { Tool.LIVE -> "dashboard"; Tool.LAPS -> "lap_analyst"; Tool.RACE -> "race_analyst" }, live.versionName())
            }
            BackHandler(enabled = tool != null || extra != null) { if (extra != null) extra = null else leave() }
            // TRACE AI shows its warning screen once, before anything else; TRACE Lite passes straight through
            AiGate(a) {
            val close = { extra = null }
            if (extra != null) when (extra) {
                MyPage.RECORDS -> RecordsScreen(a, live.lapsDir, close)
                MyPage.PROGRESS -> ProgressPage(a, live.lapsDir, close)
                MyPage.DRIVER -> DriverPage(a, live.lapsDir, close)
                MyPage.GARAGE -> GaragePage(a, live.lapsDir, close)
                MyPage.PADDOCK -> PaddockPage(a, live, close)
                MyPage.BACKUP -> BackupPage(a, live.lapsDir, close)
                null -> {}
            } else
            Column(Modifier.fillMaxSize().background(if (tool == Tool.LIVE) D.bg else a.bg)) {
                Box(Modifier.weight(1f)) {
                    when (tool) {
                        null -> Launcher(a, light, live.lapsDir, live.versionName(), !live.updateOn, { live.onUpdate(!it) }, { light = !light }, { extra = it }, startDemo) { tool = it }
                        Tool.LIVE -> LiveScreen(now) { leave() }
                        Tool.LAPS -> LapScreen(demoLaps ?: lapCtl, a, now.engineer::readOut) { leave() }
                        Tool.RACE -> RaceScreen(raceCtl, a, live.engineer::readOut) { leave() }
                    }
                }
                if (tool != null) NavBar(tool!!, demo != null) { tool = it }
            }
            }
        }
    }
    private var demo: Demo? = null
    override fun onDestroy() { if (Demo.on) demo?.stop(); live.stop(); live.engineer.shutdown(); super.onDestroy() }
}

@Composable
private fun NavBar(cur: Tool, demo: Boolean, onPick: (Tool) -> Unit) {
    Row(Modifier.fillMaxWidth().background(D.hdr).navigationBarsPadding().padding(8.dp, 6.dp), horizontalArrangement = Arrangement.spacedBy(4.dp)) {
        for ((t, n) in listOf(Tool.LIVE to stringResource(R.string.tool_live), Tool.LAPS to stringResource(R.string.tool_lap), Tool.RACE to stringResource(R.string.tool_race)).filter { !demo || it.first != Tool.RACE }) {
            Box(Modifier.weight(1f).height(48.dp).background(if (t == cur) D.acc else D.hdr).clickable { onPick(t) }, contentAlignment = Alignment.Center) {
                Text(n, color = if (t == cur) androidx.compose.ui.graphics.Color.White else D.fg, fontFamily = Mono, fontWeight = FontWeight.Bold, fontSize = 12.sp, maxLines = 1)
            }
        }
    }
}
