# udp.py — GT7 telemetry direct from PS4/PS5
# Decryption method and packet offsets from Bornhall's gt7telemetry
# https://github.com/Bornhall/gt7telemetry
#
# Protocol:
#   Send heartbeat to PS4_IP:33739 → GT7 streams to PC on port 33740

import errno
import math
import socket
import struct
import sys
import threading
import time
from collections import deque
from typing import Any, Callable

from ..config import FORWARD_TO, PS_IP
from .timed import TimedRace

__all__ = [
    "get_snapshot", "get", "get_int", "get_float",
    "set_ip", "set_car", "set_track", "is_connected", "wait_for_connection",
    "get_diagnostics", "get_last_error", "register_event",
    "reset_lap", "get_log_lines", "discover_ps_ip", "get_ip", "StintTracker",
    "parse_forward_targets", "set_forward_targets", "get_forward_targets",
]

_ps4_ip         = PS_IP    # mutable — updated by set_ip()
_ps4_ip_resolved     = None   # numeric IP for _ps4_ip, cached (it may be a hostname)
_ps4_ip_resolved_for = None   # which _ps4_ip value _ps4_ip_resolved is for
SEND_PORT       = 33739
RECV_PORT       = 33740
HEARTBEAT_MSG   = b"C"   # 'C' requests the extended 368-byte packet (B + ~ + C fields)
HEARTBEAT_EVERY = 1.0

# ── Packet forwarding ─────────────────────────────────────────────────────
# GT7 streams to one program per console, so a second tool can't listen on RECV_PORT as well. Every datagram accepted
# from the console is also copied, byte for byte, to each "host:port" in _forward_targets (resolved once, at set time).
_forward_targets: list = []      # [(ip, port), ...]
_forward_sock = None

def parse_forward_targets(specs) -> tuple[list, list]:
    """Turn ["host:port", ...] into ([(ip, port), ...], [problems]). A target that is invalid, can't be resolved, or
    points back at this program's own receive port on this PC (which would loop packets forever) is skipped and
    named in the problems list."""
    ok, bad, seen = [], [], set()
    for spec in specs or []:
        text = str(spec).strip()
        if not text:
            continue
        host, sep, port_s = text.rpartition(":")
        if not sep or not host or not port_s.isdigit() or not (1 <= int(port_s) <= 65535):
            bad.append(f"{text}: use host:port, e.g. 127.0.0.1:33741")
            continue
        port = int(port_s)
        try:
            ip = socket.gethostbyname(host.strip())
        except OSError:
            bad.append(f"{text}: can't resolve '{host}'")
            continue
        if port == RECV_PORT and (ip.startswith("127.") or ip == "0.0.0.0"):
            bad.append(f"{text}: that is TRACE's own receive port, forwarding there would loop")
            continue
        if (ip, port) not in seen:
            seen.add((ip, port))
            ok.append((ip, port))
    return ok, bad

def set_forward_targets(specs) -> list:
    """Replace the forward list; returns the problems found (empty if all good). Safe to call while running."""
    global _forward_targets, _forward_sock
    ok, bad = parse_forward_targets(specs)
    for b in bad:
        _log(f"[gt7udp] Forward target skipped -- {b}")
    if ok and _forward_sock is None:
        _forward_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    _forward_targets = ok
    if ok:
        _log("[gt7udp] Forwarding telemetry to " + ", ".join(f"{i}:{p}" for i, p in ok))
    return bad

def get_forward_targets() -> list:
    return list(_forward_targets)

def _forward(raw) -> None:
    targets, sock = _forward_targets, _forward_sock
    if not targets or sock is None:
        return
    for dest in targets:
        try:
            sock.sendto(raw, dest)
            _diag_incr("packets_forwarded")
        except OSError:
            _diag_incr("forward_errors")   # a closed or unreachable listener must never disturb TRACE itself

_latest       = {}
_lock         = threading.Lock()
_connected    = False
_last_packet_mono = None   # time.monotonic() of the last packet that decoded and parsed
STALE_AFTER   = 2.0        # seconds without a good packet before is_connected() reports False
_source       = None
_track        = "unknown_track"
_car          = "unknown_car"

# ── Connection diagnostics ────────────────────────────────────────────────
# Distinct counters so a stalled connection can be explained precisely
# instead of a generic "timeout": did we fail to even send a heartbeat
# (bad IP / no network), are heartbeats going out with nothing coming back
# (wrong IP / firewall / console not in a race), or are we receiving bytes
# that don't decrypt (wrong port already bound by something else, garbled
# traffic, or a console sending a packet format we don't recognise)?
_diag_lock            = threading.Lock()
_diag = {
    "heartbeats_sent":    0,
    "heartbeat_errors":   0,
    "packets_received":   0,   # raw UDP datagrams accepted (from the configured PS4/PS5) on RECV_PORT
    "unexpected_source":  0,   # datagrams on RECV_PORT from some other host on the network, ignored
    "decrypt_failures":   0,   # datagrams that failed Salsa20 decrypt / bad magic
    "parse_failures":     0,   # decrypted but failed to parse into a dict
    "last_heartbeat_error": None,
    "last_recv_error":      None,
    "bind_error":            None,   # fatal: couldn't bind RECV_PORT at all
    "last_good_packet_at":  None,
}

# ── Diagnostic logging ────────────────────────────────────────────────────
# These used to be bare print() calls. The shipped Windows/macOS builds are
# PyInstaller --windowed, where sys.stdout is not a real stream, so those
# lines went nowhere at best and could raise at worst. _log() never raises,
# and keeps the last few lines so get_diagnostics() can surface them in the
# Dashboard's log panel instead of dropping them on the floor.
_log_lines = deque(maxlen=50)

def _log(msg: str, end: str = "\n") -> None:
    try:
        _log_lines.append(str(msg))
    except Exception:
        pass
    try:
        stream = sys.stdout
        if stream is not None:
            stream.write(f"{msg}{end}")
            stream.flush()
    except Exception:
        pass  # frozen --windowed build, closed stream, or redirected to nothing

def get_log_lines() -> list:
    """Recent [gt7udp] diagnostic lines, newest last."""
    return list(_log_lines)

def _diag_update(**kwargs):
    with _diag_lock:
        _diag.update(kwargs)

def _diag_incr(key):
    with _diag_lock:
        _diag[key] = _diag.get(key, 0) + 1

def _reset_diagnostics():
    """Zero the per-console counters. bind_error is left alone -- it's about
    our own receive port, not whichever console we're talking to."""
    with _diag_lock:
        for key in ("heartbeats_sent", "heartbeat_errors", "packets_received",
                    "unexpected_source", "decrypt_failures", "parse_failures"):
            _diag[key] = 0
        _diag.update(last_heartbeat_error=None, last_recv_error=None, last_good_packet_at=None)

def get_diagnostics() -> dict:
    """Snapshot of connection diagnostics for the GUI's log/status panel."""
    with _diag_lock:
        return dict(_diag)

def get_last_error() -> str | None:
    """Best single-line explanation of why we're not connected right now."""
    d = get_diagnostics()
    if d["bind_error"]:
        return d["bind_error"]
    if d["packets_received"] == 0:
        if d["heartbeat_errors"] and d["heartbeats_sent"] == 0:
            return f"Can't send heartbeat to {_ps4_ip}:{SEND_PORT} — {d['last_heartbeat_error']}"
        if d["heartbeat_errors"]:
            return f"Heartbeat send failing intermittently — {d['last_heartbeat_error']}"
        return (f"Sent {d['heartbeats_sent']} heartbeat(s) to {_ps4_ip}:{SEND_PORT}, "
                f"received 0 packets back. Check: PS4/PS5 IP is correct, console and "
                f"PC are on the same network/subnet, no VPN is active, and Windows/Linux "
                f"firewall allows UDP on port {RECV_PORT}.")
    if d["packets_received"] > 0 and not _connected:
        if d["decrypt_failures"] == d["packets_received"]:
            return (f"Receiving UDP packets on :{RECV_PORT} but none decrypt successfully "
                     "(wrong console/game version, or something else is sending to this port).")
        if d["parse_failures"]:
            return "Packets decrypt but fail to parse — unexpected packet format/length."
    return None

_prev_x       = None
_prev_z       = None
_prev_heading = None
_cum_dist     = 0.0
_prev_lap_number = None   # lap counter of the previous packet -- track_position restarts when it changes

