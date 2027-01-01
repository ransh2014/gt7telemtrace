"""Voice out, voice in, inputs and the controller. The Windows tests use the real offline voice and recogniser, with a
WAV file in place of the speakers and microphone; they are skipped where those don't exist."""
import os
import subprocess
import sys
import threading
import time

import pytest

from gt7telem.raceeng import controller, inputs, voice_in, voice_out
from gt7telem.raceeng.live import Setup


class FakeVoice:
    def __init__(self):
        self.said, self.active, self.overlap = [], 0, False
        self.name = "fake"

    def say(self, text):
        self.active += 1
        self.overlap |= self.active > 1
        time.sleep(0.02)
        self.said.append(text)
        self.active -= 1

    def close(self):
        pass


def wait_for(cond, seconds=5.0):
    end = time.time() + seconds
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.01)
    return False


def test_speaker_says_one_thing_at_a_time():
    fake = FakeVoice()
    sp = voice_out.Speaker(backend_factory=lambda: fake)
    for i in range(5):
        sp.say(str(i))
    assert sp.speaking
    assert wait_for(lambda: not sp.speaking)
    sp.close()
    assert fake.said == list("01234") and not fake.overlap


def test_recognised_lines_map_to_commands():
    assert voice_in.parse("0.92 when do I box") == "box"
    assert voice_in.parse("0.10 fuel") is None
    assert voice_in.parse("0 ") is None
    assert voice_in.parse("garbage") is None


def test_one_action_per_press():
    held = [set(), {"talk"}, {"talk"}, set(), {"talk", "mute"}]
    p = inputs.Pressed(read=lambda: held.pop(0))
    assert [p.poll() for _ in range(5)] == [[], ["talk"], [], [], ["mute", "talk"]]


def controller_with_fake(**kw):
    fake = FakeVoice()
    t = [100.0]
    c = controller.Controller(setup=Setup(**kw), speaker=voice_out.Speaker(backend_factory=lambda: fake),
                              listener=voice_in.Listener(lambda _c: None), clock=lambda: t[0])
    return c, fake, t


def frame(**kw):
    return {"lap_number": 1, "total_laps": 10, "fuel_remaining": 100, "fuel_capacity": 100, "speed_kmh": 200, **kw}


def test_controller_asks_speaks_answers_mutes_and_repeats():
    c, fake, t = controller_with_fake()
    c.post(frame())
    assert wait_for(lambda: fake.said) and "tyre wear" in fake.said[0].lower()
    c.command("yes")
    for cmd in ("laps",):
        t[0] += 10
        c.command(cmd)
        assert wait_for(lambda: any("laps to go" in s for s in fake.said))
    t[0] += 10
    c.command("mute")
    n = len(fake.said)
    c.command("fuel")
    assert wait_for(lambda: "burn rate" in c.state()["text"])
    assert len(fake.said) == n and c.state()["muted"]
    t[0] += 10
    c.command("unmute")
    c.command("repeat")
    assert wait_for(lambda: len(fake.said) > n) and "burn rate" in fake.said[-1]
    c.close()


def test_controller_posting_never_blocks():
    c, _fake, _t = controller_with_fake(tyre_wear=True)
    done = threading.Event()

    def flood():
        for _ in range(2000):
            c.post(frame())
        done.set()

    threading.Thread(target=flood, daemon=True).start()
    assert done.wait(2.0)
    c.close()


def test_history_is_read_from_recorded_races(tmp_path):
    folder = tmp_path / "spa" / "races"
    folder.mkdir(parents=True)
    samples = [{"lap_number": lap, "t": lap * 90.0 + i, "fuel_remaining": 100 - lap * 3 - i * 0.03, "speed_kmh": 200}
               for lap in range(1, 6) for i in range(30)]
    import json
    race = folder / "race_gt3_20260101_000000.json"
    race.write_text(json.dumps({"samples": samples}), encoding="utf-8")
    controller.write_compounds(race, ["Soft"])
    files = controller.race_files(tmp_path, "Spa", "GT3")
    assert files == [race]
    laps = controller.load_history(files)
    assert len(laps) == 4 and {lp["compound"] for lp in laps} == {"Soft"}


windows_voice = pytest.mark.skipif(not sys.platform.startswith("win"), reason="Windows speech only")


@windows_voice
@pytest.mark.parametrize("phrase,command", [("when do I box", "box"), ("how many laps", "laps"),
                                            ("how much fuel", "fuel")])
def test_real_offline_voice_is_understood_by_real_offline_recogniser(tmp_path, phrase, command):
    wav = tmp_path / "q.wav"
    env = dict(os.environ, TRACE_VOICE_WAV=str(wav), TRACE_WAV=str(wav))
    import base64
    line = base64.b64encode(phrase.encode()).decode() + "\n"
    out = subprocess.run(voice_out.powershell_command(voice_out.WINDOWS_SCRIPT), input=line, env=env,
                         capture_output=True, text=True, timeout=90).stdout.split("\n")
    if not out[0].startswith("ready") or "done" not in out[1]:
        pytest.skip(f"no Windows voice here: {out[:2]}")
    heard = subprocess.run(voice_out.powershell_command(voice_in.script(3)), input="listen\n", env=env,
                           capture_output=True, text=True, timeout=90).stdout.split("\n")
    if heard[0] == "unavailable":
        pytest.skip("no recogniser installed")
    assert voice_in.parse(heard[1]) == command, heard
