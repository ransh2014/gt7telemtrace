package app.trace

import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.os.BatteryManager
import android.os.PowerManager
import androidx.compose.runtime.*
import app.trace.telemetry.*
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import kotlin.concurrent.thread
import kotlin.math.abs
import kotlin.math.sqrt

/** Holds everything the Live Dashboard (dashboard.App) keeps: telemetry, recorder, strategy, events, settings. */
class LiveController(private val appCtx: Context, private val demo: DemoLaps? = null) {
    private val prefs = appCtx.getSharedPreferences("trace", Context.MODE_PRIVATE)
    private val lock = Any()
    init { Accent.name = prefs.getString("accent", "red") ?: "red" }
    fun onAccent(v: String) { Accent.name = v; prefs.edit().putString("accent", v).apply() }
    /** The demo has the screen: nothing here records, talks or changes until it is over. */
    @Volatile var hold = false
    init { TrackShape.source = { appCtx.assets.open("track_shapes.bin") } }
    val db = NameDb(read("car_ids.csv"), read("course_ids.csv"))
    val lapsDir = File(appCtx.getExternalFilesDir(null) ?: appCtx.filesDir, "laps")

    val log = mutableStateListOf<String>()
    var ip by mutableStateOf(prefs.getString("ip", "192.168.1.1") ?: "192.168.1.1")
    var track by mutableStateOf(prefs.getString("track", "") ?: "")
    var car by mutableStateOf("")
    var rate by mutableStateOf(prefs.getInt("rate", 10))
    var d by mutableStateOf<Packet>(emptyMap())
    var online by mutableStateOf(false)
    var strat by mutableStateOf(StintTracker().snapshot())
    var curElapsed by mutableStateOf(0.0)
    var delta by mutableStateOf<Double?>(null)
    var trackPts by mutableStateOf<List<Pair<Double, Double>>>(emptyList())
    var flashOn by mutableStateOf(true)
    var recLapState by mutableStateOf(0)       // 0 idle, 1 waiting for start line, 2 recording
    var raceRec by mutableStateOf(false)
    val history = mutableStateListOf<Recorder.LapMeta>()
    var summaryTick by mutableStateOf(0)
    var voiceOn by mutableStateOf(prefs.getBoolean("voice", false))
    var notifyOn by mutableStateOf(prefs.getBoolean("notify", true))
    var metricsOn by mutableStateOf(prefs.getBoolean("metrics", false))
    var remoteOn by mutableStateOf(prefs.getBoolean("remote", false))
    var updateOn by mutableStateOf(prefs.getBoolean("update", true))
    var analyticsOn by mutableStateOf(prefs.getBoolean("analytics", true))
    var debugOn by mutableStateOf(prefs.getBoolean("debug", false))
    var keepAwake by mutableStateOf(prefs.getBoolean("keep_awake", true))
    var autoLapOn by mutableStateOf(prefs.getBoolean("auto_lap", false))
    var webUiOn by mutableStateOf(prefs.getBoolean("webui", false))
    var webRemoteOn by mutableStateOf(prefs.getBoolean("webui_remote", false))
    var webUiUrl by mutableStateOf("")
    var webCode by mutableStateOf("")                               // the 6-digit WEB UI code (screen only, never logged)
    var webQr by mutableStateOf<Array<BooleanArray>?>(null)         // QR for http://<ip>:8080/?t=<one-time token>
    private var webQrUrl = ""
    private val autoLap = AutoLap()
    private val webUi = WebUiServer({ appCtx.assets.open("webui.html").readBytes() }, { appCtx.assets.open("webui_login.html").readBytes() },
        File(appCtx.filesDir, "devices.json"), { appCtx.assets.open("overlay.html").readBytes() }, { appCtx.assets.open("overlay_builder.html").readBytes() })
    var battWarn by mutableStateOf<Int?>(null)       // charge % shown on the red low-battery bar; null = hidden
    val alerts = Alerts(appCtx)
    private val battery = BatteryGuard()
    private var battNext = 0.0
    private var wake: PowerManager.WakeLock? = null
    private val announcer = AlertAnnouncer()
    val engineer = RaceRadio(appCtx, lapsDir, { voiceOn }, { m -> say(m) })
    // corner coach (spoken before each coached corner) and the race engineer's pit calls; both obey VOICE ALERTS
    private val coachLock = Any()
    private val liveCoach = LiveCoach()
    private var radioText = ""
    private var radioUntil = 0.0
    private var radioLap: Int? = null
    private val metrics = MetricsServer()
    private var lastDebug = 0.0
    // ── the MORE page: units, shift beep, new best sound, today's goal (all off to start with) ──
    var imperial by mutableStateOf(prefs.getBoolean("imperial", false).also { Units.imperial = it })
    @Volatile private var shiftNow = prefs.getBoolean("shift_beep", false)
    var shiftOn by mutableStateOf(shiftNow)
    var bestSound by mutableStateOf(prefs.getString("best_sound", "off") ?: "off")
    var goal by mutableStateOf(prefs.getInt("goal_laps", 0))
    var goalClean by mutableStateOf(prefs.getBoolean("goal_clean", true))
    var goalN by mutableStateOf(0)
    private var goalDay: java.time.LocalDate? = null
    private val shift = ShiftBeep()
    @Volatile private var shiftAt = 0
    private var shiftCar = ""
    fun onImperial(v: Boolean) { Units.imperial = v; imperial = v; pref("imperial", v) }
    fun onShift(v: Boolean) { shiftOn = v; shiftNow = v; pref("shift_beep", v) }
    private fun shiftBook() = try { org.json.JSONObject(prefs.getString("shift_rpm", "{}") ?: "{}") } catch (_: Exception) { org.json.JSONObject() }
    /** The rpm you set for this car, 0 = GT7's own shift light. */
    fun shiftRpm(c: String) = shiftBook().optInt(c.trim().lowercase(), 0)
    fun setShiftRpm(c: String, rpm: Int) {
        val b = shiftBook(); val k = c.trim().lowercase()
        if (rpm > 0) b.put(k, rpm) else b.remove(k)
        prefs.edit().putString("shift_rpm", b.toString()).apply(); shiftCar = c; shiftAt = rpm
    }
    fun onBestSound(k: String) { bestSound = k; prefs.edit().putString("best_sound", k).apply() }
    fun onBestFile(u: android.net.Uri): Boolean = try {
        appCtx.contentResolver.takePersistableUriPermission(u, Intent.FLAG_GRANT_READ_URI_PERMISSION)
        prefs.edit().putString("best_file", u.toString()).apply(); onBestSound("file"); true
    } catch (_: Exception) { false }
    /** The new best sound; false when it is off, so the usual alert sound plays instead. */
    fun playBest(failed: () -> Unit = {}): Boolean {
        val own = prefs.getString("best_file", null)
        when { bestSound == "cheer" -> alerts.play(null, failed); bestSound == "file" && own != null -> alerts.play(android.net.Uri.parse(own), failed); else -> return false }
        return true
    }
    fun onGoal(n: Int) { goal = n; prefs.edit().putInt("goal_laps", n).apply(); countGoal() }
    fun onGoalClean(v: Boolean) { goalClean = v; pref("goal_clean", v); countGoal() }
    fun countGoal() {
        val day = java.time.LocalDate.now(); goalDay = day
        if (goal > 0) thread(isDaemon = true, name = "trace-goal") { goalN = Habits.goalDone(LapIndex.scanAll(lapsDir), day, goalClean) }
    }
    fun note(m: String) = say(m)
    private fun say(m: String) { log.add("[${SimpleDateFormat("HH:mm:ss", Locale.ROOT).format(Date())}] $m") }
    private fun pref(k: String, v: Boolean) = prefs.edit().putBoolean(k, v).apply()
    fun onVoice(v: Boolean) {
        voiceOn = v; pref("voice", v)
        if (v) { alerts.prepareVoice(); engineer.prepareVoice(); announcer.reset(); say("Voice alerts on -- fuel and tyre alerts will be spoken") } else say("Voice alerts muted")
    }
    fun onKeepAwake(v: Boolean) {
        keepAwake = v; pref("keep_awake", v); applyWake()
        say(if (v) "Keep awake on -- the phone won't sleep while TRACE is open" else "Keep awake off -- the screen stays on only while telemetry is flowing")
    }
    /** CPU wake lock for as long as TRACE is open (the screen flag is set by MainActivity). Released on off and on stop. */
    private fun applyWake() {
        try {
            if (!keepAwake) { releaseWake(); return }
            if (wake == null) {
                val pm = appCtx.getSystemService(Context.POWER_SERVICE) as PowerManager
                wake = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "trace:telemetry").apply { setReferenceCounted(false); acquire() }
            }
        } catch (_: Exception) {}
    }
    private fun releaseWake() { try { wake?.let { if (it.isHeld) it.release() } } catch (_: Exception) {}; wake = null }

    private fun readBattery(): Pair<Int, Boolean>? = try {
        val i = appCtx.registerReceiver(null, IntentFilter(Intent.ACTION_BATTERY_CHANGED))
        val level = i?.getIntExtra(BatteryManager.EXTRA_LEVEL, -1) ?: -1
        val scale = i?.getIntExtra(BatteryManager.EXTRA_SCALE, -1) ?: -1
        if (i == null || level < 0 || scale <= 0) null else (level * 100 / scale) to (i.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0) != 0)
    } catch (_: Exception) { null }

    /** dashboard._battery_step: warn (bar, then siren if ignored) while a lap or race is recording on a low battery. */
    private fun batteryStep(now: Double) {
        if (now < battNext) return
        battNext = now + BatteryGuard.CHECK_S
        val b = readBattery()
        val active = recorder.recording || recorder.waiting || recorder.raceRecording
        val st = battery.step(b?.first, b?.second ?: true, active, now)
        battWarn = if (st.show) b?.first else null
        val pct = b?.first ?: 0
        for (e in st.events) when (e) {
            BatteryGuard.Event.WARN -> { say("WARNING: battery at $pct% and not charging -- plug in so the recording isn't lost"); alerts.notify("Low battery", "TRACE is recording and the battery is at $pct% -- plug in") }
            BatteryGuard.Event.CRITICAL -> say("CRITICAL: battery at $pct% -- charge NOW")
            BatteryGuard.Event.ALARM -> alerts.siren()
        }
    }
    fun onBatteryAck() { battery.ack(); battWarn = null }

    fun onAutoLap(v: Boolean) {
        autoLapOn = v; pref("auto_lap", v)
        say(if (v) "Auto lap on -- in time trial / practice, laps record by themselves from the next start/finish crossing" else "Auto lap off")
    }
    private fun startWebUi() {
        if (!webUi.start(WebUiServer.PORT, webRemoteOn)) {
            say("Web UI: failed to start on port ${WebUiServer.PORT} (${webUi.lastError ?: "port in use?"})"); webUiOn = false; pref("webui", false); webUiUrl = ""
        } else {
            webUiUrl = "http://${if (webRemoteOn) (WebUiServer.lanIp() ?: "<phone-ip>") else "127.0.0.1"}:${WebUiServer.PORT}"
            say("Web UI on -- open $webUiUrl" + if (webRemoteOn) " on any device on this network -- enter the code shown here or scan the QR" else " (this phone only)")
        }
        refreshWebAuth()
    }
    /** Code + QR for the passcode panel. The QR token is single use / 5 minutes, so the screen calls this every couple of seconds. */
    fun refreshWebAuth() {
        if (!webUi.authRequired) { webCode = ""; webQr = null; webQrUrl = ""; return }
        webCode = webUi.code
        val ip = WebUiServer.lanIp()
        val url = if (ip != null) webUi.qrUrl(ip, WebUiServer.PORT) else ""
        if (url != webQrUrl) { webQrUrl = url; webQr = try { QrCode.encode(url) } catch (_: Exception) { null } }
    }
    fun onLogOutAllDevices() { webUi.logoutAll(); say("Web UI: logged out all devices -- each one needs the code again") }
    fun onWebUi(v: Boolean) { webUiOn = v; pref("webui", v); if (v) startWebUi() else { webUi.stop(); webUiUrl = ""; refreshWebAuth(); say("Web UI off") } }
    fun onWebRemote(v: Boolean) { webRemoteOn = v; pref("webui_remote", v); if (webUiOn) { webUi.stop(); startWebUi() } else refreshWebAuth() }

    fun onNotify(v: Boolean) { notifyOn = v; pref("notify", v); say(if (v) "Notifications on" else "Notifications off") }
    private fun startMetrics() {
        if (!metrics.start(9109, remoteOn)) { say("Metrics export: failed to bind port 9109 (already in use?)"); metricsOn = false; pref("metrics", false) }
        else say("Metrics export on -- http://${if (remoteOn) "<phone-ip>" else "127.0.0.1"}:9109/metrics")
    }
    fun onMetrics(v: Boolean) { metricsOn = v; pref("metrics", v); if (v) startMetrics() else { metrics.stop(); say("Metrics export off") } }
    fun onRemote(v: Boolean) { remoteOn = v; pref("remote", v); if (metricsOn) startMetrics() }
    fun onUpdate(v: Boolean) { updateOn = v; pref("update", v); say("Update check ${if (v) "on" else "off"} (it only asks GitHub for the latest release number)"); if (v) Updates.check(versionName()) }
    fun onAnalytics(v: Boolean) { analyticsOn = v; pref("analytics", v); say("Anonymous usage analytics ${if (v) "on" else "off"} (5 fields on tool launch, no telemetry content)") }
    var persona by mutableStateOf(prefs.getString("persona", "standard") ?: "standard")
    fun onPersona(v: String) { persona = v; Personas.now = v; prefs.edit().putString("persona", v).apply() }
    /** Other programs that get a copy of every packet: "host:port", separated by commas. */
    var forwardTo by mutableStateOf(prefs.getString("forward_to", "") ?: "")
    fun onForward(v: String) { forwardTo = v; prefs.edit().putString("forward_to", v).apply(); applyForward() }
    private fun applyForward() {
        thread(isDaemon = true, name = "trace-forward") {
            val specs = forwardTo.split(",").map { it.trim() }.filter { it.isNotEmpty() }
            val bad = client.forwarder.set(specs)
            for (b in bad) say("Forward target skipped -- $b")
            if (specs.size > bad.size) say("Forwarding telemetry to ${specs.size - bad.size} place${if (specs.size - bad.size == 1) "" else "s"}")
        }
    }
    fun onDebug(v: Boolean) { debugOn = v; pref("debug", v); say("Debug log ${if (v) "enabled" else "disabled"}") }
    fun versionName(): String = try { appCtx.packageManager.getPackageInfo(appCtx.packageName, 0).versionName ?: "0" } catch (_: Exception) { "0" }
    var ghostEnabled by mutableStateOf(prefs.getBoolean("ghost", true))
    var ghostGap by mutableStateOf<Double?>(null)
    private val ghosts = HashMap<Pair<String, String>, Ghost?>()
    private val ghostFetching = HashSet<Pair<String, String>>()
    private var ghostKey: Pair<String, String>? = null
    private var ghostSince = 0.0
    fun onGhostToggle(v: Boolean) {
        ghostEnabled = v; prefs.edit().putBoolean("ghost", v).apply(); ghostGap = null
        log.add(if (v) "Top-lap ghost on -- fetches the leaderboard's fastest lap for your car and track" else "Top-lap ghost off -- no leaderboard requests from the Dashboard")
    }

    private val stint = StintTracker()
    private val events = EventDetector()
    private var stratCarId: Int? = null
    private var lastAutoCarId: Int? = null
    private var fuelPerLapFallback = 0.0
    private var deltaPrevLap = -1
    private var deltaLapStartT: Double? = null
    private var flashTick = 0
    private var putBack = false

    // ── a lap to chase, and the replay commentator ──
    var chase by mutableStateOf(readChase())
        private set
    @Volatile private var chaseCurve: Challenge.Curve? = null
    private fun readChase(): Challenge.Target? = try {
        val o = org.json.JSONObject(prefs.getString("chase", "") ?: "")
        Challenge.Target(File(o.getString("path")), o.getString("who"), o.getDouble("time_s"), "", o.getString("track"), o.getString("car"), true).takeIf { it.path.isFile }
    } catch (_: Exception) { null }
    fun onChase(t: Challenge.Target?) {
        chase = t; chaseCurve = null
        prefs.edit().putString("chase", if (t == null) "" else org.json.JSONObject().put("path", t.path.path).put("who", t.who).put("time_s", t.timeS).put("track", t.track).put("car", t.car).toString()).apply()
        loadChase()
    }
    private fun loadChase() { val t = chase ?: return; thread(isDaemon = true, name = "trace-chase") { val c = try { Challenge.curve(t.path) } catch (_: Exception) { null }; if (chase === t) chaseCurve = c } }
    var commentatorOn by mutableStateOf(prefs.getBoolean("commentator", false))
    private val commentator = Commentator()
    fun onCommentator(v: Boolean) { commentatorOn = v; pref("commentator", v) }
    var raceOver by mutableStateOf(false)
        private set
    private var wasConnected = false
    private var running = false

    val client = TelemetryClient(ip) { p -> if (!hold) synchronized(lock) { events.check(p) } }
    /** dashboard._coach_lap: after a timed lap, log the coach's tips against the reference and arm the cues for the next lap. Never throws. */
    private fun coachLap(samples: List<Map<String, Any?>>, refSamples: List<Map<String, Any?>>, lapS: Double, refS: Double) {
        try {
            val lapDf = Corners.frameFromSamples(samples) ?: return
            val refDf = Corners.frameFromSamples(refSamples) ?: return
            val deltas = Corners.matchCorners(lapDf, refDf).deltas
            if (deltas.isNotEmpty()) post { say("${Corners.describeTimeLoss(deltas, 3)}  (vs your reference lap)") }
            val tips = Coach.analyse(lapDf, refDf)
            post { say(Coach.describe(tips)) }
            synchronized(coachLock) { liveCoach.setTips(Coach.named(tips, lapDf)) }
            if (lapS > 0 && refS > 0) speakReview(lapDf, refDf, lapS, refS)
        } catch (_: Exception) {}
    }

    // -- which track is this (trackdetect.py) --
    private val tracks = TrackDetect(read("course_ids.csv"), File(appCtx.filesDir, "track_fingerprints.json"), File(appCtx.filesDir, "track_fingerprints_shared.json"))
    private val stray = Stray()
    private val follow = Follow(tracks)
    /** What the track box said before TRACE changed it: shown until you answer. */
    var trackWas by mutableStateOf("")
    fun onTrackChange(ok: Boolean) { val was = trackWas; trackWas = ""; if (!ok && was.isNotEmpty()) { tracks.refuse(track); onTrack(was) } }
    private var trackAuto = false            // the box held an old track: fill in the new one without asking
    private var trackSure = false
    private val shapeLap = ArrayList<Pair<Double, Double>>()
    private var shapeFrom = -1
    /** "Looks like Suzuka Circuit": shown until you answer. */
    var trackOffer by mutableStateOf("")
    fun onTrackOffer(yes: Boolean) {
        val name = trackOffer
        trackOffer = ""
        if (name.isEmpty()) return
        if (!yes) tracks.refuse(name)
        else if (track.isBlank()) { onTrack(name); say("Track set to $name (detected from the start line)") }
    }
    /** A whole lap says for certain which layout this is: several start on the same line. */
    private fun shapeStep(lap: Int, x: Double, z: Double) {
        if (lap != shapeFrom) {
            val whole = shapeFrom > 0 && lap == shapeFrom + 1 && !putBack && shapeLap.size >= 100
            if (lap < shapeFrom || lap <= 0) trackSure = false
            if (whole && shapeWhole && !trackSure) correctTrack(TrackShape.layoutOf(DoubleArray(shapeLap.size) { shapeLap[it].first }, DoubleArray(shapeLap.size) { shapeLap[it].second }) ?: tracks.byLength(shapeLap, track))
            shapeWhole = lap == shapeFrom + 1            // this lap is seen from its line
            shapeFrom = lap
            shapeLap.clear()
        }
        if (x != 0.0 || z != 0.0) shapeLap.add(x to z)
    }
    private var shapeWhole = false

    /** You're driving on [name] ([sure]: a whole lap says so). Fixes the box if it is empty or says another known layout. */
    private fun correctTrack(name: String?, sure: Boolean = true) {
        if (name == null || tracks.refused(name)) return
        trackSure = trackSure || sure
        val was = track
        if (TrackShape.sameRoad(was, name) || (was.isNotBlank() && !tracks.isLayout(was))) return
        onTrack(name); trackOffer = ""
        if (was.isNotBlank()) trackWas = was
        say("Track set to $name" + (if (was.isNotBlank()) " instead of $was" else "") + " (from the road you drove)")
    }

    private fun learnTrack(name: String, lap: List<Map<String, Any?>>) {
        if (!tracks.canLearn(name, lap)) return
        val p = TrackDetect.fingerprint(lap) ?: return
        if (!tracks.add(name, p) || !analyticsOn) return
        val len = TrackDetect.length(lap)
        thread(isDaemon = true, name = "trace-track") {
            try {
                Supa.call("POST", "/rest/v1/rpc/submit_track_fingerprint", org.json.JSONObject().put("p_name", name).put("p_course_id", tracks.courseId(name) ?: org.json.JSONObject.NULL)
                    .put("p_x", p.x).put("p_z", p.z).put("p_heading", p.heading).put("p_length", Math.round(len * 10) / 10.0).toString())
            } catch (_: Exception) {}
        }
    }
    private fun fetchTracks() = thread(isDaemon = true, name = "trace-tracks") {
        try {
            val r = Supa.call("GET", "/rest/v1/track_fingerprints?select=layout_name%2Cx%2Cz%2Cheading&limit=5000")
            if (r.ok) tracks.setShared(org.json.JSONArray(r.body))
        } catch (_: Exception) {}
    }

    /** dashboard._speak_review: two spoken lines after a practice lap. In a race the engineer has the radio. */
    private fun speakReview(lap: Frame, ref: Frame, lapS: Double, refS: Double) {
        if (!voiceOn || engineer.racing || !engineer.settings.flag("REVIEW_SPEAK") || engineer.settings.flag("ENGINEER_QUALI", false)) return
        val text = Reviews.lap(lap, emptyMap(), ref, lapS, refS).spoken.joinToString(" ")
        if (engineer.settings.enabled) engineer.announce(text) else alerts.speak(text)
    }

    /** Something that isn't a race call (the setup lab): never over the engineer. */
    fun sayWhenFree(text: String) {
        say(text)
        if (!voiceOn) return
        if (engineer.settings.enabled) engineer.announce(text) else alerts.speak(text)
    }

    /** The last lap saved this session, or the newest one on the phone. */
    fun lastLap(): File? = history.firstOrNull { !it.incomplete && it.file?.exists() == true }?.file
        ?: LapIndex.scanAll(lapsDir).filter { !it.incomplete }.maxByOrNull { it.recordedAt }?.path

    private val saver = java.util.concurrent.Executors.newSingleThreadExecutor()
    val recorder = Recorder(lapsDir, { msg -> post { log.add("[${SimpleDateFormat("HH:mm:ss", Locale.ROOT).format(Date())}] $msg"); if (log.size > 500) log.removeAt(0) } },
        onLapSaved = { m ->
            post { history.add(0, m) }
            countGoal()
            val own = m.isPb && !m.incomplete && playBest { say("The new best sound couldn't be played. Pick another in MORE.") }
            if (m.isPb && !m.incomplete && notifyOn) {
                val mm = (m.lapTimeS / 60).toInt(); val ss = m.lapTimeS - mm * 60
                alerts.notify("New Personal Best", "${m.car} @ ${m.track}\n$mm:${"%06.3f".format(Locale.ROOT, ss)}", sound = !own)
            }
        },
        onLapComplete = { lap, ref, lapS, refS -> coachLap(lap, ref, lapS, refS) },
        onFullLap = { name, lap -> learnTrack(name, lap) },
        onRaceSaved = { ok -> summaryTick++; if (notifyOn) alerts.notify("Race Ended", if (ok) "Recording saved." else "Recording could NOT be saved -- check the log.") },
        background = { job -> saver.execute { try { job() } catch (e: Throwable) { post { log.add("SAVE ERROR: ${e.javaClass.simpleName}: ${e.message}") } } } })

    private fun post(f: () -> Unit) = f()
    private fun read(n: String) = appCtx.assets.open(n).bufferedReader().readText()
    private fun ctx() = Recorder.Ctx(track, car, ((d["gear_ratios"] as? List<*>)?.map { (it as? Number)?.toDouble() ?: 0.0 }) ?: emptyList())

    var replayOn by mutableStateOf(false)
    /** Not kept: it switches off when the app closes. */
    fun onReplay(v: Boolean) { replayOn = v; recorder.replay = v }

    init {
        engineer.onNewTyres = { newTyres() }
        recorder.recordRate = rate
        if (metricsOn) startMetrics()
        if (webUiOn) startWebUi()
        if (voiceOn) { alerts.prepareVoice(); engineer.prepareVoice() }
        if (updateOn) Updates.check(versionName())
        events.register("race_start") { recorder.onRaceStart(); raceRec = recorder.raceRecording }
        events.register("race_end") { recorder.onRaceEnd(ctx(), it); raceRec = recorder.raceRecording; if (events.timed.done) saveMinutes(0) }
        recorder.timed = events.timed
        events.register("pause") { recorder.onPause() }
        events.register("resume") { recorder.onResume { gap -> deltaLapStartT = deltaLapStartT?.plus(gap) } }
    }

    fun start() {
        if (running) return
        running = true
        applyWake()
        countGoal()
        Personas.now = persona
        loadChase()
        if (demo == null) { fetchTracks(); if (forwardTo.isNotBlank()) applyForward(); client.start() } else client.play(demo.packets())
        if (demo != null) say("Demo: two real laps, no console needed. Your own laps and settings aren't touched.")
        else log.add("[${SimpleDateFormat("HH:mm:ss", Locale.ROOT).format(Date())}] Heartbeat -> $ip:${TelemetryClient.SEND_PORT}  |  Listening on :${TelemetryClient.RECV_PORT}")
        thread(isDaemon = true, name = "trace-poll") { while (running) { try { if (!hold) poll() } catch (_: Exception) {}; Thread.sleep(50) } }
        thread(isDaemon = true, name = "trace-rec") { while (running) { if (!hold) try { if (shiftNow && client.isConnected() && !recorder.paused && shift.update(client.latest, shiftAt)) alerts.shiftBeep(); synchronized(lock) { recorder.tick(client.latest, client.isConnected(), ctx()) }; recLapState = if (recorder.recording) 2 else if (recorder.waiting) 1 else 0; raceRec = recorder.raceRecording } catch (_: Exception) {}; Thread.sleep(16) } }
    }

    fun stop() { running = false; releaseWake(); client.stop(); webUi.stop(); refreshWebAuth(); metrics.stop() }

    fun onIpChange(force: Boolean = false) { val v = ip.trim(); client.ip = v; prefs.edit().putString("ip", v).apply() }
    fun onRate(r: Int) { rate = r; recorder.recordRate = r; prefs.edit().putInt("rate", r).apply() }
    fun onTrack(t: String) { track = t; client.decoder.track = t.ifBlank { "unknown_track" }; prefs.edit().putString("track", t).apply() }
    fun onCar(c: String) { car = c; client.decoder.car = c.ifBlank { "unknown_car" } }
    var promptTick by mutableStateOf(0)
    fun resolveIncomplete(save: Boolean) { synchronized(lock) { recorder.resolvePending(save) }; promptTick++ }
    fun toggleLap() { synchronized(lock) { if (recorder.recording || recorder.waiting) autoLap.onUserStop(); recorder.toggleLap((d["lap_number"] as? Number)?.toInt() ?: 0, ctx()) }; recLapState = if (recorder.recording) 2 else if (recorder.waiting) 1 else 0; promptTick++ }
    fun toggleRace() { synchronized(lock) { if (recorder.raceRecording) recorder.stopRace(false, ctx()) else { recorder.startRace(); pressedRecord = !replayOn && d["car_on_track"] == true && ((d["total_laps"] as? Number)?.toInt() ?: 0) == 0 } }; raceRec = recorder.raceRecording }

    // ── races on time: GT7 sends no length for them, so TRACE asks ──
    var askLength by mutableStateOf(false)
        private set
    private var pressedRecord = false          // Record Race was pressed in a race GT7 gives no length for
    private fun saveMinutes(m: Int) { engineer.settings.set("minutes", "$m"); events.timed.minutes = m.toDouble(); engineer.reload() }
    /** false when it isn't a length from 1 minute to 24 hours. */
    fun onLength(text: String): Boolean {
        val m = TimedRace.minutesOf(text) ?: return false
        saveMinutes(m); events.timed.answer(m.toDouble()); pressedRecord = false; askLength = false
        say("Timed race: $m minutes. It is recorded from the start and saved when you cross the line after time is up.")
        return true
    }
    fun onNotTimed() { events.timed.skip(); pressedRecord = false; askLength = false }
    private fun lengthStep(p: Packet, now: Double) {
        val t = events.timed
        t.minutes = engineer.settings.number("minutes", 0.0)          // also set in the strategy planner
        if (t.minutes > 0 || t.done || t.skipped || ((p["total_laps"] as? Number)?.toInt() ?: 0) > 0) pressedRecord = false
        askLength = pressedRecord || (!replayOn && t.ask(p, now))
    }

    fun newTyres() { stint.resetStint(); log.add("Strategy: new tyre stint started") }
    fun discover(done: (String?) -> Unit) { thread { val f = TelemetryClient.discoverPsIp(); if (f != null) { ip = f; onIpChange() }; done(f) } }

    private fun poll() {
        batteryStep(System.nanoTime() / 1e9)
        val p = client.latest; val ok = client.isConnected()
        online = ok
        TelemetryGate.receiving = ok          // TRACE AI never works while telemetry is arriving
        if (!ok) {
            if (wasConnected) log.add("[${SimpleDateFormat("HH:mm:ss", Locale.ROOT).format(Date())}] Connection dropped: no packets received")
            wasConnected = false; return
        }
        if (!wasConnected) log.add("[${SimpleDateFormat("HH:mm:ss", Locale.ROOT).format(Date())}] Connected")
        wasConnected = true
        d = p
        fun n(k: String) = (p[k] as? Number)?.toDouble() ?: 0.0
        val curLap = n("lap_number").toInt(); val totLap = n("total_laps").toInt()
        val fuelR = n("fuel_remaining"); val lastMs = (p["last_lap_ms"] as? Number)?.toInt() ?: -1

        // car change -> reset strategy; autofill CAR box
        val carId = n("car_id").toInt()
        if (carId != 0 && carId != stratCarId) { if (stratCarId != null) stint.resetAll(); stratCarId = carId }
        if (carId > 0 && !(carId == lastAutoCarId && car.isNotBlank())) {
            car = db.carName(carId).ifEmpty { "Unknown car (ID $carId)" }; lastAutoCarId = carId; client.decoder.car = car
        }
        if (car != shiftCar) { shiftCar = car; shiftAt = shiftRpm(car) }
        if (goal > 0 && goalDay != null && goalDay != java.time.LocalDate.now()) countGoal()      // past midnight: a new day, a new goal
        stint.update(curLap, totLap, fuelR, lastMs, listOf(n("tyre_temp_fl"), n("tyre_temp_fr"), n("tyre_temp_rl"), n("tyre_temp_rr")), n("speed_kmh"))
        strat = stint.snapshot()
        fuelPerLapFallback = recorder.fuelPerLap

        if (totLap > 0 && curLap > totLap) raceOver = true else if (curLap > 0) raceOver = false      // no alerts after the flag

        flashTick = (flashTick + 1) % 4; flashOn = flashTick < 2

        // track map
        val wx = n("world_x"); val wz = n("world_z")
        if (wx != 0.0 || wz != 0.0) {
            var pts = trackPts
            if (pts.isNotEmpty()) { val (lx, lz) = pts.last()
                if (n("speed_kmh") < 5.0 && sqrt((wx - lx) * (wx - lx) + (wz - lz) * (wz - lz)) > 60) putBack = true     // GT7 put the car back: no DELTA this lap
                if (sqrt((wx - lx) * (wx - lx) + (wz - lz) * (wz - lz)) > 500) { pts = emptyList(); log.add("Track map reset (position jump)") } }
            if (pts.isEmpty() || abs(wx - pts.last().first) > 0.5 || abs(wz - pts.last().second) > 0.5) trackPts = pts + (wx to wz)
            else trackPts = pts
        }

        // no track picked: recognise it from the start line
        if (track.isNotBlank() && stray.feed(track, wx, wz, n("speed_kmh"), System.nanoTime() / 1e9)) {
            say("You're not on $track any more. TRACE picks the track when you cross the start line.")
            trackAuto = true; trackSure = false
            onTrack("")
        }
        shapeStep(curLap, wx, wz)
        follow.feed(wx, wz)?.let { if (!trackSure && !TrackShape.sameRoad(it, track)) correctTrack(it, false) }
        if (track.isBlank()) { if (p["car_on_track"] == true) tracks.watch(curLap, wx, wz)?.let { if (trackAuto) { onTrack(it); say("Track set to $it (detected from the start line)") } else trackOffer = it } } else if (trackOffer.isNotEmpty()) trackOffer = ""

        // live delta
        val now = System.nanoTime() / 1e9
        val chased = chase?.takeIf { TraceUtil.sanitize(it.track) == TraceUtil.sanitize(track.trim()) }
        if (chased != null && deltaPrevLap > 0 && curLap == deltaPrevLap + 1 && lastMs > 0 && !replayOn) sayWhenFree(Challenge.result(lastMs / 1000.0, chased.who, chased.timeS))
        if (curLap != deltaPrevLap) { deltaLapStartT = now; deltaPrevLap = curLap; putBack = false }
        val trackPos = n("track_position")
        val curLapMs = (p["current_lap_ms"] as? Number)?.toInt()
        val inLap = TraceUtil.lapClockRunning(curLap, totLap, recorder.paused, (p["car_on_track"] as? Boolean ?: true) || replayOn, p["loading"] as? Boolean)
        curElapsed = when {
            !inLap -> { deltaLapStartT = null; 0.0 }
            curLapMs != null && curLapMs > 0 -> curLapMs / 1000.0
            deltaLapStartT != null -> now - deltaLapStartT!!
            else -> 0.0
        }
        delta = if (!putBack && track.isNotBlank() && curElapsed > 0.5 && trackPos > 0)
            if (chased != null) chaseCurve?.gap(trackPos, curElapsed) else recorder.liveDelta(TraceUtil.sanitize(track.trim()), TraceUtil.sanitize(car.trim().ifEmpty { "unknown" }), curElapsed, trackPos) else null

        // metrics, spoken alerts, debug log
        metrics.update(p)
        // while the race engineer has a race, the older spoken alerts and calls stay quiet
        if (!replayOn) engineer.post(p + ("paused" to (recorder.paused || p["paused"] == true)), track, car)
        val engineerRacing = engineer.racing
        if (voiceOn && !recorder.paused && !replayOn && !engineerRacing) {
            val fpl = recorder.fuelPerLap
            val fuelLaps = strat.lapsOfFuel ?: if (fuelR > 0 && fpl > 0) fuelR / fpl else null
            val temps = listOf("tyre_temp_fl", "tyre_temp_fr", "tyre_temp_rl", "tyre_temp_rr").map { n(it) }.filter { it > 0 }
            val active = HashSet<String>()
            if (fuelLaps != null && fuelLaps < 2) active.add("fuel")
            if (temps.any { it > 100 }) active.add("hot")
            if (temps.any { it < 60 }) active.add("cold")
            if (raceOver || engineer.over || events.timed.done) active.clear()
            for (line in announcer.update(active, now, fuelLaps)) alerts.speak(line)
        }
        if (commentatorOn && replayOn && voiceOn && !recorder.paused) commentator.feed(p, track, now).let { if (it.isNotEmpty()) alerts.speak(it) }
        // coach cue before a coached corner, else the engineer's pit call; shown on the web UI, spoken only with VOICE ALERTS on
        var radio: String? = null
        if (!recorder.paused && !replayOn && !engineerRacing && !engineer.talking) {
            radio = synchronized(coachLock) { liveCoach.update(trackPos, n("speed_kmh")) }
            if (radio == null && totLap > 0 && curLap > 0) {
                Engineer.pitCall(curLap, totLap, Engineer.snapOf(strat), lastCalled = radioLap)?.let { radio = it.first; radioLap = curLap }
            }
        }
        radio?.let { radioText = it; radioUntil = now + 6.0; if (voiceOn) alerts.speak(Personas.lead(it)) }
        if (debugOn && now - lastDebug >= 2.0) {
            lastDebug = now
            say("[DEBUG] on_track=${p["car_on_track"]} paused=${recorder.paused} speed=${n("speed_kmh")} lap=$curLap/$totLap")
        }

        // live gap to the leaderboard's fastest lap
        val key = if (car.trim().isNotEmpty() && track.trim().isNotEmpty()) car.trim() to track.trim() else null
        if (key != null && ghostEnabled && key !in ghostFetching) {
            if (ghostKey != key) { ghostKey = key; ghostSince = now }
            else if (now - ghostSince >= 3.0) {
                ghostFetching.add(key)
                thread(isDaemon = true, name = "trace-ghost") {
                    var g: Ghost? = null
                    try {
                        Leaderboard.topGhost(key.first, key.second)?.let { (row, lap) ->
                            g = Ghost.build(lap.frame, row.ms.toInt())
                            if (g != null) log.add("Top-lap ghost loaded: ${TraceUtil.msToLapTime(row.ms.toInt())}" + (if (row.psn.isNotBlank()) " by ${row.psn}" else ""))
                        }
                    } catch (_: Exception) { g = null }
                    synchronized(ghosts) { ghosts[key] = g }
                }
            }
        }
        val gh = if (ghostEnabled && key != null) synchronized(ghosts) { ghosts[key] } else null
        ghostGap = if (gh != null && curElapsed > 0.5) gh.gap(trackPos, curElapsed) else null

        lengthStep(p, now)
        autoLapStep(p, now)
        webUi.update(p, true, if (curElapsed > 0) (curElapsed * 1000).toInt() else null, delta, ghostGap, strat, car, track,
            coach = if (now < radioUntil) radioText else "", radio = if (now < radioUntil) radioText else "",
            engineer = Triple(engineer.text, engineer.urgent, engineer.banner()))
    }

    /** dashboard._auto_lap_step: arm Record Lap by itself while driving in a session without race laps. */
    private fun autoLapStep(p: Packet, now: Double) {
        val inSession = AutoLap.inSession(p["car_on_track"] as? Boolean ?: false, p["loading"] as? Boolean ?: false, (p["total_laps"] as? Number)?.toInt() ?: 0, replayOn) && !events.timed.racing(p)
        val can = AutoLap.canArm(inSession, recorder.paused, (p["speed_kmh"] as? Number)?.toDouble() ?: 0.0)
        val busy = recorder.recording || recorder.waiting || recorder.raceRecording || recorder.paused
        when (autoLap.step(autoLapOn || replayOn, inSession, can, busy && !autoLap.active, now)) {
            AutoLap.Action.ARM -> synchronized(lock) {
                recorder.startLap((p["lap_number"] as? Number)?.toInt() ?: 0)
                recLapState = 1; say("Auto lap: armed -- recording starts at the next start/finish crossing")
            }
            AutoLap.Action.DISARM_OFF, AutoLap.Action.DISARM_ENDED -> synchronized(lock) {
                val n = recorder.discardArmed(ctx()); recLapState = 0
                say("Auto lap: " + (if (autoLapOn) "session ended" else "turned off") + (if (n > 0) " -- partial lap ($n samples) discarded" else ""))
            }
            AutoLap.Action.NONE -> {}
        }
    }

    fun exportSession(): File? {
        val laps = recorder.lapsSaved.toList()
        if (laps.isEmpty()) { log.add("No laps recorded this session."); return null }
        val out = File(lapsDir.parentFile, "gt7_session_${SimpleDateFormat("yyyyMMdd_HHmmss", Locale.ROOT).format(Date())}.json")
        out.bufferedWriter().use { w ->                 // each lap file is copied across as it is, never held in memory
            w.write("{\"exported_at\":\"${SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss", Locale.ROOT).format(Date())}\",\"laps\":[")
            laps.forEachIndexed { i, m ->
                if (i > 0) w.write(",")
                val f = File(m.optString("file", ""))
                if (f.isFile && f.length() > 0) f.bufferedReader().use { it.copyTo(w) } else w.write(m.toString())
            }
            w.write("]}")
        }
        log.add("Session exported: ${out.name}")
        return out
    }
}