# ── Steering ─────────────────────────────────────────────────────────────
# Packet A has no steering input at all, so `steering` used to be estimated
# from how fast the heading changes. Packets B and C carry the real thing:
# C gives both front wheels' steering angle, B the steering-wheel rotation.
# Those are used whenever present and normalised to -1..1 against the
# largest lock seen for the current car (with a floor, so a gentle first
# lap doesn't read as full lock). GT7's sign convention for these fields
# isn't documented, so the sign is matched to the heading-rate estimate
# (which older recordings used) by a running correlation -- that keeps new
# and old laps' steering traces pointing the same way.
STEER_LOCK_FLOOR = {"wheel": 0.35, "rotation": 1.5}   # radians: ~20 deg road-wheel, ~86 deg steering-wheel
_steer_lock   = {}    # (car_id, source) -> largest |angle| seen
_steer_corr   = 0.0   # running sum of real_angle * heading_estimate

# ── Event hooks (race start/end, pause/resume) ───────────────────────────
_event_callbacks   = {}     # dict[str, list[callable]]
_prev_paused       = False
_race_active       = False
_speed_hold_start  = None   # timestamp when speed_kmh first crossed ROLLING_START_KPH

ROLLING_START_KPH   = 80.0  # sustained speed to count as a rolling-start race begin
ROLLING_START_HOLD  = 2.0   # seconds it must hold above ROLLING_START_KPH
GRID_START_KPH_EPS  = 0.5   # "stationary" tolerance for grid starts
GRID_START_ARM_WINDOW = 8.0 # seconds after a loading->grid transition during
                             # which the stationary+on_track grid-start check
                             # is even considered. Outside this window, sitting
                             # still in a menu/garage (also car_on_track=True)
                             # will NOT trigger a race start.
_prev_loading         = False
_loading_since        = None   # when a mid-race loading screen began (see RACE_ABANDON_LOADING_S)
_race_top_lap         = 0      # highest lap seen in the active race
_race_left_since      = None   # when the lap counter first said this race is gone (quit or restart)
RACE_LEFT_HOLD_S      = 0.15   # longer than the one odd packet GT7 sends now and then; real quits stay
RACE_ABANDON_LOADING_S = 1.0   # loading this long while a race is active = quit/restart
_grid_start_armed_until = 0.0
timed                 = TimedRace()   # races on time: GT7 sends no length for them
_race_timed           = False

# Debug state tracking -- fires a 'debug_state' event any time loading,
# car_on_track, or total_laps changes, so misfires can be diagnosed from
# the exact state that triggered them (shows up in the GUI log panel).
_debug_prev_state = {}

def _check_debug_state(parsed, now, paused, car_on_track, loading, speed, lap_number, total_laps):
    """Fires a 'debug_state' event any time one of the key race-start-relevant
    fields changes, carrying a full snapshot -- lets us see exactly what GT7
    reported at the moment of a misfire without needing a console window."""
    cur = {
        "loading": loading, "car_on_track": car_on_track,
        "total_laps": total_laps, "speed_bucket": "moving" if speed > 1 else "stopped",
        "race_active": _race_active,
    }
    if cur != _debug_prev_state:
        _debug_prev_state.update(cur)
        _fire_event("debug_state", {
            "t": round(now, 3), "loading": loading, "car_on_track": car_on_track,
            "paused": paused, "speed_kmh": round(speed, 1),
            "lap_number": lap_number, "total_laps": total_laps,
            "race_active": _race_active,
            "grid_armed": now <= _grid_start_armed_until,
        })

def register_event(name: str, fn: Callable[[dict], None]) -> None:
    """Register a callback for an event: 'race_start', 'race_end', 'pause', 'resume'.
    Callback receives the parsed telemetry dict for the packet that triggered it.
    Keep callbacks fast/non-blocking -- they run on the UDP receive thread."""
    cbs = _event_callbacks.setdefault(name, [])
    if fn not in cbs:          # re-opening a tool must not double-fire its handlers
        cbs.append(fn)

def _fire_event(name, parsed):
    for fn in _event_callbacks.get(name, []):
        try:
            fn(parsed)
        except Exception as e:
            _log(f"[gt7udp] Event callback error ({name}): {e}")

def _check_events(parsed):
    """Called once per parsed packet. Detects race start/end and pause/resume
    from raw telemetry, using two independent start conditions:
      - Rolling start: speed held >= ROLLING_START_KPH for ROLLING_START_HOLD seconds
      - Grid start:    speed ~= 0 and car_on_track True (stationary on the grid)
    car_on_track alone is NOT used by itself -- it's also true while sitting in
    menus/replay, so it's only trusted here in the grid-start combo with speed."""
    global _prev_paused, _race_active, _speed_hold_start, _prev_loading, _grid_start_armed_until, _loading_since
    global _race_top_lap, _race_left_since, _race_timed

    paused       = parsed.get("paused", False)
    car_on_track = parsed.get("car_on_track", False)
    loading      = parsed.get("loading", False)
    speed        = parsed.get("speed_kmh", 0.0)
    lap_number   = parsed.get("lap_number", 0) or 0
    total_laps   = parsed.get("total_laps", 0) or 0
    now          = time.time()

    # ── Pause / resume ───────────────────────────────────────────
    if paused and not _prev_paused:
        _fire_event("pause", parsed)
    elif _prev_paused and not paused:
        _fire_event("resume", parsed)
    _prev_paused = paused

    # ── Grid-start arming window ───────────────────────────────────────
    # A loading->grid transition (True->False) is when GT7 hands control back
    # to the player -- either at the actual starting grid, or after backing
    # out of a menu/replay. Only arm the grid-start check for a short window
    # right after this, so idling in a garage/menu (also car_on_track=True,
    # speed=0) doesn't fire a false race start outside that window.
    if _prev_loading and not loading:
        _grid_start_armed_until = now + GRID_START_ARM_WINDOW
    _prev_loading = loading

    _check_debug_state(parsed, now, paused, car_on_track, loading, speed, lap_number, total_laps)

    timed.feed(parsed, now)
    on_time = timed.racing(parsed)
    is_race = total_laps > 0 or on_time

    # ── Race start ──────────────────────────────────────────────────
    # Past the chequered flag (e.g. lap 4 of 3) the car is still on track and
    # usually still at speed on the cool-down lap, so neither start condition
    # may fire there. The rolling-start check used to re-arm straight after
    # race_end and -- since lap_number > total_laps still held -- fire a
    # race_start + race_end pair every ROLLING_START_HOLD seconds until the
    # results screen, each pair starting and saving a near-empty race.
    race_over = total_laps > 0 and lap_number > total_laps
    if race_over:
        _speed_hold_start = None
    elif not _race_active:
        # Rolling start: sustained speed above threshold -- only inside a
        # race session (total_laps > 0, or a race on time), the same gate the grid start uses.
        # Time trial / practice / free run report total_laps == 0, and 2 s at
        # 80 km/h there used to start a "race" that never ended (lap_number
        # never passes total_laps == 0), recording the whole session and
        # blocking detection of the next real race.
        if speed >= ROLLING_START_KPH and is_race:
            if _speed_hold_start is None:
                _speed_hold_start = now
            elif now - _speed_hold_start >= ROLLING_START_HOLD:
                _race_active = True
                _speed_hold_start, _race_timed = None, on_time
                _fire_event("race_start", parsed)
        else:
            _speed_hold_start = None  # speed dropped (or not a race) -- reset the hold timer

        # Grid start: stationary and on track, only within the arm window
        # right after a loading screen ends, AND only when total_laps is
        # already populated (>0) -- total_laps stays 0 in menus/car-select/
        # lobby screens and only becomes nonzero once an actual race session
        # is loaded, so this filters out unrelated loading blips that also
        # happen to have car_on_track=True and speed=0.
        if (not _race_active and car_on_track and speed <= GRID_START_KPH_EPS
                and now <= _grid_start_armed_until and is_race):
            _race_active = True
            _speed_hold_start, _race_timed = None, on_time
            _fire_event("race_start", parsed)

    if not _race_active:
        _race_top_lap, _race_left_since = 0, None
    else:
        _race_top_lap = max(_race_top_lap, lap_number)
        # Quit to the menu (no lap, no race length) or a restart (the lap count goes back). The loading screen between
        # lasts only 0.2-0.8 s, too short for the check below.
        if lap_number < 0 or (total_laps > 0) == _race_timed or lap_number < _race_top_lap:
            if _race_left_since is None:
                _race_left_since = now
            elif now - _race_left_since >= RACE_LEFT_HOLD_S:
                _race_active, _race_left_since, _loading_since, _race_top_lap = False, None, None, 0
                _fire_event("race_end", dict(parsed, race_abandoned=True))
                return
        else:
            _race_left_since = None
        # NOTE: car_on_track alone does NOT flip false at the finish line --
        # the car is still "on track" cruising back to pits/results after the
        # last lap. Watch lap_number cross past total_laps instead (e.g. 11/10).
        if timed.finished or (total_laps > 0 and lap_number > total_laps):
            _race_active = False
            _loading_since = None
            _fire_event("race_end", parsed)
        # Quit / restart mid-race: GT7 shows a loading screen. Without this
        # the race stayed "active" forever and the next race was never
        # detected. Debounced so a single-packet loading blip can't end it.
        elif loading:
            if _loading_since is None:
                _loading_since = now
            elif now - _loading_since >= RACE_ABANDON_LOADING_S:
                _race_active = False
                _loading_since = None
                _fire_event("race_end", dict(parsed, race_abandoned=True))
        else:
            _loading_since = None

