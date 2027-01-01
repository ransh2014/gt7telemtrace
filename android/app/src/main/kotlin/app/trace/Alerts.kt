package app.trace

import android.Manifest
import android.app.NotificationChannel
import android.app.NotificationManager
import android.content.Context
import android.content.pm.PackageManager
import android.media.AudioManager
import android.media.ToneGenerator
import android.os.Build
import android.speech.tts.TextToSpeech
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import app.trace.telemetry.Versions
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.InetAddress
import java.net.ServerSocket
import java.net.URL
import java.util.Locale
import kotlin.concurrent.thread

/** voice.PERSONAS: who words the spoken fuel and tyre alerts. The race engineer has personalities of its own. */
object Personas {
    class P(val label: String, val lead: String, val fuel: String, val fuelLaps: String, val hot: String, val cold: String)
    val ALL = linkedMapOf(
        "standard" to P("Standard", "", "Fuel low", "Fuel low. About {laps} laps left", "Tyres overheating", "Tyres cold"),
        "engineer" to P("Race engineer", "Radio check. ", "Engineer here. Fuel is getting low, start saving", "Engineer here. Fuel is getting low, about {laps} laps in the tank",
            "Engineer here. Tyres are overheating, ease off the slides", "Engineer here. Tyres are cold, build the temperature"),
        "coach" to P("Friendly coach", "Heads up. ", "Heads up, fuel is running low", "Heads up, fuel is running low, roughly {laps} laps left",
            "Heads up, the tyres are getting hot", "Heads up, the tyres are still cold"),
        "terse" to P("Terse", "", "Fuel", "Fuel, {laps} laps", "Tyres hot", "Tyres cold"))
    @Volatile var now = "standard"
    val p get() = ALL[now] ?: ALL.getValue("standard")
    fun lead(text: String) = p.lead + text
}

/** voice.AlertAnnouncer: turns per-frame alert flags into a few spoken lines. Pure -- feed it the time. */
class AlertAnnouncer(private val repeatS: Double = 60.0, private val clearS: Double = 5.0) {
    private val spokenAt = HashMap<String, Double>()
    private val offSince = HashMap<String, Double>()
    private val repeats = mapOf("fuel" to true, "hot" to true, "cold" to false)
    fun reset() { spokenAt.clear(); offSince.clear() }
    fun update(active: Set<String>, now: Double, fuelLaps: Double? = null): List<String> {
        val out = ArrayList<String>()
        for (kind in listOf("fuel", "hot", "cold")) {
            if (kind in active) {
                offSince.remove(kind)
                val last = spokenAt[kind]
                if (last == null || (repeats[kind] == true && now - last >= repeatS)) { spokenAt[kind] = now; out.add(message(kind, fuelLaps)) }
            } else if (kind in spokenAt) {
                val since = offSince.getOrPut(kind) { now }
                if (now - since >= clearS) { spokenAt.remove(kind); offSince.remove(kind) }
            }
        }
        return out
    }
    private fun message(kind: String, fuelLaps: Double?) = when {
        kind == "fuel" && fuelLaps != null && fuelLaps > 0 && fuelLaps < 99 -> Personas.p.fuelLaps.replace("{laps}", "%.1f".format(Locale.ROOT, fuelLaps))
        kind == "fuel" -> Personas.p.fuel
        kind == "hot" -> Personas.p.hot
        else -> Personas.p.cold
    }
}

/** voice.py + notify.py: spoken alerts (Android TextToSpeech, alert sound if no voice) and phone notifications. */
class Alerts(private val ctx: Context) {
    private var tts: TextToSpeech? = null
    private var ttsReady = false
    private val chan = "trace_alerts"
    private var nid = 100

    init {
        if (Build.VERSION.SDK_INT >= 26) {
            val nm = ctx.getSystemService(NotificationManager::class.java)
            nm.createNotificationChannel(NotificationChannel(chan, "TRACE alerts", NotificationManager.IMPORTANCE_DEFAULT))
        }
    }

    fun voiceAvailable(): Boolean = ttsReady

    fun prepareVoice() {
        if (tts != null) return
        tts = TextToSpeech(ctx.applicationContext) { st ->
            ttsReady = st == TextToSpeech.SUCCESS
            if (ttsReady) tts?.language = Locale.getDefault()
        }
    }

