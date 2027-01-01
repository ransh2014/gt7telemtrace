import io
import json
import math
import random

import pytest

from gt7telem.core import recorder as rc
from gt7telem.core.samplelog import BLOCK, Row, SampleLog, dump_recording, plain


def packet(i, rnd):
    d = {k: rnd.uniform(-3000, 3000) for k in ("world_x", "world_y", "world_z", "speed_kmh", "rpm", "sway", "track_position", "fuel_remaining")}
    return {**d, "lap_number": i // 50 + 1, "gear": i % 8, "in_pit": i % 7 == 0, "car_id": 3521, "surface_type": ("T", "C", "", "G"), "car_category": "GR3",
            "current_lap_ms": i * 33, "flags_8e": 255, "steering_source": "wheel" if i % 3 else "heading", "wheel_steering_angle": (0.1234567, -0.2),
            "torque_vectors": [0.5, 0.25, -1.0, float(i)] if i % 90 else []}


def samples(n):
    rnd = random.Random(3)
    return [rc.sample_dict(packet(i, rnd), 0.0, i / 30) for i in range(n)]


def test_every_value_and_type_comes_back():
    src = samples(BLOCK * 2 + 10)
    log = SampleLog(src)
    assert len(log) == len(src) and list(log) == src
    for i in (0, 89, 90, 91, BLOCK - 1, BLOCK, len(src) - 1, -1):
        assert log[i] == src[i] and [type(v) for v in log[i].values()] == [type(v) for v in src[i].values()]
        assert list(log[i]) == list(src[i])
    assert log[-1]["lap_number"] == src[-1]["lap_number"] and log[0].get("nope", 7) == 7
    with pytest.raises(KeyError):
        log[0]["nope"]
    with pytest.raises(IndexError):
        log[len(src)]
    assert list(log[5:1500][1:4]) == src[6:9] and len(log[-3:]) == 3 and not SampleLog()


def test_samples_that_do_not_pack_are_kept_as_they_are():
    a, b = samples(2)
    odd = [{**a, "rpm": math.inf}, {**a, "lap_number": 2 ** 40}, {**a, "speed_kmh": 1 / 3}, {**a, "car_category": None}, {"lap_number": 1}, {}, {**b, "gear": 2.0}]
    src = [a, *odd, *[b] * 200]
    log = SampleLog(src)
    assert list(log) == src and [log[i] for i in range(len(src))] == src
    assert isinstance(log[-1], Row)      # back to packed afterwards


def test_a_batch_packs_the_same_as_one_at_a_time():
    src = samples(700)
    odd = [{**src[0], "rpm": math.nan}, {**src[0], "lap_number": -2 ** 40}, {**src[0], "torque_vectors": [0.1, 0.2, 0.3, 0.4]}, {"lap_number": 3}]
    for batch in (src, src[1:89], [*src[:50], *odd[1:], *src[50:]], [odd[3], *src[:5]], []):
        log = SampleLog()
        for i in range(0, len(batch), 40):
            log.extend(batch[i:i + 40])
        assert len(log) == len(batch) and list(log) == batch
        assert [[type(v) for v in s.values()] for s in log] == [[type(v) for v in s.values()] for s in batch]
    log = SampleLog(src[:2])
    log.extend([odd[0]])
    assert math.isnan(log[2]["rpm"])


def test_a_race_file_reads_back_the_same(tmp_path):
    import pandas as pd

    from gt7telem.analysis import race_charts
    from gt7telem.core.samplelog import load_recording
    from gt7telem.raceeng.data import laps_from_race, load_race_file
    src = samples(700)
    weird = [{"lap_number": 1, "t": 0.0, "speed_kmh": None}, {"lap_number": 1, "t": 1}, 5]
    for n, rows in enumerate((src, src[1:80], weird, [{"t": 1.0}, src[0]])):
        p = tmp_path / f"{n}.json"
        data = rc.build_race_data("ts", "t", "c", "", "", 9.0, rows, [])
        p.write_text(json.dumps(data), encoding="utf-8")
        got = load_recording(p)
        assert list(got["samples"]) == rows and {k: v for k, v in got.items() if k != "samples"} == {k: v for k, v in data.items() if k != "samples"}
        assert load_race_file(p) == laps_from_race(data)
        pd.testing.assert_frame_equal(race_charts.load_race(p)[1], race_charts.load_race_data(data)[1])
    assert isinstance(load_recording(tmp_path / "0.json")["samples"], SampleLog)


def test_saved_file_is_the_same_as_from_plain_dicts():
    src = samples(300)
    for data in (rc.build_race_data("ts", "tr\u00e4ck", "car", "", "", 10.0, src, [1.5]), {"samples": src, "after": 1}, {"samples": []}, {"no": "samples"}, [1, 2]):
        want = json.dumps(data, separators=(",", ":"))
        variants = [data]
        if isinstance(data, dict) and "samples" in data:
            variants.append({**data, "samples": SampleLog(data["samples"])})
        for v in variants:
            f = io.StringIO()
            dump_recording(v, f)
            assert f.getvalue().replace("-0.0,", "0.0,") == want.replace("-0.0,", "0.0,")
            assert json.dumps(v, separators=(",", ":"), default=plain).replace("-0.0,", "0.0,") == want.replace("-0.0,", "0.0,")


def test_race_recording_is_packed_and_reads_the_same():
    s = rc.Session()
    rc.race_begin(s, 0.0)
    assert isinstance(s.race_samples, SampleLog) and not s.race_samples
    rnd, plain_rows = random.Random(3), samples(400)
    for i in range(400):
        rc.race_step(s, packet(i, rnd), i / 30, 30, print, lambda: None)
    assert list(s.race_samples) == plain_rows
    got = rc.race_end(s)
    assert rc.laps_driven(got) == rc.laps_driven(plain_rows) == 8 and s.race_samples == []


def test_the_menu_and_dashboard_start_without_the_chart_libraries():
    import subprocess
    import sys
    code = "import sys, gt7telem.launcher; print([m for m in ('pandas', 'matplotlib', 'PIL') if m in sys.modules])"
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "[]"
