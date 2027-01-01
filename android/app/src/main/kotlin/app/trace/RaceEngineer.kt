package app.trace

import android.Manifest
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import android.speech.tts.TextToSpeech
import android.speech.tts.Voice
import android.view.KeyEvent
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import app.trace.telemetry.TraceUtil
import app.trace.telemetry.TrackShape
import app.trace.telemetry.raceeng.*
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.util.Locale
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicBoolean

/** Recorded race files, read the way raceeng/controller.py reads them. */
object RaceFiles {
    private const val MAX_FILES = 6

    fun list(lapsDir: File, track: String, car: String): List<File> {
        if (track.isBlank()) return emptyList()
        val prefix = "race_${TraceUtil.sanitize(car.ifBlank { "unknown" })}_"
        val files = File(lapsDir, "${TraceUtil.sanitize(track)}/races").listFiles() ?: return emptyList()
        return files.filter { it.name.startsWith(prefix) && it.name.endsWith(".json") }.sortedByDescending { it.name }.take(MAX_FILES)
    }

    private fun sidecar(f: File) = File(f.parentFile, f.nameWithoutExtension + ".compounds")

    fun compounds(f: File): List<String> = try {
        val a = JSONArray(sidecar(f).readText()); List(a.length()) { a.getString(it) }
    } catch (_: Exception) { emptyList() }

    fun setCompounds(f: File, names: List<String>) = try { sidecar(f).writeText(JSONArray(names).toString()) } catch (_: Exception) {}

    fun laps(files: List<File>, fallback: String): List<Lap> = files.flatMap { f ->
        try {
            val a = JSONObject(f.readText()).getJSONArray("samples")
            val samples = List(a.length()) { i -> val o = a.getJSONObject(i); o.keys().asSequence().associateWith { o.opt(it) as Any? } }
            Laps.fromSamples(samples, compounds(f).ifEmpty { listOf(fallback) })
        } catch (_: Exception) { emptyList() }
    }
}

/** Race rules and engineer settings, shared by the planner and the live engineer. */
class EngineerSettings(ctx: Context) {
    private val p = ctx.getSharedPreferences("engineer", Context.MODE_PRIVATE)
    fun text(k: String, d: String) = p.getString(k, d) ?: d
    fun set(k: String, v: String) = p.edit().putString(k, v).apply()
    private fun num(k: String, d: Double) = text(k, "").toDoubleOrNull() ?: d

    // the same names and defaults as the PC's settings file
    fun flag(k: String, d: Boolean = true) = p.getBoolean(k, d)
    fun setFlag(k: String, v: Boolean) = p.edit().putBoolean(k, v).apply()
    fun number(k: String, d: Double) = num(k, d)

    /** What n flashes ask. */
    fun flashDoes(n: Int): String {
        val d = Extras.FLASH_DEFAULTS.getValue(n)
        return text("ENGINEER_FLASH_$n", d).let { if (it in Extras.FLASH_CHOICES) it else d }
    }

    private val linesFile = File(ctx.filesDir, "engineer_lines.json")
    /** Your own lines, by situation. */
    fun loadLines(): Map<String, List<String>> = try {
        val o = JSONObject(linesFile.readText())
        o.keys().asSequence().associateWith { k -> val a = o.getJSONArray(k); List(a.length()) { a.getString(it) } }
    } catch (_: Exception) { emptyMap() }

    fun saveLines(mine: Map<String, List<String>>): Boolean = try {
        val part = File(linesFile.path + ".part")
        part.writeText(JSONObject(Personality.usable(mine).mapValues { JSONArray(it.value) }).toString())
        part.renameTo(linesFile)
    } catch (_: Exception) { false }

    fun linesStamp(): Long = linesFile.lastModified()

    var enabled: Boolean
        get() = p.getBoolean("enabled", true)
        set(v) = p.edit().putBoolean("enabled", v).apply()

