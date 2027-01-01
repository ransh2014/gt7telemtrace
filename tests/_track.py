"""A made-up circuit with real straights and corners, driven lap by lap. Each corner can be made slower on its own."""
import json
import math

CORNERS = ((600.0, 90.0, 90.0), (1300.0, 120.0, 60.0), (2100.0, 80.0, 110.0), (2900.0, 100.0, 100.0))     # start m, km/h, degrees
RADIUS = 40.0
LAP_M = 3600.0
TOP = 230.0


def lap(slow=None, early=None, t0=0.0, lap_no=None, fuel=80.0, hz=10.0, stop_s=0.0):
    """`slow`: {turn: km/h less through it}, `early`: {turn: metres braked too soon}."""
    slow, early = slow or {}, early or {}
    out, pos, t, x, z, hdg, dt = [], 0.0, t0, 0.0, 0.0, 0.0, 1 / hz
    spd = TOP
    while pos < LAP_M:
        brake, thr, yaw = 0.0, 1.0, 0.0
        for n, (start, v, deg) in enumerate(CORNERS, 1):
            v = v - slow.get(n, 0)
            length = math.radians(deg) * RADIUS
            point = start - 110.0 - early.get(n, 0)
            if point <= pos < start:
                spd, brake, thr = max(v, TOP - (TOP - v) * (pos - point) / 90.0), 0.8 if spd > v else 0.1, 0.0
            elif start <= pos < start + length:
                spd, brake, thr, yaw = v, 0.0, 0.3, v / 3.6 / RADIUS * (1 if n != 2 else -1)
        if thr == 1.0:
            spd = min(TOP, spd + 45.0 * dt)
        s = {"t": round(t, 3), "track_position": round(pos, 2), "speed_kmh": round(spd, 2), "throttle": thr, "brake": brake, "steering": yaw,
             "ang_y": yaw, "world_x": x, "world_z": z, "gear": 4, "rpm": 6000.0, "fuel_remaining": fuel - 3.0 * pos / LAP_M}
        if lap_no is not None:
            s["lap_number"] = lap_no
        out.append(s)
        hdg += yaw * dt
        x += spd / 3.6 * math.sin(hdg) * dt
        z += spd / 3.6 * math.cos(hdg) * dt
        pos += spd / 3.6 * dt
        t += dt
        if stop_s and pos > LAP_M - 200:
            for _i in range(int(stop_s * hz)):
                t += dt
                out.append({**out[-1], "t": round(t, 3), "speed_kmh": 0.0})
            stop_s = 0.0
    return out, t


def lap_file(samples, end, when="20261220_120000", car="Test Car", track="Test Ring"):
    return {"car": car, "track": track, "recorded_at": when, "lap_time_s": round(end - samples[0]["t"], 3), "samples": samples}


def save(folder, name, **kw):
    when = kw.pop("when", "20261220_120000")
    data = lap_file(*lap(**kw), when=when)
    folder.mkdir(parents=True, exist_ok=True)
    p = folder / name
    p.write_text(json.dumps(data), encoding="utf-8")
    return p, data


def race(plans, stop_after=()):
    rows, t, fuel = [], 0.0, 80.0
    for n, plan in enumerate([*plans, {}], 1):
        s, t = lap(t0=t, lap_no=n, fuel=fuel, stop_s=20.0 if n in stop_after else 0.0, **plan)
        rows += s if n <= len(plans) else s[:5]
        fuel = 80.0 if n in stop_after else fuel - 3.0
    return {"car": "Test Car", "track": "Test Ring", "recorded_at": "20261220_130000", "samples": rows}