def set_track(name: str) -> None: global _track; _track = name
def set_car(name: str) -> None:   global _car;   _car   = name
def is_connected() -> bool:
    """True while good packets are arriving. GT7 streams ~60 packets/s, so
    STALE_AFTER seconds of silence means the console stopped (game closed,
    PS asleep, network dropped). This used to stay True forever after the
    first packet: the Dashboard kept showing LIVE and the recorders kept
    appending the last frozen frame ~10 times a second."""
    if not _connected:
        return False
    last = _last_packet_mono
    return last is None or (time.monotonic() - last) < STALE_AFTER
def get_ip() -> str:         return _ps4_ip

def set_ip(new_ip: str) -> None:
    global _ps4_ip, _connected, _source, _latest, _last_packet_mono
    new_ip  = new_ip.strip()
    changed = new_ip != _ps4_ip
    _ps4_ip = new_ip
    with _lock:
        _connected = False
        _source    = None
        _latest    = {}
        _last_packet_mono = None
    if changed:
        # Counters from the previous console would otherwise decide
        # get_last_error() for the new one -- e.g. packets_received > 0 left
        # over from the old IP made it return None ("unknown error") when the
        # new IP was simply wrong. Re-setting the same IP (a reconnect) keeps them.
        _reset_diagnostics()

# Device names Windows refuses to create as files/folders at any path depth.
# A track legitimately called "Con" is unlikely, but hitting one turns every
# save into an OSError, so it costs nothing to sidestep.
_WIN_RESERVED = {
    "con", "prn", "aux", "nul",
    *(f"com{i}" for i in range(1, 10)),
    *(f"lpt{i}" for i in range(1, 10)),
}
_MAX_NAME_LEN = 64   # keeps LAPS_FOLDER/<track>/<car>_<ts>.json clear of MAX_PATH


def sanitize(name: str) -> str:
    """Fold an arbitrary user-typed car/track name into a safe path segment.

    Everything non-alphanumeric becomes "_", which is what makes this
    traversal-proof: "..", "/" and "\\" can't survive it. Three cases beyond
    that are handled explicitly, because each one silently misplaces or fails
    a save otherwise:
      - input that sanitizes to nothing ("...", "   ") -> "unknown", so laps
        land in a track folder rather than the laps root
      - Windows reserved device names -> suffixed, so mkdir doesn't OSError
      - very long names -> truncated, to stay under MAX_PATH on Windows
    """
    if not name: return "unknown"
    safe = "".join(c if c.isalnum() else "_" for c in name.lower().strip())
    while "__" in safe: safe = safe.replace("__", "_")
    safe = safe.strip("_")
    if not safe: return "unknown"
    if len(safe) > _MAX_NAME_LEN: safe = safe[:_MAX_NAME_LEN].rstrip("_")
    if safe in _WIN_RESERVED: safe = f"{safe}_"
    return safe or "unknown"

_parse_lock = threading.Lock()   # _parse() keeps running state (position, distance); reset_lap() must not interleave

def reset_lap() -> None:
    global _prev_x, _prev_z, _prev_heading, _cum_dist
    with _parse_lock:
        _prev_x = _prev_z = _prev_heading = None
        _cum_dist = 0.0
    with _lock:
        _latest.pop("track_position", None)

# ── Salsa20 decrypt — IV method from Bornhall/gt7telemetry ───────────────────
def _decrypt(data):
    if len(data) < 0x44: return None
    try:
        KEY = b'Simulator Interface Packet GT7 ver 0.0'[:32]

        seed = int.from_bytes(data[0x40:0x44], byteorder='little')
        iv1  = seed

        # XOR constant depends on packet version, which is determined by
        # packet length (per MacManley/gt7-udp): A=296B, B=316B, ~=344B, C=368B
        pkt_len = len(data)
        if pkt_len == 344:          # '~' Tilda packet uses a different constant
            xor_const = 0x55FABB4F
        elif pkt_len == 296:        # Packet A
            xor_const = 0xDEADBEAF
        else:                       # Packet B (316) and Packet C (368)
            xor_const = 0xDEADBEEF
        iv2  = iv1 ^ xor_const
        IV   = iv2.to_bytes(4, 'little') + iv1.to_bytes(4, 'little')

        try:
            from Crypto.Cipher import Salsa20
            cipher = Salsa20.new(key=KEY, nonce=IV)
            ddata  = cipher.decrypt(data)
        except ImportError:
            ddata = _salsa20_pure(data, KEY, IV)

        magic = int.from_bytes(ddata[0:4], 'little')
        if magic != 0x47375330:
            return None
        return ddata
    except Exception:
        return None