    fun speak(text: String) {
        try {
            prepareVoice()
            if (ttsReady) tts?.speak(app.trace.telemetry.Units.text(text), TextToSpeech.QUEUE_ADD, null, "trace-${System.nanoTime()}") else beep()
        } catch (_: Exception) { beep() }
    }

    fun beep() {
        try {
            val tg = ToneGenerator(AudioManager.STREAM_NOTIFICATION, 80)
            tg.startTone(ToneGenerator.TONE_PROP_BEEP2, 250)
            thread(isDaemon = true) { Thread.sleep(500); tg.release() }
        } catch (_: Exception) {}
    }

    private var shiftTone: ToneGenerator? = null
    /** sounds.beep: one short beep. The tone generator is kept, so it sounds the moment it's asked for. */
    fun shiftBeep() {
        try { (shiftTone ?: ToneGenerator(AudioManager.STREAM_MUSIC, 90).also { shiftTone = it }).startTone(ToneGenerator.TONE_PROP_BEEP, 90) } catch (_: Exception) { shiftTone = null }
    }

    private val playing = java.util.Collections.synchronizedSet(HashSet<android.media.MediaPlayer>())       // held, or Android could tidy a player away mid-sound
    /** Play a sound to the end, next to whatever is being said. [from]: null for TRACE's own cheer, else a file you picked. */
    fun play(from: android.net.Uri?, failed: () -> Unit = {}) {
        val p = android.media.MediaPlayer()
        playing.add(p)
        try {
            p.setAudioAttributes(android.media.AudioAttributes.Builder().setUsage(android.media.AudioAttributes.USAGE_MEDIA).build())
            if (from == null) ctx.assets.openFd("cheer.wav").use { p.setDataSource(it.fileDescriptor, it.startOffset, it.length) } else p.setDataSource(ctx, from)
            p.setOnCompletionListener { playing.remove(it); it.release() }
            p.setOnErrorListener { mp, _, _ -> playing.remove(mp); mp.release(); failed(); true }
            p.setOnPreparedListener { it.start() }
            p.prepareAsync()
        } catch (_: Exception) { playing.remove(p); p.release(); failed() }
    }

    /** Loud repeating siren on the alarm stream, for a low-battery warning nobody has acknowledged. */
    fun siren() {
        thread(isDaemon = true, name = "trace-siren") {
            try {
                val tg = ToneGenerator(AudioManager.STREAM_ALARM, 100)
                repeat(3) { tg.startTone(ToneGenerator.TONE_CDMA_ALERT_CALL_GUARD, 300); Thread.sleep(450) }
                tg.release()
            } catch (_: Exception) {}
        }
    }

    /** notify.notify: a phone notification plus the alert sound. Never throws. */
    fun notify(title: String, message: String, sound: Boolean = true) {
        if (sound) beep()
        try {
            if (Build.VERSION.SDK_INT >= 33 && ContextCompat.checkSelfPermission(ctx, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) return
            val n = NotificationCompat.Builder(ctx, chan).setSmallIcon(android.R.drawable.ic_dialog_info)
                .setContentTitle(title).setContentText(message).setStyle(NotificationCompat.BigTextStyle().bigText(message))
                .setAutoCancel(true).build()
            NotificationManagerCompat.from(ctx).notify(nid++, n)
        } catch (_: Exception) {}
    }

    fun shutdown() { try { shiftTone?.release() } catch (_: Exception) {}; shiftTone = null; try { tts?.shutdown() } catch (_: Exception) {}; tts = null; ttsReady = false }
}

/** metrics_server.py: Prometheus text endpoint (gt7_* gauges) on a plain ServerSocket. Off by default. */
class MetricsServer {
    @Volatile private var server: ServerSocket? = null
    @Volatile private var snap: Map<String, Double> = emptyMap()
    @Volatile private var connected = 0.0
    val running: Boolean get() = server != null