    /** "medium" and "Medium" are the same tyres. */
    private fun name(s: String) = s.trim().lowercase(Locale.ROOT).replaceFirstChar { it.uppercase() }

    /** Pit stops timed at this track, like pit_stops.json on the PC: the last few, oldest first. */
    fun timedStops(track: String): List<Map<String, Double>> = try {
        val a = JSONArray(text("pits_${TraceUtil.sanitize(track)}", "[]"))
        List(a.length()) { i -> val o = a.getJSONObject(i); Pits.plausible(o.keys().asSequence().associateWith { o.optDouble(it) }) }
    } catch (_: Exception) { emptyList() }

    fun addTimedStop(track: String, m: Map<String, Double>) {
        if (track.isBlank() || m.isEmpty()) return
        set("pits_${TraceUtil.sanitize(track)}", JSONArray((timedStops(track) + m).takeLast(Pits.KEEP).map { JSONObject(it) }).toString())
    }

    var learnPits: Boolean
        get() = p.getBoolean("learn_pits", true)
        set(v) = p.edit().putBoolean("learn_pits", v).apply()

    fun learned(track: String) = if (track.isBlank()) emptyMap() else Pits.typical(timedStops(track))

    fun setup() = Setup(
        minutes = num("minutes", 0.0), tyreWear = when (text("wear", "ask")) { "on" -> true; "off" -> false; else -> null },
        compound = name(text("compound", "Medium")).ifEmpty { "Medium" }, pitLossS = num("pit", 20.0), refuelRate = num("rate", 10.0),
        tyreChangeS = num("tyre", 4.0), mandatoryStops = num("stops", 0.0).toInt(),
        required = text("required", "").split(",").map { name(it) }.filter { it.isNotEmpty() },
        chattiness = text("chattiness", "normal"))
}

/** The phone's own voice: the best one that works with no network, or the one you picked. */
class EngineerVoice(private val ctx: Context) {
    private var tts: TextToSpeech? = null
    private var ready = false
    private var name = ""
    private var speed = 1.0
    private var volume = 1.0
    private var sample = ""
    private var sampleAt = 0L
    private var waiting: String? = null

    private fun offline(t: TextToSpeech): List<Voice> = try {
        t.voices.orEmpty().filter { v -> v.locale.language == "en" && !v.isNetworkConnectionRequired && TextToSpeech.Engine.KEY_FEATURE_NOT_INSTALLED !in v.features }
    } catch (_: Exception) { emptyList() }

    /** Names for the picker: English voices already on this phone. */
    fun names(): List<String> = tts?.takeIf { ready }?.let { t -> offline(t).map { it.name }.sorted() }.orEmpty()

    fun prepare() {
        if (tts != null) return
        tts = TextToSpeech(ctx.applicationContext) { status ->
            if (status != TextToSpeech.SUCCESS) return@TextToSpeech
            ready = true
            apply()
            waiting?.let { waiting = null; speak(it) }
        }
    }

    fun set(name: String, speed: Double, volume: Double) {
        if (name == this.name && speed == this.speed && volume == this.volume) return
        this.name = name; this.speed = speed; this.volume = volume
        apply()
    }

    private fun apply() {
        val t = tts?.takeIf { ready } ?: return
        try {
            // the engineer's lines are English, whatever the phone's language is
            val own = Locale.getDefault()
            val want = if (own.language == "en") own else Locale.UK
            t.language = want
            val all = offline(t)
            (all.firstOrNull { it.name == name }
                ?: all.maxWithOrNull(compareBy<Voice> { it.quality }.thenBy { if (it.locale.country == want.country) 1 else 0 }.thenByDescending { it.latency }))?.let { t.voice = it }
            t.setSpeechRate((1.05 * speed).toFloat())
        } catch (_: Exception) {}
    }

    val speaking: Boolean get() = try { tts?.isSpeaking == true } catch (_: Exception) { false }