# ── Pure Python Salsa20 fallback (no deps) ────────────────────────────────────
def _salsa20_pure(data, key, nonce):
    def _block(state):
        x = list(state)
        for _ in range(10):  # 10 double rounds (column + row) = Salsa20's 20 rounds
            x[ 4] ^= ((x[ 0]+x[12])&0xFFFFFFFF)<<7  | ((x[ 0]+x[12])&0xFFFFFFFF)>>25
            x[ 8] ^= ((x[ 4]+x[ 0])&0xFFFFFFFF)<<9  | ((x[ 4]+x[ 0])&0xFFFFFFFF)>>23
            x[12] ^= ((x[ 8]+x[ 4])&0xFFFFFFFF)<<13 | ((x[ 8]+x[ 4])&0xFFFFFFFF)>>19
            x[ 0] ^= ((x[12]+x[ 8])&0xFFFFFFFF)<<18 | ((x[12]+x[ 8])&0xFFFFFFFF)>>14
            x[ 9] ^= ((x[ 5]+x[ 1])&0xFFFFFFFF)<<7  | ((x[ 5]+x[ 1])&0xFFFFFFFF)>>25
            x[13] ^= ((x[ 9]+x[ 5])&0xFFFFFFFF)<<9  | ((x[ 9]+x[ 5])&0xFFFFFFFF)>>23
            x[ 1] ^= ((x[13]+x[ 9])&0xFFFFFFFF)<<13 | ((x[13]+x[ 9])&0xFFFFFFFF)>>19
            x[ 5] ^= ((x[ 1]+x[13])&0xFFFFFFFF)<<18 | ((x[ 1]+x[13])&0xFFFFFFFF)>>14
            x[14] ^= ((x[10]+x[ 6])&0xFFFFFFFF)<<7  | ((x[10]+x[ 6])&0xFFFFFFFF)>>25
            x[ 2] ^= ((x[14]+x[10])&0xFFFFFFFF)<<9  | ((x[14]+x[10])&0xFFFFFFFF)>>23
            x[ 6] ^= ((x[ 2]+x[14])&0xFFFFFFFF)<<13 | ((x[ 2]+x[14])&0xFFFFFFFF)>>19
            x[10] ^= ((x[ 6]+x[ 2])&0xFFFFFFFF)<<18 | ((x[ 6]+x[ 2])&0xFFFFFFFF)>>14
            x[ 3] ^= ((x[15]+x[11])&0xFFFFFFFF)<<7  | ((x[15]+x[11])&0xFFFFFFFF)>>25
            x[ 7] ^= ((x[ 3]+x[15])&0xFFFFFFFF)<<9  | ((x[ 3]+x[15])&0xFFFFFFFF)>>23
            x[11] ^= ((x[ 7]+x[ 3])&0xFFFFFFFF)<<13 | ((x[ 7]+x[ 3])&0xFFFFFFFF)>>19
            x[15] ^= ((x[11]+x[ 7])&0xFFFFFFFF)<<18 | ((x[11]+x[ 7])&0xFFFFFFFF)>>14
            x[ 1] ^= ((x[ 0]+x[ 3])&0xFFFFFFFF)<<7  | ((x[ 0]+x[ 3])&0xFFFFFFFF)>>25
            x[ 2] ^= ((x[ 1]+x[ 0])&0xFFFFFFFF)<<9  | ((x[ 1]+x[ 0])&0xFFFFFFFF)>>23
            x[ 3] ^= ((x[ 2]+x[ 1])&0xFFFFFFFF)<<13 | ((x[ 2]+x[ 1])&0xFFFFFFFF)>>19
            x[ 0] ^= ((x[ 3]+x[ 2])&0xFFFFFFFF)<<18 | ((x[ 3]+x[ 2])&0xFFFFFFFF)>>14
            x[ 6] ^= ((x[ 5]+x[ 4])&0xFFFFFFFF)<<7  | ((x[ 5]+x[ 4])&0xFFFFFFFF)>>25
            x[ 7] ^= ((x[ 6]+x[ 5])&0xFFFFFFFF)<<9  | ((x[ 6]+x[ 5])&0xFFFFFFFF)>>23
            x[ 4] ^= ((x[ 7]+x[ 6])&0xFFFFFFFF)<<13 | ((x[ 7]+x[ 6])&0xFFFFFFFF)>>19
            x[ 5] ^= ((x[ 4]+x[ 7])&0xFFFFFFFF)<<18 | ((x[ 4]+x[ 7])&0xFFFFFFFF)>>14
            x[11] ^= ((x[10]+x[ 9])&0xFFFFFFFF)<<7  | ((x[10]+x[ 9])&0xFFFFFFFF)>>25
            x[ 8] ^= ((x[11]+x[10])&0xFFFFFFFF)<<9  | ((x[11]+x[10])&0xFFFFFFFF)>>23
            x[ 9] ^= ((x[ 8]+x[11])&0xFFFFFFFF)<<13 | ((x[ 8]+x[11])&0xFFFFFFFF)>>19
            x[10] ^= ((x[ 9]+x[ 8])&0xFFFFFFFF)<<18 | ((x[ 9]+x[ 8])&0xFFFFFFFF)>>14
            x[12] ^= ((x[15]+x[14])&0xFFFFFFFF)<<7  | ((x[15]+x[14])&0xFFFFFFFF)>>25
            x[13] ^= ((x[12]+x[15])&0xFFFFFFFF)<<9  | ((x[12]+x[15])&0xFFFFFFFF)>>23
            x[14] ^= ((x[13]+x[12])&0xFFFFFFFF)<<13 | ((x[13]+x[12])&0xFFFFFFFF)>>19
            x[15] ^= ((x[14]+x[13])&0xFFFFFFFF)<<18 | ((x[14]+x[13])&0xFFFFFFFF)>>14
        return struct.pack('<16I', *[((x[i]+state[i])&0xFFFFFFFF) for i in range(16)])

    u = lambda b, o: struct.unpack('<I', b[o:o+4])[0]
    con = b"expand 32-byte k"
    state = [
        u(con,0),  u(key,0),  u(key,4),  u(key,8),
        u(key,12), u(con,4),  u(nonce,0),u(nonce,4),
        0,         0,         u(con,8),  u(key,16),
        u(key,20), u(key,24), u(key,28), u(con,12),
    ]
    # One 64-byte keystream block per 64 bytes of packet, block n using
    # counter n in state words 8-9. This used to run 40 rounds and decrypt
    # only block 0, passing bytes 0x40+ through untouched, so the fallback
    # never matched pycryptodome (tests/test_udp.py now pins it).
    out = bytearray()
    for n, off in enumerate(range(0, len(data), 64)):
        state[8], state[9] = n & 0xFFFFFFFF, (n >> 32) & 0xFFFFFFFF
        out.extend(a ^ b for a, b in zip(data[off:off + 64], _block(state)))
    return bytes(out)

