import math

from gt7telem.data import trackdetect as td

SUGO = "SUGO International Racing Course"


def _lap(x0=100.0, z0=-200.0, heading=10.0, length=3586.0, n=400):
    """Straight-ish synthetic lap leaving (x0,z0) at `heading` degrees."""
    h = math.radians(heading)
    step = length / n
    return [{"world_x": x0 + math.cos(h) * step * i, "world_z": z0 + math.sin(h) * step * i}
            for i in range(n)]


def _store(tmp_path):
    return td.FingerprintStore(tmp_path / "a.json", tmp_path / "b.json")


def test_fingerprint_position_and_heading():
    fp = td.fingerprint_of(_lap())
    assert abs(fp["x"] - 100.0) < 0.2 and abs(fp["z"] + 200.0) < 0.2
    assert td.angle_diff(fp["heading"], 10.0) < 0.5


def test_fingerprint_needs_movement_and_coords():
    assert td.fingerprint_of([]) is None
    assert td.fingerprint_of([{"world_x": 0, "world_z": 0}] * 5) is None
    assert td.fingerprint_of([{"world_x": 5, "world_z": 5}] * 5) is None


def test_angle_diff_wraps():
    assert td.angle_diff(359, 1) == 2


def test_learn_and_match(tmp_path):
    st = _store(tmp_path)
    fp = td.fingerprint_of(_lap())
    assert st.add(SUGO, fp) is True
    assert st.add(SUGO, fp) is False            # near-identical is not stored twice
    near = td.fingerprint_of(_lap(x0=104.0, z0=-197.0, heading=18.0))
    assert st.match(near)[0][0] == SUGO
    far = td.fingerprint_of(_lap(x0=400.0))
    assert st.match(far) == []
    assert st.match(td.fingerprint_of(_lap(heading=100.0))) == []   # other direction


def test_store_persists(tmp_path):
    _store(tmp_path).add(SUGO, td.fingerprint_of(_lap()))
    assert _store(tmp_path).known_layouts() == [SUGO]


def test_shared_rows_match(tmp_path):
    st = _store(tmp_path)
    st.set_shared([{"layout_name": SUGO, "x": 100, "z": -200, "heading": 10}, {"bad": 1}])
    assert st.match({"x": 101, "z": -199, "heading": 12})[0][0] == SUGO
    assert _store(tmp_path).known_layouts() == [SUGO]


def test_shortlist_by_length():
    assert SUGO in td.shortlist_by_length(3586)
    assert td.shortlist_by_length(0) == []
    assert td.shortlist_by_length(1) == []


def test_can_learn_rejects_wrong_length():
    assert td.can_learn(SUGO, _lap(length=3586))
    assert not td.can_learn(SUGO, _lap(length=2000))
    assert not td.can_learn("Nowhere", _lap())


def test_reverse_twin_is_symmetric_when_present():
    for name in list(td.layouts())[:200]:
        t = td.reverse_twin(name)
        if t:
            assert td.reverse_twin(t) == name

def _race(laps=3, per=400, lap0=0):
    """Race samples: optional lap-0 countdown, a grid run-up far from the line, then
    laps that each start on the line (the lap counter ticks up there)."""
    s = [{"lap_number": 0, "world_x": -300.0, "world_z": 50.0}] * lap0
    s += [{"lap_number": 1, "world_x": -300.0 + i, "world_z": 50.0} for i in range(60)]
    for k in range(laps):
        for smp in _lap(length=3586, n=per):
            s.append(dict(smp, lap_number=k + 2))
    return s


def test_rollover_and_race_fingerprints(tmp_path):
    st = _store(tmp_path)
    st.add(SUGO, td.fingerprint_of(_lap()))
    for lap0 in (0, 20):                       # with and without a lap-0 countdown
        race = _race(lap0=lap0)
        assert td.rollover_indexes(race, 2)
        hits = [h for fp in td.race_fingerprints(race) for h in st.match(fp)]
        assert hits and hits[0][0] == SUGO
    assert SUGO in td.shortlist_by_length(td.race_lap_lengths(_race())[0])


def test_race_step_offers_the_track_at_the_line(tmp_path, monkeypatch):
    st = _store(tmp_path)
    st.add(SUGO, td.fingerprint_of(_lap()))
    shown = []
    from types import SimpleNamespace

    from gt7telem.windows import dashboard
    app = SimpleNamespace(track_var=SimpleNamespace(get=lambda: ""), _td_store=st,
                          _td_rejected=set(), _show_track_offer=shown.append, _td_shape_step=lambda: None)
    dashboard.App._td_race_reset(app)
    monkeypatch.setattr(dashboard.session, "race_samples", [], raising=False)
    for smp in _race(laps=1):
        dashboard.session.race_samples.append(smp)
        dashboard.App._td_race_step(app)
    assert shown == [SUGO]
    assert app._td_race_done


def test_stray_notices_another_track_but_not_a_pit_lane():
    from gt7telem.data import trackshape
    s = td.Stray()
    way = trackshape.path("Circuit Gilles-Villeneuve")
    assert not any(s.feed("Circuit Gilles-Villeneuve", x + 40.0, z, 200.0, float(i)) for i, (x, z) in enumerate(way, 1))
    near = trackshape.path("Autumn Ring - GP").mean(axis=0) + 3000.0
    got = [s.feed("Autumn Ring - GP", near[0], near[1], v, 1000.0 + i * 0.5) for i, v in enumerate([200.0] * 12)]
    assert got.index(True) == 8                                    # five looks, a second apart
    assert not s.feed("a track nobody surveyed", near[0], near[1], 200.0, 2000.0)


