package app.trace.telemetry

import org.json.JSONObject
import java.io.File

/** core/actions.import_reference: make any saved lap the one the live delta, the coach and the corner baseline compare with. */
object ReferenceLap {
    fun use(file: File?, meta: Meta, folder: File): String {
        if (file == null) return "Save this lap on the phone first. Laps opened with Import aren't kept."
        val o = try { JSONObject(file.readText()) } catch (e: Exception) { return "Couldn't read that lap: ${e.message}" }
        val samples = o.optJSONArray("samples") ?: return "That is not a TRACE lap file (it has no samples)."
        if (o.optBoolean("incomplete")) return "That lap is incomplete; a reference must be a full lap."
        if (!LapMath.isCurrentEra(meta)) return "That lap is from before GT7's current physics, so its times can't be compared with new laps."
        if (samples.length() < 20 || (0 until 20).any { i -> samples.optJSONObject(i)?.let { !it.has("track_position") || !it.has("t") } != false })
            return "That lap has too few samples, or no position and time data, to compare against."
        val s = o.optDouble("lap_time_s", 0.0)
        if (!(s > 0)) return "That lap has no valid lap time."
        val track = TraceUtil.sanitize(o.optString("track"))
        val car = TraceUtil.sanitize(o.optString("car"))
        if (track.isEmpty() || track == "unknown_track" || car.isEmpty() || car == "unknown") return "This lap doesn't say which track and car it is for."
        val dest = File(folder, "$track/reference_$car.json")
        return try {
            if (dest.exists()) dest.copyTo(File(dest.parentFile, "reference_$car.previous.json"), overwrite = true)
            writeWhole(dest, o.put("track", track).put("car", car).toString())
            "The reference here in this car is now ${LapMath.fmtTime(s)}."
        } catch (e: Exception) { "Couldn't write the reference lap: ${e.message}" }
    }
}