    /** QUEUE_FLUSH: the radio already decides order and never overlaps, so only an urgent call can cut in. */
    private fun speak(text: String) {
        val how = Bundle().apply { putFloat(TextToSpeech.Engine.KEY_PARAM_VOLUME, volume.toFloat()) }
        tts?.speak(app.trace.telemetry.Units.text(text), TextToSpeech.QUEUE_FLUSH, how, "eng-${System.nanoTime()}")
    }

    fun say(text: String) { prepare(); if (ready) speak(text) }

    /** A test line, even with voice alerts off. Tapping again while it's being said does nothing. */
    fun preview(text: String) {
        prepare()
        val now = System.nanoTime() / 1_000_000
        val same = "$name|$speed|$volume|$text"
        if (same == sample && (speaking || waiting != null || now - sampleAt < 800)) return
        sample = same; sampleAt = now
        if (ready) speak(text) else waiting = text
    }

    fun stop() { try { tts?.stop() } catch (_: Exception) {} }
    fun shutdown() { try { tts?.shutdown() } catch (_: Exception) {}; tts = null; ready = false }
}

/** Offline speech recognition for a handful of questions. Every call must be on the main thread. */
class EngineerEars(private val ctx: Context, private val onCommand: (String) -> Unit, private val onNote: (String) -> Unit) {
    private val main = Handler(Looper.getMainLooper())
    private var rec: SpeechRecognizer? = null

    fun listen() = main.post {
        if (ctx.checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) { onNote("Allow the microphone to talk to the engineer"); return@post }
        try {
            val r = rec ?: create() ?: run { onNote("This phone has no offline speech recognition: use the buttons"); return@post }
            rec = r
            r.setRecognitionListener(object : RecognitionListener {
                override fun onResults(results: Bundle?) {
                    val heard = results?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION).orEmpty()
                    val cmd = heard.firstNotNullOfOrNull { command(it) }
                    if (cmd != null) onCommand(cmd) else onNote("Didn't catch that")
                }
                override fun onError(error: Int) = onNote("Didn't catch that")
                override fun onReadyForSpeech(params: Bundle?) = onNote("Listening...")
                override fun onBeginningOfSpeech() {}
                override fun onRmsChanged(rmsdB: Float) {}
                override fun onBufferReceived(buffer: ByteArray?) {}
                override fun onEndOfSpeech() {}
                override fun onPartialResults(partialResults: Bundle?) {}
                override fun onEvent(eventType: Int, params: Bundle?) {}
            })
            r.startListening(Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
                .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                .putExtra(RecognizerIntent.EXTRA_LANGUAGE, "en-US")
                .putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, true)
                .putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 5))
        } catch (_: Exception) { onNote("Speech recognition failed: use the buttons") }
    }

    private fun create(): SpeechRecognizer? = when {
        Build.VERSION.SDK_INT >= 31 && SpeechRecognizer.isOnDeviceRecognitionAvailable(ctx) -> SpeechRecognizer.createOnDeviceSpeechRecognizer(ctx)
        SpeechRecognizer.isRecognitionAvailable(ctx) -> SpeechRecognizer.createSpeechRecognizer(ctx)
        else -> null
    }

    fun shutdown() = main.post { try { rec?.destroy() } catch (_: Exception) {}; rec = null }

    companion object {
        fun command(heard: String): String? {
            val s = " " + heard.lowercase(Locale.ROOT) + " "
            fun has(vararg words: String) = words.any { " $it " in s }
            return when {
                has("say again", "repeat") -> "repeat"
                has("mute", "be quiet") -> "mute"
                has("radio on", "unmute") -> "unmute"
                has("i have pitted", "i pitted") -> "pitted"
                has("boxing") -> "boxing"
                has("new tyres", "new tires") -> "new_tyres"
                has("tyre wear on", "tire wear on", "yes") -> "yes"
                has("tyre wear off", "tire wear off", "no") -> "no"
                has("stay out") -> "stay_out"
                has("stretch") || has("more lap", "more laps") -> if (has("three", "3")) "stretch3" else if (has("two", "2", "to", "too")) "stretch2" else "stretch1"
                (has("box", "pit", "stop") && (has("what if", "should i") || has("now"))) -> "box_now"
                has("last lap") -> "last"
                has("best lap", "best") -> "best"
                has("position") -> "position"
                has("tyre", "tyres", "tire", "tires") -> "tyres"
                has("pace", "target") -> "pace"
                has("practise", "practice") -> "practice"
                has("box", "pit", "stop") -> "box"
                has("laps", "how long") -> "laps"
                has("fuel") -> "fuel"
                else -> null
            }
        }
    }
}