# ── Parser — all fields from Bornhall's offsets ───────────────────────────────
def _parse(data):
    global _prev_x, _prev_z, _prev_heading, _cum_dist, _prev_lap_number
    try:
        f  = lambda o: struct.unpack_from('<f', data, o)[0]
        i  = lambda o: struct.unpack_from('<i', data, o)[0]
        h  = lambda o: struct.unpack_from('<h', data, o)[0]
        H  = lambda o: struct.unpack_from('<H', data, o)[0]
        b  = lambda o: struct.unpack_from('<B', data, o)[0]

        wx = f(0x04);  wy = f(0x08);  wz = f(0x0C)
        vx = f(0x10);  vy = f(0x14);  vz = f(0x18)

        qx = f(0x1C);  qy = f(0x20);  qz = f(0x24);  qw = f(0x28)
        heading = math.atan2(
            2.0 * (qw * qy + qz * qx),
            1.0 - 2.0 * (qx*qx + qy*qy)
        )

        ang_x = f(0x2C);  ang_y = f(0x30);  ang_z = f(0x34)

        steering = 0.0
        if _prev_heading is not None:
            dh = heading - _prev_heading
            while dh >  math.pi: dh -= 2 * math.pi
            while dh < -math.pi: dh += 2 * math.pi
            steering = max(-1.0, min(1.0, dh / 0.2))
        _prev_heading = heading
        steering_source = "heading"

        speed_kmh = f(0x4C) * 3.6

        # track_position is distance along the *current* lap, so restart it
        # whenever GT7's lap counter changes. It used to be reset only by the
        # Dashboard's Record Lap code: without a lap recording running it kept
        # growing across laps, and the live delta compared lap 2 onward
        # against the reference lap's final sample.
        current_lap = h(0x74)
        if _prev_lap_number is not None and current_lap != _prev_lap_number:
            _cum_dist = 0.0
        _prev_lap_number = current_lap

        if _prev_x is not None and speed_kmh > 2.0:
            dx = wx - _prev_x
            dz = wz - _prev_z
            _cum_dist += math.sqrt(dx*dx + dz*dz)
        _prev_x, _prev_z = wx, wz

        gear_byte      = b(0x90)
        current_gear   = gear_byte & 0x0F
        suggested_gear = gear_byte >> 4
        if suggested_gear == 0x0F:  # GT7 sentinel for "no suggestion", not a real gear
            suggested_gear = 0

        fuel_remaining = f(0x44)
        fuel_capacity  = f(0x48)
        is_ev          = fuel_capacity == 0.0

        tyre_temp_fl = f(0x60);  tyre_temp_fr = f(0x64)
        tyre_temp_rl = f(0x68);  tyre_temp_rr = f(0x6C)

        tyre_diam_fl = f(0xB4);  tyre_diam_fr = f(0xB8)
        tyre_diam_rl = f(0xBC);  tyre_diam_rr = f(0xC0)
        tyre_rot_fl  = abs(f(0xA4));  tyre_rot_fr = abs(f(0xA8))
        tyre_rot_rl  = abs(f(0xAC));  tyre_rot_rr = abs(f(0xB0))
        tyre_spd_fl  = 3.6 * tyre_diam_fl * tyre_rot_fl
        tyre_spd_fr  = 3.6 * tyre_diam_fr * tyre_rot_fr
        tyre_spd_rl  = 3.6 * tyre_diam_rl * tyre_rot_rl
        tyre_spd_rr  = 3.6 * tyre_diam_rr * tyre_rot_rr
        slip_fl = (tyre_spd_fl / speed_kmh) if speed_kmh > 1 else 1.0
        slip_fr = (tyre_spd_fr / speed_kmh) if speed_kmh > 1 else 1.0
        slip_rl = (tyre_spd_rl / speed_kmh) if speed_kmh > 1 else 1.0
        slip_rr = (tyre_spd_rr / speed_kmh) if speed_kmh > 1 else 1.0

        susp_fl = f(0xC4);  susp_fr = f(0xC8)   # suspension height, metres
        susp_rl = f(0xCC);  susp_rr = f(0xD0)

        best_lap_ms = i(0x78)
        last_lap_ms = i(0x7C)

        packet_id       = i(0x70)
        total_laps      = h(0x76)
        # The starting-grid slot and the number of cars *before* the start.
        # Once the race is under way some races send -1 for both (Nenkai/PDTools
        # PreRaceStartPositionOrQualiPos / NumCarsAtPreRace), others keep the
        # position live (seen in a recorded 5-car race that went P5 to P1). Field names kept for saved-file compatibility;
        # grid_position / grid_cars below are the honest aliases.
        current_pos     = h(0x84)
        total_positions = h(0x86)

        rpm             = f(0x3C)
        rpm_warning     = H(0x88)
        rpm_limiter     = H(0x8A)
        boost           = f(0x50) - 1.0

        oil_temp        = f(0x5C)
        water_temp      = f(0x58)
        oil_pressure    = f(0x54)   # bar
        # water_temp / oil_temp: GT7 sends constants (85 / 110 C), not a simulation
        ride_height     = f(0x38) * 1000

        clutch           = f(0xF4)
        clutch_engaged   = f(0xF8)
        rpm_after_clutch = f(0xFC)

        # 0x100 is TransmissionTopSpeed (per Nenkai/PDTools' SimulatorPacket.cs),
        # a distinct field -- NOT gear 1's ratio. Real gear ratios start at 0x104:
        # 7 fixed slots, then one more slot at 0x120 that's normally 0 and only
        # populated for 8+-gear cars (GT7 quirk). Gear ratios previously read
        # from 0x100 were off by one, with gear_ratios[0] silently holding the
        # top-speed value instead of gear 1.
        transmission_top_speed = f(0x100)
        gear_ratios            = [f(0x104 + i*4) for i in range(8)]
        car_id                 = i(0x124)

        # ── Extended fields (Packet B / ~ / C) ────────────────────────────
        # Only present when the PS console is sent heartbeat 'C' and replies
        # with the longer packet. Falls back to None on plain packet A.
        pkt_len = len(data)
        wheel_rotation = steering_angular_velocity = None
        sway = heave = surge = None
        torque_vectors = energy_recovery = None
        surface_type = current_lap_ms = None
        wheel_steering_angle = wheel_base = car_category = None

        if pkt_len >= 316:   # Packet B
            wheel_rotation             = f(0x128)
            steering_angular_velocity  = f(0x12C)
            sway                       = f(0x130)
            heave                      = f(0x134)
            surge                      = f(0x138)

        throttle_filtered = brake_filtered = None
        if pkt_len >= 344:   # Packet ~ (Tilda) -- packet C carries these too
            throttle_filtered = b(0x13C) / 255.0   # after TCS / assists
            brake_filtered    = b(0x13D) / 255.0   # after ABS / assists
            torque_vectors  = [f(0x140 + i * 4) for i in range(4)]
            energy_recovery = f(0x150)

        if pkt_len >= 368:   # Packet C
            surface_type = tuple(
                chr(b(0x158 + i)) if b(0x158 + i) else "" for i in range(4)
            )  # T=tarmac, C=curb/kerb, D=dirt, G=grass, S=sand, s=snow -- per wheel FL/FR/RL/RR
            current_lap_ms       = i(0x15C)   # live in-progress lap time, ms
            wheel_steering_angle = (f(0x160), f(0x164))  # front-left, front-right, radians
            wheel_base           = f(0x168)  # meters
            car_category = "".join(
                chr(b(0x16C + i)) for i in range(4) if b(0x16C + i)
            )  # e.g. "GR3", "GRX"

        real_steer, src = None, None
        if wheel_steering_angle is not None:
            real_steer, src = (wheel_steering_angle[0] + wheel_steering_angle[1]) / 2.0, "wheel"
        elif wheel_rotation is not None:
            real_steer, src = wheel_rotation, "rotation"
        if real_steer is not None and math.isfinite(real_steer):
            norm = _normalise_steering(real_steer, src, steering, car_id, speed_kmh)
            if norm is not None:
                steering, steering_source = norm, src

        flags_8e = b(0x8E)
        flags_8f = b(0x8F)
        flags_93 = b(0x93)  # NOTE: this is NOT a flags byte -- documented as an
                             # unused/padding byte right after `brake` in the packet
                             # struct. Kept here for raw visibility only.

        # flags_8e/flags_8f together form ONE 16-bit little-endian "SimulatorFlags"
        # field (flags_8e = low byte, flags_8f = high byte). Bit layout per the
        # community-documented GT7 packet struct (Nenkai/PDTools, MacManley/gt7-udp):
        flags16 = flags_8e | (flags_8f << 8)
        car_on_track     = bool(flags16 & (1 << 0))
        paused           = bool(flags16 & (1 << 1))
        loading          = bool(flags16 & (1 << 2))
        in_gear          = bool(flags16 & (1 << 3))
        has_turbo        = bool(flags16 & (1 << 4))
        rev_limit_alert  = bool(flags16 & (1 << 5))
        handbrake_active = bool(flags16 & (1 << 6))
        lights_active    = bool(flags16 & (1 << 7))
        high_beams       = bool(flags16 & (1 << 8))
        low_beams        = bool(flags16 & (1 << 9))
        asm_active       = bool(flags16 & (1 << 10))
        tcs_active       = bool(flags16 & (1 << 11))

        # NOTE: there's no known "in pit" bit in flags16. `flags_8f & 0x02` is
        # bit 9 (low_beams) per the table above -- using it as an "in pit"
        # signal produces false positives any time headlights are toggled
        # (tunnels, night races, manual toggle). Disabled until a real
        # pit-lane bit is identified and verified against footage; left as
        # `False` (rather than None) so downstream bool/float consumers
        # (race_analyst.pit_flag, dashboard's PIT label) degrade safely
        # instead of crashing or misreporting.
        in_pit   = False

        return {
            "track_name":       _track,
            "car_name":         _car,
            "packet_id":        packet_id,
            "lap_number":       current_lap,
            "track_position":   _cum_dist,
            "world_x":          wx,
            "world_y":          wy,
            "world_z":          wz,
            "heading":          heading,
            "speed_kmh":        speed_kmh,
            "throttle":         b(0x91) / 255.0,
            "brake":            b(0x92) / 255.0,
            "steering":         steering,
            "steering_source":  steering_source,
            "gear":             current_gear,
            "suggested_gear":   suggested_gear,
            "rpm":              rpm,
            "max_rpm":          rpm_limiter,
            "rpm_warning":      rpm_warning,
            "rpm_limiter":      rpm_limiter,
            "tyre_temp_fl":     tyre_temp_fl,
            "tyre_temp_fr":     tyre_temp_fr,
            "tyre_temp_rl":     tyre_temp_rl,
            "tyre_temp_rr":     tyre_temp_rr,
            "tyre_slip_fl":     slip_fl,
            "tyre_slip_fr":     slip_fr,
            "tyre_slip_rl":     slip_rl,
            "tyre_slip_rr":     slip_rr,
            "susp_fl":          susp_fl,
            "susp_fr":          susp_fr,
            "susp_rl":          susp_rl,
            "susp_rr":          susp_rr,
            "vel_x":            vx,
            "vel_y":            vy,
            "vel_z":            vz,
            "ang_x":            ang_x,
            "ang_y":            ang_y,
            "ang_z":            ang_z,
            "fuel_remaining":   fuel_remaining,
            "fuel_capacity":    fuel_capacity,
            "is_ev":            is_ev,
            "boost":            boost,
            "oil_temp":         oil_temp,
            "water_temp":       water_temp,
            "oil_pressure":     oil_pressure,
            "ride_height_mm":   ride_height,
            "clutch":           clutch,
            "clutch_engaged":   clutch_engaged,
            "rpm_after_clutch": rpm_after_clutch,
            "gear_ratios":      gear_ratios,
            "tyre_radius_m":    tyre_diam_rl,    # GT7's "diameter" field times rad/s gives m/s, so it is a radius
            "transmission_top_speed": transmission_top_speed,
            "total_laps":       total_laps,
            "current_position": current_pos,
            "total_positions":  total_positions,
            "grid_position":    current_pos if current_pos > 0 else None,
            "grid_cars":        total_positions if total_positions > 0 else None,
            "best_lap_ms":      best_lap_ms,
            "last_lap_ms":      last_lap_ms,
            "in_pit":           in_pit,
            "car_on_track":     car_on_track,
            "paused":           paused,
            "loading":          loading,
            "in_gear":          in_gear,
            "has_turbo":        has_turbo,
            "rev_limit_alert":  rev_limit_alert,
            "handbrake_active": handbrake_active,
            "lights_active":    lights_active,
            "high_beams":       high_beams,
            "low_beams":        low_beams,
            "asm_active":       asm_active,
            "tcs_active":       tcs_active,
            "car_id":           car_id,
            "flags_8e":         flags_8e,
            "flags_8f":         flags_8f,
            "flags_93":         flags_93,
            "time_of_day":      i(0x80),
            "est_top_speed":    h(0x8C),
            # Extended (Packet B / ~ / C) -- None when console only sends packet A
            "wheel_rotation":            wheel_rotation,
            "steering_angular_velocity": steering_angular_velocity,
            "sway":                      sway,
            "heave":                     heave,
            "surge":                     surge,
            "torque_vectors":            torque_vectors,
            "energy_recovery":           energy_recovery,
            "throttle_filtered":         throttle_filtered,
            "brake_filtered":            brake_filtered,
            "surface_type":              surface_type,
            "current_lap_ms":            current_lap_ms,
            "wheel_steering_angle":      wheel_steering_angle,
            "wheel_base":                wheel_base,
            "car_category":              car_category,
        }
    except Exception:
        return None

