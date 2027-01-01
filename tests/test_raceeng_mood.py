from types import SimpleNamespace

from gt7telem.raceeng import controller as C
from gt7telem.raceeng.drive import Drive
from gt7telem.raceeng.extras import Extras
from gt7telem.raceeng.live import Engineer, Setup
from gt7telem.raceeng.mood import Mood, corrections


def smooth(saw=False):
    return [{"track_position": i * 10.0, "steering": (0.3 if i % 4 < 2 else -0.3) if saw else (0.3 if i % 100 < 50 else 0.0), "throttle": 1.0, "brake": 0.0}
            for i in range(400)]


def make():
    said = []
    e = SimpleNamespace(radio=SimpleNamespace(chattiness="normal"), setup=SimpleNamespace(chattiness="normal"), lap=1)
    m = Mood(e, lambda key, *_a, **_k: said.append(key))
    return m, e, said


def drive(m, laps):
    for t, mistakes, *saw in laps:
        m.lap(t, smooth(bool(saw)), not mistakes, mistakes)


def test_calm_driving_is_left_alone():
    m, e, said = make()
    drive(m, [(90.0, 0), (90.3, 0), (89.9, 0), (90.2, 1), (90.1, 0), (91.0, 0), (90.0, 0)] * 3)
    assert said == [] and ("tidy" in m.words_now() or "fine" in m.words_now())


def test_a_messy_patch_gets_one_calm_word_then_quiet():
    m, e, said = make()
    drive(m, [(90.0, 0)] * 5 + [(93.0, 2), (94.0, 1)])
    assert said == ["calm"] and e.radio.chattiness == "quiet" and "messy" in m.words_now()
    drive(m, [(90.1, 0), (90.0, 0)])
    assert said == ["calm", "settled"] and e.radio.chattiness == "normal"


def test_still_messy_means_take_a_break():
    m, e, said = make()
    drive(m, [(90.0, 0)] * 5 + [(93.0, 2), (94.0, 1), (93.0, 1), (93.5, 2), (94.0, 1), (93.0, 1), (93.0, 1)])
    assert said[:2] == ["calm", "take_break"] and len(said) <= 3


def test_fighting_the_car_shows_without_mistakes():
    assert corrections(smooth(True)) > 5 * corrections(smooth()) and corrections([]) == 0
    m, e, said = make()
    drive(m, [(90.0, 0)] * 5 + [(92.0, 0, True), (92.0, 0, True)])
    assert said == ["calm"]


def test_restarts():
    m, e, said = make()
    for t in (0, 100, 2000, 2100):
        m.restarted(t)
    assert said == []
    m.restarted(2200)
    assert said == ["restarts"]
    m.on = False
    for t in (2300, 2310, 2320):
        m.restarted(t)
    drive(m, [(90.0, 0)] * 5 + [(93.0, 2), (94.0, 2)])
    assert said == ["restarts"]


def test_wired_into_the_engineer():
    e = Engineer(Setup(tyre_wear=False))
    x = Extras(e)
    d = Drive(e, x)
    for start in range(4):
        for lap in (1, 2):
            snap = {"lap_number": lap, "total_laps": 9, "speed_kmh": 150.0, "track_position": 100.0, "fuel_remaining": 90.0}
            for k in range(6):
                now = start * 60.0 + lap * 20 + k
                e.feed(snap, now), x.feed(snap, now), d.feed(snap, now)
    assert any("restarts" in c.text for c in e.radio.queue)
    d.answer("mood")
    assert any("Too early" in c.text for c in e.radio.queue)
    C.apply_drive(d, {"ENGINEER_MOOD": False})
    assert not d.mood.on