/**
 * The live engineer on the phone (raceeng/controller.py). Planning runs on its own thread, so a long race never
 * stalls the Dashboard; frames that arrive while it is busy are skipped.
 */
class RaceRadio(ctx: Context, private val lapsDir: File, private val voiceOn: () -> Boolean, private val log: (String) -> Unit) {
    val settings = EngineerSettings(ctx)
    private val voice = EngineerVoice(ctx)
    private val ears = EngineerEars(ctx, { command(it) }, { note = it })
    private val worker = Executors.newSingleThreadExecutor()
    private val busy = AtomicBoolean(false)
    private var rules = settings.setup()
    private val engineer = LiveEngineer(rules, cornerFn = CornerTalk::note)
    private val extras = Extras(engineer)
    private val drive = Drive(engineer, extras)
    private var settingsAt: Double? = null
    private var words: Pair<String, Long>? = null
    private var historyKey = ""
    private var last: Map<String, Any?> = emptyMap()
    private var shownUntil = 0.0
    private var debriefLogged = false
    private var lapSeen = -1
    private var layout: String? = null

    /** The Dashboard starts a fresh tyre stint too. */
    var onNewTyres: () -> Unit = {}
    /** A timed race has run out (a race with a lap count is known from the laps). */
    val over: Boolean get() = engineer.finished && engineer.timed()

    var text by mutableStateOf("")
    var urgent by mutableStateOf(false)
    var box by mutableStateOf<Int?>(null)
    var service by mutableStateOf("")
    var target by mutableStateOf<Double?>(null)
    var muted by mutableStateOf(false)
    var racing by mutableStateOf(false)
    var askWear by mutableStateOf(false)
    var debrief by mutableStateOf("")
    var note by mutableStateOf("")
    // for the race screen
    var lap by mutableStateOf(0)
    var lapsLeft by mutableStateOf<Int?>(null)
    var fuelLaps by mutableStateOf<Double?>(null)
    var delta by mutableStateOf<Double?>(null)
    var lastCall by mutableStateOf("")
    // for the flash tester
    var beamOn by mutableStateOf(false)
    var flashesNow by mutableStateOf(0)
    var flashesLast by mutableStateOf(0)

    /** True while it has something to say, so nothing else talks over it. */
    val talking: Boolean get() = voice.speaking || now() < engineer.radio.busyUntil
    private fun now() = System.nanoTime() / 1e9
    fun prepareVoice() = voice.prepare()

    private fun run(f: () -> Unit) {
        if (worker.isShutdown) return
        worker.execute { try { f() } catch (e: Exception) { log("Race engineer error: ${e.message}") } }
    }