def _normalise_steering(angle, source, heading_estimate, car_id, speed_kmh):
    """Real steering angle (radians) -> -1..1, sign-matched to the old
    heading-rate estimate, or None until that sign has been learned from a
    first clear turn. See the Steering note near the top of this file."""
    global _steer_corr
    key = (car_id, source)
    lock = max(_steer_lock.get(key, 0.0), abs(angle), STEER_LOCK_FLOOR[source])
    _steer_lock[key] = lock
    # Only learn the sign from clear, moving turns -- parked or straight-line
    # noise would make it flap.
    if speed_kmh > 30.0 and abs(heading_estimate) > 0.005 and abs(angle) > 0.02:
        _steer_corr += angle * heading_estimate
    if _steer_corr == 0.0:
        return None   # sign not learned yet (no clear turn so far) -- caller keeps the estimate
    sign = -1.0 if _steer_corr < 0 else 1.0
    return max(-1.0, min(1.0, sign * angle / lock))

# Optional hook for the recorder: fn(parsed, mono), called on this receive thread
# for every good packet, with the packet's arrival time (time.monotonic()). It
# must be quick and must not touch Tk. An exception in it is contained (the
# packet still reaches the state and event logic) and logged once.
_packet_tap = None
_tap_error_logged = False

def set_packet_tap(fn) -> None:
    global _packet_tap, _tap_error_logged
    _packet_tap = fn
    _tap_error_logged = False

def _run_packet_tap(parsed, mono):
    global _tap_error_logged
    tap = _packet_tap
    if tap is None:
        return
    try:
        tap(parsed, mono)
    except Exception as e:
        if not _tap_error_logged:
            _tap_error_logged = True
            _log(f"[gt7udp] Packet tap error: {e}")

class BeamCounter:
    """Counts high beam flashes on every packet: the Dashboard looks ten times a second and would miss quick ones."""
    def __init__(self):
        self.on, self.count = False, 0

    def feed(self, on) -> int:
        if on and not self.on:
            self.count += 1
        self.on = bool(on)
        return self.count

_beam = BeamCounter()

def _ingest(raw):
    global _connected, _latest
    dec = _decrypt(raw)
    if dec is None:
        _diag_incr("decrypt_failures")
        return
    with _parse_lock:
        parsed = _parse(dec)
    if parsed is None:
        _diag_incr("parse_failures")
        return
    if "high_beams" in parsed:
        parsed["high_beam_count"] = _beam.feed(parsed["high_beams"])
    global _last_packet_mono
    mono = time.monotonic()
    with _lock:
        _latest    = parsed
        _connected = True
        _last_packet_mono = mono
    _diag_update(last_good_packet_at=time.time())
    _run_packet_tap(parsed, mono)
    _check_events(parsed)

# ── Thread 1: heartbeat ────────────────────────────────────────────────────────
def _classify_send_error(e):
    """Turn a raw socket exception into a message someone can actually act on."""
    if isinstance(e, socket.gaierror):
        return (f"'{_ps4_ip}' doesn't look like a valid IP/hostname "
                f"({e.strerror if hasattr(e, 'strerror') else e})")
    if isinstance(e, OSError):
        code = e.errno
        if code == errno.ENETUNREACH:
            return f"network unreachable — PC has no route to {_ps4_ip} (wrong subnet / not connected to that network)"
        if code == errno.EHOSTUNREACH:
            return f"host unreachable — {_ps4_ip} isn't answering on the local network"
        if code == errno.ECONNREFUSED:
            return f"connection refused by {_ps4_ip} — is the game/console actually on and reachable?"
        if code in (errno.EACCES, 10013):   # 10013 = WSAEACCES on Windows
            return "permission denied sending UDP (check OS firewall/antivirus rules)"
        return f"{e.strerror or e} (errno {code})"
    return str(e)

def _heartbeat_thread():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    _log(f"[gt7udp] Heartbeat -> {_ps4_ip}:{SEND_PORT}")
    last_msg = None
    while True:
        try:
            sock.sendto(HEARTBEAT_MSG, (_ps4_ip, SEND_PORT))
            _diag_incr("heartbeats_sent")
            last_msg = None
        except Exception as e:
            msg = _classify_send_error(e)
            _diag_incr("heartbeat_errors")
            _diag_update(last_heartbeat_error=msg)
            if msg != last_msg:   # a repeating error used to flood the 50-line log ring
                _log(f"[gt7udp] Heartbeat error: {msg}")
                last_msg = msg
        time.sleep(HEARTBEAT_EVERY)

# ── Thread 2: receive ──────────────────────────────────────────────────────────
def _classify_bind_error(e):
    if isinstance(e, OSError):
        if e.errno == errno.EADDRINUSE:
            return (f"Port {RECV_PORT} is already in use — another copy of TRACE (or another "
                     "GT7 telemetry tool) is probably already running and listening on it. "
                     "Close it and relaunch.")
        if e.errno in (errno.EACCES, 10013):
            return f"Permission denied binding UDP port {RECV_PORT} (check firewall/OS permissions)."
        return f"Couldn't bind UDP port {RECV_PORT}: {e.strerror or e} (errno {e.errno})"
    return f"Couldn't bind UDP port {RECV_PORT}: {e}"

def _expected_ps4_ip():
    """Numeric IP `_ps4_ip` should currently resolve to, cached so the
    receive loop doesn't do a DNS lookup per packet. Returns None (meaning
    "don't filter") if `_ps4_ip` has never resolved successfully yet --
    better to accept an unverified sender than drop real telemetry because
    of a transient DNS hiccup on a hostname-configured console."""
    global _ps4_ip_resolved, _ps4_ip_resolved_for
    if _ps4_ip_resolved_for != _ps4_ip:
        try:
            _ps4_ip_resolved = socket.gethostbyname(_ps4_ip)
            _ps4_ip_resolved_for = _ps4_ip
        except OSError:
            # A different host than the cached one: its IP is no use here, and
            # keeping it would drop the new console's packets as "unexpected".
            _ps4_ip_resolved = None
    return _ps4_ip_resolved

BIND_RETRY_EVERY = 5.0   # seconds between re-bind attempts after a bind failure