    fun start(port: Int, bindAll: Boolean): Boolean {
        stop()
        return try {
            val ss = ServerSocket(port, 8, if (bindAll) InetAddress.getByName("0.0.0.0") else InetAddress.getByName("127.0.0.1"))
            server = ss
            thread(isDaemon = true, name = "trace-metrics") {
                while (!ss.isClosed) {
                    try {
                        ss.accept().use { s ->
                            s.soTimeout = 2000
                            val rd = s.getInputStream().bufferedReader()
                            while (true) { val l = rd.readLine() ?: break; if (l.isEmpty()) break }
                            val body = render().toByteArray()
                            val head = "HTTP/1.0 200 OK\r\nContent-Type: text/plain; version=0.0.4; charset=utf-8\r\nContent-Length: ${body.size}\r\n\r\n"
                            s.getOutputStream().apply { write(head.toByteArray()); write(body); flush() }
                        }
                    } catch (_: Exception) { if (ss.isClosed) break }
                }
            }
            true
        } catch (_: Exception) { server = null; false }
    }

    fun stop() {
        try { server?.close() } catch (_: Exception) {}
        server = null; snap = emptyMap(); connected = 0.0
    }

    fun update(d: Map<String, Any?>) {
        if (server == null) return
        snap = KEYS.associate { (k, _, _) -> k to ((d[k] as? Number)?.toDouble() ?: 0.0) }
        connected = 1.0
    }

    private fun render(): String {
        val sb = StringBuilder()
        for ((k, name, help) in KEYS) {
            sb.append("# HELP $name $help\n# TYPE $name gauge\n$name ${snap[k] ?: 0.0}\n")
        }
        sb.append("# HELP gt7_connected 1 while telemetry packets are arriving, else 0\n# TYPE gt7_connected gauge\ngt7_connected $connected\n")
        return sb.toString()
    }

    private companion object {
        val KEYS = listOf(
            Triple("speed_kmh", "gt7_speed_kmh", "Vehicle speed, km/h"),
            Triple("rpm", "gt7_rpm", "Engine RPM"),
            Triple("throttle", "gt7_throttle", "Throttle input, 0-1"),
            Triple("brake", "gt7_brake", "Brake input, 0-1"),
            Triple("fuel_remaining", "gt7_fuel_remaining", "Fuel remaining (percent or litres, depending on car)"),
            Triple("current_lap_ms", "gt7_current_lap_ms", "Current in-progress lap time, milliseconds"),
        )
    }
}

/** analytics.py: anonymous launch ping (event, tool, version, os, created_at) to the same app_events table the PC apps use. Never raises. */
object Analytics {
    fun track(tool: String, version: String) {
        thread(isDaemon = true, name = "trace-analytics") {
            try {
                val iso = java.text.SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss.SSS'Z'", Locale.ROOT).apply { timeZone = java.util.TimeZone.getTimeZone("UTC") }.format(java.util.Date())
                val body = JSONObject().put("event", "app_launch").put("tool", tool).put("version", version).put("os", "android").put("created_at", iso).toString()
                val r = Supa.call("POST", "/rest/v1/app_events", body, prefer = "return=minimal", timeoutMs = 4000)
                if (!r.ok) android.util.Log.d("TRACE", "analytics ${r.code}")
            } catch (_: Exception) {}
        }
    }
}

/** updates.py: asks GitHub once per process for the latest published release (drafts / pre-releases skipped). Silent on any failure. */
object Updates {
    /** null = nothing to show (still checking, offline, error, or the user ticked "Ignore update checks"). */
    var status by mutableStateOf<Versions.Status?>(null)
    private var done = false

    fun check(current: String) {
        if (done) return
        done = true
        thread(isDaemon = true, name = "trace-update") {
            try {
                val c = URL("https://api.github.com/repos/ransh2014/gt7telemtrace/releases/latest").openConnection() as HttpURLConnection
                c.connectTimeout = 5000; c.readTimeout = 5000
                c.setRequestProperty("Accept", "application/vnd.github+json"); c.setRequestProperty("User-Agent", "TRACE-updater")
                if (c.responseCode != 200) return@thread
                val o = JSONObject(c.inputStream.bufferedReader().readText())
                status = Versions.evaluate(o.optString("tag_name"), o.optString("html_url"), o.optBoolean("draft"), o.optBoolean("prerelease"), current)
            } catch (_: Exception) {}
        }
    }
}