def test_dashboard_replaces_an_old_track(monkeypatch):
    from gt7telem.windows.dashboard import App

    class Box:
        def __init__(self, v): self.v = v
        def get(self): return self.v
        def set(self, v): self.v = v

    class Fake:
        _td_correct, _td_left, _td_check, _show_track_offer = App._td_correct, App._td_left, App._td_check, App._show_track_offer
        _td_race_reset, _td_put_back = App._td_race_reset, App._td_put_back
        def __init__(self, v): self.track_var, self._td_rejected, self._td_auto, self.bars, self.log_msg = Box(v), set(), False, [], lambda m: None
        _td_shape_sure = False
        def _td_hide(self): self.bars.append("hidden")
        def _td_show_bar(self, text, *_a): self.bars.append(text)
        def _td_changed(self, was, name): self._td_was, self._td_guess = was, name
    a = Fake("Autumn Ring - GP")
    a._td_check([], lambda _s, _t: "Autumn Ring")
    assert a.track_var.get() == "Autumn Ring" and a._td_was == "Autumn Ring - GP"
    a._td_put_back()
    a._td_check([], lambda _s, _t: "Autumn Ring")
    assert a.track_var.get() == "Autumn Ring - GP"                 # told once that it was wrong: not again
    b = Fake("Autumn Ring - GP")
    b._td_left("Autumn Ring - GP")
    assert b.track_var.get() == ""
    b._show_track_offer("Suzuka Circuit")
    assert b.track_var.get() == "Suzuka Circuit" and b.bars == []
    c = Fake("my own track")
    c._td_check([], lambda _s, _t: "Autumn Ring")
    assert c.track_var.get() == "my own track"
    d = Fake("")
    d._td_check([], lambda _s, _t: "Autumn Ring")
    assert d.track_var.get() == "Autumn Ring"                      # nothing picked, but a whole lap says which it was


def test_a_layout_without_a_shape_is_known_by_its_length():
    def ring(length, jump=False):
        r = length / (2 * math.pi)
        out = [{"world_x": 5000 + r * math.cos(i / 1000 * 2 * math.pi), "world_z": r * math.sin(i / 1000 * 2 * math.pi)} for i in range(1001)]
        return out[:500] + out[600:] if jump else out
    assert td.by_length(ring(3629.0), "Nurburgring GP") == "Nurburgring Sprint"
    assert td.by_length(ring(5148.0), "Nurburgring GP") is None
    assert td.by_length(ring(4000.0, jump=True), "Nurburgring GP") is None
    assert td.by_length(ring(3629.0), "Suzuka Circuit") is None


def test_following_the_road_names_every_mapped_layout():
    """One lap of every surveyed layout from a random spot, off the line by a few metres: never a wrong name."""
    import random

    import numpy as np

    from gt7telem.data import trackshape
    rnd, right = random.Random(3), 0
    for name in td.layouts():
        way = trackshape.path(name)
        if way is None:
            continue
        at, off, f, got = rnd.randrange(len(way)), 0.0, td.Follow(), set()
        way = np.vstack([way[at:], way[:at]])
        for a, b in zip(way, way[1:]):
            step = (b - a) / (np.hypot(*(b - a)) or 1.0)
            for k in (0.0, 0.5):
                off = 0.9 * off + rnd.gauss(0, 1.5)
                x, z = a + (b - a) * k + np.array([-step[1], step[0]]) * off
                got.add(f.feed(float(x), float(z)))
        name = trackshape.SAME_ROAD.get(name, name)
        assert got <= {None, name}, (name, got)
        right += name in got
    assert right >= 110


def test_a_shared_start_line_is_no_answer(tmp_path):
    from gt7telem.data import trackshape
    st = _store(tmp_path)
    x, z, h = next((x, z, h) for n, x, z, h in trackshape.starts() if n == "Autumn Ring - GP")
    fp = {"x": x, "z": z, "heading": h}
    st.add("Autumn Ring - GP", fp)
    assert [n for n, _d in st.match(fp)][0] == "Autumn Ring - GP" and st.only(fp) is None
    x, z, h = next((x, z, h) for n, x, z, h in trackshape.starts() if n == "Circuit Gilles-Villeneuve")
    assert st.only({"x": x, "z": z, "heading": h}) == "Circuit Gilles-Villeneuve"



def test_spa_24h_is_spa_with_another_pit_lane():
    """One road and one finish line (seen in a real race there): TRACE says Spa, and never takes a 24h layout you picked away."""
    import numpy as np

    from gt7telem.data import trackdetect, trackshape
    normal, long_race = "Circuit de Spa-Francorchamps", "Spa 24h Layout"
    assert np.array_equal(trackshape.path(normal), trackshape.path(long_race))
    lap = np.repeat(trackdetect._ring(normal), 3, axis=0)
    assert trackshape.layout_of(lap[:, 0], lap[:, 1]) == normal
    follow = trackdetect.Follow()
    assert {follow.feed(x, z) for x, z in np.vstack([lap, lap])} == {None, normal}
    assert trackshape.same_road(normal, long_race) and not trackshape.same_road("", normal) and not trackshape.same_road(normal, "Autumn Ring")