def _bind_recv_socket():
    """Bind the telemetry receive socket, or return None and record why.

    Deliberately does NOT set SO_REUSEADDR. On UDP that option lets a second
    process share (Linux/macOS) or steal (Windows) an already-bound port,
    which meant two running copies of TRACE would silently split the packet
    stream between them, each seeing half a lap -- and _classify_bind_error's
    "another copy is already running" EADDRINUSE message, which is the single
    most useful thing we can tell someone here, would almost never fire.
    Letting the bind fail loudly is the more helpful behaviour."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.bind(("0.0.0.0", RECV_PORT))
    except OSError as e:
        sock.close()
        msg = _classify_bind_error(e)
        _diag_update(bind_error=msg)
        return None, msg
    sock.settimeout(1.0)
    _diag_update(bind_error=None)
    return sock, None

def _udp_thread():
    global _source
    sock, msg = _bind_recv_socket()
    if sock is None:
        # Keep retrying rather than killing the receive path for the life of
        # the process: the usual cause is another telemetry tool holding the
        # port, and closing that used to require restarting TRACE too because
        # _ensure_started() had already latched and would never respawn us.
        _log(f"[gt7udp] {msg}")
        _log(f"[gt7udp] Retrying every {BIND_RETRY_EVERY:.0f}s -- close the other tool and it will connect itself.")
        while sock is None:
            time.sleep(BIND_RETRY_EVERY)
            sock, msg = _bind_recv_socket()
        _log(f"[gt7udp] Port {RECV_PORT} free now -- bound successfully.")
    _log(f"[gt7udp] Listening on :{RECV_PORT}")
    while True:
        try:
            raw, addr = sock.recvfrom(4096)
            expected_ip = _expected_ps4_ip()
            if expected_ip is not None and addr[0] != expected_ip:
                _diag_incr("unexpected_source")
                continue  # not our configured PS4/PS5 -- ignore rather than parse/trust it
            _diag_incr("packets_received")
            _forward(raw)
            if _source is None:
                _source = "udp"
                _log("[gt7udp] Source: direct UDP")
            if _source == "udp":
                _ingest(raw)
        except socket.timeout:
            pass
        except Exception as e:
            _diag_update(last_recv_error=str(e))
            _log(f"[gt7udp] Receive error: {e}")
            time.sleep(1.0)

# ── Start ──────────────────────────────────────────────────────────────────────
_started = False
_start_lock = threading.Lock()

def _disable_quickedit():
    """Windows console QuickEdit: clicking in the console window freezes the
    process (and with it every _log() write on the receive thread) until a
    key is pressed. Turn it off; harmless when there is no console."""
    if not sys.platform.startswith("win"):
        return
    try:
        import ctypes
        k32 = ctypes.windll.kernel32
        h = k32.GetStdHandle(-10)          # STD_INPUT_HANDLE
        mode = ctypes.c_uint32()
        if k32.GetConsoleMode(h, ctypes.byref(mode)):
            k32.SetConsoleMode(h, (mode.value & ~0x0040) | 0x0080)   # -QUICK_EDIT +EXTENDED_FLAGS
    except Exception:
        pass

_play = None       # the demo's stop switch while a recording stands in for the console

def play(packets) -> None:
    """Take snapshots from `packets` (an iterator that keeps its own time) instead of a console; None goes back to normal.
    They go the same way live ones do. Used by the demo."""
    global _play, _connected, _latest, _last_packet_mono
    if _play is not None:
        _play.set()
        _play = None
    with _lock:
        _connected, _latest, _last_packet_mono = False, {}, None
    if packets is None:
        return
    stop = _play = threading.Event()

    def run():
        global _latest, _connected, _last_packet_mono
        for parsed in packets:
            if stop.is_set():
                return
            mono = time.monotonic()
            with _lock:
                _latest, _connected, _last_packet_mono = parsed, True, mono
            _run_packet_tap(parsed, mono)
            _check_events(parsed)
    threading.Thread(target=run, daemon=True).start()

def _ensure_started():
    global _started
    if _play is not None: return
    if _started: return
    with _start_lock:
        if _started: return
        _started = True
        _disable_quickedit()
        if FORWARD_TO:
            set_forward_targets(FORWARD_TO)
        threading.Thread(target=_heartbeat_thread, daemon=True).start()
        threading.Thread(target=_udp_thread,       daemon=True).start()

# ── Public API ─────────────────────────────────────────────────────────────────
def get(key: str) -> Any:
    _ensure_started()
    with _lock: return _latest.get(key)

def get_snapshot() -> dict:
    _ensure_started()
    with _lock: return dict(_latest)

def get_int(key: str) -> int:
    try: return int(get(key) or 0)
    except Exception: return 0

def get_float(key: str) -> float:
    try: return float(get(key) or 0.0)
    except Exception: return 0.0

def wait_for_connection(timeout: int = 60) -> str | None:
    _ensure_started()
    _log(f"[gt7udp] Heartbeat -> {_ps4_ip}:{SEND_PORT}  |  Listening on :{RECV_PORT}")
    deadline = time.monotonic() + timeout
    dots = 0
    while time.monotonic() < deadline:
        ok = is_connected()   # fresh packets, not just "ever connected"
        with _lock:
            src = _source
            spd = _latest.get("speed_kmh") or 0.0
            pos = (_latest.get("world_x") or 0, _latest.get("world_z") or 0)
        if ok:
            _log(f"\n[gt7udp] Connected via {src}!  "
                  f"speed={spd:.1f} km/h  pos=({pos[0]:.0f}, {pos[1]:.0f})")
            return _track
        # Fail fast on a fatal bind error instead of burning the full timeout.
        if get_diagnostics()["bind_error"]:
            _log(f"\n[gt7udp] {get_diagnostics()['bind_error']}")
            return None
        if dots % 10 == 0: _log("  ...", end="")
        dots += 1
        time.sleep(0.1)
    reason = get_last_error() or "no reason determined"
    _log(f"\n[gt7udp] Timeout after {timeout}s.")
    _log(f"  -> {reason}")
    return None

# ── Console auto-discovery ───────────────────────────────────────────────────
# Entirely separate from the heartbeat/receive sockets above -- its own
# throwaway broadcast socket, opened and closed within the call. Purely a
# convenience for filling in the console-IP field; nothing else here depends
# on it, and it's never started automatically.
#
# The two consoles speak different versions of the discovery protocol on
# different ports (Sony's Remote Play discovery, as documented by chiaki):
# PS4 listens on 987 for version 00020020, PS5 on 9302 for 00030010. Only the
# PS5 pair used to be sent, so Auto-Detect could never find a PS4.
DISCOVERY_TARGETS = (
    (987,  "00020020"),   # PS4
    (9302, "00030010"),   # PS5
)

def _discovery_query(protocol_version: str) -> bytes:
    return f"SRCH * HTTP/1.1\ndevice-discovery-protocol-version:{protocol_version}\n".encode("ascii")

def discover_ps_ip(timeout: float = 2.0) -> str | None:
    """Broadcast a PS4 and a PS5 device-discovery query on the local network
    and return the IP of whichever console answers first, or None if nothing
    replies within `timeout` seconds (no console on, wrong network/subnet,
    or a router that blocks broadcast traffic). Consoles answer with an
    HTTP-style status line ("HTTP/1.1 200 Ok", or 620 in rest mode); anything
    else that happens to arrive on the socket is ignored."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sent = False
        for port, version in DISCOVERY_TARGETS:
            try:
                sock.sendto(_discovery_query(version), ("<broadcast>", port))
                sent = True
            except OSError:
                pass  # still try the other console type
        if not sent:
            return None
        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return None
            sock.settimeout(remaining)
            try:
                data, addr = sock.recvfrom(1024)
            except socket.timeout:
                return None
            except OSError:
                continue   # e.g. Windows ICMP "connection reset" -- keep listening
            if data.startswith(b"HTTP/"):
                return addr[0]
    except OSError:  # socket.timeout is an OSError subclass
        return None
    finally:
        sock.close()

# ── Fuel & tyre strategy (live estimates) ─────────────────────────────────────
# GT7 reports fuel (as a % of the tank for nearly every car) and tyre
# temperatures, but NOT tyre wear. Everything below is derived from the
# live stream and is an estimate -- StintTracker.snapshot() says how much
# data each number is based on so the UI can show that honestly.
FUEL_WINDOW_LAPS = 5       # median fuel burn over the last N clean laps
FUEL_SAFETY_LAPS = 0.5     # reserve, in laps of fuel, kept when suggesting a pit lap / checking the finish
FUEL_MIN_LAP_USE = 0.05    # % -- a "lap" that used less fuel than this isn't a real lap (pause / glitch)
REFUEL_JUMP_PCT  = 0.5     # fuel gained between two samples = a refuel (also treated as a tyre change)
TYRE_HOT_C       = 100.0   # same thresholds as the dashboard's tyre colours / alerts
TYRE_COLD_C      = 60.0
PACE_MIN_LAPS    = 3       # clean stint laps needed before a pace-loss estimate is shown
TREND_MIN_LAPS   = 4       # ... and before a per-lap trend is shown
PACE_SPIKE       = 1.03    # a lap this much slower than BOTH neighbours is a one-off (traffic / off-track), not wear
_PACE_BANDS = ((0.3, "Fresh"), (0.8, "Good"), (1.5, "Fading"), (float("inf"), "Worn"))


