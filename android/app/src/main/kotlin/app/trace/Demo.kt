package app.trace

import android.content.Context
import android.content.ContextWrapper
import android.content.SharedPreferences
import app.trace.telemetry.DemoLaps
import java.io.File

/** Everything the demo saves goes in a temporary folder and settings of its own; your laps and settings stay as they are. */
private class DemoContext(base: Context) : ContextWrapper(base) {
    val root = File(base.cacheDir, "demo")
    override fun getApplicationContext(): Context = this
    override fun getSharedPreferences(name: String, mode: Int): SharedPreferences = super.getSharedPreferences("demo_$name", mode)
    override fun getFilesDir(): File = File(root, "files").apply { mkdirs() }
    override fun getExternalFilesDir(type: String?): File = File(root, "data").apply { mkdirs() }
}

/** demo.py: TRACE without a console. Two real laps through the Dashboard and the Lap Analyst. */
class Demo(app: Context, private val real: LiveController) {
    private val ctx = DemoContext(app)
    private val laps = DemoLaps(app.assets.open("demo_laps.bin"))
    val files: List<File>
    val live: LiveController
    init {
        ctx.root.deleteRecursively()
        ctx.getSharedPreferences("engineer", Context.MODE_PRIVATE).edit().clear().commit()
        ctx.getSharedPreferences("trace", Context.MODE_PRIVATE).edit().clear().putBoolean("analytics", false).putBoolean("ghost", false).putBoolean("update", false).putBoolean("notify", false)
            .putBoolean("auto_lap", true).putBoolean("voice", real.voiceOn).putBoolean("imperial", real.imperial).putString("persona", real.persona).putString("accent", Accent.name).putString("track", laps.laps[0].meta.getString("track_display")).commit()
        live = LiveController(ctx, laps)
        files = laps.write(live.lapsDir)
        real.hold = true                       // last, so a demo that can't start leaves TRACE running
        on = true
        live.start()
    }
    fun stop() {
        live.stop(); live.engineer.shutdown()
        real.hold = false
        on = false
        app.trace.telemetry.Units.imperial = real.imperial
        app.trace
.Personas.now = real.persona
        ctx.root.deleteRecursively()
    }
    companion object { @Volatile var on = false; private set }
}
