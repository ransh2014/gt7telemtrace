import numpy as np
import pandas as pd

from gt7telem.analysis import chassis_events as ce


def _lap(n=400, step=5.0):
    pos = np.arange(n) * step
    return pd.DataFrame({
        "track_position": pos, "t": pos / 40.0, "speed_kmh": np.full(n, 150.0), "throttle": np.zeros(n),
        "brake": np.zeros(n), "tyre_slip_fl": np.ones(n), "tyre_slip_fr": np.ones(n), "tyre_slip_rl": np.ones(n),
        "tyre_slip_rr": np.ones(n), "ride_height_mm": np.full(n, 60.0), "surface_type": ["TTTT"] * n,
    })


def test_clean_lap_has_no_events():
    assert ce.detect_events(_lap()) == []


def test_each_kind_is_found_where_it_happens():
    d = _lap()
    d.loc[20:25, ["brake"]] = 0.9
    d.loc[20:25, ["tyre_slip_fl", "tyre_slip_fr"]] = 0.5          # front lock under braking, ~100-125 m
    d.loc[100:104, ["throttle"]] = 1.0
    d.loc[100:104, ["tyre_slip_rl", "tyre_slip_rr"]] = 1.4        # rear spin on the power, ~500 m
    d.loc[200:203, "ride_height_mm"] = 2.0                        # floor touching, ~1000 m
    d.loc[300:303, "surface_type"] = "CTTT"                       # kerb, ~1500 m
    evs = ce.detect_events(d)
    assert [e.kind for e in evs] == ["lockup", "wheelspin", "bottoming", "kerb"]
    assert evs[0].start_m == 100 and evs[0].end_m == 125 and abs(evs[0].peak - 0.5) < 1e-9
    assert evs[1].peak == 1.4 and evs[2].peak == 2.0 and evs[3].peak == 1.0
    assert evs[0].text() == "Front lock-up at 100-125 m"
    s = ce.summarise(evs)
    assert s["counts"] == {"lockup": 1, "wheelspin": 1, "bottoming": 1, "kerb": 1}


def test_single_sample_blips_and_slow_driving_are_ignored():
    d = _lap()
    d.loc[50, ["brake", "tyre_slip_fl", "tyre_slip_fr"]] = [0.9, 0.4, 0.4]       # one stray sample
    d.loc[60:70, "speed_kmh"] = 10.0
    d.loc[60:70, "ride_height_mm"] = 1.0                                          # parked, not bottoming
    assert ce.detect_events(d) == []


def test_nearby_bursts_merge_and_missing_columns_are_fine():
    d = _lap()
    d.loc[40:43, "ride_height_mm"] = 1.0
    d.loc[45:48, "ride_height_mm"] = 1.0       # 10 m after the first burst's end: separate events
    d.loc[60:62, "ride_height_mm"] = 1.0
    d.loc[63:65, "ride_height_mm"] = 1.0       # contiguous: one event
    assert [e.kind for e in ce.detect_events(d)].count("bottoming") == 3
    assert ce.detect_events(d[["track_position", "speed_kmh"]]) == []
    assert ce.detect_events(None) == []
