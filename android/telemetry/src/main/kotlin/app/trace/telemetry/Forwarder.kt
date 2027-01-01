package app.trace.telemetry

import java.net.DatagramPacket
import java.net.DatagramSocket
import java.net.InetAddress

/** udp.py's packet forwarding: every packet from the console is also copied, byte for byte, to each "host:port". */
class Forwarder {
    @Volatile private var targets: List<Pair<InetAddress, Int>> = emptyList()
    private var sock: DatagramSocket? = null

    /** Looks names up, so not on the main thread. Returns what is wrong with the list, or nothing. */
    fun set(specs: List<String>): List<String> {
        val (ok, bad) = parse(specs)
        if (ok.isNotEmpty() && sock == null) sock = DatagramSocket()
        targets = ok
        return bad
    }

    fun send(raw: ByteArray) {
        val s = sock ?: return
        for ((ip, port) in targets) try { s.send(DatagramPacket(raw, raw.size, ip, port)) } catch (_: Exception) {}     // a closed listener must never disturb TRACE
    }

    companion object {
        fun parse(specs: List<String>): Pair<List<Pair<InetAddress, Int>>, List<String>> {
            val ok = ArrayList<Pair<InetAddress, Int>>()
            val bad = ArrayList<String>()
            for (text in specs.map { it.trim() }.filter { it.isNotEmpty() }) {
                val host = text.substringBeforeLast(':', "").trim()
                val port = text.substringAfterLast(':', "").takeIf { p -> p.isNotEmpty() && p.all { it in '0'..'9' } }?.toIntOrNull()
                if (host.isEmpty() || port == null || port !in 1..65535) { bad.add("$text: use host:port, e.g. 192.168.1.20:33741"); continue }
                val ip = try { InetAddress.getByName(host) } catch (_: Exception) { bad.add("$text: can't resolve '$host'"); continue }
                if (port == TelemetryClient.RECV_PORT && (ip.isLoopbackAddress || ip.isAnyLocalAddress)) { bad.add("$text: that is TRACE's own receive port, forwarding there would loop"); continue }
                if (ok.none { it.first == ip && it.second == port }) ok.add(ip to port)
            }
            return ok to bad
        }
    }
}