    fun post(d: Map<String, Any?>, track: String, car: String) {
        if (!settings.enabled) { racing = false; return }
        if (!busy.compareAndSet(false, true)) return
        run {
            try {
                val key = "$track|$car"
                if (key != historyKey && track.isNotBlank()) {
                    historyKey = key
                    if (engineer.lap == 0) { extras.reset(); drive.reset() }      // put right in the middle of a race: keep what is known about it
                    engineer.learned = if (settings.learnPits) settings.learned(track) else emptyMap()
                    engineer.history = RaceFiles.laps(RaceFiles.list(lapsDir, track, car), engineer.setup.compound)
                }
                last = d
                val at = now()
                if (settingsAt.let { it == null || at - it >= SETTINGS_EVERY_S }) applySettings()
                engineer.feed(d, at)
                extras.feed(d, at)
                drive.feed(d, at)
                while (extras.commands.isNotEmpty()) obey(extras.commands.removeAt(0))
                for (m in engineer.measured) if (settings.learnPits) settings.addTimedStop(track, m)
                engineer.measured.clear()
                if (engineer.debrief.isNotEmpty() && !debriefLogged) log(engineer.debrief)
                debriefLogged = engineer.debrief.isNotEmpty()
                speak()
                publish()
            } finally { busy.set(false) }
        }
    }

    /** controller._settings: whatever you changed on the setup page or in the planner, used within two seconds. */
    private fun applySettings() {
        settingsAt = now()
        val new = settings.setup()
        if (new != rules) {
            rules = new
            engineer.raceRules(new, now())
            if (drive.mood.left == 0) engineer.radio.chattiness = new.chattiness
        }
        extras.flash = settings.flag("ENGINEER_FLASH")
        extras.pit = settings.flag("ENGINEER_PIT_HELPER")
        extras.push = settings.flag("ENGINEER_PUSH")
        extras.delta = settings.flag("ENGINEER_DELTA")
        extras.headsUp = settings.flag("ENGINEER_HEADS_UP")
        extras.flashDoes = Extras.FLASH_DEFAULTS.keys.associateWith { settings.flashDoes(it) }
        drive.quali = settings.flag("ENGINEER_QUALI", false)
        drive.overtakesOn = settings.flag("ENGINEER_OVERTAKES")
        drive.tyreLifeOn = settings.flag("ENGINEER_TYRE_LIFE")
        drive.mistakesOn = settings.flag("ENGINEER_MISTAKES")
        drive.enduranceOn = settings.flag("ENGINEER_ENDURANCE")
        drive.mood.on = settings.flag("ENGINEER_MOOD")
        drive.turn = settings.number("ENGINEER_TRAIN_TURN", 0.0).toInt().coerceAtLeast(0)
        drive.target = settings.number("ENGINEER_TARGET_S", 0.0).coerceAtLeast(0.0)
        val want = settings.text("ENGINEER_PERSONALITY", "standard") to settings.linesStamp()
        if (want != words) {
            words = want
            val (a, b) = Personality.tables(want.first, settings.loadLines())
            engineer.say.table = a
            extras.say.table = b
        }
        applyVoice()
    }

    fun applyVoice() = voice.set(settings.text("ENGINEER_VOICE", ""), settings.number("ENGINEER_VOICE_SPEED", 1.0), settings.number("ENGINEER_VOICE_VOLUME", 1.0))
    fun voices(): List<String> { voice.prepare(); return voice.names() }

    /** From the setup page and the review screens: heard at once, even when voice alerts are off. */
    fun readOut(text: String) { applyVoice(); voice.preview(text) }

    /** Something that isn't a race call: said when the radio is free, never over one. */
    fun announce(text: String) = run {
        engineer.now = now()
        engineer.rawCall(text, Priority.COACH, "review", 20.0)
        speak()
        publish()
    }

    /** any of LiveEngineer.QUESTIONS / Drive.QUESTIONS / Drive.COMMANDS / repeat / mute / unmute / yes / no / pitted / talk */
    fun command(cmd: String) {
        if (cmd == "talk") { voice.stop(); ears.listen(); return }
        run {
            note = ""
            obey(cmd)
            speak()
            publish()
        }
    }