def _median(values):
    vals = sorted(values)
    n = len(vals)
    if n == 0:
        return None
    mid = n // 2
    return vals[mid] if n % 2 else (vals[mid - 1] + vals[mid]) / 2.0


def _valid_pace_laps(laps):
    """Drop laps that say nothing about the tyres: anything over 25 % off the
    stint median (spin, pit lane, red flag) and one-off spikes that are
    slower than *both* neighbouring laps by PACE_SPIKE (traffic, off-track).
    A steady fade never trips either test."""
    if not laps:
        return []
    med = _median(laps)
    laps = [t for t in laps if t <= med * 1.25]
    return [t for i, t in enumerate(laps)
            if not (0 < i < len(laps) - 1 and t > PACE_SPIKE * max(laps[i - 1], laps[i + 1]))]


def _theil_sen(ys):
    """Median of all pairwise slopes of ys against 0..n-1 -- a trend that a
    single slow lap can't drag around the way a least-squares line can."""
    slopes = [(ys[j] - ys[i]) / (j - i)
              for i in range(len(ys)) for j in range(i + 1, len(ys))]
    return _median(slopes)


class StintTracker:
    """Rolling fuel-burn and tyre-stint estimates from the live telemetry
    stream. Feed it every snapshot with update(); read the numbers with
    snapshot(). Pure Python and independent of Tk, so it is unit-tested.

    * Fuel per lap is the median of the last FUEL_WINDOW_LAPS *clean* laps
      (no refuel, no restart), so one off-track lap or a lift-and-coast lap
      can't skew it.
    * A refuel is treated as a pit stop with a tyre change and starts a new
      stint; reset_stint() does the same by hand (e.g. a tyre-only stop).
    * Tyre state is the pace lost against the stint's best clean lap. Fuel
      burn-off makes the car quicker as the stint goes on, which hides some
      wear, so this under-reads rather than over-reads."""

    def __init__(self):
        self.reset_all()

    def reset_all(self):
        """Forget everything -- new car, new session or a race restart."""
        self._fuel_laps = deque(maxlen=FUEL_WINDOW_LAPS)
        self._prev_lap = 0
        self._prev_fuel = None
        self._lap_start_fuel = None
        self._lap_dirty = False
        self._total_laps = 0
        self._last_fuel = None
        self._heat = self._new_heat()
        self._last_heat = None
        self.reset_stint()

    def reset_stint(self):
        """Fresh tyres: start a new stint (pace history restarts)."""
        self._stint_laps = []    # lap times (s) of clean laps after the stint's first lap
        self._stint_age = 0      # laps completed this stint

    @staticmethod
    def _new_heat():
        return {"n": 0, "hot": 0, "cold": 0, "front": 0.0, "rear": 0.0}

    def _begin(self, lap, fuel):
        self._prev_lap = lap
        self._lap_start_fuel = fuel
        self._lap_dirty = False
        self._heat = self._new_heat()

    def update(self, lap_number, total_laps, fuel, last_lap_ms, temps=None, speed_kmh=0.0):
        """Call once per telemetry snapshot. `temps` is (fl, fr, rl, rr) in C."""
        try:
            lap = int(lap_number or 0)
            fuel = None if fuel is None else float(fuel)
        except (TypeError, ValueError):
            return
        if fuel is None or lap <= 0:
            return
        self._total_laps = int(total_laps or 0)
        self._last_fuel = fuel

        if self._prev_lap == 0 or self._lap_start_fuel is None:
            self._begin(lap, fuel)
            self._prev_fuel = fuel
            return
        if lap < self._prev_lap or lap > self._prev_lap + 1:
            # race restarted or laps were skipped: nothing learned so far can be trusted
            self._fuel_laps.clear()
            self.reset_stint()
            self._begin(lap, fuel)
            self._prev_fuel = fuel
            return

        if self._prev_fuel is not None and fuel - self._prev_fuel > REFUEL_JUMP_PCT:
            self._lap_dirty = True      # this lap's burn is meaningless
            self.reset_stint()          # ... and a stop means new tyres

        if temps and speed_kmh > 20:
            vals = [float(x) for x in temps if x is not None]
            if len(vals) == 4 and all(v > 0 for v in vals):
                h = self._heat
                h["n"] += 1
                h["hot"] += 1 if max(vals) > TYRE_HOT_C else 0
                h["cold"] += 1 if min(vals) < TYRE_COLD_C else 0
                h["front"] += (vals[0] + vals[1]) / 2.0
                h["rear"] += (vals[2] + vals[3]) / 2.0

        if lap == self._prev_lap + 1:
            self._finish_lap(fuel, last_lap_ms)
            self._begin(lap, fuel)
        self._prev_fuel = fuel

    def _finish_lap(self, fuel, last_lap_ms):
        used = self._lap_start_fuel - fuel
        lap_s = (last_lap_ms / 1000.0) if (last_lap_ms and last_lap_ms > 0) else None
        if not self._lap_dirty and used >= FUEL_MIN_LAP_USE:
            self._fuel_laps.append(used)
            # the first lap of a stint (standing start / out-lap, cold tyres) is slow for
            # reasons that aren't wear, so it never goes into the pace history
            if lap_s and self._stint_age > 0:
                self._stint_laps.append(lap_s)
        self._stint_age += 1
        h = self._heat
        if h["n"] >= 5:
            self._last_heat = {
                "front_avg": h["front"] / h["n"],
                "rear_avg":  h["rear"] / h["n"],
                "pct_hot":   100.0 * h["hot"] / h["n"],
                "pct_cold":  100.0 * h["cold"] / h["n"],
            }

    def snapshot(self):
        """Current estimates. Anything that can't be known yet is None."""
        fpl = _median(self._fuel_laps)
        out = {
            "fuel_per_lap": fpl, "fuel_basis_laps": len(self._fuel_laps),
            "laps_of_fuel": None, "spare_laps": None, "laps_to_run": None, "stop_needed": None,
            "pit_by_lap": None, "stint_age": self._stint_age,
            "stint_clean_laps": 0, "pace_loss_s": None, "trend_s_per_lap": None,
            "tyre_state": None, "heat": self._last_heat,
        }
        if fpl and fpl > 0 and self._last_fuel is not None:
            laps_of_fuel = self._last_fuel / fpl
            out["laps_of_fuel"] = laps_of_fuel
            lap = self._prev_lap
            is_race = self._total_laps > 0 and 0 < lap <= self._total_laps
            if is_race and self._lap_start_fuel is not None:
                laps_to_run = self._total_laps - lap + 1          # includes the current lap
                spare = self._lap_start_fuel / fpl - laps_to_run   # fixed for the whole lap
                out["spare_laps"] = spare
                out["laps_to_run"] = laps_to_run
                out["stop_needed"] = spare < FUEL_SAFETY_LAPS
            else:
                out["stop_needed"] = True   # no race distance known: always show a pit-by lap
            if out["stop_needed"]:
                can_finish = int(math.floor(laps_of_fuel - FUEL_SAFETY_LAPS))
                out["pit_by_lap"] = lap + max(0, can_finish - 1)

        if self._stint_laps:
            valid = _valid_pace_laps(self._stint_laps)
            out["stint_clean_laps"] = len(valid)
            if len(valid) >= PACE_MIN_LAPS:
                recent = min(valid[-2:])   # the better of the last two, so one bad lap can't fake a verdict
                out["pace_loss_s"] = max(0.0, recent - min(valid))
                for limit, label in _PACE_BANDS:
                    if out["pace_loss_s"] < limit:
                        out["tyre_state"] = label
                        break
            if len(valid) >= TREND_MIN_LAPS:
                out["trend_s_per_lap"] = _theil_sen(valid)
        return out