    private fun obey(cmd: String) {
        engineer.now = now()
        when (cmd) {
            in LiveEngineer.QUESTIONS -> engineer.answer(cmd)
            in Drive.QUESTIONS, in Drive.COMMANDS -> drive.answer(cmd)
            "repeat" -> engineer.radio.repeat(engineer.now)
            "mute", "unmute" -> {
                engineer.radio.muted = cmd == "mute" && !engineer.radio.muted
                if (engineer.radio.muted) voice.stop()
            }
            "yes", "no" -> if (engineer.wear == null) engineer.setWear(cmd == "yes")
            "pitted" -> if (engineer.lap > 0) engineer.pitted(manual = true)
            "boxing" -> engineer.boxing()
            "new_tyres" -> if (racing) engineer.newTyres()
        }
    }

    private fun speak() {
        val call = engineer.tick(now(), last, voice.speaking) ?: return
        val words = named(call.text)
        text = words
        urgent = call.priority <= Priority.PIT
        shownUntil = now() + 8.0
        log("Engineer: $words")
        if (!engineer.radio.muted && voiceOn()) voice.say(words)
    }

    /** Corners by their own names, once a full lap has shown which layout this is. */
    private fun named(words: String): String {
        val best = engineer.bestSamples ?: extras.bestSamples?.let { b -> b.map { mapOf("world_x" to it["world_x"], "world_z" to it["world_z"]) } }
        if (best != null && best.size != lapSeen) { lapSeen = best.size; layout = TrackShape.layoutOf(best) }
        return TrackShape.withNames(words, layout)
    }

    private var tyreSets = 0

    private fun publish() {
        if (engineer.tyreSets > tyreSets) onNewTyres()          // seen in the box, or you said so
        tyreSets = engineer.tyreSets
        if (now() >= shownUntil) text = ""
        box = engineer.boxLap
        service = if (engineer.boxLap != null) engineer.service() else ""
        target = engineer.saving
        muted = engineer.radio.muted
        racing = engineer.lap > 0 && !engineer.finished
        askWear = racing && engineer.wear == null
        debrief = engineer.debrief
        lap = engineer.lap
        lapsLeft = if (engineer.lap > 0) engineer.lapsLeft() else null
        val burn = engineer.fuelPerLap()
        fuelLaps = if (engineer.fuelOn == true && burn > 0) engineer.fuel / burn else null
        delta = extras.gap
        lastCall = engineer.radio.last?.text ?: ""
        beamOn = extras.beamOn
        flashesNow = extras.flashes
        flashesLast = extras.lastFlashes
    }

    /** Use changed settings now instead of within two seconds. */
    fun reload() = run { applySettings(); publish() }

    fun banner(): String = listOfNotNull(box?.let { "BOX LAP $it" }, service.takeIf { it.isNotEmpty() },
        target?.let { "SAVE FUEL: ${"%.1f".format(Locale.ROOT, it)} / LAP" }).joinToString("  ")

    /** Keyboard keys match the PC; on a gamepad paired to the phone: A talk, B repeat, X mute (while racing). */
    fun onKey(keyCode: Int): Boolean {
        if (!settings.enabled) return false
        val cmd = when (keyCode) {
            KeyEvent.KEYCODE_F2 -> "fuel"; KeyEvent.KEYCODE_F3 -> "laps"; KeyEvent.KEYCODE_F4 -> "box"
            KeyEvent.KEYCODE_F7 -> "mute"; KeyEvent.KEYCODE_F8 -> "talk"; KeyEvent.KEYCODE_F9 -> "repeat"
            KeyEvent.KEYCODE_BUTTON_A -> if (racing) "talk" else null
            KeyEvent.KEYCODE_BUTTON_B -> if (racing) "repeat" else null
            KeyEvent.KEYCODE_BUTTON_X -> if (racing) "mute" else null
            else -> null
        } ?: return false
        command(cmd)
        return true
    }

    fun shutdown() { voice.shutdown(); ears.shutdown(); worker.shutdown() }

    private companion object { const val SETTINGS_EVERY_S = 2.0 }
}
